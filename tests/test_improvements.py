"""Tests for UX polish (#1) and personal-finance features (#2)."""
from __future__ import annotations

import csv
from datetime import date
import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from PyQt6.QtCore import Qt

from finfore.account_view import BankBalance
from finfore.bank_feed import apply_batch
from finfore.categorize import personal_transactions
from finfore.export import CSV_COLUMNS, export_transactions_csv
from finfore.history import category_spending
from finfore.insights import category_monthly_trend, monthly_aggregates, period_spending_comparison
from finfore.learning import feedback_key
from finfore.models import Account, AccountType, Goal
from finfore.store import Store
from finfore.ui.accounts import UpdateBalanceDialog
from finfore.ui.main_window import MainWindow
from finfore.ui.rules_dialog import LearnedRulesDialog
from finfore.ui.split_dialog import EditNoteDialog, SplitTransactionDialog
from finfore.ui import prefs, theme
from tests.test_usability import desktop_test_app


class FeatureImprovementsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = desktop_test_app()
        theme.apply(cls.app)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self._orig_app = prefs.APP
        prefs.APP = f"FWD-Test-{self._testMethodName}"
        prefs.app_settings().clear()
        self.store = Store(self.root / "ledger.db")
        self.store.enable_undo()

    def tearDown(self):
        prefs.app_settings().clear()
        prefs.APP = self._orig_app
        self.store.close()
        self.tmp.cleanup()

    def _open_window(self) -> MainWindow:
        win = MainWindow(self.store, real_db_path=str(self.root / "ledger.db"))
        win.resize(1200, 760)
        win.show()
        self.app.processEvents()
        self.addCleanup(lambda: (win.close(), win.deleteLater()))
        return win

    def test_update_balance_dialog_one_click_bank_fill_and_auto_sync(self):
        card = Account("Sapphire", AccountType.CREDIT, -300.0, date(2026, 1, 1))
        card.id = self.store.add_account(card)
        loan = Account("Auto Loan", AccountType.LOAN, 12000.0, date(2026, 1, 1), monthly_payment=350)
        loan.id = self.store.add_account(loan)

        bank_bal = BankBalance(current=412.55, available=None, as_of="2026-02-10",
                               synced_at="2026-02-10T14:00:00+00:00")
        dlg = UpdateBalanceDialog(card, bank_balance=bank_bal, auto_sync=False)
        self.addCleanup(dlg.deleteLater)
        self.assertIsNotNone(dlg.use_bank_btn)
        self.assertIsNotNone(dlg.auto_sync_chk)
        dlg.use_bank_btn.click()
        dlg.auto_sync_chk.setChecked(True)
        stored, when = dlg.get_values()
        self.assertAlmostEqual(stored, -412.55)
        self.assertEqual(when, date(2026, 2, 10))
        self.assertTrue(dlg.auto_sync_enabled())

        # Opt-in auto-sync updates the account balance on bank sync; opt-out leaves anchor untouched.
        self.store.con.execute("INSERT INTO bank_items(item, cursor) VALUES ('item-1', '')")
        self.store.con.commit()
        self.store.set_auto_sync_balance(loan.id, True)
        apply_batch(
            self.store, "item-1", "",
            [{"added": [], "modified": [], "removed": [], "has_more": False, "next_cursor": "cur-1"}],
            new_account=("remote-loan", loan.id),
            account_balances={"remote-loan": {"current": 11650.0, "available": None, "as_of": "2026-02-10"}},
            synced_at="2026-02-10T14:00:00+00:00",
        )
        self.assertAlmostEqual(self.store.account(loan.id).balance, 11650.0)
        self.assertEqual(self.store.account(loan.id).balance_date, date(2026, 2, 10))

        # Without auto_sync_balance enabled, card balance stays anchored at -300.
        apply_batch(
            self.store, "item-1", "",
            [{"added": [], "modified": [], "removed": [], "has_more": False, "next_cursor": "cur-2"}],
            new_account=("remote-card", card.id),
            account_balances={"remote-card": {"current": 412.55, "available": None, "as_of": "2026-02-10"}},
            synced_at="2026-02-10T14:00:00+00:00",
        )
        self.assertAlmostEqual(self.store.account(card.id).balance, -300.0)

    def test_goals_page_shows_account_allocation_signpost_until_first_savings_goal(self):
        self.store.add_account(Account("Main Checking", AccountType.CHECKING, 4200.0, date.today()))
        win = self._open_window()
        win.show_page("Goals")
        self.app.processEvents()
        page = win.current_page()

        self.assertFalse(page.funding_map.isVisible())
        self.assertTrue(page.funding_placeholder.isVisible())
        self.assertIn("Main Checking", page.funding_placeholder_accounts.text())

        self.store.add_goal(Goal("Emergency fund", 5000.0, "savings", saved_amount=1000.0))
        page.refresh()
        self.app.processEvents()
        self.assertTrue(page.funding_map.isVisible())
        self.assertFalse(page.funding_placeholder.isVisible())

    def test_transaction_notes_and_multi_category_splits_end_to_end(self):
        aid = self.store.add_account(Account("Checking", AccountType.CHECKING, 5000.0, date(2026, 3, 1)))
        self.store.add_transactions(pd.DataFrame([
            dict(account_id=aid, date=date(2026, 1, 15), description="PAYROLL",
                 amount=3000.0, category="Income", import_hash="p1"),
            dict(account_id=aid, date=date(2026, 1, 20), description="TARGET #1234",
                 amount=-180.0, category="Shopping", import_hash="t1"),
        ]))
        tx_id = int(self.store.transactions().query("description == 'TARGET #1234'").iloc[0]["id"])

        # Notes: save, verify, undo, redo.
        self.store.set_transaction_note(tx_id, "Birthday supplies and groceries")
        row = self.store.transactions().query("id == @tx_id").iloc[0]
        self.assertEqual(row["note"], "Birthday supplies and groceries")
        self.store.undo.undo()
        self.assertEqual(self.store.transactions().query("id == @tx_id").iloc[0]["note"], "")
        self.store.undo.redo()
        self.assertEqual(self.store.transactions().query("id == @tx_id").iloc[0]["note"], "Birthday supplies and groceries")

        # Splits: reject unbalanced, save balanced, verify bank amount unchanged & analytics split!
        with self.assertRaises(ValueError):
            self.store.set_transaction_splits(tx_id, [
                {"category": "Groceries", "amount": -100.0, "note": ""},
                {"category": "Shopping", "amount": -50.0, "note": ""},
            ])
        self.store.set_transaction_splits(tx_id, [
            {"category": "Groceries", "amount": -120.0, "note": "Produce & pantry"},
            {"category": "Dining", "amount": -60.0, "note": "Pizza night"},
        ])
        tx_df = self.store.transactions()
        self.assertAlmostEqual(float(tx_df.query("id == @tx_id").iloc[0]["amount"]), -180.0)

        # personal_transactions expands split legs cleanly and is idempotent!
        expanded = personal_transactions(tx_df)
        self.assertEqual(len(expanded), 3)
        self.assertEqual(len(personal_transactions(expanded)), 3)
        agg = monthly_aggregates(tx_df)
        self.assertAlmostEqual(agg.essential, 120.0)
        self.assertAlmostEqual(agg.frivolous, 60.0)
        cats = category_spending(tx_df, days=9999)
        self.assertAlmostEqual(float(cats["Groceries"]), 120.0)
        self.assertAlmostEqual(float(cats["Dining"]), 60.0)

        # Bulk recategorize refuses to clobber a split row silently.
        with self.assertRaises(ValueError):
            self.store.review_transactions([tx_id], "Misc")

        # Dialog round-trip & UI search/category filter on TransactionsPage.
        win = self._open_window()
        win.show_page("Transactions")
        page = win.current_page()
        page.f_since.setCurrentIndex(page.f_since.findData(None))  # All time
        self.app.processEvents()
        # Searching by note finds the transaction!
        page.search.setText("birthday")
        self.app.processEvents()
        self.assertEqual(page.table.rowCount(), 1)
        # Filtering by secondary split category ("Dining") finds the split transaction!
        page.search.clear()
        page.f_category.setCurrentIndex(page.f_category.findData("Dining"))
        self.app.processEvents()
        self.assertEqual(page.table.rowCount(), 1)

        # SplitTransactionDialog & EditNoteDialog work cleanly.
        sdlg = SplitTransactionDialog("TARGET #1234", date(2026, 1, 20), -180.0, "Shopping",
                                      ["Groceries", "Dining", "Shopping"],
                                      self.store.transaction_splits(tx_id), win)
        self.addCleanup(sdlg.deleteLater)
        self.assertTrue(sdlg.save_btn.isEnabled())
        sdlg._rows[0]["amount"].setValue(100.0)
        self.assertFalse(sdlg.save_btn.isEnabled())
        sdlg._fill_remaining()
        self.assertTrue(sdlg.save_btn.isEnabled())
        self.assertEqual(len(sdlg.splits()), 2)
        self.assertAlmostEqual(sum(s["amount"] for s in sdlg.splits()), -180.0)

        ndlg = EditNoteDialog("TARGET #1234", date(2026, 1, 20), -180.0, "Old note", win)
        self.addCleanup(ndlg.deleteLater)
        ndlg.editor.setPlainText("Updated note")
        self.assertEqual(ndlg.note_text(), "Updated note")

        # Removing split restores ordinary single-category mode.
        self.store.set_transaction_splits(tx_id, [])
        self.assertEqual(self.store.transaction_splits(tx_id), [])

    def test_learned_rules_manager_and_csv_export(self):
        aid = self.store.add_account(Account("Checking", AccountType.CHECKING, 2000.0, date(2026, 2, 1)))
        self.store.add_transactions(pd.DataFrame([
            dict(account_id=aid, date=date(2026, 1, 10), description="BLUE BOTTLE #42",
                 amount=-6.50, category="Misc", import_hash="c1"),
            dict(account_id=aid, date=date(2026, 1, 12), description="BLUE BOTTLE #42",
                 amount=-7.25, category="Misc", import_hash="c2"),
            dict(account_id=aid, date=date(2026, 1, 15), description="COSTCO WHSE",
                 amount=-150.00, category="Shopping", import_hash="c3"),
        ]))
        tx = self.store.transactions()
        c1_id = int(tx.query("amount == -6.5").iloc[0]["id"])
        c3_id = int(tx.query("amount == -150.0").iloc[0]["id"])
        self.store.review_transactions([c1_id], "Dining", remember=True)
        self.store.set_transaction_note(c3_id, "Bulk paper towels & berries")
        self.store.set_transaction_splits(c3_id, [
            {"category": "Groceries", "amount": -90.0, "note": "Food"},
            {"category": "Shopping", "amount": -60.0, "note": "Household"},
        ])

        # Learned rules inspection, edit, retroactive apply, delete, and undo.
        rules = self.store.learned_rule_rows()
        self.assertEqual(len(rules), 1)
        key = feedback_key("BLUE BOTTLE #42", -6.50)
        self.assertEqual(rules[0]["norm_key"], key)
        self.assertEqual(rules[0]["matches"], 2)

        self.store.set_learned_rule(key, "Groceries")
        self.assertEqual(self.store.learned_categories()[key], "Groceries")
        updated = self.store.apply_learned_rule(key, "Groceries", include_reviewed=False)
        self.assertEqual(updated, 1)  # only the unreviewed second Blue Bottle row
        updated_all = self.store.apply_learned_rule(key, "Groceries", include_reviewed=True)
        self.assertEqual(updated_all, 1)  # now the first reviewed row too

        dlg = LearnedRulesDialog(self.store, ["Dining", "Groceries", "Shopping", "Misc"])
        self.addCleanup(dlg.deleteLater)
        self.assertEqual(dlg.table.rowCount(), 1)
        dlg.table.selectRow(0)
        dlg._delete_selected()
        self.assertEqual(self.store.learned_categories(), {})
        self.store.undo.undo()
        self.assertEqual(self.store.learned_categories()[key], "Groceries")

        # CSV export expands splits cleanly so totals match without double-counting.
        out_csv = self.root / "ledger.csv"
        n_rows = export_transactions_csv(self.store, out_csv, expand_splits=True)
        self.assertEqual(n_rows, 4)  # 2 Blue Bottle + 2 Costco split legs
        with out_csv.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = list(csv.DictReader(fh))
        self.assertEqual(list(reader[0].keys()), CSV_COLUMNS)
        costco_rows = [r for r in reader if r["Description"] == "COSTCO WHSE"]
        self.assertEqual(len(costco_rows), 2)
        self.assertAlmostEqual(sum(float(r["Amount"]) for r in costco_rows), -150.0)
        self.assertIn("Bulk paper towels & berries", costco_rows[0]["Note"])

        # Collapsed split export writes one row per bank transaction.
        out_raw = self.root / "ledger_raw.csv"
        self.assertEqual(export_transactions_csv(self.store, out_raw, expand_splits=False), 3)

    def test_category_trends_and_yoy_spending_comparison(self):
        aid = self.store.add_account(Account("Checking", AccountType.CHECKING, 8000.0, date(2026, 6, 1)))
        rows = []
        # 15 complete months (Mar 2025 through May 2026) so YoY compares Mar-May 2026 vs Mar-May 2025.
        for idx in range(15):
            yr = 2025 + (2 + idx) // 12
            mo = (2 + idx) % 12 + 1
            groceries = -400.0 if yr == 2025 else -460.0
            dining = -150.0 if yr == 2025 else -120.0
            rows.append(dict(account_id=aid, date=date(yr, mo, 10), description="GROCER",
                             amount=groceries, category="Groceries", import_hash=f"g-{idx}"))
            rows.append(dict(account_id=aid, date=date(yr, mo, 15), description="CAFE",
                             amount=dining, category="Dining", import_hash=f"d-{idx}"))
        self.store.add_transactions(pd.DataFrame(rows))
        tx = self.store.transactions()
        ref_today = date(2026, 6, 10)

        trend = category_monthly_trend(tx, months=12, today=ref_today)
        self.assertEqual(len(trend), 12)
        self.assertIn("Groceries", trend.columns)
        self.assertAlmostEqual(float(trend["Groceries"].iloc[-1]), 460.0)

        yoy = period_spending_comparison(tx, mode="yoy", today=ref_today)
        self.assertTrue(yoy["available"])
        self.assertEqual(yoy["months_compared"], 3)
        by_cat = {r["category"]: r for r in yoy["rows"]}
        self.assertAlmostEqual(by_cat["Groceries"]["current"], 460.0 * 3)
        self.assertAlmostEqual(by_cat["Groceries"]["prior"], 400.0 * 3)
        self.assertAlmostEqual(by_cat["Groceries"]["delta"], 180.0)
        self.assertAlmostEqual(by_cat["Dining"]["delta"], -90.0)

        qtr = period_spending_comparison(tx, mode="quarter", today=ref_today)
        self.assertTrue(qtr["available"])
        self.assertEqual(qtr["months_compared"], 3)

        # Render in InsightsPage UI across dark and light themes without error.
        win = self._open_window()
        win.show_page("Spending")
        self.app.processEvents()
        page = win.current_page()
        self.assertGreater(page.charts.compare_table.rowCount(), 1)
        self.assertTrue(page.charts.trend_summary)
        win.set_appearance("light")
        self.app.processEvents()
        win.set_appearance("dark")
        self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
