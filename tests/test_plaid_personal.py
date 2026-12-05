"""Exercise the owner's Production setup with fake credentials and a disposable ledger."""
from contextlib import closing, redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from scripts import plaid_broker, plaid_personal


class PersonalPilotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        home = patch.object(Path, 'home', return_value=self.home)
        home.start()
        self.addCleanup(home.stop)

    def configure(self, institutions):
        response = BytesIO(json.dumps({'institutions': institutions}).encode())
        with patch.object(plaid_personal, 'getpass', side_effect=['test-id', 'test-secret']), patch(
            'scripts.plaid_sandbox.urlopen', return_value=response
        ) as send, redirect_stdout(StringIO()) as output:
            plaid_personal.setup()
        send.assert_called_once()
        request = send.call_args.args[0]
        self.assertEqual(request.full_url, 'https://production.plaid.com/institutions/search')
        self.assertEqual(json.loads(request.data)['products'], ['transactions'])
        self.assertNotIn('test-secret', output.getvalue())

    def test_preflight_only_queries_directory_and_preserves_verified_keys(self):
        self.configure([{'name': 'Navy Federal Credit Union'}])
        path = plaid_personal.credential_path()
        saved = path.read_bytes()
        self.assertEqual(json.loads(saved)['PLAID_PRODUCTION_SECRET'], 'test-secret')
        if os.name == 'posix':
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        with self.assertRaisesRegex(ValueError, 'Navy Federal'):
            self.configure([])
        self.assertEqual(path.read_bytes(), saved)
        self.assertFalse((path.parent / 'production-broker').exists())

    def test_broker_routes_only_to_production_vault(self):
        with patch.object(plaid_personal, 'production_client', return_value='production'), patch.object(
            plaid_broker, 'sandbox_client'
        ) as sandbox, patch.object(plaid_broker, 'broker_request', return_value={}) as broker, patch(
            'sys.stdin', StringIO('{"action":"connect"}')
        ), patch('os.umask'), redirect_stdout(StringIO()):
            self.assertEqual(plaid_broker.main(['--personal']), 0)
        sandbox.assert_not_called()
        broker.assert_called_once_with('production', self.home / '.config/fwd/production-broker',
                                       {'action': 'connect'}, key_name='production.key')

    def test_sandbox_keys_do_not_enable_the_personal_broker(self):
        saved = self.home / '.config/fwd/plaid-sandbox.json'
        saved.parent.mkdir(parents=True)
        saved.write_text('{"PLAID_CLIENT_ID":"test-id","PLAID_SANDBOX_SECRET":"test-secret"}')
        with self.assertRaisesRegex(ValueError, 'configure Production'):
            plaid_personal.production_client()

    def test_snapshot_includes_committed_wal_and_keeps_existing_pilot(self):
        source = self.home / 'original.db'
        target = self.home / 'pilot.db'
        with closing(sqlite3.connect(source)) as original:
            original.execute('PRAGMA journal_mode=WAL')
            for table in ('accounts', 'transactions', 'settings'):
                original.execute(f'CREATE TABLE {table} (v INTEGER)')
            original.execute('INSERT INTO transactions VALUES (4)')
            original.commit()
            plaid_personal.seed_copy(source, target)
            with closing(sqlite3.connect(target)) as pilot:
                self.assertEqual(pilot.execute('SELECT v FROM transactions').fetchone(), (4,))
                pilot.execute('DELETE FROM transactions')
                pilot.commit()
            with self.assertRaisesRegex(ValueError, 'already exists'):
                plaid_personal.seed_copy(source, target)
            self.assertEqual(original.execute('SELECT v FROM transactions').fetchone(), (4,))
            original.execute('CREATE TABLE bank_items (item TEXT)')
            original.execute("INSERT INTO bank_items VALUES ('connected')")
            original.commit()
            other = self.home / 'other.db'
            with self.assertRaisesRegex(ValueError, 'ordinary FWD ledger'):
                plaid_personal.seed_copy(source, other)
            self.assertFalse(other.exists())


class WindowsReuseTests(unittest.TestCase):
    def test_only_sync_can_reach_production(self):
        for action in ('connect', 'disconnect', 'reconnect', 'share_accounts', 'accounts'):
            with self.subTest(action=action), patch('sys.stdin', StringIO(json.dumps(dict(action=action)))), patch(
                'scripts.plaid_personal.production_client'
            ) as client, patch('os.umask'), redirect_stdout(StringIO()):
                self.assertEqual(plaid_broker.main(['--existing-only']), 1)
                client.assert_not_called()

    def test_windows_snapshot_preserves_mapping_cursor_and_reviews_once(self):
        from scripts import plaid_windows
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            win = root / 'Windows profile'
            win.mkdir()
            source = root / 'ledger.db'
            vault = root / '.config/fwd/production-broker'
            vault.mkdir(parents=True)
            with closing(sqlite3.connect(vault / 'connections.sqlite')) as db, db:
                db.execute('CREATE TABLE connection (id TEXT)')
                db.execute("INSERT INTO connection VALUES ('existing')")
            with closing(sqlite3.connect(source)) as ledger, patch.object(Path, 'home', return_value=root):
                ledger.execute('PRAGMA journal_mode=WAL')
                ledger.executescript("""
                    CREATE TABLE bank_items (item TEXT,cursor TEXT);
                    CREATE TABLE bank_accounts (item TEXT,remote TEXT);
                    CREATE TABLE reviews (decision TEXT);
                    INSERT INTO bank_items VALUES ('wrong','last-page');
                    INSERT INTO bank_accounts VALUES ('existing','checking');
                    INSERT INTO reviews VALUES ('kept');
                """)
                with self.assertRaisesRegex(ValueError, 'mapped'):
                    plaid_windows.prepare(source, win, 'Ubuntu', 'owner')
                target = win / '.ledgerline/plaid-wsl'
                self.assertFalse(target.exists())
                ledger.execute("UPDATE bank_items SET item='existing'")
                ledger.commit()
                plaid_windows.prepare(source, win, 'Ubuntu', 'owner')
                with closing(sqlite3.connect(target / 'ledger.db')) as snapshot:
                    self.assertEqual(snapshot.execute('SELECT * FROM bank_items').fetchall(), [('existing','last-page')])
                    self.assertEqual(snapshot.execute('SELECT * FROM reviews').fetchall(), [('kept',)])
                with self.assertRaisesRegex(ValueError, 'already prepared'):
                    plaid_windows.prepare(source, win, 'Ubuntu', 'owner')
                with patch.dict(os.environ, {'SystemRoot': 'Windows'}):
                    cmd = plaid_windows.broker_command(target)
                self.assertEqual(cmd[-3:], ['-m','scripts.plaid_broker','--existing-only'])
