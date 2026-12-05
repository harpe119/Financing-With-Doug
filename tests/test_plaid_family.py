"""Exercise independent family clients over TLS, with disposable host and device state."""
from contextlib import closing
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch
import json
from uuid import uuid4

from scripts.plaid_family import export_invite, read_invitation, pair_device, identify, invite, registry, request, service


class FictionalBank:
    def __init__(self):
        self.removed = set()

    def __call__(self, endpoint, **fields):
        if endpoint == '/link/token/create':
            token = uuid4().hex
            return dict(link_token=token, hosted_link_url='https://secure.plaid.com/' + token)
        if endpoint == '/link/token/get':
            return dict(link_sessions=[dict(results=dict(item_add_results=[dict(public_token=fields['link_token'])]))])
        if endpoint == '/item/public_token/exchange':
            return dict(access_token='secret-' + fields['public_token'])
        token = fields['access_token']
        assert token not in self.removed
        if endpoint == '/item/get':
            return dict(item={})
        if endpoint == '/accounts/get':
            return dict(accounts=[dict(account_id=token[-8:], name='Checking', subtype='checking',
                                       balances=dict(iso_currency_code='USD'))])
        if endpoint == '/transactions/sync':
            return dict(added=[dict(account_id=token[-8:], transaction_id='row-' + token[-8:])],
                        removed=[], modified=[], has_more=False, next_cursor='seen')
        if endpoint == '/item/remove':
            self.removed.add(token)
            return {}
        raise AssertionError(endpoint)


def exercise(root, plaid, opener, live=False):
    cert = root / 'cert.pem'
    key = root / 'key.pem'
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
                    '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost',
                    '-keyout', str(key), '-out', str(cert)], check=True, capture_output=True)
    host = root / 'host'
    with service(host, ('127.0.0.1', 0), cert, key, plaid) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        config = dict(url='https://localhost:' + str(server.server_port), certificate=cert.read_text())
        def bank(device, **fields):
            return request(config, '/bank', device, fields, opener=opener)

        active = []
        try:
            members = []
            for name in ('one', 'two'):
                invitation = root / (name + '.fwdinvite')
                export_invite(host, name, invitation, config['url'], cert)
                payload = read_invitation(invitation)
                code = payload['invitation']
                device_path = root / name / 'device.json'
                with patch('scripts.plaid_family.CONFIG', device_path):
                    pair_device(payload)
                    device = json.loads(device_path.read_text())['device']
                    pair_device(payload)  # Reopening the file resumes the test.
                    selfsame = json.loads(device_path.read_text())
                    assert selfsame['device'] == device and 'invitation' not in selfsame
                try:
                    request(config, '/pair', code, {})
                except ValueError:
                    pass
                else:
                    raise AssertionError('Invitation was reusable')
                linked = bank(device, action='connect')
                active.append((device, linked['item']))
                members.append((device, linked))
            first, second = members
            assert first[1]['item'] != second[1]['item']
            for device, other in ((first[0], second[1]), (second[0], first[1])):
                for action in ('accounts', 'sync', 'disconnect'):
                    assert 'error' in bank(device, action=action, item=other['item'], accounts=[], cursor='')
            for device, linked in members:
                ids = [account['id'] for account in linked['accounts']]
                assert ids
                result = bank(device, action='sync', item=linked['item'], accounts=ids, cursor='')
                assert result['pages']
                assert all(row['account_id'] in ids for page in result['pages'] for row in page['added'])
                if not live:
                    assert result['pages'][0]['added']
                assert bank(device, action='disconnect', item=linked['item']) == {}
                active.remove((device, linked['item']))
            code = invite(host, 'one')
            request(config, '/pair', code, {})
            try:
                bank(first[0], action='connect')
            except ValueError:
                pass
            else:
                raise AssertionError('Replaced device kept access')
        finally:
            try:
                for device, item in active:
                    bank(device, action='disconnect', item=item)
            finally:
                server.shutdown()
                worker.join()


class FamilySandboxTests(unittest.TestCase):
    def test_expired_invite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code = invite(root, 'relative')
            with closing(registry(root)) as db, db:
                db.execute("UPDATE member SET expires=0")
            with self.assertRaises(PermissionError):
                identify(root, code, True)

    def test_desktop_family_request_runs_off_ui_thread(self):
        import os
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
        pilot.family_sandbox = True
        pilot.window = Mock(demo_key=None)
        pilot.process = None
        pilot.update = Mock()
        pilot._apply_reply = Mock()
        callers = []
        def bank(command):
            callers.append(threading.get_ident())
            return {'accounts': []}
        command = {'action': 'connect'}
        with patch('scripts.plaid_family.device_request', side_effect=bank):
            pilot.request(command)
            deadline = time.monotonic() + 5
            while pilot.process is not None and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.01)
        self.assertNotEqual(callers, [threading.get_ident()])
        pilot._apply_reply.assert_called_once_with(pilot.window.store, command, {'accounts': []}, None)

    @unittest.skipUnless(shutil.which('openssl'), 'TLS fixture needs openssl')
    def test_two_devices(self):
        opened = []
        with tempfile.TemporaryDirectory() as tmp:
            exercise(Path(tmp), FictionalBank(), lambda url: opened.append(url) or True)
        self.assertEqual(len(set(opened)), 2)
