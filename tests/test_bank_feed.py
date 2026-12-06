"""Offline bank feed acceptance cases. All records are fictional."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from finfore.bank_feed import map_accounts, apply_batch, resolve_overlap, resolve_bank_review, review_queue
from finfore.history import account_balance_history
from finfore.models import Account, AccountType
from finfore.pipeline import import_csv
from finfore.store import Store


def charge(identifier, amount=40, name='Market', **fields):
    return dict(dict(account_id='checking', transaction_id=identifier, amount=amount,
                     name=name, date='2026-09-02', pending=False, iso_currency_code='USD'), **fields)


def page(cursor, added=(), modified=(), removed=(), has_more=False):
    return dict(next_cursor=cursor, added=added, modified=modified, removed=removed, has_more=has_more)


class BankFeedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PyQt6.QtWidgets import QApplication
        # Keep Qt alive while review dialogs and their deferred deletions run.
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / 'pilot.db')
        self.addCleanup(self.store.close)
        self.account = self.store.add_account(Account('Pilot', AccountType.CHECKING, 1000, date(2026,9,1)))
        map_accounts(self.store, 'item', {'checking': self.account})

    def apply(self, start, *pages):
        return apply_batch(self.store, 'item', start, pages)

    def statement(self):
        path = self.root / 'bank.csv'
        path.write_text('Posting Date,Description,Amount\n2026-09-02,Market,-40\n')
        return import_csv(self.store, str(path), self.account)

    def test_additional_account_backfill_keeps_original_cursor_and_card_history(self):
        self.apply('', page('existing', [charge('original')]))
        incoming = charge('second', account_id='second-account')
        backfill = page('later', [incoming], removed=[{'transaction_id': 'original'}])
        apply_batch(self.store, 'item', 'existing', [backfill],
                    new_account=('second-account', Account('Savings', AccountType.SAVINGS)))
        self.assertEqual(self.store.con.execute('SELECT cursor FROM bank_items').fetchone()[0], 'existing')
        self.assertFalse(review_queue(self.store))
        self.assertEqual(self.apply('existing', page('later', [incoming, charge('third')])), 1)
        self.assertEqual(len(self.store.transactions()), 3)

    def test_deposits_and_loan_use_separate_ledger_paths(self):
        from scripts.plaid_broker import supported_accounts
        records = [dict(account_id=subtype, name=subtype, type=kind, subtype=subtype,
                        balances=dict(iso_currency_code='USD', current=7500))
                   for subtype, kind in [('auto', 'loan'), ('money market', 'depository'), ('cd', 'depository')]]
        discovered = {a['id']: a for a in supported_accounts(records)}
        self.assertEqual({k: a['kind'] for k, a in discovered.items()},
                         {'auto': 'loan', 'cd': 'savings', 'money market': 'savings'})
        self.apply('', page('old', [charge('original')]))
        for name in ('cd', 'money market'):
            apply_batch(self.store, 'item', 'old', [page('history', [charge(name, -5, account_id=name)])],
                        new_account=(name, Account(name, AccountType.SAVINGS)))
        balances = {'auto': dict(balance=7500, date='2026-10-01')}
        loan = Account('Car', AccountType.LOAN, 8000, date(2026,9,1))
        apply_batch(self.store, 'item', 'old', [page('history')], new_account=('auto', loan),
                    loan_balances=balances)
        incoming = [charge('payment', account_id='auto'), charge('interest', -1, account_id='cd')]
        for cursor in ('old', 'next'):
            apply_batch(self.store, 'item', cursor, [page('next', incoming)], loan_balances=balances)
        saved = next(a for a in self.store.accounts() if a.type == AccountType.LOAN)
        self.assertEqual(saved.signed_balance, -7500)
        self.assertEqual(len(self.store.snapshots(saved.id)), 1)
        self.assertEqual(len(self.store.transactions()), 4)
        self.assertNotIn(saved.id, self.store.transactions().account_id.tolist())

    def test_loan_activity_replays_and_corrects_without_posting_spending(self):
        self.apply('', page('item-position'))
        loan = Account('Car', AccountType.LOAN, 7000, date(2026, 10, 1))
        def sync(start, end, changes, **kwargs):
            apply_batch(self.store, 'item', 'item-position', [page('item-position')],
                        loan_activity={'auto': dict(start=start, end=end, changes=changes)}, **kwargs)
        first = [charge('payment', account_id='auto')]
        sync('', 'one', first, new_account=('auto', loan))
        sync('', 'one', first)
        sync('one', 'two', [charge('payment', 55, account_id='auto')])
        self.assertEqual(self.store.con.execute('SELECT amount FROM loan_feed_activity').fetchall()[0][0], 55)
        self.assertTrue(self.store.transactions().empty)
        sync('two', 'three', [dict(transaction_id='payment', removed=True)])
        self.assertEqual(self.store.con.execute('SELECT count(*) FROM loan_feed_activity').fetchone()[0], 0)

    def test_overview_uses_posted_loan_activity_and_preserves_principal_readings(self):
        from finfore.history import networth_history
        loan = self.store.add_account(Account('Car', AccountType.LOAN, 910, date(2026,9,11)))
        self.store.add_snapshot(loan, date(2026,9,1), 1000)
        self.store.con.executemany("INSERT INTO loan_feed_activity VALUES (?,?,?,?,?,?,?)", [
            (loan, 'paid', '2026-09-05', 'Payment', -100, 'USD', 0),
            (loan, 'hold', '2026-09-06', 'Pending', -70, 'USD', 1)])
        owed = -account_balance_history(self.store, [loan])[loan]
        debt = networth_history(self.store, [loan]).debt
        for day, expected in [('01',1000), ('04',1003), ('05',904), ('06',905), ('11',910)]:
            self.assertAlmostEqual(owed.loc['2026-09-' + day], expected)
            self.assertAlmostEqual(debt.loc['2026-09-' + day], expected)

    def test_cutover_retry_and_csv_fallback(self):
        self.statement()
        original = int(self.store.transactions().iloc[0].id)
        self.store.review_transactions([original], 'Groceries', remember=False)
        batch = page('first', [charge('purchase'), charge('deposit', -100, 'Deposit')])
        self.assertEqual(self.apply('', batch), 1)
        self.assertEqual(self.apply('', batch), 0)
        self.assertEqual(self.statement(), (0,1))
        rows = self.store.transactions().set_index('id')
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows.loc[original,'category'], 'Groceries')
        self.assertEqual(rows.loc[original,'category_reviewed'], 1)
        self.assertEqual(account_balance_history(self.store).loc['2026-09-02',self.account], 1060)
        self.assertEqual(self.store.con.execute("SELECT local_id FROM bank_entries WHERE remote_id='purchase'").fetchone()[0], original)

    def test_pending_correction_and_removal_review(self):
        self.apply('', page('a', [charge('hold', pending=True)]))
        self.apply('a', page('b', [charge('posted', 48)], removed=[{'transaction_id':'hold'}]))
        self.apply('b', page('c', modified=[charge('posted', 50)]))
        self.apply('c', page('d', removed=[{'transaction_id':'posted'}]))
        self.assertEqual(list(self.store.transactions().amount), [-50])
        self.assertEqual(dict(self.store.con.execute('SELECT remote_id,status FROM bank_entries')),
                         {'hold':'removed','posted':'review removal'})

    def test_ambiguous_and_suppressed_rows_are_staged(self):
        self.statement()
        self.apply('', page('a', [charge('one'), charge('two')]))
        self.assertEqual(list(self.store.con.execute("SELECT count(*) FROM bank_entries WHERE status='review overlap'").fetchone()), [2])
        self.store.delete_transactions([int(self.store.transactions().iloc[0].id)])
        self.apply('a', page('b', [charge('three')]))
        self.assertTrue(self.store.transactions().empty)
        self.assertEqual(self.store.con.execute("SELECT status FROM bank_entries WHERE remote_id='three'").fetchone()[0], 'review possible exclusion')

    def test_review_choices_survive_replay(self):
        self.statement()
        original = int(self.store.transactions().iloc[0].id)
        self.apply('', page('a', [charge('one'), charge('two'), charge('three')]))
        resolve_overlap(self.store, 'item', 'one', 'match', local_id=original)
        resolve_overlap(self.store, 'item', 'two', 'keep both')
        resolve_overlap(self.store, 'item', 'three', 'exclude')
        self.apply('a', page('b', modified=[charge('one'), charge('two'), charge('three')]))
        self.assertEqual(len(self.store.transactions()), 2)
        statuses = dict(self.store.con.execute('SELECT remote_id,status FROM bank_entries'))
        self.assertEqual(statuses, {'one':'posted', 'two':'posted', 'three':'excluded'})

    def test_correction_uses_current_preview_and_preserves_reviewed_category(self):
        self.statement()
        original = int(self.store.transactions().iloc[0].id)
        self.store.review_transactions([original], 'Groceries', remember=False)
        self.apply('', page('a', [charge('one')]))
        self.apply('a', page('b', modified=[charge('one', 44)]))
        stale, = review_queue(self.store)
        self.apply('b', page('c', modified=[charge('one', 48)]))
        with self.assertRaisesRegex(ValueError, 'changed'):
            resolve_bank_review(self.store, stale, 'apply correction')
        current, = review_queue(self.store)
        resolve_bank_review(self.store, current, 'keep local')
        self.apply('c', page('d', modified=[charge('one', 48)]))
        self.assertFalse(review_queue(self.store))
        self.assertEqual(list(self.store.transactions().amount), [-40])
        self.apply('d', page('e', modified=[charge('one', 50)]))
        current, = review_queue(self.store)
        resolve_bank_review(self.store, current, 'apply correction')
        row = self.store.transactions().iloc[0]
        self.assertEqual((int(row.id), row.category, row.amount), (original, 'Groceries', -50))

    def test_accept_or_keep_removal_survives_replay(self):
        self.apply('', page('a', [charge('one'), charge('two', 25)]))
        removals = [{'transaction_id':'one'}, {'transaction_id':'two'}]
        self.apply('a', page('b', removed=removals))
        keep, remove = review_queue(self.store)
        resolve_bank_review(self.store, keep, 'keep local')
        self.store.enable_undo()
        resolve_bank_review(self.store, remove, 'remove')
        self.store.undo.undo()
        self.assertEqual(len(self.store.transactions()), 2)
        self.assertEqual(review_queue(self.store), [remove])
        resolve_bank_review(self.store, remove, 'remove')
        self.apply('b', page('c', removed=removals))
        self.assertFalse(review_queue(self.store))
        self.assertEqual(list(self.store.transactions().amount), [-40])

    def test_allocated_deposit_blocks_removal(self):
        self.apply('', page('a', [charge('deposit', -100, 'Payroll')]))
        tx_id = int(self.store.transactions().iloc[0].id)
        self.store.set_business_reimbursement(tx_id, 40)
        self.apply('a', page('b', removed=[{'transaction_id':'deposit'}]))
        row, = review_queue(self.store)
        with self.assertRaisesRegex(ValueError, 'reimbursement'):
            resolve_bank_review(self.store, row, 'remove')
        self.assertEqual(review_queue(self.store), [row])
        self.assertEqual(self.store.transactions().iloc[0].business_reimbursement, 40)

    def test_pending_reversal_can_post_again_without_duplication(self):
        self.apply('', page('a', [charge('one')]))
        self.apply('a', page('b', modified=[charge('one', pending=True)]))
        row, = review_queue(self.store)
        resolve_bank_review(self.store, row, 'remove')
        self.assertTrue(self.store.transactions().empty)
        self.apply('b', page('c', modified=[charge('one', 48)]))
        self.assertEqual(list(self.store.transactions().amount), [-48])

    def test_review_dialog_shows_and_applies_signed_effect(self):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PyQt6.QtWidgets import QApplication
        from finfore.ui.bank_review import BankReviewDialog
        app = QApplication.instance() or QApplication([])
        self.statement()
        self.apply('', page('a', [charge('one', name='Market Downtown')]))
        dialog = BankReviewDialog(self.store)
        dialog.show()
        app.processEvents()
        self.assertFalse(dialog.apply.isEnabled())
        dialog.choices.setCurrentIndex(1)
        self.assertIn('Market', dialog.local.text())
        self.assertIn('stays the same', dialog.effect.text())
        dialog.choices.setCurrentIndex(2)
        self.assertIn('-40.00 USD', dialog.effect.text())
        dialog.apply.click()
        self.assertFalse(review_queue(self.store))
        self.assertFalse(dialog.isVisible())
        self.assertEqual(list(self.store.transactions().amount), [-40, -40])

    def test_pilot_menu_review_and_undo_restore_queue_and_badge(self):
        import os
        from unittest.mock import patch
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PyQt6.QtCore import QTimer
        from PyQt6.QtWidgets import QApplication
        from finfore.ui.bank_pilot import BankPilot
        from finfore.ui.main_window import MainWindow
        app = QApplication.instance() or QApplication([])
        self.apply('', page('a', [charge('one')]))
        self.apply('a', page('b', removed=[{'transaction_id':'one'}]))
        with patch.object(BankPilot, 'sync_if_linked'):
            window = MainWindow(self.store, bank_pilot=True)
            window.show()
            app.processEvents()
            pilot = window.bank_pilot
            self.assertFalse(pilot.review_button.isHidden())
            def confirm_removal():
                dialog = app.activeModalWidget()
                dialog.choices.setCurrentIndex(1)
                dialog.apply.click()
            QTimer.singleShot(0, confirm_removal)
            pilot.review_action.trigger()
            self.assertTrue(self.store.transactions().empty)
            self.assertTrue(pilot.review_button.isHidden())
            window.undo()
            self.assertEqual(list(self.store.transactions().amount), [-40])
            self.assertFalse(pilot.review_button.isHidden())
            self.assertTrue(pilot.review_action.isEnabled())
            window.close()
            from PyQt6 import sip
            sip.delete(window)

    def test_desktop_offers_manual_reconnect_and_resumes_from_saved_cursor(self):
        import json
        import os
        from unittest.mock import Mock, patch
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PyQt6 import sip
        from PyQt6.QtWidgets import QApplication
        from finfore.ui.bank_pilot import BankPilot
        from finfore.ui.main_window import MainWindow

        self.apply('', page('saved', [charge('original')]))
        app = QApplication.instance() or QApplication([])
        with patch.object(BankPilot, 'request') as request:
            window = MainWindow(self.store, bank_pilot=True)
            self.addCleanup(lambda: sip.delete(window) if not sip.isdeleted(window) else None)
            app.processEvents()
            pilot = window.bank_pilot
            sync = dict(action='sync', item='item', cursor='saved', accounts=['checking'],
                        include_balances=True)
            request.assert_called_with(sync)
            def finish(command, result, code):
                proc = pilot.process = Mock()
                proc.readAllStandardOutput.return_value = json.dumps(result).encode()
                pilot._finish(proc, self.store, command, code)

            request.reset_mock()
            finish(sync, {'error_code':'ITEM_LOGIN_REQUIRED', 'error':'expired'}, 1)
            pilot.sync_if_linked()
            request.assert_not_called()
            self.assertIn('Reconnect', pilot.button.text())
            pilot.button.click()
            repair = dict(action='reconnect', item='item')
            request.assert_called_once_with(repair)
            finish(repair, {'error':'Browser sign-in cancelled'}, 1)
            self.assertIn('Reconnect', pilot.button.text())
            pilot.reconnect_action.trigger()
            finish(repair, {}, 0)
            request.assert_called_with(sync)
            self.assertEqual(list(self.store.transactions().amount), [-40])

    def test_periodic_sync_retries_then_returns_to_regular_interval(self):
        import json
        import os
        from unittest.mock import Mock, patch
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PyQt6 import sip
        from PyQt6.QtWidgets import QApplication, QDialog
        from finfore.ui.bank_pilot import BankPilot
        from finfore.ui.main_window import MainWindow

        self.apply('', page('first', [charge('one')]))
        app = QApplication.instance() or QApplication([])
        with patch.object(BankPilot, 'request') as request:
            window = MainWindow(self.store, bank_pilot=True)
            pilot = window.bank_pilot
            timer = pilot.sync_timer
            try:
                app.processEvents()
                command = request.call_args.args[0]
                def finish(result, code=0):
                    timer.stop()
                    proc = pilot.process = Mock()
                    proc.readAllStandardOutput.return_value = json.dumps(result).encode()
                    pilot._finish(proc, self.store, command, code)

                for minutes in (1, 2, 4, 8, 16, 30, 30):
                    finish({'retryable':True, 'error':'NETWORK_UNAVAILABLE'}, 1)
                    self.assertTrue(timer.isActive())
                    self.assertEqual(timer.interval(), minutes * 60000)
                    self.assertEqual(pilot.connection()['cursor'], 'first')

                pending = page('second', [charge('two', -100, 'Deposit')])
                dialog = QDialog(window)
                dialog.setModal(True)
                dialog.show()
                app.processEvents()
                finish({'pages':[pending]})
                self.assertEqual(pilot.connection()['cursor'], 'first')
                self.assertEqual(timer.interval(), 10000)
                dialog.close()
                finish({'pages':[pending]})
                self.assertEqual(timer.interval(), 30 * 60000)
                self.assertEqual(list(self.store.transactions().amount), [-40, 100])
                request.reset_mock()
                timer.timeout.emit()
                self.assertEqual(request.call_args.args[0]['cursor'], 'second')
                finish({'retryable':True, 'error':'NETWORK_UNAVAILABLE'}, 1)
                self.assertEqual(timer.interval(), 60000)
                finish({'error_code':'ITEM_LOGIN_REQUIRED', 'error':'expired'}, 1)
                self.assertFalse(timer.isActive())
                window.demo_key = 'fictional'
                pilot.update()
                request.reset_mock()
                timer.timeout.emit()
                request.assert_not_called()
                pilot.shutdown()
                self.assertFalse(timer.isActive())
            finally:
                sip.delete(window)

    def test_backup_replays_from_its_own_cursor(self):
        self.apply('', page('a', [charge('one')]))
        snapshot = self.store.backup_to(self.root / 'backup.db')
        second = page('b', [charge('two', -100, 'Deposit')])
        self.apply('a', second)
        restored = Store(snapshot)
        self.addCleanup(restored.close)
        self.assertEqual(apply_batch(restored, 'item', 'a', [second]), 1)
        self.assertEqual(list(restored.transactions().amount), list(self.store.transactions().amount))

    def test_currency_and_account_selection(self):
        self.apply('', page('a', [charge('foreign', iso_currency_code='GBP'),
                                  charge('skipped', account_id='another')]))
        self.assertTrue(self.store.transactions().empty)
        self.assertEqual(dict(self.store.con.execute('SELECT remote_id,status FROM bank_entries')),
                         {'foreign':'review currency'})

    def test_failure_after_first_page_rolls_back_everything(self):
        with self.assertRaises(ValueError):
            self.apply('', page('a', [charge('one')], has_more=True),
                       page('b', [charge('two', date='bad')]))
        self.assertTrue(self.store.transactions().empty)
        self.assertEqual(self.store.con.execute('SELECT cursor FROM bank_items').fetchone()[0], '')
        self.assertEqual(self.store.con.execute('SELECT COUNT(*) FROM bank_entries').fetchone()[0], 0)
        with self.assertRaises(ValueError):
            self.apply('stale', page('new'))
        with self.assertRaises(ValueError):
            self.apply('', page('partial', has_more=True))


class SandboxRunnerTests(unittest.TestCase):
    def test_private_key_file_and_environment(self):
        import json
        import os
        from unittest.mock import patch
        from scripts.plaid_sandbox import sandbox_credentials

        with TemporaryDirectory() as tmp, patch('pathlib.Path.home', return_value=Path(tmp)), patch.dict(os.environ, clear=True):
            path = Path(tmp) / '.config' / 'fwd' / 'plaid-sandbox.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'PLAID_CLIENT_ID':'example-id', 'PLAID_SANDBOX_SECRET':'example-secret'}))
            path.chmod(0o600)
            self.assertEqual(sandbox_credentials(), ('example-id', 'example-secret'))
            if os.name == 'posix':
                path.chmod(0o644)
                with self.assertRaises(SystemExit):
                    sandbox_credentials()
            os.environ.update(PLAID_CLIENT_ID='env-id', PLAID_SANDBOX_SECRET='env-secret')
            self.assertEqual(sandbox_credentials(), ('env-id', 'env-secret'))

    def test_broker_reports_transient_network_and_http_failures(self):
        from contextlib import redirect_stdout
        import io
        import json
        from unittest.mock import patch
        from urllib.error import HTTPError, URLError
        from scripts.plaid_broker import main

        def attempt(call, root, request, *, key_name):
            call('/item/get', access_token='test')

        cases = [
            (URLError('unavailable'), True, 'NETWORK_UNAVAILABLE'),
            (HTTPError('sandbox', 503, 'unavailable', {}, io.BytesIO(b'unavailable')), True, 'PLAID_REQUEST_FAILED'),
            (HTTPError('sandbox', 429, 'busy', {}, io.BytesIO(b'{}')), True, 'PLAID_REQUEST_FAILED'),
            (HTTPError('sandbox', 400, 'login', {}, io.BytesIO(b'{"error_code":"ITEM_LOGIN_REQUIRED"}')),
             False, 'ITEM_LOGIN_REQUIRED'),
        ]
        for error, retryable, code in cases:
            with self.subTest(code=code), patch('scripts.plaid_sandbox.sandbox_credentials', return_value=('id', 'key')), patch(
                'scripts.plaid_sandbox.urlopen', side_effect=error
            ), patch('scripts.plaid_broker.broker_request', side_effect=attempt), patch(
                'sys.stdin', io.StringIO('{}')
            ), patch('os.umask'), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(), 1)
                self.assertEqual(json.loads(output.getvalue()), {'error':code,'error_code':code,'retryable':retryable})

    def test_wsl_sign_in_uses_windows_default_browser(self):
        import os
        from unittest.mock import patch
        from scripts.plaid_sandbox import open_sign_in

        with patch.dict(os.environ, {'BROWSER': ''}), patch('platform.release', return_value='microsoft-WSL2'), patch('shutil.which', return_value='/windows/rundll32.exe'), patch('subprocess.run') as launch:
            launch.return_value.returncode = 0
            self.assertTrue(open_sign_in('https://example.invalid'))
            self.assertEqual(launch.call_args.args[0], [
                '/windows/rundll32.exe', 'url.dll,FileProtocolHandler', 'https://example.invalid'])

    def test_hosted_login_paginated_sync_and_disconnect(self):
        from unittest.mock import patch
        from scripts.plaid_sandbox import run

        calls = []
        replies = {
            '/link/token/create': {'link_token':'link','hosted_link_url':'https://example.invalid'},
            '/link/token/get': {'link_sessions':[{'results':{'item_add_results':[{'public_token':'public'}]}}]},
            '/item/public_token/exchange': {'access_token':'test', 'item_id':'item'},
            '/accounts/get': {'accounts':[{'account_id':'checking','subtype':'checking',
                                           'balances':{'iso_currency_code':'USD'},'name':'Checking'}]},
            '/item/remove': {},
        }
        def call(endpoint, **params):
            calls.append(endpoint)
            if endpoint == '/transactions/sync':
                if not params.get('cursor'):
                    return page('a', [charge('one')], has_more=True)
                return page('b', [charge('two')])
            return replies[endpoint]

        with patch('scripts.plaid_sandbox.open_sign_in', return_value=True), patch('builtins.print') as output:
            run(call)
        self.assertEqual(calls.count('/transactions/sync'), 2)
        self.assertEqual(calls[-1], '/item/remove')
        self.assertIn('2 posted transactions', output.call_args.args[0])

    def test_update_mode_uses_existing_access_and_handles_tokenless_success(self):
        from unittest.mock import Mock, patch
        from scripts.plaid_sandbox import hosted_link
        create = {'link_token':'session', 'hosted_link_url':'https://example.invalid'}
        finished = {'link_sessions':[{'finished_at':'now', 'events':[{'event_name':'HANDOFF'}]}]}
        client = Mock(side_effect=[create, finished])
        with patch('scripts.plaid_sandbox.open_sign_in', return_value=True):
            self.assertIsNone(hosted_link(client, 'saved-user', access_token='existing-access'))
        request = client.call_args_list[0].kwargs
        self.assertEqual(request['access_token'], 'existing-access')
        self.assertEqual(request['user'], {'client_user_id':'saved-user'})
        self.assertNotIn('products', request)
        self.assertEqual([c.args[0] for c in client.call_args_list], ['/link/token/create','/link/token/get'])

    def test_finished_but_cancelled_update_is_retryable(self):
        from unittest.mock import Mock, patch
        from scripts.plaid_sandbox import hosted_link
        client = Mock(side_effect=[{'link_token':'session', 'hosted_link_url':'https://example.invalid'},
                                   {'link_sessions':[{'finished_at':'now','events':[{'event_name':'EXIT'}]}]}])
        with patch('scripts.plaid_sandbox.open_sign_in', return_value=True):
            with self.assertRaisesRegex(RuntimeError, 'ended'):
                hosted_link(client, 'saved-user', access_token='existing-access')

    def test_mutation_restarts_from_original_cursor(self):
        from unittest.mock import Mock
        from scripts.plaid_sandbox import PlaidError, fetch_pages
        client = Mock(side_effect=[page('partial', has_more=True),
                                   PlaidError('TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION'),
                                   page('complete')])
        self.assertEqual(fetch_pages(client, 'access', 'original'), [page('complete')])
        self.assertEqual([c.kwargs['cursor'] for c in client.call_args_list],
                         ['original','partial','original'])


class PersistentBrokerTests(unittest.TestCase):
    def test_expired_login_does_not_advance_cursor_or_exchange_again(self):
        from importlib.util import find_spec
        if find_spec('cryptography') is None:
            self.skipTest('optional desktop Sandbox dependency')
        from unittest.mock import Mock, patch
        from scripts.plaid_broker import broker_request
        from scripts.plaid_sandbox import PlaidError

        client = Mock(side_effect=[
            {'access_token':'original'}, {'accounts':[]},
            {'item':{'error':{'error_code':'ITEM_LOGIN_REQUIRED'}}},
            {'item':{'error':None}}, {'item':{'error':None}}, page('after'),
        ])
        with TemporaryDirectory() as directory:
            root = Path(directory)
            link = broker_request(client, root, {'action':'connect'}, lambda _: 'public')
            item = link['item']
            sync = dict(action='sync', item=item, cursor='before', accounts=['checking'])
            with self.assertRaisesRegex(PlaidError, 'ITEM_LOGIN_REQUIRED'):
                broker_request(client, root, sync)
            with patch('scripts.plaid_broker.hosted_link', side_effect=RuntimeError('closed')):
                with self.assertRaisesRegex(RuntimeError, 'closed'):
                    broker_request(client, root, dict(action='reconnect', item=item))
            with patch('scripts.plaid_broker.hosted_link') as renew:
                broker_request(client, root, dict(action='reconnect', item=item))
                renew.assert_called_once_with(client, item, access_token='original')
            self.assertEqual(broker_request(client, root, sync)['pages'][0]['next_cursor'], 'after')
            client.assert_called_with('/transactions/sync', access_token='original', cursor='before')
            self.assertEqual(sum(c.args[0] == '/item/public_token/exchange' for c in client.call_args_list), 1)

    def test_retries_reuse_encrypted_connection_and_failed_removal_is_retryable(self):
        from importlib.util import find_spec
        if find_spec('cryptography') is None:
            self.skipTest('optional desktop Sandbox dependency')
        from unittest.mock import Mock
        from scripts.plaid_broker import broker_request
        from scripts.plaid_sandbox import PlaidError

        token = 'fictional-long-lived-access-token'
        issue = Mock(return_value='public-test')
        call = Mock(side_effect=[
            {'access_token': token}, PlaidError('TEMPORARY_ERROR'),
            {'accounts': []}, PlaidError('TEMPORARY_ERROR'), {},
        ])
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaises(PlaidError):
                broker_request(call, root, {'action': 'connect'}, issue)
            link = broker_request(call, root, {'action': 'connect'}, issue)
            issue.assert_called_once()
            self.assertNotIn(token.encode(), (root / 'connections.sqlite').read_bytes())
            with self.assertRaises(ValueError):
                broker_request(call, root, {'action': 'disconnect', 'item': 'other'}, issue)
            disconnect = {'action': 'disconnect', 'item': link['item']}
            with self.assertRaises(PlaidError):
                broker_request(call, root, disconnect, issue)
            self.assertEqual(broker_request(call, root, disconnect, issue), {})
            self.assertEqual(broker_request(call, root, disconnect, issue), {})
            self.assertEqual(call.call_count, 5)
