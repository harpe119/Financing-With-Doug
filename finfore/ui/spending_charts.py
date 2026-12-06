"""Monthly cash flow and spending by category, folded under the Spending tab.

They used to sit under the net worth chart on Home. Home now leads with the
answer, and these two charts are about spending, so they live where spending
does. Both start folded; nothing about them changed in the move, including the
category bars that open that category's transactions.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PyQt6.QtCore import QEvent, QSignalBlocker, Qt
from PyQt6.QtGui import QBrush
from PyQt6.QtWidgets import (QComboBox, QHBoxLayout, QHeaderView, QLabel,
                             QSizePolicy, QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from ..history import category_spending, monthly_cashflow
from ..insights import category_monthly_trend, period_spending_comparison
from ..util import fmt_money
from . import charts, theme
from .widgets import ChartKey, CollapsibleCard, hint

# Tall enough to read once unfolded: the data area plus the axis.
PLOT_MIN = 170 + charts.AXIS_ALLOWANCE


class SpendingCharts(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self._cats = None            # every category the chart could show
        self._cat_fit = 0            # …and how many of them fit right now
        self._tx = pd.DataFrame()
        self._trend_df = pd.DataFrame()
        self._compare_user_picked = False
        self.flow_summary = ""
        self.cat_summary = ""
        self.trend_summary = ""
        self.compare_summary = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        self.flow_card = CollapsibleCard("Monthly cash flow", expanded=False)
        self.plot_flow = charts.new_plot()
        self.plot_flow.setAccessibleName("Monthly cash flow chart")
        self.flow_card.body.addWidget(self.plot_flow, 1)
        self.flow_card.body.addWidget(ChartKey([("Income", theme.ACCENT, "bar"),
                                                ("Spending", theme.RED, "bar")]))

        self.cat_card = CollapsibleCard("Spending by category · last 90 days",
                                        expanded=False)
        self.plot_cat = charts.new_plot(date_axis=False, money_left=False,
                                        money_bottom=True)
        self.plot_cat.setAccessibleName("Spending by category chart")
        self.plot_cat.installEventFilter(self)
        self.cat_card.body.addWidget(self.plot_cat, 1)

        # A plot's own size hint is a 640x480 default, so each is given exactly
        # the height set here. A fixed height rather than an ignored size hint:
        # the cash flow card also holds a wrapping key, and a layout that wraps
        # measures its height from its parts' hints, which for an ignored one
        # is zero, so the opened card came up with the plot squeezed out of it.
        for plot in (self.plot_flow, self.plot_cat):
            plot.setFixedHeight(PLOT_MIN)
            plot.setSizePolicy(QSizePolicy.Policy.Expanding,
                               QSizePolicy.Policy.Fixed)
        lay.addWidget(self.flow_card)
        lay.addWidget(self.cat_card)

        # ---- category trend over time ----
        self.trend_card = CollapsibleCard("Category trend over time", expanded=False)
        tctrl = QHBoxLayout()
        tctrl.setSpacing(8)
        self.trend_cat = QComboBox()
        self.trend_cat.setAccessibleName("Trend category")
        self.trend_cat.addItem("All spending", "Total")
        self.trend_months = QComboBox()
        self.trend_months.setAccessibleName("Trend window")
        for n in (6, 12, 24):
            self.trend_months.addItem(f"Last {n} months", n)
        self.trend_months.setCurrentIndex(1)
        tctrl.addWidget(QLabel("Category"))
        tctrl.addWidget(self.trend_cat)
        tctrl.addWidget(self.trend_months)
        tctrl.addStretch(1)
        self.trend_card.body.addLayout(tctrl)
        self.trend_note = hint("")
        self.trend_card.body.addWidget(self.trend_note)
        self.plot_trend = charts.new_plot()
        self.plot_trend.setAccessibleName("Category spending trend chart")
        self.plot_trend.setFixedHeight(PLOT_MIN)
        self.plot_trend.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.trend_card.body.addWidget(self.plot_trend, 1)
        self.trend_cat.currentIndexChanged.connect(self._draw_trend)
        self.trend_months.currentIndexChanged.connect(self._refresh_trend)
        lay.addWidget(self.trend_card)

        # ---- year-over-year / multi-month period comparison ----
        self.compare_card = CollapsibleCard("Spending comparison · year-over-year & period", expanded=False)
        cctrl = QHBoxLayout()
        cctrl.setSpacing(8)
        self.compare_mode = QComboBox()
        self.compare_mode.setAccessibleName("Spending comparison period")
        self.compare_mode.addItem("Year-over-year", "yoy")
        self.compare_mode.addItem("Last 3 mo vs. prior 3 mo", "quarter")
        self.compare_mode.addItem("Last month vs. prior month", "month")
        cctrl.addWidget(QLabel("Compare"))
        cctrl.addWidget(self.compare_mode)
        cctrl.addStretch(1)
        self.compare_card.body.addLayout(cctrl)
        self.compare_note = hint("")
        self.compare_card.body.addWidget(self.compare_note)
        self.compare_table = QTableWidget(0, 5)
        self.compare_table.setHorizontalHeaderLabels(["Category", "Current", "Prior", "Change", "%"])
        self.compare_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.compare_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.compare_table.setAlternatingRowColors(True)
        self.compare_table.verticalHeader().setVisible(False)
        self.compare_table.verticalHeader().setDefaultSectionSize(30)
        self.compare_table.setMaximumHeight(280)
        chdr = self.compare_table.horizontalHeader()
        chdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3, 4):
            chdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.compare_card.body.addWidget(self.compare_table)
        self.compare_mode.currentIndexChanged.connect(self._on_compare_mode_changed)
        lay.addWidget(self.compare_card)

    def refresh(self, tx) -> None:
        self._tx = tx
        self._render_flow(tx)
        self._cats = category_spending(tx)
        self._cat_fit = 0
        self._draw_categories()
        self._refresh_trend()
        self._refresh_comparison(auto_pick=not self._compare_user_picked)

    def _on_compare_mode_changed(self) -> None:
        self._compare_user_picked = True
        self._refresh_comparison(auto_pick=False)

    def _refresh_trend(self) -> None:
        months = int(self.trend_months.currentData() or 12)
        self._trend_df = category_monthly_trend(self._tx, months=months)
        prev = self.trend_cat.currentData() or "Total"
        with QSignalBlocker(self.trend_cat):
            self.trend_cat.clear()
            self.trend_cat.addItem("All spending", "Total")
            if not self._trend_df.empty:
                for col in self._trend_df.columns:
                    if col != "Total":
                        self.trend_cat.addItem(str(col), str(col))
            idx = self.trend_cat.findData(prev)
            self.trend_cat.setCurrentIndex(idx if idx >= 0 else 0)
        self._draw_trend()

    def _draw_trend(self) -> None:
        p = self.plot_trend
        p.clear()
        self.trend_summary = ""
        df = self._trend_df
        col = self.trend_cat.currentData() or "Total"
        if df.empty or col not in df.columns:
            self.trend_note.setText("Need at least one completed month of spending to plot a trend.")
            p.setAccessibleDescription("")
            return
        months = list(df.index)
        vals = df[col].values.astype(float)
        mx = charts.to_ts(months)
        bar_w = 86400.0 * 18
        accent = theme.qcolor(theme.BLUE if col != "Total" else theme.RED, 185)
        p.addItem(pg.BarGraphItem(x=mx, height=vals, width=bar_w, brush=accent, pen=pg.mkPen(None)))
        avg = float(np.mean(vals)) if len(vals) else 0.0
        p.addItem(pg.InfiniteLine(pos=avg, angle=0,
                                  pen=pg.mkPen(theme.qcolor(theme.MUTED, 190), width=1.4,
                                               style=Qt.PenStyle.DashLine)))
        pad = 86400.0 * 16
        charts.lock_view(p, float(mx[0]) - pad, float(mx[-1]) + pad, [vals],
                         include_y=[0.0, avg], x_data=mx, zoom_y=False, lock_y=True)
        label = "Total spending" if col == "Total" else str(col)
        charts.attach_readout(
            p, mx, [(label, theme.BLUE if col != "Total" else theme.RED, vals)],
            label=lambda ts: pd.Timestamp(ts, unit="s").strftime("%B %Y"),
            tolerance=86400.0 * 16)
        self.trend_summary = (
            f"{label} averaged {fmt_money(avg)}/mo over {len(vals)} complete month"
            f"{'s' if len(vals) != 1 else ''} (low {fmt_money(float(vals.min()))}, "
            f"high {fmt_money(float(vals.max()))}).")
        self.trend_note.setText(self.trend_summary)
        p.setAccessibleDescription(self.trend_summary)

    def _refresh_comparison(self, *, auto_pick: bool = False) -> None:
        if auto_pick:
            for candidate in ("yoy", "quarter", "month"):
                probe = period_spending_comparison(self._tx, mode=candidate)
                if probe["available"]:
                    with QSignalBlocker(self.compare_mode):
                        self.compare_mode.setCurrentIndex(self.compare_mode.findData(candidate))
                    break
        mode = self.compare_mode.currentData() or "yoy"
        comp = period_spending_comparison(self._tx, mode=mode)
        self.compare_summary = ""
        if not comp["available"]:
            self.compare_note.setText(comp["reason"])
            self.compare_table.setRowCount(0)
            self.compare_table.hide()
            return
        self.compare_table.show()
        pct_text = (f" ({comp['total_pct']:+.1f}%)" if comp["total_pct"] is not None else "")
        self.compare_summary = (
            f"{comp['current_label']} vs. {comp['prior_label']}: "
            f"{fmt_money(comp['total_current'])} vs. {fmt_money(comp['total_prior'])} "
            f"({fmt_money(comp['total_delta'], signed=True)}{pct_text}).")
        self.compare_note.setText(self.compare_summary)

        rows = comp["rows"]
        self.compare_table.setRowCount(len(rows) + 1)
        mono = theme.mono_font(12, False)
        mono_bold = theme.mono_font(12, True)
        all_rows = [
            {
                "category": "Total personal spending",
                "current": comp["total_current"],
                "prior": comp["total_prior"],
                "delta": comp["total_delta"],
                "pct": comp["total_pct"],
                "_total": True,
            },
            *rows,
        ]
        for r_idx, row in enumerate(all_rows):
            is_total = bool(row.get("_total"))
            font = mono_bold if is_total else mono
            pct_str = "New" if row["pct"] is None and row["current"] > 0 else (
                "—" if row["pct"] is None else f"{row['pct']:+.1f}%")
            cells = [
                row["category"],
                fmt_money(row["current"]),
                fmt_money(row["prior"]),
                fmt_money(row["delta"], signed=True),
                pct_str,
            ]
            for c_idx, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if c_idx > 0:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    item.setFont(font)
                elif is_total:
                    f = item.font()
                    f.setBold(True)
                    item.setFont(f)
                if c_idx in (3, 4) and abs(row["delta"]) >= 0.01:
                    color = theme.AMBER if row["delta"] > 0 else theme.POSITIVE
                    item.setForeground(QBrush(theme.qcolor(color)))
                self.compare_table.setItem(r_idx, c_idx, item)

    # ---- monthly cash flow: zero is the break-even line between the bars ----
    def _render_flow(self, tx) -> None:
        p = self.plot_flow
        p.clear()
        if p.plotItem.legend:
            p.plotItem.legend.clear()
        mc = monthly_cashflow(tx)
        self.flow_summary = ""
        if len(mc):
            months = list(mc["month_start"])
            charts.month_bars(p, months, mc["income"].values,
                              mc["spending"].values)
            mx = charts.to_ts(months)
            # Half a bar-group of slack at each end so the outermost bars are
            # not clipped by the axis they sit against.
            pad = 86400.0 * 16
            charts.lock_view(p, float(mx[0]) - pad, float(mx[-1]) + pad,
                             [mc["income"].values, mc["spending"].values],
                             include_y=[0.0],
                             initial_days=charts.HISTORY_INITIAL_DAYS + 30,
                             x_data=mx, zoom_y=False, lock_y=True)
            charts.attach_readout(
                p, mx, [("Income", theme.ACCENT, mc["income"].values),
                        ("Spending", theme.RED, mc["spending"].values)],
                label=lambda ts: pd.Timestamp(ts, unit="s").strftime("%B %Y"),
                tolerance=86400.0 * 16)
            full = mc[mc["month_start"] < pd.Timestamp.today().normalize().replace(day=1)]
            full = full.tail(3)
            if len(full):
                self.flow_summary = (
                    f"Over the last {len(full)} full month"
                    f"{'s' if len(full) != 1 else ''}, about "
                    f"{fmt_money(float(full['income'].mean()))} came in and "
                    f"{fmt_money(float(full['spending'].mean()))} went out "
                    f"each month.")
        self.plot_flow.setAccessibleDescription(self.flow_summary)

    # ---- spending by category ----------------------------------------------
    def _open_category(self, name: str) -> None:
        self.main.show_page("Transactions")
        page = self.main.current_page()
        fn = getattr(page, "show_category", None)
        if fn is not None:
            fn(name, 90)

    def _draw_categories(self) -> None:
        """Draw as many category bars as the plot is tall enough to label.

        Nine bars in a short plot leave their labels overprinting each other
        or dropped at random, so a short plot shows its biggest few instead.
        """
        p = self.plot_cat
        p.clear()
        cs = self._cats
        self.cat_summary = ""
        if cs is not None and len(cs):
            fit = self._bars_that_fit(len(cs))
            self._cat_fit = fit
            shown = cs.iloc[:fit]
            names = list(shown.index)
            charts.category_bars(p, names, shown.values)
            charts.on_bar_click(p, names, self._open_category)
            p.autoRange()
            self.cat_summary = (
                f"{names[0]} is the biggest category: "
                f"{fmt_money(float(shown.values[0]))} in the last 90 days.")
        p.setAccessibleDescription(self.cat_summary)

    def _bars_that_fit(self, n: int) -> int:
        """How many category rows the plot can label legibly.

        A 12px label needs about 17px of row, plus room for the axis below.
        Fewer rows with every label drawn beats more rows with half of them
        silently dropped; the rest of this page has the whole breakdown.
        """
        return int(min(n, max(3, (self.plot_cat.height() - 36) // 17)))

    def eventFilter(self, obj, ev) -> bool:
        if (obj is self.plot_cat and ev.type() == QEvent.Type.Resize
                and self._cats is not None and len(self._cats)):
            fit = self._bars_that_fit(len(self._cats))
            if fit != self._cat_fit:
                self._draw_categories()
        return super().eventFilter(obj, ev)
