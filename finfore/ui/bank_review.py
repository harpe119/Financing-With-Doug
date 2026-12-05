"""Compare a staged bank change with the posted ledger before applying it."""
import json

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                             QLabel, QPushButton, QVBoxLayout)

from ..bank_feed import overlap_candidates, resolve_bank_review, review_queue
from ..pipeline import refresh_derived


REASONS = {
    'review overlap': 'Possible duplicate',
    'review possible exclusion': 'Similar to a previously deleted entry',
    'review correction': 'Bank corrected a posted entry',
    'review removal': 'Bank removed a posted entry',
    'review pending reversal': 'Bank changed a posted entry to pending',
    'review currency': 'Unsupported or missing currency',
}


def money(amount, currency='USD'):
    return f'{amount:+,.2f} {currency or "(currency unknown)"}'


def ledger_line(row):
    return f"{row['date']}   {money(row['amount'])}   {row['description']}"


class BankReviewDialog(QDialog):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.changed = False
        self.setWindowTitle('Review bank changes')
        self.resize(650, 285)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        layout.addLayout(form)
        self.entries = QComboBox()
        form.addRow('&Account and entry', self.entries)
        self.reason = self.text_field(form, 'Reason for review')
        self.bank = self.text_field(form, 'Bank entry')
        self.local = self.text_field(form, 'Posted in Doug')
        self.choices = QComboBox()
        form.addRow('&Decision', self.choices)
        self.effect = self.text_field(form, 'Effect on posted activity')
        self.feedback = self.text_field(form, '')
        layout.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.apply = QPushButton('Apply decision')
        self.apply.setAutoDefault(False)
        buttons.addButton(self.apply, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.rejected.connect(self.reject)
        self.apply.clicked.connect(self.commit)
        layout.addWidget(buttons)
        self.entries.currentIndexChanged.connect(self.select_entry)
        self.choices.currentIndexChanged.connect(self.preview)
        self.reload()

    @staticmethod
    def text_field(form, title):
        label = QLabel()
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow(title, label)
        return label

    def reload(self):
        self.rows = review_queue(self.store)
        self.entries.blockSignals(True)
        self.entries.clear()
        for row in self.rows:
            data = json.loads(row['detail'])
            self.entries.addItem(f"{row['account_name']} · {data['date']} · {data['name']}")
        self.entries.blockSignals(False)
        if self.rows:
            self.select_entry(0)
        else:
            self.accept()

    def select_entry(self, index):
        if index < 0:
            return
        row = self.rows[index]
        raw = json.loads(row['detail'])
        self.bank_amount = -float(raw['amount'])
        reason = row['status']
        self.reason.setText(REASONS[reason])
        prefix = 'Removed · last reported ' if reason == 'review removal' else ''
        self.bank.setText(f"{prefix}{raw['date']}   {money(self.bank_amount, raw['iso_currency_code'])}   {raw['name']}")
        self.choices.blockSignals(True)
        self.choices.clear()
        self.choices.addItem('Choose a decision…')
        if reason in ('review overlap', 'review possible exclusion'):
            candidates = overlap_candidates(self.store, row['local'], dict(date=raw['date'], amount=self.bank_amount))
            for c in candidates:
                self.choices.addItem(f"Match existing · #{c['id']} · {ledger_line(c)}", ('match', dict(c)))
            self.choices.addItem('Add as a separate purchase or deposit', ('keep both', None))
        elif reason == 'review correction' and row['local_id'] is not None:
            if not row['allocated'] or (self.bank_amount, raw['date']) == (row['amount'], row['date']):
                self.choices.addItem('Apply the bank correction', ('apply correction', None))
        elif reason in ('review removal', 'review pending reversal') and row['local_id'] is not None and not row['allocated']:
            self.choices.addItem('Remove from posted activity', ('remove', None))
        if row['local_id'] is None:
            self.choices.addItem('Exclude this bank entry', ('exclude', None))
        else:
            self.choices.addItem('Keep the posted entry', ('keep local', None))
        self.choices.blockSignals(False)
        self.feedback.setVisible(bool(row['allocated']))
        self.feedback.setText('This entry is linked to a reimbursement or goal. Review that link before changing the amount, date, or removing it.' if row['allocated'] else '')
        self.preview()

    def preview(self):
        row = self.rows[self.entries.currentIndex()]
        choice = self.choices.currentData()
        action, candidate = choice or (None, None)
        local = candidate or (row if row['local_id'] is not None else None)
        self.local.setText(ledger_line(local) if local else 'No linked posted entry')
        self.apply.setEnabled(bool(choice))
        effect = {'remove': -(row['amount'] or 0), 'keep both': self.bank_amount,
                  'apply correction': self.bank_amount - (row['amount'] or 0)}.get(action, 0)
        if not choice:
            summary = 'Choose a decision to preview its effect.'
        elif effect:
            summary = f'Posted transactions change by {money(effect)}.'
        else:
            summary = 'Posted transaction total stays the same.'
        if action == 'apply correction':
            new_date = json.loads(row['detail'])['date']
            if new_date != row['date']:
                summary += f" Posting moves from {row['date']} to {new_date}."
        self.effect.setText(summary)

    def commit(self):
        choice = self.choices.currentData()
        if not choice:
            return
        row = self.rows[self.entries.currentIndex()]
        action, candidate = choice
        try:
            with self.store.undo_group('Review bank change'):
                changed = resolve_bank_review(self.store, row, action, candidate=candidate)
                self.changed = True
                if changed:
                    refresh_derived(self.store, label='Bank review')
        except (ValueError, LookupError) as exc:
            self.reload()
            self.feedback.setText(str(exc))
            self.feedback.show()
            return
        self.reload()
