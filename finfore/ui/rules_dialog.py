"""Dialog to inspect, edit, delete, and retroactively apply learned category rules."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout,
                             QHeaderView, QLabel, QLineEdit, QMessageBox,
                             QPushButton, QTableWidget, QTableWidgetItem,
                             QVBoxLayout)

from ..categorize import BUSINESS_CATEGORY
from ..store import Store
from ..util import fmt_day
from .widgets import BoundedComboBox, hint


class LearnedRulesDialog(QDialog):
    """Inspect and manage merchant rules Doug has learned from past edits."""

    COLS = ["Merchant pattern", "Direction", "Category", "Matching txns", "Updated"]

    def __init__(self, store: Store, categories: list[str], parent=None):
        super().__init__(parent)
        self.store = store
        self._categories = [c for c in categories if c != BUSINESS_CATEGORY]
        self._rules: list[dict] = []
        self._visible_rules: list[dict] = []
        self._loading = False
        self.changed = False

        self.setWindowTitle("Learned category rules")
        self.setMinimumSize(760, 480)
        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        lay.addWidget(hint(
            "Whenever you re-categorize a merchant with “Remember category changes” enabled, "
            "Doug saves an exact-match rule here so future imports use that category automatically. "
            "Edit any category inline, apply a rule to past matching transactions, or remove rules "
            "for broad retailers that sell many kinds of items."))

        top = QHBoxLayout()
        top.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter learned rules by merchant or category…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._render)
        top.addWidget(self.search, 1)
        self.count_lbl = hint("")
        top.addWidget(self.count_lbl)
        lay.addLayout(top)

        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(36)
        hdr = self.table.horizontalHeader()
        for col, mode in enumerate([
            QHeaderView.ResizeMode.Stretch,
            QHeaderView.ResizeMode.ResizeToContents,
            QHeaderView.ResizeMode.Interactive,
            QHeaderView.ResizeMode.ResizeToContents,
            QHeaderView.ResizeMode.ResizeToContents,
        ]):
            hdr.setSectionResizeMode(col, mode)
        self.table.setColumnWidth(2, 180)
        self.table.itemSelectionChanged.connect(self._sync_buttons)
        lay.addWidget(self.table, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.include_reviewed = QCheckBox("Also update previously reviewed transactions")
        self.include_reviewed.setToolTip(
            "By default, applying a rule only updates matching transactions that have not been manually reviewed.")
        self.apply_btn = QPushButton("Apply to past transactions")
        self.apply_btn.setObjectName("small")
        self.apply_btn.clicked.connect(self._apply_selected)
        self.delete_btn = QPushButton("Delete rule")
        self.delete_btn.setObjectName("danger")
        self.delete_btn.clicked.connect(self._delete_selected)
        actions.addWidget(self.apply_btn)
        actions.addWidget(self.include_reviewed)
        actions.addStretch(1)
        actions.addWidget(self.delete_btn)
        lay.addLayout(actions)

        self.status_lbl = hint("")
        lay.addWidget(self.status_lbl)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btns.rejected.connect(self.accept)
        lay.addWidget(btns)

        self.reload()

    def reload(self) -> None:
        self._rules = self.store.learned_rule_rows()
        self._render()

    def _render(self) -> None:
        q = self.search.text().strip().lower()
        shown = [
            r for r in self._rules
            if not q or q in r["pattern"].lower() or q in r["description"].lower() or q in r["category"].lower()
        ]
        self._visible_rules = shown
        self._loading = True
        self.table.setRowCount(len(shown))
        for row_idx, rule in enumerate(shown):
            pattern_item = QTableWidgetItem(rule["pattern"])
            pattern_item.setData(Qt.ItemDataRole.UserRole, rule["norm_key"])
            if rule["description"]:
                pattern_item.setToolTip(f"Example description: {rule['description']}")
            dir_item = QTableWidgetItem(rule["direction"])
            count_item = QTableWidgetItem(str(rule["matches"]))
            count_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            updated_text = fmt_day(rule["updated_at"][:10]) if rule["updated_at"] else "—"
            updated_item = QTableWidgetItem(updated_text)

            self.table.setItem(row_idx, 0, pattern_item)
            self.table.setItem(row_idx, 1, dir_item)
            self.table.setItem(row_idx, 3, count_item)
            self.table.setItem(row_idx, 4, updated_item)

            combo = BoundedComboBox()
            combo.addItems(self._categories)
            if combo.findText(rule["category"]) < 0:
                combo.insertItem(0, rule["category"])
            combo.setCurrentText(rule["category"])
            combo.textActivated.connect(
                lambda text, key=rule["norm_key"], desc=rule["description"]: self._change_rule(key, text, desc))
            self.table.setCellWidget(row_idx, 2, combo)
        self._loading = False
        total = len(self._rules)
        if total == 0:
            self.count_lbl.setText("No learned rules yet")
        elif len(shown) == total:
            self.count_lbl.setText(f"{total} rule{'s' if total != 1 else ''}")
        else:
            self.count_lbl.setText(f"Showing {len(shown)} of {total}")
        self._sync_buttons()

    def _selected_rule(self) -> dict | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        idx = rows[0].row()
        return self._visible_rules[idx] if 0 <= idx < len(self._visible_rules) else None

    def _sync_buttons(self) -> None:
        rule = self._selected_rule()
        self.apply_btn.setEnabled(rule is not None and rule["matches"] > 0)
        self.delete_btn.setEnabled(rule is not None)

    def _change_rule(self, norm_key: str, category: str, description: str) -> None:
        if self._loading:
            return
        try:
            self.store.set_learned_rule(norm_key, category, description=description)
            self.changed = True
            self.status_lbl.setText(f"Updated rule to “{category}”. Future imports will use it.")
            self.reload()
        except Exception as exc:
            QMessageBox.warning(self, "Could not update rule", str(exc))

    def _apply_selected(self) -> None:
        rule = self._selected_rule()
        if rule is None:
            return
        try:
            updated = self.store.apply_learned_rule(
                rule["norm_key"],
                rule["category"],
                include_reviewed=self.include_reviewed.isChecked(),
            )
            self.changed = self.changed or updated > 0
            if updated:
                self.status_lbl.setText(
                    f"Applied “{rule['category']}” to {updated} matching transaction"
                    f"{'s' if updated != 1 else ''}.")
            else:
                self.status_lbl.setText(
                    "No matching transactions needed updating (split or already-reviewed rows were kept).")
            self.reload()
        except Exception as exc:
            QMessageBox.warning(self, "Could not apply rule", str(exc))

    def _delete_selected(self) -> None:
        rule = self._selected_rule()
        if rule is None:
            return
        try:
            self.store.forget_learned_rule(rule["norm_key"])
            self.changed = True
            self.status_lbl.setText(f"Removed learned rule for “{rule['pattern']}”. Ctrl+Z restores it.")
            self.reload()
        except Exception as exc:
            QMessageBox.warning(self, "Could not delete rule", str(exc))
