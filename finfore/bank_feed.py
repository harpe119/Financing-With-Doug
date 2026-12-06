"""Apply complete Transactions Sync batches to explicitly mapped FWD accounts."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime
from decimal import Decimal
import hashlib
import json

import pandas as pd

from .learning import apply_chain, full_chain
from .models import Account, AccountType


def map_accounts(store, item, accounts):
    """Install one confirmed account selection before the initial backfill."""
    if not item or not accounts:
        raise ValueError("Select a connection and at least one account.")
    supported = {a.id for a in store.accounts() if a.type.is_cashlike or a.type == AccountType.LOAN}
    if not all(accounts) or any(
        not ((a.type.is_cashlike or a.type == AccountType.LOAN) if isinstance(a, Account) else a in supported)
        for a in accounts.values()
    ):
        raise ValueError("Choose a deposit, credit card or loan account.")
    with store.undo_group("Connect bank accounts"), store.con:
        store.con.execute("INSERT INTO bank_items(item) VALUES (?)", (item,))
        store.con.executemany("INSERT INTO bank_accounts VALUES (?,?,?)",
                              [(item, remote, store.add_account(local, _commit=False) if isinstance(local, Account) else local)
                               for remote, local in accounts.items()])


def _record(raw):
    amount = -Decimal(str(raw['amount']))
    if not amount.is_finite() or amount != amount.quantize(Decimal('.01')):
        raise ValueError("Expected an amount in whole cents.")
    posted = date.fromisoformat(raw['date']).isoformat()
    authorized = raw.get('authorized_date')
    return dict(date=posted, posting_date=posted,
                transaction_date=date.fromisoformat(authorized).isoformat() if authorized else None,
                description=raw['name'], amount=float(amount), date_basis='posted')


def overlap_candidates(store, local, record):
    return store.con.execute("""
        SELECT id,date,description,amount FROM transactions t
        WHERE account_id=? AND amount=? AND abs(julianday(date)-julianday(?))<=7
        AND NOT EXISTS (SELECT 1 FROM bank_entries b WHERE b.local_id=t.id)
        ORDER BY date, id
    """, (local, record['amount'], record['date'])).fetchall()


def _match_existing(store, local, record, incoming_count):
    params = (local, record['amount'], record['date'])
    suppressed = store.con.execute("""
        SELECT 1 FROM suppressed WHERE account_id=? AND
        (amount IS NULL OR (amount=? AND abs(julianday(date)-julianday(?))<=7)) LIMIT 1
    """, params).fetchone()
    if suppressed:
        return None, 'bank', 'review possible exclusion'
    candidates = overlap_candidates(store, local, record)
    if not candidates:
        return None, 'bank', 'new'
    candidate = candidates[0]
    if (len(candidates) == incoming_count == 1 and candidate['date'] == record['date']
            and candidate['description'].casefold() == record['description'].casefold()):
        return candidate['id'], 'csv', 'posted'
    return None, 'bank', 'review overlap'


def _insert(store, key, local, record, chain):
    digest = hashlib.sha256(json.dumps(key).encode()).hexdigest()
    identity = 'bank:' + digest
    frame = pd.DataFrame([dict(record, account_id=local, import_hash=identity)])
    added, _ = store.add_transactions(apply_chain(frame, chain), _commit=False)
    if added != 1:
        raise ValueError("Bank transaction identity conflict.")
    return store.con.execute("SELECT id FROM transactions WHERE import_hash=?", (identity,)).fetchone()[0]


def apply_batch(store, item, start, pages, *, new_account=None, loan_balances=None,
                loan_activity=None, account_balances=None, synced_at=None):
    """Commit a complete set of pages and its cursor together. Return posted changes."""
    if not pages or any(p['has_more'] != (i < len(pages)-1) for i, p in enumerate(pages)):
        raise ValueError("Expected a complete ordered sync batch.")
    end = pages[-1]['next_cursor']
    if not isinstance(end, str):
        raise ValueError("Invalid bank cursor.")
    con = store.con
    with store.undo_group("Sync bank transactions"), con:
        con.execute("BEGIN IMMEDIATE")
        current = con.execute("SELECT cursor FROM bank_items WHERE item=?", (item,)).fetchone()
        if current is None:
            raise ValueError("Unknown connection.")
        if current[0] != start:
            if current[0] == end:
                return 0
            raise ValueError("The ledger has moved beyond this batch.")
        if new_account:
            remote, local = new_account
            if isinstance(local, Account):
                local = store.add_account(local, _commit=False)
            con.execute("INSERT INTO bank_accounts VALUES (?,?,?)", (item, remote, local))
        accounts = dict(con.execute("SELECT remote,local FROM bank_accounts WHERE item=?", (item,)))
        if new_account:
            accounts = {remote: local}
        loans = dict(con.execute("""
            SELECT b.remote,b.local FROM bank_accounts b JOIN accounts a ON a.id=b.local
            WHERE b.item=? AND a.type='loan'
        """, (item,)))
        for remote, batch in (loan_activity or {}).items():
            if remote not in accounts or remote not in loans:
                continue
            saved = con.execute("SELECT cursor FROM loan_feed_cursor WHERE item=? AND remote=?", (item, remote)).fetchone()
            cursor = saved[0] if saved else ''
            if cursor != batch['start']:
                if cursor == batch['end']:
                    continue
                raise ValueError('Loan activity changed during sync. Retry the sync.')
            for row in batch['changes']:
                key = (loans[remote], row['transaction_id'])
                if row.get('removed'):
                    con.execute("DELETE FROM loan_feed_activity WHERE account_id=? AND transaction_id=?", key)
                else:
                    con.execute("""INSERT OR REPLACE INTO loan_feed_activity
                        (account_id,transaction_id,posted_date,description,amount,currency,pending)
                        VALUES (?,?,?,?,?,?,?)""", (*key, row['date'], row['name'], row['amount'],
                                                    row.get('iso_currency_code'), int(row['pending'])))
            con.execute("INSERT OR REPLACE INTO loan_feed_cursor VALUES (?,?,?)", (item, remote, batch['end']))
        for remote, observation in (loan_balances or {}).items():
            if remote in accounts and remote in loans:
                day = date.fromisoformat(observation['date'])
                amount = Decimal(str(observation['balance']))
                if not amount.is_finite() or amount < 0:
                    raise ValueError('Invalid loan principal balance.')
                store.import_snapshots(loans[remote], [(day, float(amount))], _commit=False)
        if account_balances is not None or synced_at is not None:
            stamp = synced_at or datetime.now().astimezone().isoformat(timespec='seconds')
            for remote, local in accounts.items():
                bal = (account_balances or {}).get(remote)
                if isinstance(bal, dict):
                    con.execute("""INSERT INTO bank_balances(account_id,current,available,as_of,synced_at)
                        VALUES (?,?,?,?,?)
                        ON CONFLICT(account_id) DO UPDATE SET
                            current=excluded.current, available=excluded.available,
                            as_of=excluded.as_of, synced_at=excluded.synced_at""",
                        (local, bal.get('current'), bal.get('available'), bal.get('as_of'), stamp))
                    cur_val = bal.get('current')
                    if cur_val is not None and store.auto_sync_balance(local):
                        try:
                            cur_dec = Decimal(str(cur_val))
                            if cur_dec.is_finite():
                                acct_row = con.execute("SELECT type FROM accounts WHERE id=?", (local,)).fetchone()
                                if acct_row is not None:
                                    stored_bal = -float(cur_dec) if acct_row['type'] == 'credit' else float(cur_dec)
                                    day_str = str(bal.get('as_of') or stamp)[:10]
                                    store.import_snapshots(local, [(date.fromisoformat(day_str), stored_bal)], _commit=False)
                        except (ValueError, ArithmeticError):
                            pass
                else:
                    con.execute("""INSERT INTO bank_balances(account_id,current,available,as_of,synced_at)
                        VALUES (?,NULL,NULL,NULL,?)
                        ON CONFLICT(account_id) DO UPDATE SET synced_at=excluded.synced_at""",
                        (local, stamp))
        accounts = {remote: local for remote, local in accounts.items() if remote not in loans}
        changes = [r for p in pages for group in ('added','modified') for r in p[group]
                   if r['account_id'] in accounts]
        groups = Counter((r['account_id'], r['amount'], r['date']) for r in changes if not r['pending'])
        chain = full_chain(store) if changes else []
        changed = 0
        for raw in changes:
            remote = raw['account_id']
            local = accounts[remote]
            key = (item, raw['transaction_id'])
            old = con.execute("SELECT * FROM bank_entries WHERE item=? AND remote_id=?", key).fetchone()
            if old and old['remote_account'] != remote:
                raise ValueError("Bank transaction changed accounts.")
            row_id = old['local_id'] if old else None
            origin = old['origin'] if old else 'bank'
            detail = {k:raw.get(k) for k in ('name','amount','date','authorized_date','iso_currency_code','pending','pending_transaction_id')}
            status = 'posted'
            if old and old['status'] == 'excluded':
                status = 'excluded'
            elif (old and row_id and origin == 'csv' and old['status'] == 'posted'
                  and json.loads(old['detail']) == detail):
                status = 'posted'
            elif old and row_id and old['status'] == 'kept version' and json.loads(old['detail']) == detail:
                status = 'kept version'
            elif raw.get('iso_currency_code') != 'USD':
                status = 'review currency'
            elif raw['pending']:
                status = 'review pending reversal' if row_id else 'pending'
            elif old and not row_id and old['status'] in ('posted','review correction','review removal','kept version','kept removal'):
                status = 'excluded'
            else:
                record = _record(raw)
                if old and row_id:
                    previous = con.execute("""SELECT date, description, amount, transaction_date, category_reviewed
                        FROM transactions WHERE id=?""", (row_id,)).fetchone()
                    incoming = tuple(record[k] for k in ('date', 'description', 'amount', 'transaction_date'))
                    if tuple(previous)[:4] != incoming:
                        protected = con.execute('''
                            SELECT 1 FROM business_reimbursements WHERE transaction_id=?
                            UNION ALL SELECT 1 FROM transaction_splits WHERE transaction_id=?
                            UNION ALL SELECT 1 FROM goal_activity WHERE transaction_id=?
                                OR transaction_hash=(SELECT import_hash FROM transactions WHERE id=?)
                        ''', (row_id, row_id, row_id, row_id)).fetchone()
                        if origin == 'csv' or protected:
                            status = 'review correction'
                        else:
                            con.execute('''
                                UPDATE transactions SET date=:date, posting_date=:posting_date,
                                transaction_date=:transaction_date, description=:description,
                                amount=:amount WHERE id=:id
                            ''', dict(record, id=row_id))
                            if not previous['category_reviewed']:
                                decision = apply_chain(pd.DataFrame([record]), chain).iloc[0]
                                con.execute("""UPDATE transactions SET category=?,category_source=?,category_reason=?
                                    WHERE id=?""", (decision.category, decision.category_source,
                                                    decision.category_reason, row_id))
                            changed += 1
                else:
                    row_id, origin, status = _match_existing(store, local, record, groups[remote, raw['amount'], raw['date']])
                    if status == 'new':
                        row_id = _insert(store, key, local, record, chain)
                        changed += 1
                        status = 'posted'
            con.execute("""INSERT INTO bank_entries VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(item,remote_id) DO UPDATE SET local_id=excluded.local_id,
                origin=excluded.origin,status=excluded.status,detail=excluded.detail""",
                (item, remote, key[1], row_id, origin, status, json.dumps(detail)))
        for page in pages:
            for removal in page['removed']:
                con.execute("""UPDATE bank_entries SET status=CASE
                    WHEN status IN ('excluded', 'kept removal') THEN status WHEN local_id IS NULL THEN 'removed' ELSE 'review removal' END
                    WHERE item=? AND remote_id=? AND (? IS NULL OR remote_account=?)""",
                    (item, removal['transaction_id'], new_account[0] if new_account else None,
                     new_account[0] if new_account else None))
        if not new_account:
            con.execute("UPDATE bank_items SET cursor=? WHERE item=?", (end, item))
    return changed


def review_queue(store):
    """Snapshots used for both the preview and the write-time comparison."""
    return [dict(row) for row in store.con.execute("""
        SELECT e.*, a.local, accounts.name AS account_name, t.date, t.description, t.amount,
               EXISTS(SELECT 1 FROM business_reimbursements WHERE transaction_id=t.id)
               OR EXISTS(SELECT 1 FROM transaction_splits WHERE transaction_id=t.id)
               OR EXISTS(SELECT 1 FROM goal_activity WHERE transaction_id=t.id
                         OR transaction_hash=t.import_hash) AS allocated
        FROM bank_entries e JOIN bank_accounts a ON e.item=a.item AND e.remote_account=a.remote
        JOIN accounts ON accounts.id=a.local LEFT JOIN transactions t ON t.id=e.local_id
        WHERE e.status LIKE 'review %' ORDER BY accounts.name, e.remote_id
    """)]


def resolve_bank_review(store, entry, decision, *, candidate=None):
    """Apply the decision only if its bank and ledger snapshots are still current."""
    with store.undo_group('Review bank transaction'), store.con:
        store.con.execute('BEGIN IMMEDIATE')
        key = (entry['item'], entry['remote_id'])
        latest = next((r for r in review_queue(store) if (r['item'], r['remote_id']) == key), None)
        if latest != entry:
            raise ValueError('This entry changed. Review the current details.')
        kind = entry['status']
        row_id, origin = entry['local_id'], entry['origin']
        raw = json.loads(entry['detail'])
        overlap = kind in ('review overlap', 'review possible exclusion')
        status = 'posted'
        changed = False
        if decision == 'match' and overlap:
            candidates = overlap_candidates(store, entry['local'], _record(raw))
            if not candidate or not any(dict(row) == candidate for row in candidates):
                raise ValueError('The selected ledger entry changed or is already matched.')
            row_id, origin = candidate['id'], 'csv'
        elif decision == 'keep both' and overlap:
            row_id = _insert(store, key, entry['local'], _record(raw), full_chain(store))
            changed = True
        elif decision == 'exclude' and row_id is None:
            status = 'excluded'
        elif decision == 'keep local' and row_id is not None:
            status = 'kept removal' if kind == 'review removal' else 'kept version'
        elif decision == 'apply correction' and kind == 'review correction' and row_id is not None:
            record = _record(raw)
            if entry['allocated'] and (record['amount'], record['date']) != (entry['amount'], entry['date']):
                raise ValueError('Review the linked reimbursement or goal activity before changing its amount or date.')
            store.con.execute("""
                UPDATE transactions SET date=:date, posting_date=:posting_date, date_basis=:date_basis,
                transaction_date=:transaction_date, description=:description, amount=:amount WHERE id=:id
            """, dict(record, id=row_id))
            changed = True
        elif decision == 'remove' and kind in ('review removal', 'review pending reversal') and row_id is not None:
            if entry['allocated']:
                raise ValueError('Review the linked reimbursement or goal activity before removing this entry.')
            if kind == 'review removal':
                store.delete_transactions([row_id], 'Confirmed bank removal', _commit=False)
                status = 'excluded'
            else:
                # A future posted update may reuse this provider ID.
                store.delete_transactions([row_id], suppress=False, _commit=False)
                status = 'pending'
            row_id = None
            changed = True
        else:
            raise ValueError('Choose an available action for this bank change.')
        store.con.execute("""UPDATE bank_entries SET status=?,origin=?,local_id=?
                             WHERE item=? AND remote_id=?""", (status, origin, row_id, *key))
    return changed


def resolve_overlap(store, item, remote_id, decision, *, local_id=None):
    entry = next((r for r in review_queue(store) if r['item'] == item and r['remote_id'] == remote_id), None)
    if not entry or entry['status'] not in ('review overlap', 'review possible exclusion'):
        raise ValueError('This transaction no longer needs an overlap decision.')
    candidate = None
    if decision == 'match':
        rows = overlap_candidates(store, entry['local'], _record(json.loads(entry['detail'])))
        candidate = next((dict(r) for r in rows if r['id'] == local_id), None)
    return resolve_bank_review(store, entry, decision, candidate=candidate)
