"""Clippy Doug — an animated cartoon orangutan in thick glasses."""
from __future__ import annotations

import math
import random

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (QBrush, QColor, QCursor, QPainter, QPainterPath, QPen,
                         QPolygonF)
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMenu, QPushButton,
                             QVBoxLayout, QWidget)

from . import theme
from .doug_says import doug_fact, launch_banana_rain


_PAGE_QUIPS: dict[str, tuple[str, ...]] = {
    "Overview": (
        "It looks like you're checking your net worth. Tip: triple-click it if you prefer your wealth measured in bananas.",
        "It looks like you're on Overview. Everything here stays right on your computer — Doug's reach is roughly one SQLite file.",
    ),
    "Spending": (
        "It looks like you're inspecting your spending. Doug has read your ledger 10,000 times and promises not to judge the milk budget.",
        "It looks like you're reviewing spending categories. Orangutans never pay rent, which Doug considers an aggressive budget optimization.",
    ),
    "Balances": (
        "It looks like you're checking account balances. Doug calculates cash from posted transactions — pending holds are merely financial rumours.",
        "It looks like you're reconciling balances. Doug rounds to the cent and has strong feelings about missing pennies.",
    ),
    "Transactions": (
        "It looks like you're browsing the ledger. Press Enter on any row to categorize it while Doug supervises.",
    ),
    "Calendar": (
        "It looks like you're checking upcoming bills. Orangutans live in trees and avoid rent entirely, though Doug acknowledges this is niche advice.",
    ),
    "Detected bills and pay": (
        "It looks like you're reviewing recurring patterns. Doug spots repeating bills automatically — and occasionally your favorite coffee shop.",
    ),
    "Goals": (
        "It looks like you're planning savings goals. Wild orangutans hold big leaves over their heads as umbrellas — a classic emergency fund.",
    ),
    "Monthly budget": (
        "It looks like you're tuning your monthly budget. Doug's favourite number is the median, because one bad month shouldn't shout over eleven good ones.",
    ),
    "Projection": (
        "It looks like you're running a Monte Carlo forecast. Doug has been asked to stop calling it \u201cthe casino\u201d.",
        "It looks like you're projecting the future. Remember: Doug's 2024 model predicted $7.00 for every month, so we've come a long way.",
    ),
    "Track record": (
        "It looks like you're checking Doug's accuracy. Doug's original loss function was simply feeling bad about it.",
    ),
}


