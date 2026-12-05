"""Prepare a separate Windows ledger for a connection already owned by WSL."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile


def prepare(source, windows_home, distro, user):
    if not distro or not user or not windows_home.is_dir():
        raise ValueError('Run setup in WSL and supply your Windows user profile directory.')
    target = windows_home / '.ledgerline' / 'plaid-wsl'
    if target.exists():
        raise ValueError('The Windows bank ledger is already prepared. Open it from the File menu.')
    vault = Path.home() / '.config/fwd/production-broker/connections.sqlite'
    with closing(sqlite3.connect(vault.as_uri() + '?mode=ro', uri=True)) as db:
        handles = db.execute('SELECT id FROM connection').fetchall()
    if len(handles) != 1:
        raise ValueError('The owner pilot must already have one saved Production connection.')
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        staging = Path(tmp) / 'plaid-wsl'
        staging.mkdir(mode=0o700)
        with closing(sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)) as original, closing(
            sqlite3.connect(staging / 'ledger.db')
        ) as snapshot:
            original.backup(snapshot)
            if (snapshot.execute('SELECT item FROM bank_items').fetchall() != handles
                    or not snapshot.execute('SELECT 1 FROM bank_accounts WHERE item=? LIMIT 1', handles[0]).fetchone()):
                raise ValueError('Choose a ledger mapped to the saved Production connection.')
            if snapshot.execute('PRAGMA quick_check').fetchone() != ('ok',):
                raise ValueError('The ledger snapshot failed its integrity check.')
        config = dict(distro=distro, user=user, checkout=str(Path(__file__).resolve().parents[1]),
                      python=sys.executable)
        (staging / 'wsl.json').write_text(json.dumps(config), encoding='utf-8')
        staging.rename(target)


def broker_command(folder):
    config = json.loads((folder / 'wsl.json').read_text(encoding='utf-8'))
    if not isinstance(config, dict) or not all(isinstance(config.get(k), str) and config[k]
            for k in ('distro', 'user', 'checkout', 'python')):
        raise ValueError('The saved WSL setup is incomplete.')
    if not (folder / 'ledger.db').is_file():
        raise ValueError('The prepared Windows bank ledger is missing.')
    return [str(Path(os.environ['SystemRoot']) / 'System32/wsl.exe'),
            '--distribution', config['distro'], '--user', config['user'], '--cd', config['checkout'],
            '--exec', config['python'], '-m', 'scripts.plaid_broker', '--existing-only']


if __name__ == '__main__':
    import getpass
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ledger', type=Path, required=True)
    parser.add_argument('--windows-home', type=Path, required=True)
    args = parser.parse_args()
    try:
        prepare(args.ledger, args.windows_home, os.environ.get('WSL_DISTRO_NAME'), getpass.getuser())
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.exit(1, f'{exc}\n')
    print('Windows bank ledger ready. In FWD choose File > Open linked bank ledger.')
