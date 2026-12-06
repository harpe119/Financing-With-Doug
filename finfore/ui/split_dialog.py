"""Dialogs for editing transaction notes and multi-category splits."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                             QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                             QScrollArea, QVBoxLayout, QWidget)

from ..util import fmt_date, fmt_money
from . import theme
from .account_dialog import _money_spin
from .widgets import BoundedComboBox, hint


class EditNoteDialog(QDialog):
    """Attach or edit a freeform searchable note on one transaction."""

    def __init__(self, description: str, when, amount: float, current_note: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Transaction note")
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        summary = QLabel(f"{description}  ·  {fmt_date(when)}  ·  {fmt_money(amount, signed=True)}")
        summary.setWordWrap(True)
        summary.setTextFormat(Qt.TextFormat.PlainText)
        summary.setObjectName("statSub")
        lay.addWidget(summary)

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Add a note (e.g. birthday gift for Sam, tax-deductible receipt, Costco snacks)…")
        self.editor.setPlainText(current_note or "")
        self.editor.setMaximumHeight(110)
        self.editor.setAccessibleName("Transaction note")
        lay.addWidget(self.editor)

        self.counter = hint("")
        lay.addWidget(self.counter)
        self.editor.textChanged.connect(self._sync_counter)

        foot = QHBoxLayout()
        self.clear_btn = QPushButton("Clear note")
        self.clear_btn.setObjectName("small")
        self.clear_btn.clicked.connect(lambda: self.editor.setPlainText(""))
        foot.addWidget(self.clear_btn)
        foot.addStretch(1)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                                QDialogButtonBox.StandardButton.Cancel)
        self.save_btn = btns.button(QDialogButtonBox.StandardButton.Save)
        self.save_btn.setObjectName("primary")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        foot.addWidget(btns)
        lay.addLayout(foot)
        self._sync_counter()

    def _sync_counter(self) -> None:
        text = self.editor.toPlainText().strip()
        n = len(text)
        too_long = n > 500
        self.counter.setText(f"{n} / 500 characters" + (" — shorten before saving" if too_long else ""))
        self.counter.setStyleSheet(f"color: {theme.AMBER};" if too_long else "")
        self.save_btn.setEnabled(not too_long)
        self.clear_btn.setEnabled(bool(text))

    def note_text(self) -> str:
        return self.editor.toPlainText().strip()


class SplitTransactionDialog(QDialog):
    """Split a single transaction across multiple categories without changing its bank amount."""

    def __init__(self, description: str, when, amount: float, default_category: str,
                 categories: list[str], existing_splits: list[dict] | None = None,
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle("Split transaction across categories")
        self.setMinimumSize(620, 380)
        self._amount = round(float(amount), 2)
        self._sign = -1.0 if self._amount < 0 else 1.0
        self._abs_total = round(abs(self._amount), 2)
        self._categories = list(categories)
        self._default_category = default_category or (categories[0] if categories else "Misc")
        self._rows: list[dict] = []
        self.removed_split = False

        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        header = QLabel(f"{description}  ·  {fmt_date(when)}  ·  {fmt_money(self._amount, signed=True)}")
        header.setWordWrap(True)
        header.setTextFormat(Qt.TextFormat.PlainText)
        header.setObjectName("headline")
        lay.addWidget(header)

        lay.addWidget(hint(
            "Divide this transaction across two or more categories. Your bank ledger keeps the "
            "original transaction untouched; Spending, Monthly budget, and reports use your split."))

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(scroll.Shape.NoFrame)
        self._list_host = QWidget()
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(0, 0, 4, 0)
        self._list_layout.setSpacing(8)
        self._list_layout.addStretch(1)
        scroll.setWidget(self._list_host)
        lay.addWidget(scroll, 1)

        add_row = QHBoxLayout()
        self.add_btn = QPushButton("+ Add category line")
        self.add_btn.setObjectName("small")
        self.add_btn.clicked.connect(lambda: self.add_split_row())
        add_row.addWidget(self.add_btn)
        self.fill_btn = QPushButton("Fill remaining into last line")
        self.fill_btn.setObjectName("small")
        self.fill_btn.clicked.connect(self._fill_remaining)
        add_row.addWidget(self.fill_btn)
        add_row.addStretch(1)
        lay.addLayout(add_row)

        self.status_lbl = QLabel("")
        self.status_lbl.setWordWrap(True)
        lay.addWidget(self.status_lbl)

        foot = QHBoxLayout()
        self.remove_split_btn = QPushButton("Remove split")
        self.remove_split_btn.setObjectName("danger")
        self.remove_split_btn.setVisible(bool(existing_splits))
        self.remove_split_btn.clicked.connect(self._remove_split)
        foot.addWidget(self.remove_split_btn)
        foot.addStretch(1)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                                QDialogButtonBox.StandardButton.Cancel)
        self.save_btn = btns.button(QDialogButtonBox.StandardButton.Save)
        self.save_btn.setObjectName("primary")
        self.save_btn.setText("Save split")
        btns.accepted.connect(self._accept)
        btns.rejected.connect(self.reject)
        foot.addWidget(btns)
        lay.addLayout(foot)

        if existing_splits:
            for leg in existing_splits:
                self.add_split_row(
                    category=str(leg.get("category", self._default_category)),
                    abs_amount=round(abs(float(leg.get("amount", 0.0))), 2),
                    note=str(leg.get("note") or ""),
                )
        else:
            half = round(self._abs_total / 2.0, 2)
            other = round(self._abs_total - half, 2)
            second_cat = next((c for c in self._categories if c != self._default_category), self._default_category)
            self.add_split_row(category=self._default_category, abs_amount=half)
            self.add_split_row(category=second_cat, abs_amount=other)
        self._sync_totals()

    def add_split_row(self, category: str | None = None, abs_amount: float = 0.0, note: str = "") -> None:
        container = QWidget()
        row_lay = QHBoxLayout(container)
        row_lay.setContentsMargins(0, 0, 0, 0)
        row_lay.setSpacing(8)

        cat_box = BoundedComboBox()
        cat_box.addItems(self._categories)
        chosen = category or self._default_category
        idx = cat_box.findText(chosen)
        if idx < 0:
            cat_box.insertItem(0, chosen)
            idx = 0
        cat_box.setCurrentIndex(idx)
        cat_box.setMinimumWidth(160)
        cat_box.setAccessibleName("Split category")

        spin = _money_spin(0.0, max(self._abs_total, 0.01))
        spin.setValue(round(float(abs_amount), 2))
        spin.setMinimumWidth(120)
        spin.setAccessibleName("Split amount")
        spin.valueChanged.connect(lambda _v: self._sync_totals())

        note_edit = QLineEdit(note)
        note_edit.setPlaceholderText("Optional note for this part…")
        note_edit.setMaxLength(300)
        note_edit.setAccessibleName("Split note")

        del_btn = QPushButton("×")
        del_btn.setObjectName("small")
        del_btn.setFixedWidth(28)
        del_btn.setToolTip("Remove this split line")

        entry = {"widget": container, "cat": cat_box, "amount": spin, "note": note_edit, "del": del_btn}
        del_btn.clicked.connect(lambda _c=False, e=entry: self._remove_row(e))

        row_lay.addWidget(cat_box)
        row_lay.addWidget(spin)
        row_lay.addWidget(note_edit, 1)
        row_lay.addWidget(del_btn)

        # Insert before trailing stretch.
        self._list_layout.insertWidget(self._list_layout.count() - 1, container)
        self._rows.append(entry)
        self._sync_totals()

    def _remove_row(self, entry: dict) -> None:
        if len(self._rows) <= 2:
            return
        self._rows.remove(entry)
        self._list_layout.removeWidget(entry["widget"])
        entry["widget"].deleteLater()
        self._sync_totals()

    def _fill_remaining(self) -> None:
        if not self._rows:
            return
        others = round(sum(r["amount"].value() for r in self._rows[:-1]), 2)
        remaining = round(max(0.0, self._abs_total - others), 2)
        self._rows[-1]["amount"].setValue(remaining)

    def _sync_totals(self) -> None:
        assigned = round(sum(r["amount"].value() for r in self._rows), 2)
        diff = round(self._abs_total - assigned, 2)
        all_positive = all(r["amount"].value() >= 0.01 for r in self._rows)
        balanced = abs(diff) < 0.005 and len(self._rows) >= 2 and all_positive
        for r in self._rows:
            r["del"].setEnabled(len(self._rows) > 2)
        if balanced:
            self.status_lbl.setText(
                f"Assigned {fmt_money(assigned)} of {fmt_money(self._abs_total)} · Balanced and ready to save.")
            self.status_lbl.setStyleSheet(f"color: {theme.ACCENT};")
        elif abs(diff) < 0.005 and not all_positive:
            self.status_lbl.setText("Every split line needs a dollar amount greater than $0.00.")
            self.status_lbl.setStyleSheet(f"color: {theme.AMBER};")
        elif diff > 0:
            self.status_lbl.setText(
                f"Assigned {fmt_money(assigned)} of {fmt_money(self._abs_total)} · "
                f"{fmt_money(diff)} left to assign.")
            self.status_lbl.setStyleSheet(f"color: {theme.AMBER};")
        else:
            self.status_lbl.setText(
                f"Assigned {fmt_money(assigned)} of {fmt_money(self._abs_total)} · "
                f"Over by {fmt_money(-diff)}.")
            self.status_lbl.setStyleSheet(f"color: {theme.AMBER};")
        self.fill_btn.setEnabled(abs(diff) >= 0.005)
        self.save_btn.setEnabled(balanced)

    def _remove_split(self) -> None:
        self.removed_split = True
        self.accept()

    def _accept(self) -> None:
        for r in self._rows:
            r["amount"].interpretText()
        self._sync_totals()
        if self.save_btn.isEnabled():
            self.accept()

    def splits(self) -> list[dict]:
        if self.removed_split:
            return []
        return [
            {
                "category": r["cat"].currentText().strip(),
                "amount": round(self._sign * r["amount"].value(), 2),
                "note": r["note"].text().strip(),
            }
            for r in self._rows
        ]
