"""Developer-only Hosted Link smoke test. Run with python -m scripts.plaid_sandbox."""
import argparse
from contextlib import closing
from datetime import date
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4
import webbrowser

from finfore.bank_feed import apply_batch, map_accounts
from finfore.models import Account, AccountType
from finfore.store import Store


class PlaidError(RuntimeError):
    def __init__(self, code, *, retryable=False):
        super().__init__(code)
        self.retryable = retryable or code in ('INSTITUTION_DOWN', 'INSTITUTION_NOT_RESPONDING')


def sandbox_credentials():
    """Prefer environment variables, then the developer's private local file."""
    path = Path.home() / '.config' / 'fwd' / 'plaid-sandbox.json'
    names = ('PLAID_CLIENT_ID', 'PLAID_SANDBOX_SECRET')
    keys = {name: os.getenv(name) for name in names}
    if not all(keys.values()) and path.is_file():
        with path.open() as source:
            if os.name == 'posix' and os.fstat(source.fileno()).st_mode & 0o077:
                raise SystemExit(f"Restrict {path} to its owner with chmod 600.")
            saved = json.load(source)
        keys = {name: keys[name] or saved.get(name) for name in names}
    if not all(isinstance(value, str) and value.strip() for value in keys.values()):
        raise SystemExit(f"Set both Sandbox environment variables or create {path}.")
    return tuple(keys[name] for name in names)


def sandbox_client():
    return plaid_client('sandbox', *sandbox_credentials())


def plaid_client(environment, client_id, secret):
    host = {'sandbox': 'https://sandbox.plaid.com', 'production': 'https://production.plaid.com'}[environment]

    def call(endpoint, **fields):
        body = json.dumps(dict(fields, client_id=client_id, secret=secret)).encode()
        request = Request(host + endpoint, data=body,
                          headers={'Content-Type': 'application/json'})
        try:
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as exc:
            with exc:
                try:
                    error = json.load(exc)
                except ValueError:
                    error = {}
            retryable = exc.code in (408, 429) or 500 <= exc.code < 600
            code = error.get('error_code') if isinstance(error, dict) else None
            raise PlaidError(code or 'PLAID_REQUEST_FAILED', retryable=retryable) from None
        except (URLError, TimeoutError, ConnectionError) as exc:
            raise PlaidError('NETWORK_UNAVAILABLE', retryable=True) from exc
    return call


def open_sign_in(url):
    """On WSL, open Hosted Link in the Windows user's default browser."""
    if not os.environ.get('BROWSER') and 'microsoft' in platform.release().lower():
        launcher = shutil.which('rundll32.exe')
        if launcher:
            result = subprocess.run([launcher, 'url.dll,FileProtocolHandler', url],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return result.returncode == 0
    return webbrowser.open(url)


def public_token(call, client_user_id=None):
    return hosted_link(call, client_user_id or str(uuid4()))


def hosted_link(call, client_user_id, *, access_token=None, select_accounts=False, opener=None):
    """Create a connection or reauthorize the Item identified by access_token."""
    mode = {'access_token': access_token} if access_token else {
        'products': ['transactions'], 'transactions': {'days_requested': 730}}
    if select_accounts:
        mode['update'] = {'account_selection_enabled': True}
    session = call('/link/token/create', client_name='Financing with Doug', language='en',
                   country_codes=['US'], hosted_link={}, user={'client_user_id': client_user_id}, **mode)
    if not (opener or open_sign_in)(session['hosted_link_url']):
        raise RuntimeError("A default browser is required to open the bank sign-in.")
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        result = call('/link/token/get', link_token=session['link_token'])
        for attempt in result.get('link_sessions') or []:
            additions = (attempt.get('results') or {}).get('item_add_results') or []
            if access_token:
                if not attempt.get('finished_at'):
                    continue
                events = attempt.get('events') or []
                handed_off = any(event.get('event_name') == 'HANDOFF' for event in events)
                if additions or attempt.get('on_success') or handed_off:
                    return
            elif additions:
                return additions[0]['public_token']
            if attempt.get('finished_at'):
                raise RuntimeError("Bank sign-in ended without a connection.")
        time.sleep(3)
    raise RuntimeError("Bank sign-in timed out.")


def fetch_pages(call, access, start):
    for attempt in range(3):
        pages = []
        cursor = start
        try:
            while True:
                params = {'access_token': access}
                if cursor:
                    params['cursor'] = cursor
                page = call('/transactions/sync', **params)
                pages.append(page)
                if not page['has_more']:
                    return pages
                cursor = page['next_cursor']
        except PlaidError as exc:
            if str(exc) != 'TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION' or attempt == 2:
                raise


def run(call, *, test_institution=None):
    if test_institution:
        token = call('/sandbox/public_token/create', institution_id=test_institution,
                     initial_products=['transactions'])['public_token']
    else:
        token = public_token(call)
    exchange = call('/item/public_token/exchange', public_token=token)
    access, item = exchange['access_token'], exchange['item_id']
    try:
        with TemporaryDirectory() as tmp, closing(Store(Path(tmp) / 'sandbox.db')) as store:
            accounts = {}
            for bank in call('/accounts/get', access_token=access)['accounts']:
                kind = {'checking': AccountType.CHECKING, 'savings': AccountType.SAVINGS,
                        'credit card': AccountType.CREDIT}.get(bank['subtype'])
                if kind and bank['balances'].get('iso_currency_code') == 'USD':
                    accounts[bank['account_id']] = store.add_account(
                        Account(bank['name'], kind, 0, date.today()))
            map_accounts(store, item, accounts)
            cursor = ''
            for _ in range(40):
                pages = fetch_pages(call, access, cursor)
                apply_batch(store, item, cursor, pages)
                cursor = pages[-1]['next_cursor']
                count = len(store.transactions())
                if count:
                    print(f'Sandbox sync imported {count} posted transactions across {len(accounts)} mapped accounts.')
                    return
                time.sleep(3)
            raise RuntimeError("No posted USD transactions arrived during the Sandbox test.")
    finally:
        call('/item/remove', access_token=access)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--test-institution', metavar='INSTITUTION_ID',
                        help='Use a Sandbox test Item to exercise sync without a browser.')
    args = parser.parse_args()
    run(sandbox_client(), test_institution=args.test_institution)
