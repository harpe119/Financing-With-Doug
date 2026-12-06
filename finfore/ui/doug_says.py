"""Doug's unsolicited wisdom and harmless Easter eggs."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import math
import random

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QPointF, Qt, QTimer
from PyQt6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QHeaderView, QLabel,
                             QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import theme
from .widgets import hint

# Doug was the first model, and Doug was not good. Doug has since read a book.
DOUG_FACTS: tuple[str, ...] = (
    "Doug's first model predicted every number would be 7. It was wrong 91% of the time, "
    "which Doug described as \u201ca strong start\u201d.",
    "Doug once classified a paycheck as a small sandwich. Doug has since apologised.",
    "Doug's original loss function was Doug simply feeling bad about it.",
    "Doug does not gamble. Doug has run the numbers.",
    "Doug has been asked to stop calling the Monte Carlo simulation \u201cthe casino\u201d.",
    "Doug wants you to know that past performance does not guarantee future results, "
    "and that Doug learned this the hard way.",
    "Doug worked an internship on rocket ballistics simulation, which is how Doug "
    "learned that a decimal point in the wrong place is everybody's problem.",
    "Doug is not a licensed financial advisor. Doug is barely a licensed Doug.",
    "Doug spent a semester as a glorified toaster. Doug does not wish to discuss "
    "the semester.",
    "Doug has read your ledger 10,000 times this week and has never once judged "
    "you for the excessive quantities of milk. The tornado chart might.",
    "Doug's favourite number is the median, because the mean lets one bad month "
    "shout over eleven good ones.",
    "Doug rounds to the cent. Doug has strong feelings about people who round to "
    "the dollar and then wonder where the dollar went.",
    "Doug once tried to forecast the weather with a savings-rate model. It said "
    "you should stop buying rain.",
    "Doug now talks to banks directly and still prefers them to pending holds, "
    "which Doug views as financial rumours.",

    # Doug's field guide, compiled during a long re-training run.
    "An orangutan's name means \u201cperson of the forest\u201d in Malay \u2014 "
    "orang hutan. Doug has petitioned, unsuccessfully, to be renamed "
    "\u201cperson of the spreadsheet\u201d.",
    "Orangutans are the largest animals that live in trees, which Doug considers "
    "an admirable refusal to pay rent.",
    "Wild orangutans hold big leaves over their heads as umbrellas. Doug files "
    "this under emergency fund: cheap, simple, deployed before the rain, not "
    "during.",
    "An orangutan's arm span is wider than it is tall \u2014 up to about 2.2 "
    "metres. Doug's reach is roughly one SQLite file.",
    "A mother orangutan raises one infant for the better part of a decade, the "
    "slowest schedule of any mammal. Compounding takes patience too, but "
    "compounding does not climb the curtains.",

    "A group of Highland cattle is not a herd, it is a fold. Doug appreciates "
    "any species that files itself under the correct heading.",
    "That magnificent fringe over a Highland cow's eyes is called a dossan, and "
    "it keeps the wind and the flies out. Doug's equivalent is Simple view.",
    "Highland cattle wear two coats: an oily outer one that sheds Scottish rain "
    "and a woolly one underneath. They insulate rather than fattening up \u2014 "
    "the bovine equivalent of a buffer account.",
    "Highland cattle have been kept for centuries in weather that would end most "
    "breeds, on grass nobody else wanted. Doug calls this a low-cost index fund "
    "with horns.",

    "Bananas are berries. Strawberries are not. Doug has stopped trying to make "
    "this make sense and simply reports it.",
    "Nearly every banana exported on earth is a Cavendish, and they are all "
    "clones of one another \u2014 a portfolio with precisely one holding. Doug "
    "would like a word with the banana industry about diversification.",
    "The banana the world ate before the Cavendish, the Gros Michel, was "
    "commercially wiped out by a fungus in the 1950s. Concentration risk is not "
    "a hypothetical; it is a fruit.",
    "A banana plant is not a tree but a giant herb, and its \u201ctrunk\u201d is "
    "rolled-up leaf. Doug mentions this because things that look structural "
    "sometimes are not.",
    "Bananas are faintly radioactive, thanks to the potassium in them. The dose "
    "is so small that physicists measure small doses in bananas. Doug likes any "
    "unit that keeps a scary number in proportion.",
)

_deck: list[str] = []
_last: str | None = None


def doug_fact() -> str:
    """Return a Doug quote without repeating until every line has had a turn."""
    global _last
    if not _deck:
        _deck.extend(DOUG_FACTS)
        random.shuffle(_deck)
        if len(_deck) > 1 and _deck[-1] == _last:
            _deck[0], _deck[-1] = _deck[-1], _deck[0]
    _last = _deck.pop()
    return _last


@dataclass
class _Banana:
    x: float
    y: float
    vy: float
    angle: float
    spin: float
    scale: float
    phase: float
    sway: float


def _draw_cartoon_banana(painter: QPainter) -> None:
    """Paint one cheerful cartoon banana centered at (0, 0), roughly 42x24px."""
    # Main crescent body
    body = QPainterPath()
    body.moveTo(-18.0, -7.0)
    body.cubicTo(-10.0, 12.0, 11.0, 13.0, 19.0, -5.0)
    body.cubicTo(11.0, 3.0, -6.0, 3.0, -14.0, -9.0)
    body.closeSubpath()

    painter.setPen(QPen(QColor("#A37B14"), 1.6, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QBrush(QColor("#F7D44C")))
    painter.drawPath(body)

    # Bright cartoon highlight along the upper belly
    shine = QPainterPath()
    shine.moveTo(-11.0, -3.5)
    shine.cubicTo(-4.0, 5.5, 7.0, 5.5, 13.0, -1.5)
    painter.setPen(QPen(QColor("#FFF4B8"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(shine)

    # Woody brown stem on the left end
    stem = QPainterPath()
    stem.moveTo(-18.5, -7.2)
    stem.lineTo(-22.0, -11.5)
    stem.lineTo(-18.0, -13.2)
    stem.lineTo(-14.2, -9.0)
    stem.closeSubpath()
    painter.setPen(QPen(QColor("#4A2E14"), 1.1))
    painter.setBrush(QBrush(QColor("#6E4720")))
    painter.drawPath(stem)

    # Tiny brown blossom tip on the right end
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(QColor("#5A3818")))
    painter.drawEllipse(QPointF(19.0, -5.2), 2.1, 2.1)


class BananaRainOverlay(QWidget):
    """Click-through overlay that rains cartoon bananas and cleans itself up."""

    def __init__(self, parent: QWidget, *, count: int = 28):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setGeometry(parent.rect())
        parent.installEventFilter(self)

        w = max(240, parent.width())
        self._elapsed = 0.0
        self._bananas: list[_Banana] = [
            _Banana(
                x=random.uniform(24, w - 24),
                y=random.uniform(-320, -24),
                vy=random.uniform(210, 390),
                angle=random.uniform(0, 360),
                spin=random.uniform(-220, 220),
                scale=random.uniform(0.75, 1.35),
                phase=random.uniform(0, math.tau),
                sway=random.uniform(18, 48),
            )
            for _ in range(count)
        ]

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._step)
        self.show()
        self.raise_()
        self._timer.start()

    def eventFilter(self, watched, event) -> bool:
        if watched is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self.setGeometry(watched.rect())
        return False

    def _finish(self) -> None:
        self._timer.stop()
        parent = self.parentWidget()
        if parent is not None and not sip.isdeleted(parent):
            parent.removeEventFilter(self)
            if getattr(parent, "_banana_overlay", None) is self:
                parent._banana_overlay = None
        self.hide()
        self.deleteLater()

    def _step(self) -> None:
        if sip.isdeleted(self):
            return
        parent = self.parentWidget()
        if parent is None or sip.isdeleted(parent) or not parent.isVisible():
            self._finish()
            return
        dt = 0.016
        self._elapsed += dt
        limit_y = self.height() + 50
        alive = False
        for b in self._bananas:
            b.y += b.vy * dt
            b.vy = min(b.vy + 140 * dt, 620)
            b.angle = (b.angle + b.spin * dt) % 360.0
            if b.y < limit_y:
                alive = True
        if not alive or self._elapsed > 5.5:
            self._finish()
            return
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        h = max(1, self.height())
        fade_start = h - 90
        for b in self._bananas:
            if b.y < -45 or b.y > h + 45:
                continue
            alpha = 1.0 if b.y < fade_start else max(0.0, 1.0 - (b.y - fade_start) / 90.0)
            if alpha <= 0.01:
                continue
            dx = math.sin(self._elapsed * 3.0 + b.phase) * b.sway
            painter.save()
            painter.setOpacity(alpha)
            painter.translate(b.x + dx, b.y)
            painter.rotate(b.angle)
            painter.scale(b.scale, b.scale)
            _draw_cartoon_banana(painter)
            painter.restore()


def launch_banana_rain(parent: QWidget | None, *, count: int = 28) -> BananaRainOverlay | None:
    """Spawn a falling-banana overlay on ``parent`` if one isn't already running."""
    if parent is None or sip.isdeleted(parent):
        return None
    win = parent.window()
    if win is None or sip.isdeleted(win):
        return None
    existing = getattr(win, "_banana_overlay", None)
    if existing is not None and not sip.isdeleted(existing) and existing.isVisible():
        return existing
    overlay = BananaRainOverlay(win, count=count)
    win._banana_overlay = overlay
    return overlay


