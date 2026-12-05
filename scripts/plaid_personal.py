"""Configure the owner's private Production pilot. Does not create a Plaid Item."""
from contextlib import closing
from getpass import getpass
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from scripts.plaid_sandbox import PlaidError, plaid_client


def credential_path():
    return Path.home() / '.config/fwd/plaid-production.json'


def production_client():
    path = credential_path()
    try:
        with path.open() as source:
            if os.name == 'posix' and os.fstat(source.fileno()).st_mode & 0o077:
                raise ValueError(f'Restrict {path} to its owner with chmod 600.')
            credentials = json.load(source)
    except FileNotFoundError:
        raise ValueError('Run python -m scripts.plaid_personal to configure Production access.') from None
    names = ('PLAID_CLIENT_ID', 'PLAID_PRODUCTION_SECRET')
    if not isinstance(credentials, dict) or not all(
        isinstance(credentials.get(name), str) and credentials[name].strip() for name in names
    ):
        raise ValueError('Run python -m scripts.plaid_personal to set both Production credentials.')
    return plaid_client('production', *(credentials[name] for name in names))


def seed_copy(source, target):
    """Initialize once from a consistent, read-only SQLite snapshot, including WAL."""
    if target.exists():
        raise ValueError('The personal pilot ledger already exists. Reopen it without --copy-ledger.')
    uri = Path(source).expanduser().resolve().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as original:
        tables = {row[0] for row in original.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'accounts', 'transactions', 'settings'} <= tables:
            raise ValueError('Select an existing FWD ledger database.')
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
            temp_path = Path(tmp.name)
        try:
            with closing(sqlite3.connect(temp_path)) as copy:
                original.backup(copy)
                if 'bank_items' in tables and copy.execute('SELECT 1 FROM bank_items LIMIT 1').fetchone():
                    raise ValueError('Choose your ordinary FWD ledger, which has no pilot bank connections.')
                if copy.execute('PRAGMA quick_check').fetchone() != ('ok',):
                    raise ValueError('The ledger copy failed its integrity check.')
            os.link(temp_path, target)
        finally:
            temp_path.unlink(missing_ok=True)


def seed_mapping(source, store):
    """Give a fresh ledger its own cursor, using only the selected account and balance anchor."""
    from datetime import date
    from finfore.bank_feed import map_accounts
    from finfore.models import Account, AccountType

    if store.con.execute('SELECT 1 FROM bank_accounts LIMIT 1').fetchone():
        return
    if store.accounts():
        raise ValueError('This test ledger already has accounts but no bank mapping.')
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as original:
        rows = original.execute("""
            SELECT b.item,b.remote,a.name,a.type,a.balance,a.balance_date
            FROM bank_accounts b JOIN accounts a ON a.id=b.local
        """).fetchall()
    if len(rows) != 1:
        raise ValueError('The personal pilot must have one mapped account for this test.')
    item, remote, name, kind, balance, day = rows[0]
    account = Account(name, AccountType(kind), balance, date.fromisoformat(day))
    map_accounts(store, item, {remote: account})


def setup():
    client_id = getpass('Plaid Client ID: ').strip()
    secret = getpass('Plaid Production secret: ').strip()
    if not client_id or not secret:
        raise ValueError('Enter both Production credentials.')
    call = plaid_client('production', client_id, secret)
    bank = 'Navy Federal Credit Union'
    result = call('/institutions/search', query=bank, country_codes=['US'], products=['transactions'])
    if not any(i['name'].strip().casefold() == bank.casefold() for i in result['institutions']):
        raise ValueError('The Production search did not return Navy Federal Credit Union for Transactions.')
    path = credential_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, mode='w', delete=False)
    temp_path = Path(tmp.name)
    try:
        with tmp:
            json.dump({'PLAID_CLIENT_ID': client_id, 'PLAID_PRODUCTION_SECRET': secret}, tmp)
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)
    print('Production credentials verified. Navy Federal lists Transactions. No bank connection was created.')


if __name__ == '__main__':
    try:
        setup()
    except (ValueError, OSError, PlaidError) as exc:
        raise SystemExit(str(exc)) from None
