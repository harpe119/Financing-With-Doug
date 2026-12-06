"""Dashboard page — where the ledger becomes a picture."""
from __future__ import annotations
from html import escape

from datetime import date, timedelta

import numpy as np
import pandas as pd
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtWidgets import (QButtonGroup, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                             QLabel, QMenu,
                             QPushButton, QScrollArea, QSizePolicy,
                             QVBoxLayout, QWidget)

from ..account_view import account_statuses
from ..alerts import annual_total, bill_changes, summarise
from ..calendar import upcoming_schedule
from ..category_review import needs_attention
from ..data_quality import BALANCE_REMINDER_DAYS, data_freshness, inspect_data_quality
from ..forecast import goal_plan_enabled, run_forecast
from ..models import Scenario
from ..history import (acknowledge, headline_stats,
                       networth_history, account_balance_history, unacknowledged)
from ..insights import emergency_fund_target, essential_monthly, monthly_aggregates
from ..store import Store
from ..util import fmt_money
from . import charts, theme
from .widgets import (Card, ChartKey, LegendToggles, SeriesRegistry, StatCard, FlowLayout,
                      WrappingLabel, hint, info_button)

# How far ahead the "where is this heading" line looks. Ninety days is far
# enough to see a squeeze coming and near enough that the answer is not mostly
# the model's assumptions; the Forecast page is the place for longer views.
LOOKAHEAD_DAYS = 90
LOOKAHEAD_PATHS = 300

# Chart heights below which a plot stops being readable. The page scrolls
# rather than squeezing a chart under these.
# Below this page width the "kept from income" card drops to its own row.
STATS_WIDE_MIN = 880
# Keep the chart readable at the smallest supported window size.
HIST_PLOT_MIN = 280 + charts.AXIS_ALLOWANCE
HIST_PLOT_MAX = 300 + charts.AXIS_ALLOWANCE

# Net worth history windows: label, days (None = the whole ledger).
_RANGES = (("3 months", 90.0, "the last 3 months"),
           ("1 year", 365.0, "the last year"),
           ("All", None, "the whole ledger"))


def _approx_money(v: float) -> str:
    """Round a projected figure to what it can honestly claim.

    A forecast of $20,208 implies precision the model does not have; $20,200
    does not. Negative values keep their sign in front of the dollar sign.
    """
    a = abs(v)
    step = 100 if a >= 2000 else 10 if a >= 200 else 1
    r = int(round(a / step) * step)
    return f"\u2212${r:,}" if v < 0 and r else f"${r:,}"


def _date_text(d) -> str:
    d = pd.Timestamp(d)
    return f"{d:%b} {d.day}"


def _span_text(months: float) -> str:
    if months >= 1.0:
        return f"{months:.1f} months"
    days = round(months * 30.4)
    return "less than a day" if days < 1 else f"{days} day{'s' if days != 1 else ''}"