class _OrangutanAvatar(QWidget):
    """Cartoon orangutan wearing comically thick round brown spectacles."""

    clicked = pyqtSignal()
    hideRequested = pyqtSignal()
    bananaRequested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(88, 92)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Doug — click for advice, drag to move, right-click to hide")
        self.setAccessibleName("Doug the orangutan assistant")
        self._phase = 0.0
        self._hop = 0.0
        self._blink = 0.0
        self._next_blink = random.uniform(2.5, 5.0)
        self._talking = 0.0
        self._look_x = 0.0
        self._look_y = 0.0
        self._drag_origin: QPoint | None = None
        self._dragged = False

    def poke(self, *, talk: bool = True) -> None:
        self._hop = 1.0
        if talk:
            self._talking = 1.4
        self.update()

    def tick(self, dt: float) -> None:
        self._phase += dt * 2.6
        if self._hop > 0:
            self._hop = max(0.0, self._hop - dt * 3.4)
        if self._talking > 0:
            self._talking = max(0.0, self._talking - dt)
        self._next_blink -= dt
        if self._next_blink <= 0:
            self._blink = 0.16
            self._next_blink = random.uniform(2.8, 5.8)
        elif self._blink > 0:
            self._blink = max(0.0, self._blink - dt)

        # Gently glance toward the cursor without jitter.
        center = self.mapToGlobal(QPoint(self.width() // 2, int(self.height() * 0.48)))
        cursor = QCursor.pos()
        dx, dy = cursor.x() - center.x(), cursor.y() - center.y()
        dist = math.hypot(dx, dy)
        if dist > 4:
            tx = max(-1.0, min(1.0, dx / 180.0))
            ty = max(-1.0, min(1.0, dy / 180.0))
        else:
            tx, ty = 0.0, 0.0
        self._look_x += (tx - self._look_x) * min(1.0, dt * 8.0)
        self._look_y += (ty - self._look_y) * min(1.0, dt * 8.0)
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = event.globalPosition().toPoint()
            self._dragged = False
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton:
            menu = QMenu(self)
            menu.addAction("Ask Doug something", self.clicked.emit)
            menu.addAction("Rain bananas", self.bananaRequested.emit)
            menu.addSeparator()
            menu.addAction("Hide Doug assistant", self.hideRequested.emit)
            menu.exec(event.globalPosition().toPoint())
            menu.deleteLater()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_origin is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            now = event.globalPosition().toPoint()
            delta = now - self._drag_origin
            if not self._dragged and delta.manhattanLength() > 4:
                self._dragged = True
            if self._dragged:
                host = self.parentWidget()
                if host is not None and hasattr(host, "move_by"):
                    host.move_by(delta)
                self._drag_origin = now
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._drag_origin is not None:
            was_drag = self._dragged
            self._drag_origin = None
            self._dragged = False
            if not was_drag:
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        bob = math.sin(self._phase) * 1.8 - math.sin(self._hop * math.pi) * 8.0
        p.translate(44.0, 50.0 + bob)

        # Subtle ground shadow
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(0, 0, 0, 45)))
        p.drawEllipse(QPointF(0, 36 - bob * 0.4), 24, 5)

        # Shoulders: pale-blue nerd button-down + tiny pocket protector!
        shirt = QPainterPath()
        shirt.moveTo(-22, 34)
        shirt.quadTo(-20, 19, -9, 17)
        shirt.lineTo(9, 17)
        shirt.quadTo(20, 19, 22, 34)
        shirt.closeSubpath()
        p.setPen(QPen(QColor("#3E627A"), 1.3))
        p.setBrush(QBrush(QColor("#A7D0EB")))
        p.drawPath(shirt)

        # Little pocket protector & two pens on the right chest
        p.setPen(QPen(QColor("#4C6678"), 1.0))
        p.setBrush(QBrush(QColor("#EDF5FA")))
        p.drawRoundedRect(QRectF(6, 24, 9, 8), 1.5, 1.5)
        p.setPen(QPen(QColor("#E05A47"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(8.5, 24), QPointF(8.0, 20.5))
        p.setPen(QPen(QColor("#2A7D66"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(12.0, 24), QPointF(12.5, 20.8))

        # Ears behind the shaggy head
        fur_dark = QColor("#8B370C")
        fur_main = QColor("#D15B1D")
        fur_hi = QColor("#E67935")
        skin = QColor("#E8B788")
        skin_shade = QColor("#CF9664")

        p.setPen(QPen(fur_dark, 1.4))
        p.setBrush(QBrush(skin_shade))
        p.drawEllipse(QPointF(-27, -2), 6.5, 8.0)
        p.drawEllipse(QPointF(27, -2), 6.5, 8.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor("#B87D4E")))
        p.drawEllipse(QPointF(-26.5, -2), 3.0, 4.5)
        p.drawEllipse(QPointF(26.5, -2), 3.0, 4.5)

        # Shaggy orangutan head + cheek flanges
        head = QPainterPath()
        head.moveTo(-24, -12)
        head.cubicTo(-30, -2, -31, 13, -18, 21)
        head.cubicTo(-8, 26, 8, 26, 18, 21)
        head.cubicTo(31, 13, 30, -2, 24, -12)
        head.cubicTo(20, -27, 8, -32, 0, -31)
        head.cubicTo(-8, -32, -20, -27, -24, -12)
        head.closeSubpath()
        p.setPen(QPen(fur_dark, 1.6))
        p.setBrush(QBrush(fur_main))
        p.drawPath(head)

        # Fluffy crown hair tufts on top of Doug's head
        tufts = QPainterPath()
        tufts.moveTo(-10, -29)
        tufts.quadTo(-6, -39, -1, -31)
        tufts.quadTo(3, -41, 7, -30)
        tufts.quadTo(14, -36, 13, -26)
        p.setPen(QPen(fur_dark, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(QBrush(fur_hi))
        p.drawPath(tufts)

        # Warm orangutan face / muzzle oval
        p.setPen(QPen(skin_shade, 1.1))
        p.setBrush(QBrush(skin))
        p.drawEllipse(QPointF(0, 6), 18.5, 16.0)
        p.drawEllipse(QPointF(0, -5), 17.5, 11.0)

        # Cute nose + nostrils
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor("#A36B42")))
        p.drawEllipse(QPointF(-2.8, 5.5), 1.8, 1.3)
        p.drawEllipse(QPointF(2.8, 5.5), 1.8, 1.3)

        # Solemnly pursed Doug mouth (or tiny talking 'o' when speaking)
        if self._talking > 0 and int(self._talking * 8) % 2 == 0:
            p.setPen(QPen(QColor("#6B3B1E"), 1.3))
            p.setBrush(QBrush(QColor("#8C4332")))
            p.drawEllipse(QPointF(0, 13.5), 3.4, 2.8)
        else:
            mouth = QPainterPath()
            mouth.moveTo(-6.5, 13.0)
            mouth.quadTo(0.0, 15.2, 6.5, 12.6)
            p.setPen(QPen(QColor("#6B3B1E"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(mouth)

        # Raised earnest eyebrows peeking above the huge glasses
        p.setPen(QPen(fur_dark, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(-20, -24, 15, 8), 25 * 16, 130 * 16)
        p.drawArc(QRectF(5, -24, 15, 8), 25 * 16, 130 * 16)

        # BIG THICK ROUND BROWN GLASSES!
        lens_r = 12.2
        left_c = QPointF(-12.5, -5.5)
        right_c = QPointF(12.5, -5.5)

        # Thick tinted glass lenses
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(232, 248, 255, 225)))
        p.drawEllipse(left_c, lens_r, lens_r)
        p.drawEllipse(right_c, lens_r, lens_r)

        # Magnified cartoon eyes behind the thick lenses
        if self._blink > 0:
            p.setPen(QPen(QColor("#3A2210"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(left_c.x() - 6.5, left_c.y()), QPointF(left_c.x() + 6.5, left_c.y()))
            p.drawLine(QPointF(right_c.x() - 6.5, right_c.y()), QPointF(right_c.x() + 6.5, right_c.y()))
        else:
            ox, oy = self._look_x * 3.8, self._look_y * 3.0
            for c in (left_c, right_c):
                # Big white sclera magnified by lenses
                p.setPen(QPen(QColor("#8C6A4A"), 0.8))
                p.setBrush(QBrush(QColor("#FFFFFF")))
                p.drawEllipse(c, 8.2, 8.2)
                # Warm brown iris
                iris = QPointF(c.x() + ox, c.y() + oy)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(QColor("#5C3418")))
                p.drawEllipse(iris, 4.9, 4.9)
                # Dark pupil
                p.setBrush(QBrush(QColor("#140B05")))
                p.drawEllipse(iris, 2.7, 2.7)
                # Bright specular catchlight
                p.setBrush(QBrush(QColor("#FFFFFF")))
                p.drawEllipse(QPointF(iris.x() - 1.7, iris.y() - 1.8), 1.5, 1.5)

        # Glossy diagonal glass sheen
        p.setPen(QPen(QColor(255, 255, 255, 165), 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for c in (left_c, right_c):
            p.drawLine(QPointF(c.x() - 6.5, c.y() - 6.0), QPointF(c.x() - 2.5, c.y() - 8.5))

        # Chunky dark-brown spectacle rims & bridge
        frame = QPen(QColor("#43240F"), 3.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(frame)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(left_c, lens_r, lens_r)
        p.drawEllipse(right_c, lens_r, lens_r)
        # Inner tortoise highlight rim
        p.setPen(QPen(QColor("#784421"), 1.2))
        p.drawEllipse(left_c, lens_r - 1.2, lens_r - 1.2)
        p.drawEllipse(right_c, lens_r - 1.2, lens_r - 1.2)
        # Bridge & temple arms
        p.setPen(frame)
        p.drawLine(QPointF(-1.5, -5.5), QPointF(1.5, -5.5))
        p.drawLine(QPointF(-24.5, -6.5), QPointF(-28.0, -5.0))
        p.drawLine(QPointF(24.5, -6.5), QPointF(28.0, -5.0))


class _SpeechBubble(QFrame):
    """Clippy-style speech bubble sitting above Orangutan Doug."""

    nextRequested = pyqtSignal()
    closeRequested = pyqtSignal()
    hideRequested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("dougBubble")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMaximumWidth(292)
        self.setMinimumWidth(220)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 16)
        lay.setSpacing(8)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.heading = QLabel("Doug")
        self.heading.setObjectName("cardTitle")
        top.addWidget(self.heading)
        top.addStretch(1)
        close_btn = QPushButton("×")
        close_btn.setObjectName("small")
        close_btn.setFixedSize(22, 22)
        close_btn.setToolTip("Close bubble")
        close_btn.clicked.connect(self.closeRequested.emit)
        top.addWidget(close_btn)
        lay.addLayout(top)

        self.body = QLabel("")
        self.body.setWordWrap(True)
        self.body.setTextFormat(Qt.TextFormat.PlainText)
        lay.addWidget(self.body)

        foot = QHBoxLayout()
        foot.setContentsMargins(0, 0, 0, 0)
        foot.setSpacing(6)
        self.next_btn = QPushButton("Next")
        self.next_btn.setObjectName("small")
        self.next_btn.clicked.connect(self.nextRequested.emit)
        foot.addWidget(self.next_btn)
        foot.addStretch(1)
        self.hide_btn = QPushButton("Hide Doug")
        self.hide_btn.setObjectName("link")
        self.hide_btn.clicked.connect(self.hideRequested.emit)
        foot.addWidget(self.hide_btn)
        lay.addLayout(foot)

    def set_text(self, text: str) -> None:
        self.body.setText(text)
        self.adjustSize()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 10.0)
        tail_x = min(self.width() - 28.0, max(28.0, self.width() - 42.0))

        path = QPainterPath()
        path.addRoundedRect(rect, 10.0, 10.0)
        tail = QPolygonF([
            QPointF(tail_x - 8.0, rect.bottom() - 1.0),
            QPointF(tail_x + 8.0, rect.bottom() - 1.0),
            QPointF(tail_x + 2.0, self.height() - 1.0),
        ])
        tail_path = QPainterPath()
        tail_path.addPolygon(tail)
        shape = path.united(tail_path)

        p.setPen(QPen(theme.qcolor(theme.ACCENT), 1.4))
        p.setBrush(QBrush(theme.qcolor(theme.SURFACE)))
        p.drawPath(shape)


class DougClippy(QWidget):
    """Floating Clippy-style Orangutan Doug anchored inside MainWindow."""

    dismissed = pyqtSignal()

    def __init__(self, main_window: QWidget):
        super().__init__(main_window)
        self.main = main_window
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._offset: QPoint | None = None
        self._page_label = "Overview"
        self._said_page: set[str] = set()

        self.bubble = _SpeechBubble(self)
        self.bubble.nextRequested.connect(self.say_something)
        self.bubble.closeRequested.connect(self.hide_bubble)
        self.bubble.hideRequested.connect(self._hide_assistant)

        self.avatar = _OrangutanAvatar(self)
        self.avatar.clicked.connect(self.say_something)
        self.avatar.hideRequested.connect(self._hide_assistant)
        self.avatar.bananaRequested.connect(lambda: launch_banana_rain(self.main))

        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._on_tick)

        main_window.installEventFilter(self)
        self.hide()

    def _on_tick(self) -> None:
        if sip.isdeleted(self) or not self.isVisible():
            self._timer.stop()
            return
        self.avatar.tick(0.04)

    def _hide_assistant(self) -> None:
        self.set_active(False)
        self.dismissed.emit()

    def set_active(self, active: bool, *, greet: bool = True) -> None:
        if not active:
            self._timer.stop()
            self.hide()
            return
        self.show()
        self.raise_()
        if not self._timer.isActive():
            self._timer.start()
        if greet:
            self.say(
                "It looks like you're trying to manage your finances! "
                "Would you like an orangutan in thick glasses to supervise?"
            )
        else:
            self._reposition()

    def hide_bubble(self) -> None:
        self.bubble.hide()
        self._reposition()

    def say(self, text: str) -> None:
        self.bubble.set_text(text)
        self.bubble.show()
        self.avatar.poke(talk=True)
        self._reposition()
        self.raise_()
        if "banana" in text.casefold():
            launch_banana_rain(self.main)

    def say_something(self) -> None:
        """Speak either a page-relevant quip or a random Doug fact."""
        if self._page_label not in self._said_page:
            quip = self._context_quip(self._page_label)
            if quip:
                self._said_page.add(self._page_label)
                self.say(quip)
                return
        self.say(doug_fact())

    def on_page_changed(self, page_label: str) -> None:
        self._page_label = page_label
        if not self.isVisible() or not self.bubble.isVisible():
            return
        if page_label in self._said_page:
            return
        quip = self._context_quip(page_label)
        if quip:
            self._said_page.add(page_label)
            self.say(quip)

    def _context_quip(self, page_label: str) -> str | None:
        if page_label == "Transactions":
            try:
                from ..category_review import needs_attention
                df = self.main.store.transactions()
                n = int(needs_attention(df).sum()) if not df.empty else 0
                if n > 0:
                    return (
                        f"It looks like you have {n} transaction{'s' if n != 1 else ''} "
                        "needing a look. Would you like me to stare nervously while you categorize them?"
                    )
                if not df.empty:
                    return "0 transactions needing review. Doug is quietly impressed and slightly suspicious."
            except Exception:
                pass
        lines = _PAGE_QUIPS.get(page_label)
        return random.choice(lines) if lines else None

    def move_by(self, delta: QPoint) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        if self._offset is None:
            self._offset = self.pos()
        self._offset = self._clamp_pos(self._offset + delta)
        self.move(self._offset)

    def _clamp_pos(self, pos: QPoint) -> QPoint:
        parent = self.parentWidget()
        if parent is None:
            return pos
        margin = 10
        status_h = parent.statusBar().height() if hasattr(parent, "statusBar") and parent.statusBar() else 24
        max_x = max(margin, parent.width() - self.width() - margin)
        max_y = max(margin, parent.height() - self.height() - status_h - 6)
        return QPoint(max(margin, min(pos.x(), max_x)), max(margin, min(pos.y(), max_y)))

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None or sip.isdeleted(parent):
            return
        old_bottom_right = QPoint(self.x() + self.width(), self.y() + self.height())
        if self.bubble.isVisible():
            self.bubble.setMinimumSize(220, 0)
            self.bubble.setMaximumSize(292, 16777215)
            self.bubble.layout().activate()
            bw = min(292, max(220, self.bubble.sizeHint().width()))
            bh = self.bubble.heightForWidth(bw) if self.bubble.hasHeightForWidth() else self.bubble.sizeHint().height()
            bh = max(bh, self.bubble.sizeHint().height())
            self.bubble.setFixedSize(bw, bh)
            w = max(bw, self.avatar.width())
            h = bh + 2 + self.avatar.height()
            self.setFixedSize(w, h)
            self.bubble.move(w - bw, 0)
            self.avatar.move(w - self.avatar.width(), bh + 2)
        else:
            self.setFixedSize(self.avatar.width(), self.avatar.height())
            self.avatar.move(0, 0)

        if self._offset is None:
            status_h = parent.statusBar().height() if hasattr(parent, "statusBar") and parent.statusBar() else 24
            pos = QPoint(parent.width() - self.width() - 16,
                         parent.height() - self.height() - status_h - 8)
            self.move(self._clamp_pos(pos))
        else:
            # Anchor the bottom-right corner so growing/shrinking the bubble keeps Doug in place!
            new_pos = QPoint(old_bottom_right.x() - self.width(), old_bottom_right.y() - self.height())
            self._offset = self._clamp_pos(new_pos)
            self.move(self._offset)

    def eventFilter(self, watched, event) -> bool:
        if watched is self.parentWidget() and event.type() == QEvent.Type.Resize and self.isVisible():
            self._reposition()
        return False

    def shutdown(self) -> None:
        self._timer.stop()
        parent = self.parentWidget()
        if parent is not None and not sip.isdeleted(parent):
            parent.removeEventFilter(self)
