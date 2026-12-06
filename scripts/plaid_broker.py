"""Single-user broker for FWD's opt-in bank pilots."""
from contextlib import closing
import ctypes
from datetime import date, datetime
import math
import json
import os
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4

from scripts.plaid_sandbox import PlaidError, fetch_pages, hosted_link, public_token, sandbox_client


class _DataBlob(ctypes.Structure):
    _fields_ = [('cbData', ctypes.c_uint32), ('pbData', ctypes.POINTER(ctypes.c_char))]


class _DpapiCipher:
    """Encrypt bytes tied to the current Windows user login via DPAPI."""

    def encrypt(self, data: bytes) -> bytes:
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        buf = ctypes.create_string_buffer(data, len(data))
        inp = _DataBlob(len(data), buf)
        out = _DataBlob()
        if not crypt32.CryptProtectData(ctypes.byref(inp), None, None, None, None, 0, ctypes.byref(out)):
            raise ctypes.WinError()
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            kernel32.LocalFree(out.pbData)

    def decrypt(self, data: bytes) -> bytes:
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        buf = ctypes.create_string_buffer(data, len(data))
        inp = _DataBlob(len(data), buf)
        out = _DataBlob()
        if not crypt32.CryptUnprotectData(ctypes.byref(inp), None, None, None, None, 0, ctypes.byref(out)):
            raise ctypes.WinError()
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            kernel32.LocalFree(out.pbData)


