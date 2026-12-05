"""Run the opt-in desktop restart check against one disposable Plaid Sandbox Item."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from unittest.mock import patch


def desktop(phase):
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication, QInputDialog, QMessageBox
    from finfore.ui.account_dialog import AccountDialog
    from finfore.ui.bank_pilot import BankPilot
    import run

    initialize = BankPilot.__init__
    def attach(pilot, window, layout):
        repair_started = False
        initialize(pilot, window, layout)
        if phase == 'connect':
            QTimer.singleShot(0, pilot.button.click)
        def observe():
            nonlocal repair_started
            message = window.statusBar().currentMessage()
            if phase == 'repair' and pilot.login_required_item and not pilot.process and not repair_started:
                repair_started = True
                print('Expired Sandbox login detected. Opening reconnect in the browser.', flush=True)
                pilot.button.click()
            elif message.startswith('Sandbox bank:'):
                print(message, flush=True)
                QApplication.exit(1)
            elif phase == 'disconnect' and message.startswith('Sandbox bank disconnected.'):
                timer.stop()
                window.close()
            elif message.startswith('Sandbox sync complete.') and window.store.has_transactions() and pilot.history_ready:
                if phase == 'repair' and not repair_started:
                    print('The expired login was not detected.', flush=True)
                    QApplication.exit(1)
                    return
                if phase == 'disconnect':
                    pilot.disconnect_action.trigger()
                    return
                print(phase, message, flush=True)
                timer.stop()
                window.close()
            elif message.startswith('Sandbox sync complete.') and not pilot.process:
                pilot.button.click()
        timer = QTimer(pilot)
        timer.timeout.connect(observe)
        timer.start(500)
        QTimer.singleShot(690000 if phase == 'repair' else 120000, lambda: QApplication.exit(2))

    with patch.object(BankPilot, '__init__', attach), patch.object(
        QInputDialog, 'getItem', side_effect=lambda parent, title, prompt, labels, *args: (labels[0], True)
    ), patch.object(AccountDialog, 'exec', return_value=1), patch.object(
        QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes
    ), patch.object(sys, 'argv', ['run.py', '--plaid-sandbox']):
        return run.main()


def verify(*, reconnect=False):
    from scripts.plaid_sandbox import sandbox_client, sandbox_credentials
    from scripts.plaid_broker import broker_request
    call = sandbox_client()
    client_id, secret = sandbox_credentials()
    def authorize(client):
        return client('/sandbox/public_token/create', institution_id='ins_109508',
                      initial_products=['transactions'])['public_token']

    with tempfile.TemporaryDirectory() as temporary:
        home = Path(temporary)
        root = home / '.config/fwd/sandbox-broker'
        # Capture only the disposable test Item so the test can expire its login.
        def seed_call(endpoint, **params):
            result = call(endpoint, **params)
            if endpoint == '/item/public_token/exchange':
                disposable['access'] = result['access_token']
            return result
        disposable = {}
        link = broker_request(seed_call, root, {'action':'connect'}, authorize)
        try:
            env = dict(os.environ, HOME=temporary, USERPROFILE=temporary, QT_QPA_PLATFORM='offscreen',
                       XDG_CONFIG_HOME=str(home / '.config'), PYTHONFAULTHANDLER='1',
                       PLAID_CLIENT_ID=client_id, PLAID_SANDBOX_SECRET=secret)
            snapshots = []
            mappings = []
            phases = ['connect', 'reopen', 'disconnect']
            if reconnect:
                phases.insert(1, 'repair')
            for phase in phases:
                if phase == 'repair':
                    call('/sandbox/item/reset_login', access_token=disposable['access'])
                subprocess.run([sys.executable, '-m', 'scripts.check_plaid_restart', '--desktop', phase],
                               check=True, timeout=720 if phase == 'repair' else 145, env=env)
                with closing(sqlite3.connect(home / '.ledgerline/plaid-sandbox/ledger.db')) as db:
                    snapshots.append(db.execute('SELECT id,import_hash,amount FROM transactions ORDER BY id').fetchall())
                    if phase != 'disconnect':
                        mappings.append(db.execute('SELECT item,remote,local FROM bank_accounts ORDER BY local').fetchall())
                    expected = 0 if phase == 'disconnect' else 1
                    if db.execute("SELECT count(*) FROM bank_items WHERE cursor!=''").fetchone()[0] != expected:
                        raise RuntimeError('The ledger did not retain its applied cursor.')
            if not mappings[0] or any(rows != mappings[0] for rows in mappings[1:]):
                raise RuntimeError('The saved account mapping changed.')
            if not snapshots[0] or any(rows != snapshots[0] for rows in snapshots[1:]):
                raise RuntimeError('Restart changed the posted rows.')
            print(f'{len(snapshots[0])} posted transactions retained their IDs and amounts after restart and disconnect.')
        finally:
            broker_request(call, root, {'action':'disconnect', 'item':link['item']})
            print('Removed the disposable Sandbox connection.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--desktop', choices=['connect', 'repair', 'reopen', 'disconnect'], help=argparse.SUPPRESS)
    parser.add_argument('--reconnect', action='store_true',
                        help='Expire the disposable login and complete Hosted Link in your browser.')
    args = parser.parse_args()
    sys.exit(desktop(args.desktop) if args.desktop else verify(reconnect=args.reconnect))
