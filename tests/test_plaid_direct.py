"""Exercise direct per-computer Plaid setup files, encrypted storage, and threaded BankPilot requests."""
from datetime import date
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import plaid_direct
from scripts.plaid_sandbox import PlaidError


class FakePlaid:
    def __init__(self):
        self.removed = set()

    def __call__(self, endpoint, **fields):
        if endpoint == '/link/token/create':
            return {'link_token': 'tok-1', 'hosted_link_url': 'https://secure.plaid.com/tok-1'}
        if endpoint == '/link/token/get':
            return {'link_sessions': [{'results': {'item_add_results': [{'public_token': 'pub-1'}]}}]}
        if endpoint == '/item/public_token/exchange':
            return {'access_token': 'access-secret-1'}
        token = fields['access_token']
        assert token not in self.removed
        if endpoint == '/accounts/get':
            return {'accounts': [{
                'account_id': 'acct-1', 'name': 'Checking', 'mask': '1234',
                'subtype': 'checking', 'balances': {
                    'iso_currency_code': 'USD', 'current': 1234.56, 'available': 1200.00,
                },
            }]}
        if endpoint == '/item/get':
            return {'item': {}}
        if endpoint == '/transactions/sync':
            return {
                'added': [{
                    'account_id': 'acct-1', 'transaction_id': 'tx-1', 'name': 'Coffee Shop',
                    'date': date.today().isoformat(), 'authorized_date': None, 'amount': 5.25,
                    'iso_currency_code': 'USD', 'pending': False, 'pending_transaction_id': None,
                }],
                'modified': [], 'removed': [], 'has_more': False,
                'next_cursor': 'cur-1', 'transactions_update_status': 'HISTORICAL_UPDATE_COMPLETE',
            }
        if endpoint == '/item/remove':
            self.removed.add(token)
            return {}
        raise AssertionError(f'Unexpected endpoint: {endpoint}')


class DirectPlaidTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        home = patch.object(Path, 'home', return_value=self.home)
        home.start()
        self.addCleanup(home.stop)

    def _write_source_creds(self, env):
        cfg = self.home / '.config' / 'fwd'
        cfg.mkdir(mode=0o700, parents=True, exist_ok=True)
        if env == 'sandbox':
            p = cfg / 'plaid-sandbox.json'
            p.write_text(json.dumps({'PLAID_CLIENT_ID': 'cid-sbx', 'PLAID_SANDBOX_SECRET': 'sec-sbx'}))
        else:
            p = cfg / 'plaid-production.json'
            p.write_text(json.dumps({'PLAID_CLIENT_ID': 'cid-prod', 'PLAID_PRODUCTION_SECRET': 'sec-prod'}))
        if os.name == 'posix':
            os.chmod(p, 0o600)
        return p

    def test_export_install_and_encrypted_round_trip(self):
        for env, expected_id, expected_sec in (
            ('sandbox', 'cid-sbx', 'sec-sbx'),
            ('production', 'cid-prod', 'sec-prod'),
        ):
            with self.subTest(env=env):
                self._write_source_creds(env)
                out = self.home / f'brother-{env}.fwdinvite'
                plaid_direct.export_invite(env, out)
                self.assertEqual(plaid_direct.invite_format(out), plaid_direct.FORMAT)
                data = plaid_direct.read_invite(out)
                self.assertEqual(data['environment'], env)
                self.assertEqual(data['client_id'], expected_id)
                self.assertEqual(data['secret'], expected_sec)
                self.assertFalse(plaid_direct.has_credentials(env))
                target = plaid_direct.install_credentials(data)
                self.assertTrue(plaid_direct.has_credentials(env))
                raw = target.read_bytes()
                self.assertNotIn(expected_sec.encode(), raw)
                if os.name == 'posix':
                    self.assertEqual(target.stat().st_mode & 0o777, 0o600)
                self.assertEqual(plaid_direct.load_credentials(env), (expected_id, expected_sec))

    def test_export_rejects_bad_suffix_and_existing_file(self):
        self._write_source_creds('sandbox')
        with self.assertRaisesRegex(ValueError, '.fwdinvite'):
            plaid_direct.export_invite('sandbox', self.home / 'bad.json')
        out = self.home / 'once.fwdinvite'
        plaid_direct.export_invite('sandbox', out)
        with self.assertRaises(FileExistsError):
            plaid_direct.export_invite('sandbox', out)

    def test_read_invite_rejects_family_host_or_invalid_payloads(self):
        family = self.home / 'family.fwdinvite'
        family.write_text(json.dumps({'format': 'fwd-family-sandbox-v1', 'url': 'https://localhost:8443'}))
        self.assertEqual(plaid_direct.invite_format(family), 'fwd-family-sandbox-v1')
        with self.assertRaisesRegex(ValueError, 'Not a direct'):
            plaid_direct.read_invite(family)
        bad_env = self.home / 'badenv.fwdinvite'
        bad_env.write_text(json.dumps({'format': plaid_direct.FORMAT, 'environment': 'staging',
                                       'client_id': 'a', 'secret': 'b'}))
        with self.assertRaisesRegex(ValueError, 'unsupported bank environment'):
            plaid_direct.read_invite(bad_env)

    def test_direct_request_connect_sync_and_disconnect(self):
        self._write_source_creds('production')
        out = self.home / 'prod.fwdinvite'
        plaid_direct.export_invite('production', out)
        plaid_direct.install_credentials(plaid_direct.read_invite(out))
        fake = FakePlaid()
        with patch.object(plaid_direct, 'plaid_client', return_value=fake) as make_client, \
                patch('scripts.plaid_sandbox.open_sign_in', return_value=True):
            connected = plaid_direct.direct_request('production', {'action': 'connect'})
            self.assertIn('item', connected)
            self.assertEqual(connected['accounts'][0]['id'], 'acct-1')
            make_client.assert_called_with('production', 'cid-prod', 'sec-prod')

            synced = plaid_direct.direct_request('production', {
                'action': 'sync', 'item': connected['item'], 'cursor': '',
                'accounts': ['acct-1'], 'include_balances': True,
            })
            self.assertEqual(len(synced['pages']), 1)
            self.assertEqual(synced['pages'][0]['added'][0]['name'], 'Coffee Shop')
            self.assertEqual(synced['account_balances']['acct-1']['current'], 1234.56)
            self.assertEqual(synced['account_balances']['acct-1']['available'], 1200.0)

            done = plaid_direct.direct_request('production', {'action': 'disconnect', 'item': connected['item']})
            self.assertEqual(done, {})
            self.assertIn('access-secret-1', fake.removed)

    def test_direct_request_propagates_retryable_plaid_error(self):
        self._write_source_creds('sandbox')
        out = self.home / 'sbx.fwdinvite'
        plaid_direct.export_invite('sandbox', out)
        plaid_direct.install_credentials(plaid_direct.read_invite(out))

        def failing_call(*_args, **_kwargs):
            raise PlaidError('NETWORK_UNAVAILABLE', retryable=True)

        with patch.object(plaid_direct, 'plaid_client', return_value=failing_call):
            reply = plaid_direct.direct_request('sandbox', {'action': 'connect'})
        self.assertEqual(reply['error_code'], 'NETWORK_UNAVAILABLE')
        self.assertTrue(reply['retryable'])

    def test_desktop_direct_request_runs_off_ui_thread(self):
        import threading
        import time
        from unittest.mock import Mock
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PyQt6.QtCore import QObject
        from PyQt6.QtWidgets import QApplication
        from finfore.ui.bank_pilot import BankPilot
        app = QApplication.instance() or QApplication([])
        pilot = BankPilot.__new__(BankPilot)
        QObject.__init__(pilot)
        pilot.family_finished.connect(pilot._family_finished)
        pilot.sync_only = False
        pilot.family_sandbox = False
        pilot.direct_env = 'production'
        pilot.bank_label = 'bank'
        pilot.window = Mock(demo_key=None)
        pilot.process = None
        pilot.update = Mock()
        pilot._apply_reply = Mock()
        callers = []

        def fake_direct(env, command):
            callers.append((env, threading.get_ident()))
            return {'accounts': []}

        command = {'action': 'connect'}
        with patch('scripts.plaid_direct.direct_request', side_effect=fake_direct):
            pilot.request(command)
            deadline = time.monotonic() + 5
            while pilot.process is not None and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.01)
        self.assertEqual(len(callers), 1)
        self.assertEqual(callers[0][0], 'production')
        self.assertNotEqual(callers[0][1], threading.get_ident())
        pilot._apply_reply.assert_called_once_with(pilot.window.store, command, {'accounts': []}, None)


if __name__ == '__main__':
    unittest.main()