def open_cipher(root: Path, key_name: str, *, allow_create: bool = True):
    """Return a user-scoped cipher for ``root``.

    Windows uses DPAPI by default (zero third-party dependencies, bound to the
    Windows login). POSIX uses an owner-only Fernet key file. If a Fernet key
    file already exists in ``root``, keep using it for backwards compatibility.
    """
    key_path = root / key_name
    if sys.platform == 'win32' and not key_path.exists():
        return _DpapiCipher()
    from cryptography.fernet import Fernet
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if allow_create and not key_path.exists():
        with os.fdopen(os.open(key_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as key_file:
            key_file.write(Fernet.generate_key())
    return Fernet(key_path.read_bytes())


def _finite_number(value):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _balance_snapshot(record):
    balances = record.get('balances') or {}
    if balances.get('iso_currency_code') != 'USD':
        return None
    current = _finite_number(balances.get('current'))
    available = _finite_number(balances.get('available'))
    if current is None and available is None:
        return None
    stamp = balances.get('last_updated_datetime')
    return {'current': current, 'available': available, 'as_of': stamp}


def supported_accounts(records):
    kinds = {'checking': 'checking', 'savings': 'savings', 'credit card': 'credit',
             'cd': 'savings', 'money market': 'savings'}
    result = []
    for record in records:
        balances = record['balances']
        subtype = record['subtype']
        kind = 'loan' if record.get('type') == 'loan' else kinds.get(subtype)
        if not kind or balances.get('iso_currency_code') != 'USD':
            continue
        account = dict(id=record['account_id'], name=record['name'], mask=record.get('mask'),
                       kind=kind, subtype=subtype)
        if kind == 'loan':
            amount = balances.get('current')
            if isinstance(amount, (int, float)) and math.isfinite(amount) and amount >= 0:
                stamp = balances.get('last_updated_datetime')
                day = datetime.fromisoformat(stamp.replace('Z', '+00:00')).astimezone().date() if stamp else date.today()
                account['observation'] = {'date': day.isoformat(), 'balance': amount}
        result.append(account)
    return result


def broker_request(call, root, request, authorize=None, *, key_name='sandbox.key', opener=None):
    # One owner and one institution per pilot. An interrupted account mapping
    # can resume because the exchanged token is saved before fetching accounts.
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(root / 'connections.sqlite', timeout=5)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS connection (id TEXT PRIMARY KEY, token BLOB NOT NULL)')
        with db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT id,token FROM connection').fetchone()
            cipher = open_cipher(root, key_name, allow_create=not row)
            action = request['action']
            if action == 'connect' and not row:
                handle = str(uuid4())
                if authorize:
                    public = authorize(call)
                elif opener:
                    public = hosted_link(call, handle, opener=opener)
                else:
                    public = public_token(call, handle)
                exchanged = call('/item/public_token/exchange', public_token=public)
                access = exchanged['access_token']
                try:
                    db.execute('INSERT INTO connection VALUES (?,?)',
                               (handle, cipher.encrypt(access.encode())))
                    db.commit()
                except Exception:
                    call('/item/remove', access_token=access)
                    raise
            else:
                if row is None:
                    if action == 'disconnect':
                        return {}
                    raise ValueError('The saved bank connection is missing.')
                handle, encrypted = row
                if action != 'connect' and request['item'] != handle:
                    raise ValueError('This ledger belongs to a different bank connection.')
                access = cipher.decrypt(encrypted).decode()
            if action == 'share_accounts':
                hosted_link(call, handle, access_token=access, select_accounts=True, **({'opener': opener} if opener else {}))
            if action in ('connect', 'accounts', 'share_accounts'):
                accounts = supported_accounts(call('/accounts/get', access_token=access)['accounts'])
                return dict(item=handle, accounts=accounts)
            if action == 'reconnect':
                hosted_link(call, handle, access_token=access, **({'opener': opener} if opener else {}))
            if action in ('reconnect', 'sync'):
                # Sync can return cached transactions while the bank login is expired.
                error = call('/item/get', access_token=access)['item'].get('error')
                if error:
                    raise PlaidError(error['error_code'])
                if action == 'reconnect':
                    return {}
            if action == 'sync':
                selected = set(request['accounts'])
                loans = set(request.get('loans', []))
                observations = {}
                account_balances = {}
                if loans or (request.get('include_balances') and selected):
                    try:
                        records = call('/accounts/get', access_token=access)['accounts']
                    except PlaidError:
                        if loans:
                            raise
                        records = []
                    observations = {a['id']: a['observation'] for a in supported_accounts(records)
                                    if a['id'] in loans and 'observation' in a}
                    wanted = selected | loans
                    for record in records:
                        rid = record.get('account_id')
                        if rid in wanted:
                            snap = _balance_snapshot(record)
                            if snap is not None:
                                account_balances[rid] = snap
                if selected:
                    pages = fetch_pages(call, access, request['cursor'])
                else:
                    pages = [dict(next_cursor=request['cursor'], has_more=False, added=[], modified=[],
                                  removed=[], transactions_update_status='HISTORICAL_UPDATE_COMPLETE')]
                fields = ('account_id', 'transaction_id', 'name', 'date', 'authorized_date',
                          'amount', 'iso_currency_code', 'pending', 'pending_transaction_id')
                result = []
                for page in pages:
                    filtered = {k: page.get(k) for k in
                                ('next_cursor', 'has_more', 'transactions_update_status')}
                    for group in ('added', 'modified'):
                        filtered[group] = [{k: r.get(k) for k in fields} for r in page[group]
                                           if r['account_id'] in selected]
                    filtered['removed'] = [{'transaction_id': r['transaction_id']} for r in page['removed']]
                    result.append(filtered)
                activity = {}
                cursors = request.get('loan_cursors', {})
                for cursor in {cursors.get(remote, '') for remote in loans}:
                    loan_pages = pages if selected and cursor == request['cursor'] else fetch_pages(call, access, cursor)
                    for remote in loans:
                        if cursors.get(remote, '') != cursor:
                            continue
                        changes = []
                        for page in loan_pages:
                            for group in ('added', 'modified'):
                                changes.extend({k: row.get(k) for k in fields} for row in page[group]
                                               if row['account_id'] == remote)
                            changes.extend({'transaction_id': row['transaction_id'], 'removed': True}
                                           for row in page['removed'])
                        activity[remote] = dict(start=cursor, end=loan_pages[-1]['next_cursor'], changes=changes)
                return dict(pages=result, loan_balances=observations, loan_activity=activity,
                            account_balances=account_balances)
            if action == 'disconnect':
                try:
                    call('/item/remove', access_token=access)
                except PlaidError as error:
                    if str(error) != 'INVALID_ACCESS_TOKEN':
                        raise
                db.execute('DELETE FROM connection WHERE id=?', (handle,))
                return {}
            raise ValueError('Unknown pilot action.')


def main(args=()):
    if os.name == 'posix':
        os.umask(0o077)
    try:
        request = json.load(sys.stdin)
        if tuple(args) == ('--existing-only',) and request.get('action') != 'sync':
            raise ValueError('Windows can only sync an existing bank connection.')
        if tuple(args) in (('--personal',), ('--existing-only',)):
            from scripts.plaid_personal import production_client
            call, directory, key_name = production_client(), 'production-broker', 'production.key'
        elif not args:
            call, directory, key_name = sandbox_client(), 'sandbox-broker', 'sandbox.key'
        else:
            raise ValueError('Unknown broker mode.')
        result = broker_request(call, Path.home() / '.config/fwd' / directory, request,
                                key_name=key_name)
    except PlaidError as exc:
        print(json.dumps({'error': str(exc), 'error_code': str(exc), 'retryable': exc.retryable}))
        return 1
    except (ValueError, RuntimeError, OSError, sqlite3.Error, SystemExit) as exc:
        print(json.dumps({'error': str(exc)}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
