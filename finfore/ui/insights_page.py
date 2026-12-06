"""Monthly spending composition, habits and suggestions for a chosen period."""
from __future__ import annotations

import pandas as pd

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea,
                             QSizePolicy, QVBoxLayout, QWidget)

from ..insights import (breakdown, monthly_aggregates, monthly_breakdown, spending_score,
                        suggestions)
from ..store import Store
from ..util import fmt_money
from . import prefs, theme
from .first_use import (NO_ACCOUNTS, NO_TRANSACTIONS, READY, FirstUsePanel,
                        setup_stage)
from .spending_charts import SpendingCharts
from .widgets import Card, DonutChart, hint

_KIND_ACCENT = {
    "subscriptions": theme.PURPLE, "trim": theme.AMBER,
    "categorize": theme.BLUE, "info": theme.MUTED, "praise": theme.ACCENT,
}


def _grade_color(score: float) -> str:
    if score >= 7.0:
        return theme.ACCENT          # living within means
    if score >= 3.0:
        return theme.AMBER           # room to improve (caution, not alarm)
    return theme.RED                 # genuinely dire


class InsightsPage(QWidget):
    def __init__(self, store: Store, main):
        super().__init__()
        self.setObjectName("page")
        self.store = store
        self.main = main

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        scroll.setWidget(content)
        outer.addWidget(scroll)
        root = QVBoxLayout(content)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        self.first_use = FirstUsePanel(
            main, "Your spending will show up here",
            "A spending score, where the money goes, and a few changes worth "
            "trying, all worked out from your own statements.",
            {NO_ACCOUNTS: "Add an account, then import its statements.",
             NO_TRANSACTIONS: "Import a CSV from your bank. One complete month "
                              "is enough to start; about three make the score steadier.",
             READY: "Doug needs a complete month that includes income, such as "
                    "a paycheck. Import your checking account's statement, or "
                    "an earlier month."},
            ready_label="Import more history…", ready_action=main.open_import)
        root.addWidget(self.first_use, 0, Qt.AlignmentFlag.AlignTop)

        # ---- score panel ----
        self.score_card = Card("Spending habits")
        # The score is two benchmarked sub-scores blended with an interaction
        # penalty, and saying that on the card helped nobody. What goes on the
        # card is the grade and the sentence; the ratios, the targets they are
        # measured against and the weighting live behind the button.
        srow = QHBoxLayout()
        srow.setSpacing(18)
        self.grade = QLabel("—")
        self.grade.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.grade.setFixedWidth(150)
        self.grade.setStyleSheet("font-size: 58px; font-weight: 700;")
        gcol = QVBoxLayout()
        gcol.setSpacing(0)
        gcol.addStretch(1)
        gcol.addWidget(self.grade)
        self.grade_num = QLabel("")
        self.grade_num.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.grade_num.setObjectName("statSub")
        gcol.addWidget(self.grade_num)
        gcol.addStretch(1)
        srow.addLayout(gcol)

        tcol = QVBoxLayout()
        tcol.setSpacing(6)
        tcol.addStretch(1)
        self.means = QLabel("")
        self.means.setObjectName("headline")
        self.means.setWordWrap(True)
        self.detail = hint("")
        self.verdict = QLabel("")
        self.verdict.setWordWrap(True)
        self.provisional = hint(
            "This score is provisional because much of the spending is uncategorized. "
            "Review those transactions before relying on the score.")
        self.provisional.setVisible(False)
        self.components = QLabel("")
        self.components.setObjectName("statSub")
        self.components.setWordWrap(True)
        self.explain = hint(
            "The score compares spending on wants with spending on needs, and savings "
            "with income. It uses the 50/30/20 guideline: 50% of income for needs, "
            "30% for wants, and 20% saved. This is a benchmark, not a personal budget.")
        # Say how far back this looks, in the terms people actually ask about.
        # "24 months" on its own invites the reading that two years are treated
        # evenly; the half-life is what makes the recent quarter half the answer.
        self.window_note = hint("")
        tcol.addWidget(self.means)
        tcol.addWidget(self.verdict)
        tcol.addWidget(self.detail)
        tcol.addWidget(self.components)
        tcol.addWidget(self.provisional)
        tcol.addWidget(self.window_note)
        tcol.addWidget(self.explain)
        tcol.addStretch(1)
        srow.addLayout(tcol, 1)
        self.score_card.body.addLayout(srow)

        # ---- composition + suggestions ----
        self.composition = Card("Average monthly spending")
        comp_card = self.composition
        period_row = QHBoxLayout()
        self.period = QComboBox()
        for months in (1, 3, 6, 12, 24):
            self.period.addItem("Last full month" if months == 1 else f"Last {months} full months", months)
        index = self.period.findData(prefs.app_settings().value("spending_months", 24, type=int))
        self.period.setCurrentIndex(index if index >= 0 else self.period.findData(24))
        self.period.setAccessibleName("Spending lookback")
        self.period_note = hint("")
        period_row.addWidget(self.period)
        period_row.addWidget(self.period_note, 1)
        self.how_btn = QPushButton("How this works")
        self.how_btn.setObjectName("small")
        self.how_btn.setToolTip("Inspect the transactions and month weights behind these figures.")
        self.how_btn.clicked.connect(self._show_breakdown)
        period_row.addWidget(self.how_btn)
        comp_card.body.addLayout(period_row)
        crow = QHBoxLayout()
        self.donut = DonutChart()
        self.donut.setFixedSize(280, 280)
        self.donut.setAccessibleName("Average monthly spending by group")
        crow.addStretch()
        crow.addWidget(self.donut)
        crow.addSpacing(16)
        self.legend = QVBoxLayout()
        self.legend.setSpacing(7)
        self.legend.addStretch(1)
        self.legend_caption = hint("Share of spending")
        self.legend.insertWidget(0, self.legend_caption)
        legend_host = QWidget()
        legend_host.setLayout(self.legend)
        legend_host.setFixedWidth(210)
        crow.addWidget(legend_host)
        crow.addStretch()
        comp_card.body.addLayout(crow)

        sug_card = Card("Possible spending changes")
        self.sug_scroll = QScrollArea()
        self.sug_scroll.setWidgetResizable(True)
        self.sug_host = QWidget()
        self.sug_box = QVBoxLayout(self.sug_host)
        self.sug_box.setContentsMargins(0, 0, 6, 0)
        self.sug_box.setSpacing(0)
        self.sug_scroll.setWidget(self.sug_host)
        sug_card.body.addWidget(self.sug_scroll)

        comp_card.setMinimumWidth(510)
        root.addWidget(comp_card)
        root.addWidget(self.score_card)
        self.sug_card = sug_card
        self.sug_scroll.setMinimumHeight(160)
        root.addWidget(sug_card)
        # Where the money went, month by month and by category. Folded: they back
        # up the figures above and used to sit under Home's net worth chart.
        self.charts = SpendingCharts(main)
        root.addWidget(self.charts)
        root.addStretch()
        self.period.currentIndexChanged.connect(self._change_period)

    def _change_period(self):
        prefs.app_settings().setValue("spending_months", self.period.currentData())
        self.refresh()

    def _period_transactions(self, tx):
        end = pd.Timestamp.today().normalize().replace(day=1)
        start = end - pd.DateOffset(months=self.period.currentData())
        self.period_note.setText(f"{start:%b %Y} – {end - pd.Timedelta(days=1):%b %Y}"
                                 " · Recent months carry more weight.")
        return tx.loc[(tx.date >= start) & (tx.date < end)]

    # ---------------------------------------------------------------
    def _show_breakdown(self):
        from .spending_details import SpendingDetailsDialog
        try:
            self.refresh()
            details = monthly_breakdown(self._period_transactions(self.store.transactions()))
            _, html = self._nerd_panel()
            accounts = {a.id: a.name for a in self.store.accounts()}
            SpendingDetailsDialog(details, html, accounts, self).exec()
        except Exception:
            QMessageBox.warning(self, "Spending details unavailable",
                                "The spending details could not be loaded. Refresh the page and try again.")

    def set_simple(self, on: bool) -> None:
        """Drop the score's arithmetic; keep the grade and the sentence.

        "how you spend 8.5/10 · how you're doing 4.4/10" is the grade shown
        working, and the working is only interesting once you already trust the
        grade. Same for the two-year weighting note. Both are in For nerds.
        """
        self._simple = on
        self.components.setVisible(not on)
        self.window_note.setVisible(not on)

    def refresh(self) -> None:
        tx = self.store.transactions()
        self.charts.refresh(tx)
        ledger_empty = tx.empty
        self.first_use.setVisible(ledger_empty)
        if ledger_empty:
            self.first_use.sync(setup_stage(self.store))
        self.composition.setVisible(not ledger_empty)
        self.charts.setVisible(not ledger_empty)
        tx = self._period_transactions(tx) if not ledger_empty else tx
        agg = monthly_aggregates(tx)
        self._agg = agg
        slices = ([(label, value, theme.SPENDING_COLORS.get(label, colour))
                   for label, value, colour in breakdown(agg)] if agg else [])
        total = agg.spending if agg else 0
        self.donut.set_data(slices, "per month" if total else "", fmt_money(total) if total else "")
        self.donut.setAccessibleDescription(f"Average monthly spending {fmt_money(total)}")
        self._rebuild_legend(slices, total)
        self.legend_caption.setText("Share of spending" if total else "No spending in this period")
        scored = bool(agg and agg.income > 0)
        self.score_card.setVisible(scored)
        self.sug_card.setVisible(scored)
        if not scored:
            self._score = None
            self._clear_suggestions()
            return

        # score
        sc = spending_score(agg)
        self._score = sc
        col = _grade_color(sc.value)
        self.grade.setText(sc.letter)
        self.grade.setStyleSheet(f"font-size: 58px; font-weight: 700; color: {col};")
        self.grade_num.setText(f"{sc.value:.1f} / 10")
        self.means.setText(sc.means_line)
        self.means.setStyleSheet(f"color: {col};")
        self.detail.setText(sc.detail)
        # Two plainly-named halves and no acronym. "FESR 0.62 vs 0.60 target"
        # is a precise statement of something the reader has no unit for; "for
        # every $1 on necessities you spend 62c on wants" is the same fact in
        # money they recognise.
        self.components.setText(
            f"how you spend  {sc.habit_component:.1f}/10   ·   "
            f"how you're doing  {sc.means_component:.1f}/10")
        self.verdict.setText(sc.headline)
        self.verdict.setStyleSheet(f"font-size: 13px; color: {col};")
        self.provisional.setVisible(sc.provisional)
        self.window_note.setText(f"Based on {agg.n_months} complete month"
                                 f"{'s' if agg.n_months != 1 else ''} with recorded activity.")

        # suggestions
        self._rebuild_suggestions(suggestions(agg, self.store.recurring(), tx))

    # ---------------- for nerds ----------------
    def _nerd_panel(self) -> tuple[str, str]:
        """How the grade is actually constructed, for whoever wants to argue."""
        title = "Habits score · how the grade is built"
        sc = getattr(self, "_score", None)
        agg = getattr(self, "_agg", None)
        if sc is None or agg is None:
            return title, "<p>The score needs recorded income in the selected period.</p>"
        from ..insights import (FESR_TARGET, HALF_LIFE_MONTHS,
                                SAVINGS_TARGET)
        rows = [
            "<h3>Two sub-scores, blended</h3>",
            "<table>",
            f"<tr><th>Wants ÷ needs (FESR)</th>"
            f"<td>{sc.fesr:.2f} <span class='m'>· target ≤ "
            f"{FESR_TARGET:.2f}, the 30/50 of 50/30/20</span></td></tr>",
            f"<tr><th>→ how you spend</th>"
            f"<td>{sc.habit_component:.2f} / 10</td></tr>",
            f"<tr><th>Savings rate</th>"
            f"<td>{sc.savings_rate * 100:.1f}% <span class='m'>· target "
            f"{SAVINGS_TARGET * 100:.0f}%</span></td></tr>",
            f"<tr><th>→ how you're doing</th>"
            f"<td>{sc.means_component:.2f} / 10</td></tr>",
            f"<tr><th>Overspending penalty</th>"
            f"<td>−{sc.danger_penalty:.2f}</td></tr>",
            f"<tr><th>Final</th><td><b>{sc.value:.2f} / 10 "
            f"({sc.letter})</b></td></tr>",
            f"<tr><th>Quadrant</th><td><code>{sc.quadrant}</code></td></tr>",
            "</table>",
            f"<p class='m'>The penalty is an interaction term: it only bites "
            f"when both halves are weak, so a shortfall caused by circumstance "
            f"is not punished the way the same shortfall caused by "
            f"spending on wants is.</p>",
            f"<p class='m'>FESR compares wants to <i>needs</i> rather than to "
            f"income on purpose — grading someone against their income "
            f"punishes a low earner for a circumstance rather than a habit. It "
            f"is scale-free, though, so wants and needs can inflate together "
            f"and the ratio still reads as fine; the shares of income are what "
            f"catch that, and the verdict consults them before blaming or "
            f"absolving spending habits.</p>",
            "<h3>The monthly figures being scored</h3><table>",
            f"<tr><th>Income</th><td>{fmt_money(agg.income)}</td></tr>",
            f"<tr><th>Needs</th><td>{fmt_money(agg.essential)}</td></tr>",
            f"<tr><th>Wants</th><td>{fmt_money(agg.frivolous)}</td></tr>",
            f"<tr><th>Giving</th><td>{fmt_money(agg.giving)} "
            f"<span class='m'>· own bucket, kept out of the ratio</span>"
            f"</td></tr>",
            f"<tr><th>Not yet categorized</th><td>{fmt_money(agg.unknown)} "
            f"({sc.unknown_share * 100:.0f}% of spending)</td></tr>",
            f"<tr><th>Left over</th>"
            f"<td>{fmt_money(agg.surplus, signed=True)}</td></tr>",
            "</table>",
            "<h3>The window</h3>",
            f"<p>{agg.n_months} months with recorded activity contribute within the "
            f"selected {self.period.currentData()}-month window. Each month’s weight halves "
            f"for every {HALF_LIFE_MONTHS:.0f} months of age. The current month is excluded.</p>",
        ]
        if sc.provisional:
            rows.append(
                f"<p style='color:{theme.AMBER}'>Provisional: "
                f"{sc.unknown_share * 100:.0f}% of spending is still "
                f"uncategorized and excluded from the ratio, which is above the "
                f"25% threshold at which the grade stops being trustworthy.</p>")
        return title, "".join(rows)

    # ---- legend ----
    def _clear_legend(self) -> None:
        while self.legend.count():
            it = self.legend.takeAt(0)
            w = it.widget()
            if w and w is not self.legend_caption:
                w.deleteLater()

    def _rebuild_legend(self, slices, total: float) -> None:
        self._clear_legend()
        self.legend.addStretch(1)
        self.legend.addWidget(self.legend_caption)
        for lbl, val, col in slices:
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(8)
            swatch = QLabel()
            swatch.setFixedSize(12, 12)
            swatch.setStyleSheet(f"background: {col}; border-radius: 3px;")
            name = QLabel(lbl)
            pct = QLabel(f"{val / total * 100:.0f}%  ·  {fmt_money(val)}")
            pct.setObjectName("statSub")
            pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            rl.addWidget(swatch)
            rl.addWidget(name)
            rl.addStretch(1)
            rl.addWidget(pct)
            self.legend.addWidget(row)
        self.legend.addStretch(1)

    # ---- suggestions ----
    def _clear_suggestions(self) -> None:
        while self.sug_box.count():
            it = self.sug_box.takeAt(0)
            w = it.widget()
            if w:
                w.deleteLater()

    def _rebuild_suggestions(self, sugs) -> None:
        self._clear_suggestions()
        if not sugs:
            self.sug_box.addWidget(hint("No suggestions — nothing stands out."))
            self.sug_box.addStretch(1)
            return
        for i, s in enumerate(sugs):
            # Entries in the card's list, parted by a hairline. Each used to be a
            # bordered card of its own inside this one.
            card = QFrame()
            card.setObjectName("listEntryFirst" if i == 0 else "listEntry")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(0, 2 if i == 0 else 10, 0, 10)
            cl.setSpacing(3)
            head = QHBoxLayout()
            accent = theme.live(_KIND_ACCENT.get(s.kind, theme.MUTED))
            title = QLabel(s.title)
            title.setStyleSheet(f"font-weight: 600; color: {accent};")
            title.setWordWrap(True)
            head.addWidget(title, 1)
            if s.monthly_impact > 0:
                badge = QLabel(f"~{fmt_money(s.monthly_impact)}/mo")
                badge.setObjectName("statSub")
                badge.setStyleSheet(f"color: {theme.ACCENT};")
                head.addWidget(badge)
            cl.addLayout(head)
            body = QLabel(s.detail)
            body.setWordWrap(True)
            body.setObjectName("muted")
            cl.addWidget(body)
            card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
            self.sug_box.addWidget(card)
        self.sug_box.addStretch(1)