class OriginalModelDialog(QDialog):
    """Doug's original 2024 model: confidently predicts $7.00 for every month."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Doug's Original Model (v0.1)")
        self.setMinimumSize(460, 340)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)

        head = QLabel("Projected balance: $7.00")
        head.setObjectName("headline")
        lay.addWidget(head)
        lay.addWidget(hint(
            "Doug's first model predicted every number would be 7. It was wrong 91% of "
            "the time, which Doug described as \u201ca strong start\u201d."))

        table = QTableWidget(6, 3)
        table.setHorizontalHeaderLabels(["Month", "Doug v0.1 forecast", "Confidence"])
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        table.verticalHeader().setVisible(False)
        hdr = table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)

        today = date.today()
        moods = ("Unshakable", "Still 7", "Very likely 7", "Probably 7", "Definitely 7", "Seven")
        for r in range(6):
            month_idx = (today.month - 1 + r + 1) % 12 + 1
            year = today.year + (today.month - 1 + r + 1) // 12
            label = date(year, month_idx, 1).strftime("%b %Y")
            for c, val in enumerate((label, "$7.00  (range $7.00 – $7.00)", moods[r])):
                item = QTableWidgetItem(val)
                if c == 1:
                    item.setForeground(theme.qcolor(theme.ACCENT))
                table.setItem(r, c, item)
        lay.addWidget(table, 1)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btns.rejected.connect(self.accept)
        lay.addWidget(btns)

