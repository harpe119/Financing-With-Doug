"""Bank pilot controls. Network and credential handling run in a child process."""
from datetime import datetime
import json
from pathlib import Path
import sys
from threading import Thread

from PyQt6.QtCore import QObject, QProcess, QTimer, Qt, pyqtSignal
from PyQt6.QtWidgets import QApplication, QInputDialog, QMessageBox, QPushButton

from ..bank_feed import apply_batch, map_accounts
from ..models import AccountType
from ..pipeline import refresh_derived
from .account_dialog import AccountDialog


_MINUTE_MS = 60_000
_CHECK_INTERVAL = 30 * _MINUTE_MS
_HISTORY_INTERVAL = 10_000


class BankPilot(QObject):
    wsl_command = None
    direct_env = None
    family_finished = pyqtSignal(object, object)

    def __init__(self, window, layout, *, personal=False):
        super().__init__(window)
        self.window = window
        self.sync_only = False
        self.family_sandbox = False
        self.direct_env = None
        self.family_finished.connect(self._family_finished, Qt.ConnectionType.QueuedConnection)
        self.personal = personal
        self.bank_label = 'bank' if personal else 'Sandbox bank'
        self.sync_label = 'Bank' if personal else 'Sandbox'
        self.history_ready = False
        self.login_required_item = None
        self.process = None
        self.initial_retries = 0
        self.retry_delay = _MINUTE_MS
        self.last_checked = None
        self.timer_item = None
        self.sync_timer = QTimer(self)
        self.sync_timer.setSingleShot(True)
        self.sync_timer.timeout.connect(self.sync_if_linked)
        self.button = QPushButton()
        layout.insertWidget(layout.indexOf(window.import_btn), self.button)
        self.button.clicked.connect(self.activate)
        self.reviewing = False
        self.review_button = QPushButton()
        window.statusBar().addPermanentWidget(self.review_button)
        self.review_button.clicked.connect(self.review)
        self.review_action = window.file_menu.addAction('Review bank changes…')
        self.review_action.triggered.connect(self.review)
        self.reconnect_action = window.file_menu.addAction(f'Reconnect {self.bank_label}…')
        self.reconnect_action.triggered.connect(self.reconnect)
        self.disconnect_action = window.file_menu.addAction(f'Disconnect {self.bank_label}…')
        self.disconnect_action.triggered.connect(self.disconnect)
        self.add_action = window.file_menu.addAction('Add account from connected bank…')
        self.loan_action = window.file_menu.addAction('Loan transaction history…')
        self.loan_action.triggered.connect(self.show_loan_activity)
        self.add_action.triggered.connect(self.add_account)
        self.update()

    def show_loan_activity(self):
        from PyQt6.QtWidgets import QDialog, QTableWidget, QTableWidgetItem, QVBoxLayout, QLabel
        rows = list(self.window.store.con.execute("""
            SELECT a.name,h.posted_date,h.description,h.amount,h.currency,h.pending
            FROM loan_feed_activity h JOIN accounts a ON a.id=h.account_id
            ORDER BY h.posted_date DESC,h.transaction_id
        """))
        dialog = QDialog(self.window)
        dialog.setWindowTitle('Loan transaction history')
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel('Amounts use the sign reported by the bank.' if rows else
                                'No loan activity received yet. Choose Sync bank to check.', dialog))
        table = QTableWidget(len(rows), 5)
        table.setHorizontalHeaderLabels(['Account', 'Date', 'Description', 'Bank amount', 'Status'])
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for index, (name, day, description, amount, currency, pending) in enumerate(rows):
            for col, value in enumerate((name, day, description, f"{amount:,.2f} {currency or ''}",
                                         'Pending' if pending else 'Posted')):
                table.setItem(index, col, QTableWidgetItem(value))
        table.resizeColumnsToContents()
        layout.addWidget(table)
        dialog.resize(780, 400)
        dialog.exec()

    def add_account(self):
        row = self.connection()
        if row:
            self.request(dict(action='accounts', item=row['item']))

    def connection(self):
        return self.window.store.con.execute('SELECT item,cursor FROM bank_items').fetchone()

    def update(self):
        active = self.window.demo_key is None
        linked = active and self.connection()
        count = self.window.store.con.execute(
            "SELECT count(*) FROM bank_entries WHERE status LIKE 'review %'").fetchone()[0] if linked else 0
        self.review_button.setVisible(bool(count))
        self.review_button.setText(f'Review bank changes ({count})')
        self.review_button.setEnabled(self.process is None)
        self.review_action.setVisible(bool(linked))
        self.review_action.setEnabled(bool(count) and self.process is None)
        self.loan_action.setVisible(active and bool(self.window.store.con.execute(
            "SELECT 1 FROM accounts WHERE type='loan' LIMIT 1").fetchone()))
        self.add_action.setVisible(bool(linked) and not self.wsl_command)
        self.add_action.setEnabled(self.process is None)
        self.button.setVisible(active)
        self.button.setEnabled(self.process is None and (not self.sync_only or bool(linked and linked["item"] != self.login_required_item)))
        self.button.setText(f'Sync {self.bank_label}' if linked else ('Connect a real bank…' if self.personal else 'Connect a bank (Sandbox)…'))
        if linked and linked['item'] == self.login_required_item:
            self.button.setText('Renew bank access in WSL' if self.wsl_command else f'Reconnect {self.bank_label}…')
        self.reconnect_action.setVisible(bool(linked) and not self.sync_only)
        self.reconnect_action.setEnabled(self.process is None)
        self.disconnect_action.setVisible(bool(linked) and not self.sync_only)
        self.disconnect_action.setEnabled(self.process is None)
        item = linked['item'] if linked else None
        if not item or item == self.login_required_item or self.process:
            self.sync_timer.stop()
        elif item != self.timer_item:
            self.sync_timer.start(0)
        elif not self.sync_timer.isActive():
            self.sync_timer.start(_CHECK_INTERVAL)
        if item != self.timer_item:
            self.retry_delay = _MINUTE_MS
            self.initial_retries = 0
            self.last_checked = None
        hint = ('Check the latest transactions available from Plaid. Purchases appear in your ledger '
                'after the bank posts them and Plaid picks them up.')
        if self.last_checked:
            hint += f' Last successful check: {self.last_checked}.'
        if linked and item == self.login_required_item:
            hint = ('Renew access in your WSL pilot, then reopen this ledger.' if self.wsl_command
                    else 'Sign in again to resume bank checks.')
        elif self.retry_delay > _MINUTE_MS:
            hint += ' The last check failed. Doug will retry automatically.'
        self.button.setToolTip(hint if linked else ('Sign in to your bank through Plaid.' if self.personal else 'Connect a fictional bank through Plaid Sandbox.'))
        self.button.setAccessibleDescription(self.button.toolTip())
        self.timer_item = item

    def review(self):
        from .bank_review import BankReviewDialog
        if self.process or self.reviewing or self.window.demo_key is not None:
            return
        self.reviewing = True
        try:
            dialog = BankReviewDialog(self.window.store, self.window)
            if dialog.rows:
                dialog.exec()
            if dialog.changed:
                self.window.refresh_current()
        finally:
            self.reviewing = False
            self.update()

    def sync_if_linked(self):
        if self.reviewing or QApplication.activeModalWidget() is not None:
            self.sync_timer.start(_HISTORY_INTERVAL)
            return
        row = self.connection() if self.window.demo_key is None else None
        if row and row['item'] != self.login_required_item and not self.process:
            self.activate()

    def activate(self):
        row = self.connection()
        if row and row['item'] == self.login_required_item:
            self.reconnect()
        elif row:
            mappings = self.window.store.con.execute("""
                SELECT b.remote,a.type FROM bank_accounts b JOIN accounts a ON a.id=b.local WHERE b.item=?
            """, (row['item'],)).fetchall()
            command = dict(action='sync', item=row['item'], cursor=row['cursor'],
                           accounts=[remote for remote, kind in mappings if kind != 'loan'],
                           include_balances=True)
            loans = [remote for remote, kind in mappings if kind == 'loan']
            if loans:
                command['loans'] = loans
                command['loan_cursors'] = dict(self.window.store.con.execute(
                    'SELECT remote,cursor FROM loan_feed_cursor WHERE item=?', (row['item'],)))
            self.request(command)
        else:
            self.request(dict(action='connect'))

    def reconnect(self):
        row = self.connection()
        if row:
            self.request(dict(action='reconnect', item=row['item']))

    def disconnect(self):
        row = self.connection()
        if row and QMessageBox.question(self.window, f'Disconnect {self.bank_label}',
                'Stop syncing this bank and keep its transactions in Doug?') == QMessageBox.StandardButton.Yes:
            self.request(dict(action='disconnect', item=row['item']))

    def request(self, command, *, new_account=None):
        if self.wsl_command and command["action"] != "sync":
            return
        if self.sync_only and command["action"] not in ("sync", "accounts", "share_accounts"):
            return
        if self.process or self.window.demo_key is not None:
            return
        store = self.window.store
        if self.direct_env:
            context = (store, command, new_account)
            self.process = context
            self.update()
            self.window.status(f'Waiting for {self.bank_label} sign-in…'
                               if command['action'] in ('connect', 'reconnect', 'share_accounts')
                               else 'Contacting Plaid…')
            Thread(target=self._direct_request, args=(context,), daemon=True).start()
            return
        if self.family_sandbox:
            context = (store, command, new_account)
            self.process = context
            self.update()
            self.window.status('Contacting the family Sandbox host…')
            Thread(target=self._family_request, args=(context,), daemon=True).start()
            return
        proc = self.process = QProcess(self)
        proc.setWorkingDirectory(str(Path(__file__).resolve().parents[2]))
        proc.started.connect(lambda: self._send(proc, command))
        proc.finished.connect(lambda code, _: self._finish(proc, store, command, code, new_account=new_account))
        proc.errorOccurred.connect(lambda err: self._finish(proc, store, command, 1)
                                   if err == QProcess.ProcessError.FailedToStart else None)
        self.update()
        self.window.status(f'Waiting for {self.bank_label} sign-in…' if command['action'] in ('connect', 'reconnect')
                           else 'Contacting Plaid…')
        args = ['-m', 'scripts.plaid_broker']
        if self.personal:
            args.append('--personal')
        if self.wsl_command:
            proc.start(self.wsl_command[0], self.wsl_command[1:])
        else:
            proc.start(sys.executable, args)

    def _direct_request(self, context):
        from scripts.plaid_direct import direct_request
        try:
            result = direct_request(self.direct_env, context[1])
        except Exception as exc:
            result = {'error': str(exc)}
        try:
            self.family_finished.emit(context, result)
        except RuntimeError:
            pass  # The window was closed while Plaid was replying.

    def _family_request(self, context):
        from scripts.plaid_family import device_request
        try:
            result = device_request(context[1])
        except Exception as exc:
            result = {'error': str(exc)}
        try:
            self.family_finished.emit(context, result)
        except RuntimeError:
            pass  # The window was closed while the host was replying.

    def _family_finished(self, context, result):
        if self.process is context:
            self.process = None
            store, command, new_account = context
            self._apply_reply(store, command, result, new_account)

    def shutdown(self):
        self.sync_timer.stop()
        proc, self.process = self.process, None
        if isinstance(proc, QProcess) and proc.state() != QProcess.ProcessState.NotRunning:
            proc.blockSignals(True)
            proc.terminate()
            if not proc.waitForFinished(1000):
                proc.kill()
                proc.waitForFinished(1000)

    @staticmethod
    def _send(proc, command):
        proc.write(json.dumps(command).encode())
        proc.closeWriteChannel()

    def _finish(self, proc, store, command, code, *, new_account=None):
        if self.process is not proc:
            return
        self.process = None
        output = bytes(proc.readAllStandardOutput())
        proc.deleteLater()
        try:
            result = json.loads(output) if output else {}
        except ValueError:
            result = {'error': 'Invalid bank broker reply.'}
        if code:
            result.setdefault('error', 'Bank broker failed. Check pilot dependencies and credentials.')
        self._apply_reply(store, command, result, new_account)

    def _apply_reply(self, store, command, result, new_account):
        try:
            if store is not self.window.store:
                return
            if result.get('error_code') == 'ITEM_LOGIN_REQUIRED' and command.get('item'):
                self.login_required_item = command['item']
                if self.wsl_command:
                    self.window.status('Renew bank access in your WSL pilot, then reopen this ledger.')
                else:
                    self.window.status(f'Your bank needs a new sign-in. Choose Reconnect {self.bank_label}.')
                return
            if new_account and result.get('retryable'):
                raise ValueError('Bank history is temporarily unavailable. Choose Add account from connected bank to retry.')
            if result.get('retryable') and command['action'] == 'sync':
                minutes = self.retry_delay // _MINUTE_MS
                self.sync_timer.start(self.retry_delay)
                self.retry_delay = min(self.retry_delay * 2, _CHECK_INTERVAL)
                self.window.status(f"Bank sync unavailable. Retrying in {minutes} min. You can keep using Doug.")
                return
            if 'error' in result:
                raise ValueError(result.get('error') or 'Bank broker failed. Check pilot dependencies and credentials.')
            if command['action'] in ('accounts', 'share_accounts'):
                mapped = {r[0] for r in store.con.execute('SELECT remote FROM bank_accounts WHERE item=?', (command['item'],))}
                result['accounts'] = [a for a in result['accounts'] if a['id'] not in mapped]
                self.choose_account(result, adding=True, allow_share=command['action'] == 'accounts')
            elif new_account:
                remote, local, cursor = new_account
                synced_at = datetime.now().astimezone().isoformat(timespec='seconds')
                with store.undo_group('Add connected bank account'):
                    apply_batch(store, command['item'], cursor, result['pages'], new_account=(remote, local),
                                loan_balances=result.get('loan_balances'), loan_activity=result.get('loan_activity'),
                                account_balances=result.get('account_balances'), synced_at=synced_at)
                    refresh_derived(store, label='Add bank account')
                self.window.refresh_current()
                self.sync_if_linked()
            elif command['action'] == 'connect':
                self.choose_account(result)
            elif command['action'] == 'reconnect':
                self.login_required_item = None
                self.initial_retries = 0
                self.sync_if_linked()
            elif command['action'] == 'sync':
                if self.reviewing or QApplication.activeModalWidget() is not None:
                    # The ledger underneath an open edit or import preview must
                    # remain stable. Fetch again from the same cursor afterward.
                    self.sync_timer.start(_HISTORY_INTERVAL)
                    return
                self.retry_delay = _MINUTE_MS
                synced_at = datetime.now().astimezone().isoformat(timespec='seconds')
                with store.undo_group(f'Sync {self.bank_label}'):
                    changed = apply_batch(store, command['item'], command['cursor'], result['pages'],
                                          loan_balances=result.get('loan_balances'), loan_activity=result.get('loan_activity'),
                                          account_balances=result.get('account_balances'), synced_at=synced_at)
                    if changed:
                        refresh_derived(store, label=f'{self.bank_label} sync')
                self.last_checked = datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %Z')
                review = store.con.execute("SELECT count(*) FROM bank_entries WHERE status LIKE 'review %'").fetchone()[0]
                state = result['pages'][-1].get('transactions_update_status')
                self.history_ready = state == 'HISTORICAL_UPDATE_COMPLETE'
                self.window.refresh_current()
                self.window.status(f'{self.sync_label} sync complete. Posted changes: {changed}. Awaiting review: {review}.')
                if set(command.get('loans', [])) - result.get('loan_balances', {}).keys():
                    self.window.status('Bank sync complete. A loan balance was unavailable. Its saved balance was retained.')
                if (state in ('NOT_READY', 'INITIAL_UPDATE_COMPLETE')
                        and self.initial_retries < 12):
                    self.window.status(f"{self.sync_label} initial history is loading…")
                    self.initial_retries += 1
                    self.sync_timer.start(_HISTORY_INTERVAL)
            elif command['action'] == 'disconnect':
                self.login_required_item = None
                with store.con:
                    store.con.execute('DELETE FROM bank_items WHERE item=?', (command['item'],))
                self.window.status(f'{self.bank_label.capitalize()} disconnected. Imported transactions retained.')
        except Exception as exc:
            self.window.status(f'{self.bank_label.capitalize()}: {exc}')
        finally:
            self.update()

    def cancel_mapping(self, item):
        if self.personal:
            reply = QMessageBox.question(
                self.window, 'Disconnect this bank?',
                'Disconnect this bank from Doug? Plaid counts the Trial slot even after disconnecting. '
                'Choose No to keep the connection and finish account setup later.',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if reply != QMessageBox.StandardButton.Yes:
                self.window.status('Connection saved. Choose Connect a real bank to finish account setup.')
                return
        self.request(dict(action='disconnect', item=item))

    def choose_account(self, result, *, adding=False, allow_share=False):
        banks = result['accounts']
        if adding:
            manage = 'Choose more accounts at the bank…'
            options = [f"{i}. {a['name']} ({a['mask'] or a['kind']})" for i, a in enumerate(banks, 1)]
            if allow_share:
                options.append(manage)
            if not options:
                QMessageBox.information(self.window, 'Bank accounts', 'No additional supported USD accounts are available.')
                return
            choice, ok = QInputDialog.getItem(self.window, 'Add bank account', 'Account to add', options, 0, False)
            if not ok:
                return
            if choice == manage:
                self.request(dict(action='share_accounts', item=result['item']))
                return
            bank = banks[options.index(choice)]
        elif not banks:
            QMessageBox.information(self.window, self.bank_label.capitalize(), 'Select a supported USD deposit, credit card or loan account.')
            self.cancel_mapping(result['item'])
            return
        else:
            labels = [f"{i}. {a['name']} ({a['mask'] or a['kind']})" for i,a in enumerate(banks, 1)]
            label, ok = QInputDialog.getItem(self.window, 'Connect a bank', 'Bank account to sync', labels, 0, False)
            if not ok:
                self.cancel_mapping(result['item'])
                return
            bank = banks[labels.index(label)]
        kind = AccountType(bank['kind'])
        store = self.window.store
        eligible = [a for a in store.accounts() if a.type == kind]
        if adding:
            mapped = {r[0] for r in store.con.execute("SELECT local FROM bank_accounts")}
            eligible = [a for a in eligible if a.id not in mapped]
        choices = ['Create account…'] + [f'{a.name} (#{a.id})' for a in eligible]
        selection, ok = QInputDialog.getItem(self.window, 'Connect a bank', 'Account in Doug', choices, 0, False)
        if not ok:
            if not adding:
                self.cancel_mapping(result['item'])
            return
        new = None
        if selection == choices[0]:
            dialog = AccountDialog(self.window)
            dialog.name.setText(bank['name'])
            dialog.type.setCurrentIndex(dialog.type.findData(kind))
            dialog.type.setEnabled(False)
            if kind == AccountType.LOAN and bank.get('observation'):
                from PyQt6.QtCore import QDate
                observation = bank['observation']
                dialog.balance.setValue(observation['balance'])
                dialog.balance_date.setDate(QDate.fromString(observation['date'], 'yyyy-MM-dd'))
                dialog.balance_hint.setText('Principal reported by the bank. The date is the bank update date when supplied, otherwise the observation date.')
            if not dialog.exec():
                if not adding:
                    self.cancel_mapping(result['item'])
                return
            new = dialog.get_account()
        if adding:
            local = new if new else eligible[choices.index(selection)-1].id
            command = dict(action='sync', item=result['item'], cursor='', accounts=[bank['id']],
                           include_balances=True)
            if kind == AccountType.LOAN:
                command.update(accounts=[], loans=[bank['id']])
            self.request(command,
                         new_account=(bank['id'], local, self.connection()['cursor']))
            return
        with store.undo_group(f'Map {self.bank_label} account'):
            local = new if new else eligible[choices.index(selection)-1].id
            map_accounts(store, result['item'], {bank['id']: local})
        self.initial_retries = 0
        self.sync_if_linked()