class DashboardPage(QWidget):
    def __init__(self, store: Store, main):
        super().__init__()
        self.setObjectName("page")
        self.store = store
        self.main = main
        self._issues: list = []      # what the warning strip is currently about
        self._range_days: float | None = 365.0
        self._selected_account_ids = None
        self._history_mode = "totals"
        self._chart_h = None
        self._h = None               # the net worth frame the chart shows
        self._expanded = False       # net worth chart has the whole page
        self._hist_data: dict = {}   # layer key -> plotted values
        self._hist_floors: dict = {} # layer key -> reference value

        # The whole page scrolls below the height where the charts stop being
        # readable, instead of squeezing three plots into a strip.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll)
        self.body = QWidget()
        self.body.setObjectName("page")
        self.scroll.setWidget(self.body)

        lay = QVBoxLayout(self.body)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)

        # --- where this is heading ------------------------------------------
        # One plain sentence a person can read aloud, above the numbers. It
        # reuses the Forecast page's own engine, so the two never disagree, and
        # it is always labelled as an estimate.
        self.verdict_band = QFrame()
        self.verdict_band.setObjectName("verdictBand")
        vb = QVBoxLayout(self.verdict_band)
        vb.setContentsMargins(16, 12, 16, 12)
        vb.setSpacing(4)
        vrow = QHBoxLayout()
        vrow.setSpacing(12)
        self.verdict = QLabel("")
        self.verdict.setObjectName("verdict")
        self.verdict.setWordWrap(True)
        vrow.addWidget(self.verdict, 1)
        self.verdict_btn = QPushButton("See the forecast")
        self._verdict_action = lambda: self.main.show_page("Projection")
        self.verdict_btn.clicked.connect(lambda: self._verdict_action())
        vrow.addWidget(self.verdict_btn, 0, Qt.AlignmentFlag.AlignTop)
        vb.addLayout(vrow)
        self.verdict_detail = hint("")
        vb.addWidget(self.verdict_detail)
        self.verdict_band.setVisible(False)

        # --- what needs a look -----------------------------------------------
        # The few things across the whole program that deserve a person's
        # attention, each with a way to act on it. Until now they were scattered:
        # a stale balance on Accounts, a count on Transactions, a card on
        # Forecast. Amber, because this is "look closer", never an error, and it
        # is not on the page at all when there is nothing to look at.
        self.needs_look = Card("Needs a look")
        self.needs_look.title.setStyleSheet(f"color: {theme.AMBER};")
        self.look_rows = QVBoxLayout()
        self.look_rows.setSpacing(6)
        self.needs_look.body.addLayout(self.look_rows)
        self.needs_look.setVisible(False)

        # --- the figures, read as an equation -------------------------------
        # Net worth is what you own minus what you owe, and the cards are laid
        # out so that is visible: the hero, then the three numbers it is made
        # of. Kept-from-income is a different kind of figure and stands apart.
        self.card_nw = StatCard("Net worth", swatch=theme.ACCENT, hero=True)
        self.card_cash = StatCard("Cash", swatch=theme.BLUE)
        self.card_inv = StatCard("Investments", swatch=theme.PURPLE,
                                 dashed=True)
        self.card_debt = StatCard("You owe", swatch=theme.RED, dashed="dot")
        self.card_save = StatCard("Saved from income")
        self.stats_w = QWidget()
        self.stats_grid = QGridLayout(self.stats_w)
        g = self.stats_grid
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(8)
        g.setVerticalSpacing(8)
        g.addWidget(self.card_nw, 0, 0)
        col = 1
        for op, card in (("=", self.card_cash), ("+", self.card_inv),
                         ("−", self.card_debt)):
            sym = QLabel(op)
            sym.setObjectName("statOp")
            sym.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sym.setFixedWidth(14)
            g.addWidget(sym, 0, col)
            g.addWidget(card, 0, col + 1)
            g.setColumnStretch(col + 1, 3)
            col += 2
        g.setColumnStretch(0, 5)
        g.setColumnMinimumWidth(7, 2)       # a little extra air before the odd one out
        self._stats_narrow: bool | None = None
        self._place_kept(narrow=False)
        self.stats_w.setVisible(False)

        # --- first run -------------------------------------------------------
        # The empty dashboard is the first thing a new user sees. It says what
        # Doug is for, names the three steps, and offers exactly one next
        # action; the rest of the page is hidden until there is something real
        # to show on it.
        self.welcome = self._build_welcome()

        # Bills that moved on their own. This is the one thing on the dashboard
        # that is *news* rather than a measurement, which is why it gets a strip
        # of its own at the top rather than a number in a card: a subscription
        # that went up four dollars is invisible in a net-worth line and obvious
        # in a sentence. It appears only when there is something to say.
        self.alert_row = QWidget()
        arl = QHBoxLayout(self.alert_row)
        arl.setContentsMargins(0, 0, 0, 0)
        arl.setSpacing(8)
        self.alert = QLabel("")
        self.alert.setObjectName("billAlert")
        self.alert.setWordWrap(True)
        self.alert.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        arl.addWidget(self.alert, 1)
        self.alert_btn = info_button(
            "What changed?", self._changes_panel,
            tooltip="Every recurring charge whose amount has moved, what it "
                    "used to be, and what it now costs you a year")
        arl.addWidget(self.alert_btn)
        self.alert_row.setVisible(False)

        # A reconstruction that has been forced somewhere impossible must say
        # so. The alternative is a chart that quietly shows a savings account
        # at −$1,469 for three years, which reads as the program being broken
        # rather than as the export being incomplete.
        # ...and must then let the reader put it down. A warning that cannot be
        # dismissed stops being read: it becomes part of the furniture, and the
        # next one — about a different account, for a different reason — is
        # furniture too. Acknowledging is recorded against the numbers as they
        # stand, so it silences this discrepancy rather than this account.
        self.warn_row = QWidget()
        warning_layout = QVBoxLayout(self.warn_row)
        warning_layout.setContentsMargins(0, 0, 0, 0)
        warning_layout.setSpacing(8)
        wrl = QHBoxLayout()
        wrl.setContentsMargins(0, 0, 0, 0)
        wrl.setSpacing(8)
        self.warn = QLabel("")
        self.warn.setObjectName("ledgerWarning")
        self.warn.setWordWrap(True)
        self.warn.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        self.warn.hide()
        self.warn_summary = QLabel("")
        self.warn_summary.setObjectName("ledgerWarning")
        self.warn_summary.setWordWrap(True)
        self.warn_summary.setTextFormat(Qt.TextFormat.PlainText)
        wrl.addWidget(self.warn_summary, 1)
        self.warn_details = QPushButton("Details")
        self.warn_details.setCheckable(True)
        self.warn_details.setAccessibleName("Show history reconciliation details")
        self.warn_details.toggled.connect(self.warn.setVisible)
        wrl.addWidget(self.warn_details, 0, Qt.AlignmentFlag.AlignTop)
        self.warn_ack = QPushButton("Got it")
        self.warn_ack.setToolTip(
            "Stop showing this. It comes back if the numbers change, and "
            "Accounts → Check my balances always has the full detail.")
        self.warn_ack.clicked.connect(self._ack_warning)
        wrl.addWidget(self.warn_ack, 0, Qt.AlignmentFlag.AlignTop)
        warning_layout.addLayout(wrl)
        warning_layout.addWidget(self.warn)
        self.warn_row.setVisible(False)

        # --- net worth history ----------------------------------------------
        hist_card = Card("Net worth history")
        self.hist_card = hist_card
        hist_card.body.removeWidget(hist_card.title)
        heading = QHBoxLayout()
        heading.setSpacing(12)
        heading.addWidget(hist_card.title)
        self.data_chip = hint("")
        self.data_chip.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        heading.addWidget(self.data_chip, 1)
        hist_card.body.addLayout(heading)
        self.history_controls = QWidget()
        selection = FlowLayout(self.history_controls, spacing=8)
        selection.addWidget(QLabel("Chart view"))
        self.history_view = QComboBox()
        self.history_view.addItem("Combined totals", "totals")
        self.history_view.addItem("Separate accounts", "accounts")
        self.history_view.setAccessibleName("Dashboard history chart view")
        self.history_view.setToolTip("Plot combined totals or a separate balance line for each selected account.")
        self.history_view.currentIndexChanged.connect(self._history_mode_changed)
        selection.addWidget(self.history_view)
        self.history_accounts_btn = QPushButton("All accounts")
        self.history_accounts_btn.setObjectName("small")
        self.history_accounts_menu = QMenu(self.history_accounts_btn)
        self.history_accounts_btn.setMenu(self.history_accounts_menu)
        self.history_account_actions = {}
        selection.addWidget(self.history_accounts_btn)
        self.range_group = QButtonGroup(self)
        self.range_group.setExclusive(True)
        self.range_btns: list[QPushButton] = []
        for label, days, phrase in _RANGES:
            b = QPushButton(label)
            b.setObjectName("range")
            b.setCheckable(True)
            b.setChecked(days == self._range_days)
            b.setToolTip(f"Show {phrase}")
            b.clicked.connect(lambda _c=False, d=days: self._set_range(d))
            self.range_group.addButton(b)
            self.range_btns.append(b)
            selection.addWidget(b)
        self.expand_btn = QPushButton("Expand")
        self.expand_btn.setObjectName("range")
        self.expand_btn.setCheckable(True)
        self.expand_btn.setToolTip(
            "Give the net worth chart the whole page, for a taller, clearer "
            "view of its ups and downs")
        self.expand_btn.clicked.connect(self._set_expanded)
        selection.addWidget(self.expand_btn)
        control_policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        control_policy.setHeightForWidth(True)
        self.history_controls.setSizePolicy(control_policy)
        hist_card.body.addWidget(self.history_controls)
        self.plot_hist = charts.new_plot()
        self.plot_hist.setAccessibleName("Net worth history chart")
        self.hist_empty = QLabel("Choose accounts above to display their balance history.", self.plot_hist.viewport())
        self.hist_empty.setObjectName("hint")
        self.hist_empty.setWordWrap(True)
        self.hist_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hist_empty.setStyleSheet(f"background: {theme.BG};")
        self.hist_empty.hide()
        self.plot_hist.viewport().installEventFilter(self)
        self.hist_series = SeriesRegistry()
        self.hist_legend = LegendToggles(
            [("networth", "net worth", theme.ACCENT, "line"),
             ("cash", "cash", theme.BLUE, "line"),
             ("invest", "investments", theme.PURPLE, "dash"),
             ("debt", "what you owe (drawn below $0)", theme.RED, "dot"),
             ("zero", "$0", theme.REFERENCE, "line"),
             ("starter", "starter buffer", theme.AMBER, "dash"),
             ("emergency", "emergency fund", theme.ACCENT, "dash")],
            on_toggle=self._toggle_layer)
        self.plot_hist.setMinimumHeight(HIST_PLOT_MIN)
        hist_card.body.addWidget(self.plot_hist, 1)
        hist_card.body.addWidget(self.hist_legend)
        self.account_legend = QWidget()
        self.account_legend_box = QVBoxLayout(self.account_legend)
        self.account_legend_box.setContentsMargins(0, 0, 0, 0)
        self.account_legend.hide()
        hist_card.body.addWidget(self.account_legend)
        self.hist_note = hint("")
        hist_card.body.addWidget(self.hist_note)

        # The net worth history is the only chart on Home. The two supporting
        # spending charts (monthly cash flow, spending by category) moved to the
        # Spending tab, where spending is; Expand gives this one the whole page.
        hist_card.setSizePolicy(QSizePolicy.Policy.Expanding,
                                QSizePolicy.Policy.Expanding)
        self.plot_hist.setSizePolicy(QSizePolicy.Policy.Expanding,
                                     QSizePolicy.Policy.Ignored)
        hist_card.setVisible(False)
        lay.addWidget(self.hist_card, 2)
        lay.addWidget(self.warn_row)
        lay.addWidget(self.stats_w)
        lay.addWidget(self.welcome, 1)
        self.review_toggle = QPushButton("Show outlook and items to review")
        self.review_toggle.setObjectName("small")
        self.review_toggle.setCheckable(True)
        lay.addWidget(self.review_toggle, 0, Qt.AlignmentFlag.AlignLeft)
        self.review_content = QWidget()
        review = QVBoxLayout(self.review_content)
        review.setContentsMargins(0, 0, 0, 0)
        for widget in (self.verdict_band, self.alert_row, self.needs_look):
            review.addWidget(widget)
        self.review_content.hide()
        self.review_toggle.toggled.connect(self._toggle_review)
        lay.addWidget(self.review_content)
        self.scroll.viewport().installEventFilter(self)
        self.hist_card.installEventFilter(self)

    # ---------------------------------------------------------------
    def _toggle_review(self, opened: bool) -> None:
        self.review_content.setVisible(opened)
        self.review_toggle.setText(("Hide" if opened else "Show") + " outlook and items to review")
        if opened:
            self._render_verdict(self.store.transactions())
            self.scroll.ensureWidgetVisible(self.review_content)

    def _place_kept(self, narrow: bool) -> None:
        """Seat the savings-rate card beside the equation, or under it.

        Five cards and three operators need about 860px. Narrower than that the
        row would run off the edge of a page that does not scroll sideways, so
        the card that is not part of the equation drops to a row of its own.
        """
        if narrow == self._stats_narrow:
            return
        self._stats_narrow = narrow
        g = self.stats_grid
        g.removeWidget(self.card_save)
        if narrow:
            g.addWidget(self.card_save, 1, 0, 1, 7)
            g.setColumnStretch(8, 0)
        else:
            g.addWidget(self.card_save, 0, 8)
            g.setColumnStretch(8, 4)

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._place_kept(self.width() < STATS_WIDE_MIN)
        self._fit_history_height()

    def _fit_history_height(self) -> None:
        """Keep history readable instead of letting secondary content crush it."""
        width = max(0, self.scroll.viewport().width() - 36)
        height = max(HIST_PLOT_MIN, min(HIST_PLOT_MAX, round(width * .3)))
        if self.plot_hist.minimumHeight() != height:
            self.plot_hist.setMinimumHeight(height)
        # QSplitter asks for minimumSizeHint at the card's *minimum width*,
        # where the toolbar/key wrap into several rows. Use their height at
        # the actual page width; otherwise the chart grows past a short screen.
        chrome = max(0, self.hist_card.heightForWidth(width))
        required = height + chrome
        if self.hist_card.minimumHeight() != required:
            self.hist_card.setMinimumHeight(required)

    # ---------------------------------------------------------------
    def _build_welcome(self) -> QWidget:
        """The first-run panel: what Doug does, three steps, one next action."""
        wrap = QWidget()
        outer = QVBoxLayout(wrap)
        outer.setContentsMargins(0, 8, 0, 8)
        self._welcome_outer = outer
        outer.addStretch(1)
        mid = QHBoxLayout()
        mid.addStretch(1)
        card = QFrame()
        card.setObjectName("card")
        card.setMaximumWidth(640)
        card.setMinimumWidth(420)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(28, 24, 28, 22)
        cl.setSpacing(12)

        title = QLabel("Let’s see where your money is headed")
        title.setObjectName("welcomeTitle")
        title.setWordWrap(True)
        cl.addWidget(title)
        intro = QLabel(
            "Doug reads the statements you download from your bank, shows "
            "where your money stands today, and projects where your habits "
            "are taking it.")
        intro.setWordWrap(True)
        cl.addWidget(intro)
        cl.addWidget(hint("You can use bank sync or import CSV statements. "
                          "Doug stores your ledger on this computer."))

        sep = QFrame()
        sep.setObjectName("hsep")
        sep.setFrameShape(QFrame.Shape.HLine)
        cl.addWidget(sep)

        self.steps: list[dict] = []
        spec = (
            ("Add your accounts",
             "Enter each account and what is in it today.",
             "Add an account", lambda: self.main.add_account()),
            ("Import a statement",
             "Download a CSV file from your bank’s website, then choose it here.",
             "Import a CSV…", lambda: self.main.open_import()),
            ("See where you’re headed",
             "Your dashboard and forecast fill in on their own.",
             None, None),
        )
        for n, (head, body, btn_text, action) in enumerate(spec, start=1):
            r = QHBoxLayout()
            r.setSpacing(12)
            mark = QLabel(f"{n}.")
            mark.setObjectName("stepTitle")
            mark.setFixedWidth(26)
            mark.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            r.addWidget(mark)
            col = QVBoxLayout()
            col.setSpacing(2)
            t = QLabel(head)
            t.setObjectName("stepTitle")
            col.addWidget(t)
            d = hint(body)
            col.addWidget(d)
            r.addLayout(col, 1)
            btn = None
            if btn_text:
                btn = QPushButton(btn_text)
                btn.clicked.connect(action)
                r.addWidget(btn, 0, Qt.AlignmentFlag.AlignVCenter)
            cl.addLayout(r)
            self.steps.append({"mark": mark, "title": t, "desc": d, "btn": btn,
                               "n": n})

        links = QHBoxLayout()
        links.setSpacing(4)
        self.demo_btn = QPushButton("Explore with a demo first")
        self.demo_btn.setObjectName("link")
        self.demo_btn.setToolTip("Opens fictional data in a separate file; "
                                 "your own data is untouched")
        self.demo_btn.clicked.connect(
            lambda: self.main._load_demo("balanced", confirm=False))
        links.addWidget(self.demo_btn)
        self.guide_btn = QPushButton("Getting started guide")
        self.guide_btn.setObjectName("link")
        self.guide_btn.setToolTip("Open the Getting started guide (F1)")
        self.guide_btn.clicked.connect(lambda: self.main.show_guide())
        links.addWidget(self.guide_btn)
        links.addStretch(1)
        cl.addLayout(links)

        mid.addWidget(card, 10)
        mid.addStretch(1)
        outer.addLayout(mid)
        outer.addStretch(2)
        return wrap

    def focus_first_step(self) -> None:
        """Put the keyboard on the step to take, not on the first thing in the header."""
        for step in self.steps:
            button = step["btn"]
            if button is not None and button.isVisibleTo(self.welcome):
                button.setFocus()
                return

    def _sync_welcome(self, has_accounts: bool) -> None:
        """Mark the step the person is on: one primary button, the rest quiet."""
        current = 2 if has_accounts else 1
        # Alone on the page the card is centred; under the figures it is top-aligned.
        self._welcome_outer.setStretch(0, 0 if has_accounts else 1)
        self._welcome_outer.setStretch(2, 1 if has_accounts else 2)
        for s in self.steps:
            n, btn = s["n"], s["btn"]
            done = n < current
            s["title"].setText(
                s["title"].text().removesuffix(" — done") + (" — done" if done else ""))
            s["mark"].setObjectName("stepDone" if done else "stepTitle")
            s["mark"].style().unpolish(s["mark"])
            s["mark"].style().polish(s["mark"])
            if btn is not None:
                btn.setVisible(n == current)
                btn.setObjectName("primary" if n == current else "")
                btn.style().unpolish(btn)
                btn.style().polish(btn)
        self.demo_btn.setEnabled(True)

    # ---------------------------------------------------------------
    def _selected_chart_accounts(self):
        return [a for a in self.store.accounts()
                if self._selected_account_ids is None or a.id in self._selected_account_ids]

    def reset_for_store(self):
        self._selected_account_ids = None
        self._history_mode = "totals"
        self._chart_h = self._h = None
        self._hist_data = {}
        self._hist_floors = {}

    def _load_chart_selection(self):
        settings = self.store.get_setting("dashboard_history_view", {})
        if not isinstance(settings, dict):
            settings = {}
        self._history_mode = settings.get("mode", "totals")
        if self._history_mode not in ("totals", "accounts"):
            self._history_mode = "totals"
        ids = settings.get("account_ids")
        self._selected_account_ids = {i for i in ids if isinstance(i, int)} if isinstance(ids, list) else None
        self.history_view.blockSignals(True)
        self.history_view.setCurrentIndex(self.history_view.findData(self._history_mode))
        self.history_view.blockSignals(False)
        menu = self.history_accounts_menu
        menu.clear()
        menu.addAction("All accounts", lambda: self._set_chart_accounts(None))
        menu.addAction("Clear selection", lambda: self._set_chart_accounts(set()))
        menu.addSeparator()
        self.history_account_actions = {}
        for account in self.store.accounts():
            action = menu.addAction(account.name.replace("&", "&&"))
            action.setCheckable(True)
            action.setChecked(self._selected_account_ids is None or account.id in self._selected_account_ids)
            action.toggled.connect(lambda on, aid=account.id: self._toggle_chart_account(aid, on))
            self.history_account_actions[account.id] = action
        self._update_account_button()

    def _update_account_button(self):
        selected = self._selected_chart_accounts()
        total = len(self.store.accounts())
        self.history_accounts_btn.setText("All accounts" if self._selected_account_ids is None
                                         else f"{len(selected)} of {total} accounts")
        names = ", ".join(a.name for a in selected) or "No accounts selected"
        self.history_accounts_btn.setToolTip(f"Select the accounts shown in this chart. {names}")
        self.hist_card.title.setText("ACCOUNT BALANCE HISTORY" if self._history_mode == "accounts" else "NET WORTH HISTORY")
        self.plot_hist.setAccessibleName("Account balance history chart" if self._history_mode == "accounts"
                                        else "Net worth history chart")

    def _history_mode_changed(self):
        self._history_mode = self.history_view.currentData()
        self._save_chart_selection()

    def _toggle_chart_account(self, account_id, on):
        ids = {a.id for a in self.store.accounts()} if self._selected_account_ids is None else set(self._selected_account_ids)
        if on:
            ids.add(account_id)
        else:
            ids.discard(account_id)
        self._set_chart_accounts(ids)

    def _set_chart_accounts(self, ids):
        self._selected_account_ids = ids
        for aid, action in self.history_account_actions.items():
            action.blockSignals(True)
            action.setChecked(ids is None or aid in ids)
            action.blockSignals(False)
        self._save_chart_selection()

    def _save_chart_selection(self):
        # A chart filter is a view preference, not a financial edit to undo.
        with self.store.undo_suspended():
            self.store.set_setting("dashboard_history_view", {
                "mode": self._history_mode,
                "account_ids": sorted(self._selected_account_ids) if self._selected_account_ids is not None else None})
        self._update_account_button()
        self._render_history(self.store.transactions(), bool(self.store.accounts()))

    def _render_history(self, tx, has_data):
        h = networth_history(self.store, self._selected_account_ids) if self._selected_account_ids is not None else self._h
        self._chart_h = h
        accounts = self._selected_chart_accounts()
        if self._selected_account_ids is not None:
            tx = tx[tx.account_id.isin({a.id for a in accounts})]
        p = self.plot_hist
        self.hist_empty.setGeometry(p.viewport().rect())
        self.hist_empty.setVisible(not accounts)
        if not accounts:
            self.hist_empty.raise_()
        self._has_loan_activity = False
        p.clear()
        charts.unlock_view(p)
        if p.plotItem.legend:
            p.plotItem.legend.clear()
        self.hist_series.reset()
        self._hist_data = {}
        self._hist_floors = {}
        charts.detach_readout(p)
        p.getViewBox()._window_ctx = None
        if self._history_mode == "accounts":
            self._render_account_lines(accounts, tx)
            self._update_hist_note()
            self._apply_expanded()
            return
        self.account_legend.hide()
        self.hist_legend.setVisible(bool(accounts))
        last_tx = tx["date"].max() if not tx.empty else pd.NaT
        self._render_data_chip(last_tx)
        if len(h) > 1 and has_data and accounts:
            reg = self.hist_series
            reg.reset()
            ef = emergency_fund_target(self.store, 3)
            reg.add("zero", charts.zero_floor(p))
            reg.add("starter", charts.soft_floor(
                p, 1000.0, "$1.0k · starter buffer", theme.AMBER,
                slot="starter"))
            if ef > 1050.0:
                reg.add("emergency", charts.soft_floor(
                    p, ef, f"{charts._short(ef)} · 3-month emergency fund",
                    theme.ACCENT, slot="emergency"))
            x = charts.to_ts(h.index)
            # Hue alone is not enough to tell three thin lines apart (blue and
            # violet collapse together for some colour-blind readers), so the
            # series differ in stroke as well: solid, dashed, dotted.
            reg.add("networth", charts.line(p, x, h["networth"].values,
                                            theme.ACCENT, 2.6, "Net worth"))
            reg.add("cash", charts.line(p, x, h["cash"].values, theme.BLUE,
                                        1.7, "Cash"))
            series = [("Net worth", theme.ACCENT, h["networth"].values),
                      ("Cash", theme.BLUE, h["cash"].values)]
            if np.any(h["investments"].values > 0):
                reg.add("invest", charts.line(p, x, h["investments"].values,
                                              theme.PURPLE, 1.7, "Investments",
                                              dashed=True))
                series.append(("Investments", theme.PURPLE,
                               h["investments"].values))
            if np.any(h["debt"].values > 0):
                reg.add("debt", charts.line(p, x, -h["debt"].values, theme.RED,
                                            2.0, "What you owe", dashed="dot"))
                series.append(("You owe", theme.RED, h["debt"].values))
                self._mark_loan_activity(accounts, -h["debt"], "debt")
            if pd.notna(last_tx) and (pd.Timestamp.today().normalize()
                                      - last_tx).days > 7:
                reg.add("dataend", charts.data_end_line(p, last_tx.date()))
            reg.apply()
            # Opens on the chosen window (a year by default) — where the detail
            # people came for lives — and zooms out to the whole ledger.
            self._hist_data = {"networth": h["networth"].values,
                               "cash": h["cash"].values,
                               "invest": h["investments"].values,
                               "debt": -h["debt"].values}
            self._hist_floors = {"zero": 0.0, "starter": 1000.0,
                                 "emergency": ef}
            y_series, include_y = self._hist_frame()
            charts.lock_view(
                p, float(x[0]), float(x[-1]), y_series, include_y=include_y,
                initial_days=self._range_days, x_data=x)
            charts.attach_readout(p, x, [(name, theme.graph_color(color).name(), values)
                                         for name, color, values in series])
        self._update_hist_note()
        self._apply_expanded()


    def _mark_loan_activity(self, accounts, balances, key):
        loan_ids = {a.id for a in accounts if a.type.value == "loan"}
        if not loan_ids:
            return
        rows = self.store.con.execute("""
            SELECT account_id,posted_date,amount,currency FROM loan_feed_activity
            WHERE pending=0 ORDER BY posted_date,transaction_id
        """)
        dates, values, labels = [], [], []
        for account_id, day, amount, currency in rows:
            stamp = pd.Timestamp(day)
            if account_id in loan_ids and stamp in balances.index:
                dates.append(stamp)
                values.append(float(balances.loc[stamp]))
                labels.append(f"{day} · Loan activity · {amount:,.2f} {currency or ''}")
        if dates:
            import pyqtgraph as pg
            markers = pg.ScatterPlotItem(x=charts.to_ts(pd.DatetimeIndex(dates)), y=values,
                                         data=labels, symbol="d", size=10, brush=theme.graph_color(theme.RED),
                                         hoverable=True, tip=lambda x, y, data: data)
            self.plot_hist.addItem(markers)
            self.hist_series.add(key, markers)
            self._has_loan_activity = True

    def _render_account_lines(self, accounts, tx):
        p = self.plot_hist
        self.hist_legend.hide()
        while self.account_legend_box.count():
            item = self.account_legend_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        frame = account_balance_history(self.store, {a.id for a in accounts})
        self._account_history = frame
        self._chart_h = None
        self._render_data_chip(tx.date.max() if not tx.empty else pd.NaT)
        if not accounts or frame.empty:
            self.account_legend.hide()
            return
        self.account_legend.show()
        x = charts.to_ts(frame.index)
        entries, series = [], []
        colors = {"checking": theme.BLUE, "savings": theme.ACCENT,
                  "investment": theme.PURPLE, "credit": theme.RED, "loan": theme.RED}
        for account in accounts:
            color = colors.get(account.type.value, theme.BLUE)
            dashed = (False, True, "dot")[account.id % 3]
            if account.type.value in ("credit", "loan"):
                dashed = "dot"
            values = frame[account.id].to_numpy(dtype=float)
            key = f"account:{account.id}"
            curve = charts.line(p, x, values, color, 2.1, dashed=dashed)
            if len(x) == 1:
                curve.setSymbol("o")
                curve.setSymbolBrush(theme.graph_color(color))
            self.hist_series.add(key, curve)
            if account.type.value == "loan":
                self._mark_loan_activity([account], frame[account.id], key)
            self._hist_data[key] = values
            entries.append((account.name, color, "dot" if dashed == "dot" else "dash" if dashed else "line"))
            series.append((account.name, color, values))
        legend = ChartKey(entries)
        for label in legend.findChildren(QLabel):
            label.setTextFormat(Qt.TextFormat.PlainText)
        self.account_legend_box.addWidget(legend)
        self.hist_series.add("zero", charts.zero_floor(p))
        self._hist_floors = {"zero": 0.0}
        charts.lock_view(p, float(x[0]), float(x[-1]), list(self._hist_data.values()),
                         include_y=[0.0], initial_days=self._range_days, x_data=x)
        charts.attach_readout(p, x, [(name, theme.graph_color(color).name(), values)
                                     for name, color, values in series])

    def _hist_frame(self):
        """The series and reference lines the vertical range should fit.

        Only layers that are switched on count: hide the debt line or the
        floors and the axis stretches to the net worth, cash and investment
        lines that are left.
        """
        vis = self.hist_series.visible
        y = [v for k, v in self._hist_data.items() if vis.get(k, True)]
        inc = [v for k, v in self._hist_floors.items() if vis.get(k, True)]
        if not y:
            y = list(self._hist_data.values())
        return y, inc

    def _toggle_layer(self, key: str, on: bool) -> None:
        self.hist_series.set_visible(key, on)
        if self._hist_data:
            y, inc = self._hist_frame()
            charts.reframe(self.plot_hist, y, inc, self._range_days)

    def _set_expanded(self, on: bool) -> None:
        """Give the net worth chart the whole page, or put the page back."""
        self._expanded = bool(on)
        self.expand_btn.setChecked(self._expanded)
        self.expand_btn.setText("Restore" if self._expanded else "Expand")
        if self._expanded:
            self._apply_expanded()
        else:
            self.refresh()

    def _apply_expanded(self) -> None:
        """Hide everything but the history while it is expanded.

        The figures, the outlook line and the other two charts are one click
        away again; what the person asked for is height, and everything else on
        the page is what was taking it.
        """
        self.expand_btn.setVisible(not self.hist_card.isHidden() or self._expanded)
        if not self._expanded:
            return
        for w in (self.verdict_band, self.needs_look, self.stats_w, self.alert_row,
                  self.warn_row, self.welcome, self.review_toggle, self.review_content):
            w.setVisible(False)

    def _set_range(self, days: float | None) -> None:
        self._range_days = days
        charts.show_window(self.plot_hist, days)
        self._update_hist_note()

    def _render_alerts(self) -> None:
        """Say plainly which recurring charges moved on their own."""
        try:
            self._changes = bill_changes(self.store)
        except Exception:
            self._changes = []
        self.alert_row.setVisible(bool(self._changes))
        if self._changes:
            self.alert.setText(summarise(self._changes))

    def _changes_panel(self) -> tuple[str, str]:
        changes = getattr(self, "_changes", [])
        if not changes:
            return ("What changed",
                    "<p>Nothing has moved — every recurring charge is still "
                    "what it was.</p>")
        net = annual_total(changes)
        rows = [f"<p>{summarise(changes)}</p>"]
        if abs(net) >= 1:
            rows.append(
                f"<p>Net effect: <b>{fmt_money(abs(net))} a year "
                f"{'more' if net > 0 else 'less'}</b> than before these "
                f"changes.</p>")
        for c in changes:
            col = theme.RED if c.worse else theme.ACCENT
            rows.append(
                f"<h4 style='color:{col}'>{c.headline()}</h4>"
                f"<p>{c.detail()}</p>")
        rows.append(
            "<p class='m'>How this is judged: each charge is compared against "
            "its own history, not against a fixed threshold. A bill that "
            "normally varies — electricity, a phone bill with roaming on it — "
            "has to move by more than three times its usual swing before it is "
            "mentioned at all, which is why a hot August does not appear here "
            "and a subscription going up by two dollars does. Deactivating a "
            "pattern under Bills &amp; payday → Detected bills &amp; pay stops it being checked.</p>")
        return "What changed without being asked", "".join(rows)

    def _ack_warning(self) -> None:
        try:
            acknowledge(self.store, self._issues)
        except Exception:
            return
        self.warn_row.setVisible(False)
        self.main.status(
            "Dismissed. It will reappear if the figures change — the full "
            "detail is always on Accounts → Check my balances.")

    def _render_warnings(self) -> None:
        """Explain a history the arithmetic has forced somewhere impossible."""
        try:
            issues = unacknowledged(self.store)
        except Exception:
            issues = []
        self._issues = issues
        if not issues:
            self.warn_row.setVisible(False)
            return
        rows = ['<b>Check the posted ledger and dated balances before relying on this history.</b>']
        for i in issues:
            rows.append(f"<div style='margin-top:5px'>{escape(i.message)}</div>")
            if i.duplicates:
                rows.append(
                    f"<div style='margin-left:12px'>{i.duplicates} row"
                    f"{'s' if i.duplicates != 1 else ''} look like the same "
                    f"transaction posted twice under different wording "
                    f"({fmt_money(i.duplicate_value, signed=True)} between "
                    f"them) — banks often do this around a system change, and "
                    f"the duplicate check can't catch it because the "
                    f"descriptions differ.</div>")
        rows.append(
            '<div>Use Posting Date for bank balance history and a closing posted balance, excluding pending holds. '
            'Earlier observations are checked against the ledger; discrepancies are shown without inventing money.</div>')
        rows.append(
            "<div style='margin-top:5px'><b>Got it</b> hides this until the "
            "numbers change. The full detail stays on Accounts → Check my "
            "balances.</div>")
        self.warn.setText("".join(rows))
        count = len(issues)
        self.warn_summary.setText(
            f"History needs review: {count} account{'s do' if count != 1 else ' does'} "
            "not reconcile with the imported transactions.")
        self.warn_row.setVisible(True)

    # ---------------------------------------------------------------
    def _render_verdict(self, tx) -> None:
        """One sentence on where cash is heading, with the range behind it.

        It is the Forecast page's engine on a short horizon, so the two pages
        cannot disagree, and it is worded as an estimate every time. If the
        projection cannot be produced the band simply is not shown: a missing
        sentence is better than a wrong one.
        """
        self.verdict_band.setVisible(False)
        if tx.empty:
            return
        fresh = data_freshness(tx, demo=bool(getattr(self.main, "demo_key", None)))
        self._verdict_action = lambda: self.main.show_page("Projection")
        try:
            ess = essential_monthly(self.store)
            res = run_forecast(self.store, LOOKAHEAD_DAYS, LOOKAHEAD_PATHS,
                               Scenario(follow_goal_plan=goal_plan_enabled(self.store)),
                               emergency_target=ess * 3, essential_monthly=ess)
            sf = res.shortfall
            lo = float(res.cash_pct[10][-1])
            hi = float(res.cash_pct[90][-1])
        except Exception:
            return
        month = f"{sf.low_date:%B}" if sf and sf.low_date else None
        level = sf.level if sf else "ok"
        caution = level in ("crunch", "watch", "high")
        level_ok = level in ("ok", "thin", "brief")
        if fresh.thin and level_ok:
            # Under four weeks of statements the forecast leaves everyday spending
            # out, so "you're on track" would be a statement about nothing. Good
            # news is held back until there is something to base it on; bad news
            # (a balance that really does run short) is never held back.
            self.verdict.setText("Too early to say where your cash is headed.")
            self.verdict_detail.setText(
                f"Only {fresh.span_days} day{'s' if fresh.span_days != 1 else ''} of "
                f"statements so far. Import at least four weeks and Doug will give you "
                f"a range.\nAn estimate from your own history, not a promise.")
            self.verdict_btn.setText("Import more history…")
            self._verdict_action = lambda: self.main.open_import()
            self.verdict_band.setProperty("caution", "true")
            self.verdict_band.style().unpolish(self.verdict_band)
            self.verdict_band.style().polish(self.verdict_band)
            self.verdict_band.setVisible(True)
            return
        between = f"between {_approx_money(lo)} and {_approx_money(hi)}"
        rng = (f"In {LOOKAHEAD_DAYS} days your cash will most likely be {between}."
               if level_ok else f"By then it will most likely be {between}.")
        if level == "high":
            head = (f"There’s a high risk your cash runs short in the next "
                    f"{LOOKAHEAD_DAYS} days.")
        elif level == "watch":
            head = "Worth watching: some outcomes run short."
        elif level == "crunch":
            head = (f"A tight patch is likely around {month}, then it clears."
                    if month else "A tight patch is likely, then it clears.")
        elif level == "brief":
            head = "A short dip is possible, but nothing serious."
        elif level == "thin":
            head = "Your cash stays above zero, but it gets thin at times."
        else:
            head = "You’re on track."
        if fresh.stale and level_ok:
            # Reassurance is only as good as the statements behind it.
            head = f"Going by older statements, {head[0].lower()}{head[1:]}"
        self.verdict.setText(f"{head} {rng}")

        bits = []
        if res.runway_months is not None:
            bits.append(f"Cash covers about {_span_text(res.runway_months)} "
                        f"of essentials.")
        bits.extend(self._next_events())
        caveat = "An estimate from your own history, not a promise."
        if fresh.span_days < 90:
            caveat += (f" Only {fresh.span_days} day{'s' if fresh.span_days != 1 else ''} of "
                       f"history so far, so treat it as rough.")
        if fresh.stale:
            when = f"{fresh.last:%b} {fresh.last.day}"
            caveat = (f"Based on statements through {when} · {fresh.age_days} days ago, "
                      f"so recent months may be missing.\n") + caveat
        self.verdict_detail.setText(
            ("  ·  ".join(bits) + "\n" if bits else "") + caveat)
        self.verdict_btn.setText("See what could change this" if caution
                                 else "See the forecast")
        # "What could change this" means the what-if controls, which Simple view
        # keeps in a drawer on the Forecast page, so the link opens it.
        self._verdict_action = (self._open_forecast_controls if caution
                                else lambda: self.main.show_page("Projection"))
        self.verdict_band.setProperty("caution", "true" if (caution or fresh.stale) else "false")
        self.verdict_band.style().unpolish(self.verdict_band)
        self.verdict_band.style().polish(self.verdict_band)
        self.verdict_band.setVisible(True)

    def _open_forecast_controls(self) -> None:
        self.main.show_page("Projection")
        page = self.main.current_page()
        if hasattr(page, "open_controls"):
            page.open_controls()

    def _look_items(self, tx) -> list[tuple[str, str, object]]:
        """(sentence, link label, what the link does), most pressing first, at most three."""
        items = []
        statuses = account_statuses(self.store)
        look = sum(1 for st in statuses.values() if st.needs_a_look)
        if look:
            items.append((f"{look} account{'s' if look != 1 else ''} "
                          f"{'need' if look != 1 else 'needs'} a look",
                          "Check balances", lambda: self.main.show_page("Accounts")))
        waiting = sum(1 for st in statuses.values() if st.level == "info")
        if waiting:
            items.append((f"{waiting} account{'s' if waiting != 1 else ''} still "
                          f"{'need' if waiting != 1 else 'needs'} transactions imported",
                          "Import…", self.main.open_import))
        attention = int(needs_attention(tx).sum()) if len(tx) else 0
        if attention:
            items.append((f"{attention} transaction{'s' if attention != 1 else ''} "
                          f"{'need' if attention != 1 else 'needs'} a look",
                          "Review", self.main.show_attention))
        try:
            checks = len(inspect_data_quality(self.store).concerns)
        except Exception:
            checks = 0
        if checks:
            items.append((f"{checks} forecast check{'s' if checks != 1 else ''} "
                          f"{'need' if checks != 1 else 'needs'} a look",
                          "See checks", lambda: self.main.show_page("Projection")))
        return items[:3]

    def _render_needs_look(self, tx) -> None:
        while self.look_rows.count():
            item = self.look_rows.takeAt(0)
            if item.layout() is not None:
                while item.layout().count():
                    child = item.layout().takeAt(0)
                    if child.widget() is not None:
                        child.widget().deleteLater()
            elif item.widget() is not None:
                item.widget().deleteLater()
        items = [] if tx.empty or self._expanded else self._look_items(tx)
        for sentence, label, action in items:
            row = QHBoxLayout()
            row.setSpacing(12)
            text = WrappingLabel(sentence)
            text.setTextFormat(Qt.TextFormat.PlainText)
            button = QPushButton(label)
            button.setObjectName("link")
            button.setAccessibleName(f"{label}: {sentence}")
            if label == "Review":
                button.setToolTip(
                    "Doug guessed these categories from the description, or could "
                    "not place them. Check each one: the spending score is only as "
                    "good as its categories.")
            button.clicked.connect(lambda _checked=False, fn=action: fn())
            row.addWidget(text, 1)
            row.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
            self.look_rows.addLayout(row)
        self.needs_look.setVisible(bool(items))

    def _next_events(self) -> list[str]:
        """The next bill and the next payday, from the same schedule as the
        Bills & payday calendar."""
        try:
            entries = upcoming_schedule(
                self.store, date.today() + timedelta(days=35)).entries
        except Exception:
            return []
        out = []
        bills = [e for e in entries if e.amount < 0]
        if bills:
            e = bills[0]
            out.append(f"Next bill: {e.label[:28]}, {fmt_money(-e.amount)} "
                       f"on {_date_text(e.when)}.")
        income = [e for e in entries if e.amount > 0]
        if income:
            big = max(e.amount for e in income)
            e = next(x for x in income if x.amount >= big * 0.5)
            out.append(f"Next payday: {fmt_money(e.amount)} on "
                       f"{_date_text(e.when)}.")
        return out

    def _update_hist_note(self) -> None:
        """A sentence for the net worth chart, for anyone who cannot read it."""
        if not self._selected_chart_accounts():
            self.hist_note.setText("Select one or more accounts to show their balance history.")
            self.plot_hist.setAccessibleDescription(self.hist_note.text())
            return
        marker_note = (" Diamonds mark posted loan activity. Loan balance estimates apply USD activity on its posted date and spread any remaining difference between recorded balances."
                       if getattr(self, "_has_loan_activity", False) else "")
        if self._history_mode == "accounts":
            text = ("Each line is one selected account. Investments and loans use dated balances; "
                    "cash accounts use the posted ledger. Negative cash needs review; credit-card debt is below $0. Overview totals include all accounts.")
            self.hist_note.setText(text + marker_note)
            self.plot_hist.setAccessibleDescription(text + marker_note)
            return
        h = self._chart_h
        if h is None or len(h) < 2:
            self.hist_note.setText("")
            self.plot_hist.setAccessibleDescription("")
            return
        phrase = next(p for _l, d, p in _RANGES if d == self._range_days)
        nw = h["networth"]
        end = float(nw.iloc[-1])
        if self._range_days:
            start_ts = nw.index[-1] - pd.Timedelta(days=self._range_days)
            start = float(nw.iloc[0] if start_ts <= nw.index[0]
                          else nw.asof(start_ts))
        else:
            start = float(nw.iloc[0])
        d = end - start
        word = "up" if d >= 0 else "down"
        label = "net worth" if self._selected_account_ids is None else "selected accounts’ net worth"
        text = (f"Over {phrase}, {label} went {word} {fmt_money(abs(d))}: "
                f"from {fmt_money(start)} to {fmt_money(end)}.")
        self.hist_note.setText(text + marker_note)
        self.plot_hist.setAccessibleDescription(text + marker_note)

    def refresh(self) -> None:
        store = self.store
        st = headline_stats(store)
        tx = store.transactions()
        has_accounts = bool(store.accounts())
        has_data = has_accounts or not tx.empty
        h = networth_history(store)
        self._h = h

        # Net worth: what you own minus what you owe, and how it has moved.
        sub = "What you own, minus what you owe."
        if len(h) > 31 and has_data:
            nwh = h["networth"]
            then = float(nwh.asof(nwh.index[-1] - pd.Timedelta(days=30)))
            d = float(nwh.iloc[-1]) - then
            if abs(d) >= 1:
                sub += (f" {'Up' if d > 0 else 'Down'} {fmt_money(abs(d))} "
                        f"in 30 days.")
        self.card_nw.set_money(st["networth"] if has_data else None,
                               colored=has_data, sub=sub)
        self.card_cash.set_money(st["cash"] if has_data else None,
                                 sub="Checking and savings")
        self.card_inv.set_money(st["investments"] if has_data else None,
                                sub="Investment accounts")
        if has_data and st["debt"] > 0:
            self.card_debt.set_text(fmt_money(st["debt"]), color=theme.NEGATIVE,
                                    sub="Cards and loans")
        else:
            self.card_debt.set_money(st["debt"] if has_data else None,
                                     sub="Cards and loans")
        # The same figures the Spending score and the Goals allowance are built
        # from: recent complete months, the latest counting most. Home used to
        # read the raw last 90 days, so it said 33% where Spending said 22%. The
        # 90 days stand in only until there is a complete month to average.
        typical = monthly_aggregates(tx) if has_data else None
        if typical is not None and typical.income > 0:
            rate, burn = typical.savings_rate, typical.spending
            basis, per = "A typical month", ""
        else:
            rate, burn = st["savings_rate"], st["burn"]
            basis, per = "Last 3 months", " a month"
        if rate is not None:
            note = (f"{basis} · " +
                    (f"you spend about {fmt_money(burn)}{per}"
                     if rate >= 0 and burn else
                     "more went out than came in"))
            self.card_save.set_text(
                f"{rate * 100:.0f}%",
                color=theme.POSITIVE if rate >= 0 else theme.NEGATIVE,
                sub=note)
        else:
            self.card_save.set_text("—", sub="Needs a few months of history")

        # What the page shows depends on how far along the person is.
        moves = len(h) > 1 and float(h["networth"].nunique()) > 1
        show_charts = (not tx.empty) or (moves and has_data)
        self.stats_w.setVisible(has_data)
        self.welcome.setVisible(tx.empty)
        self.welcome.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Preferred if show_charts
            else QSizePolicy.Policy.Expanding)
        self._sync_welcome(has_accounts)
        self.hist_card.setVisible(show_charts)
        if self.review_toggle.isChecked() and not self._expanded:
            self._render_verdict(tx)
        self._render_needs_look(tx)
        self._render_alerts()
        self.review_toggle.setVisible(not tx.empty or not self.alert_row.isHidden())
        self.review_content.setVisible(self.review_toggle.isChecked() and not self.review_toggle.isHidden())
        self._render_warnings()

        self._load_chart_selection()
        self._render_history(tx, has_data)


    def eventFilter(self, obj, ev) -> bool:
        if obj is self.scroll.viewport() and ev.type() == QEvent.Type.Resize:
            self._fit_history_height()
        if obj is getattr(self, "hist_card", None) and ev.type() == QEvent.Type.LayoutRequest:
            self._fit_history_height()
        if obj is self.plot_hist.viewport() and ev.type() == QEvent.Type.Resize:
            self.hist_empty.setGeometry(self.plot_hist.viewport().rect())
        return super().eventFilter(obj, ev)

    def _render_data_chip(self, last_tx) -> None:
        """Say how fresh the data is; amber once it is stale enough to matter."""
        if pd.isna(last_tx):
            self.data_chip.setText("")
            return
        age = (pd.Timestamp.today().normalize() - last_tx).days
        text = f"Data through {_date_text(last_tx)}"
        stale = age > BALANCE_REMINDER_DAYS
        if stale:
            text += f" · {age} days ago, so recent months may be missing"
        self.data_chip.setText(text)
        self.data_chip.setStyleSheet(
            f"color: {theme.AMBER};" if stale else "")
