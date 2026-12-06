"""Export the cleaned, categorized transaction ledger to CSV."""
from __future__ import annotations

import csv
import os
from pathlib import Path
import tempfile

import pandas as pd

from .categorize import parse_splits
from .store import Store

CSV_COLUMNS = [
    "Date",
    "Account",
    "Description",
    "Category",
    "Amount",
    "Note",
    "Split",
    "Category Source",
    "Reviewed",
    "Business Reimbursement",
]


def export_transactions_csv(store: Store, path: str | Path, *, expand_splits: bool = True) -> int:
    """Write the categorized ledger to a UTF-8-BOM CSV suitable for Excel.

    When ``expand_splits`` is True (default), split transactions emit one row per
    category leg so spreadsheet sums and pivot tables match Spending & Monthly
    budget without double-counting. Returns the number of data rows written.
    """
    target = Path(path).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    tx = store.transactions()
    accounts = {a.id: a.name for a in store.accounts()}
    rows: list[list[str]] = []

    if not tx.empty:
        ordered = tx.sort_values(["date", "id"], ascending=True, na_position="last", kind="stable")
        for row in ordered.itertuples(index=False):
            when = pd.Timestamp(row.date).strftime("%Y-%m-%d") if pd.notna(row.date) else ""
            acct = accounts.get(int(row.account_id), f"Account {row.account_id}")
            desc = str(row.description or "")
            note = str(getattr(row, "note", "") or "")
            source = str(getattr(row, "category_source", "") or "")
            reviewed = "Yes" if getattr(row, "category_reviewed", 0) else "No"
            reimb = float(getattr(row, "business_reimbursement", 0.0) or 0.0)
            reimb_str = f"{reimb:.2f}" if reimb > 0 else ""
            legs = parse_splits(getattr(row, "splits", ""))
            if legs and expand_splits:
                n_legs = len(legs)
                for idx, leg in enumerate(legs, start=1):
                    leg_note = str(leg.get("note") or "")
                    combined_note = (f"{note} — {leg_note}" if note and leg_note
                                     else leg_note or note)
                    rows.append([
                        when,
                        acct,
                        desc,
                        str(leg["category"]),
                        f"{float(leg['amount']):.2f}",
                        combined_note,
                        f"Split {idx}/{n_legs}",
                        source,
                        reviewed,
                        "",
                    ])
            else:
                split_summary = (
                    "; ".join(f"{leg['category']} ({float(leg['amount']):+.2f})" for leg in legs)
                    if legs else ""
                )
                rows.append([
                    when,
                    acct,
                    desc,
                    str(row.category or ""),
                    f"{float(row.amount):.2f}",
                    note,
                    split_summary,
                    source,
                    reviewed,
                    reimb_str,
                ])

    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8-sig", newline="",
                dir=target.parent, prefix=".doug-export-", suffix=".csv",
                delete=False) as fh:
            temp_path = Path(fh.name)
            writer = csv.writer(fh)
            writer.writerow(CSV_COLUMNS)
            writer.writerows(rows)
        os.replace(temp_path, target)
        temp_path = None
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink(missing_ok=True)
    return len(rows)
