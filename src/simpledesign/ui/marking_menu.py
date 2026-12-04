"""The marking menu: a right click puts eight commands in a ring around the
cursor, as in Fusion. Each direction keeps its command, so the hand learns
the way ("right click, up: repeat"); the full context menu is one slot away.

The ring is a shaped window (a mask, no translucency), so it looks the same
with and without a compositing window manager.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QAction, QKeyEvent, QPainter, QPaintEvent, QPalette, QPen, QRegion
from PySide6.QtWidgets import QToolButton, QWidget

CENTRE = 9  # radius of the dot at the cursor
SLOT_HEIGHT = 28
MIN_WIDTH, MAX_WIDTH = 96, 200
# Compass order, starting at the top, clockwise: N, NE, E, SE, S, SW, W, NW
DIRECTIONS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
# Where a slot sits, relative to the cursor (y down): its vertical centre and
# how far its near edge keeps off the cursor. Right slots start there, left
# slots end there, top and bottom are centred (as in Fusion).
_PLACES = {
    "N": (-76, 0),
    "NE": (-40, 30),
    "E": (0, 42),
    "SE": (40, 30),
    "S": (76, 0),
    "SW": (40, 30),
    "W": (0, 42),
    "NW": (-40, 30),
}
HALF_WIDTH = 42 + MAX_WIDTH + 6
HALF_HEIGHT = 76 + SLOT_HEIGHT // 2 + 6

type Slot = QAction | tuple[QAction, str] | None


def slot_rect(direction: str, width: int, centre: QPoint) -> QRect:
    """The rectangle of a slot of ``width`` around the cursor at ``centre``."""
    dy, gap = _PLACES[direction]
    rect = QRect(0, 0, width, SLOT_HEIGHT)
    y = centre.y() + dy - SLOT_HEIGHT // 2
    if direction.endswith("E"):
        rect.moveTopLeft(QPoint(centre.x() + gap, y))
    elif direction.endswith("W"):
        rect.moveTopLeft(QPoint(centre.x() - gap - width, y))
    else:
        rect.moveTopLeft(QPoint(centre.x() - width // 2, y))
    return rect


class MarkingMenu(QWidget):
    def __init__(
        self,
        slots: Sequence[Slot],
        more: Callable[[], object] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """``slots``: up to eight actions in compass order, each alone or with a
        short label (None: an empty slot). ``more`` opens the full context menu
        (it takes the bottom slot if that is free)."""
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.buttons: dict[str, QToolButton] = {}
        entries: list[Slot] = list(slots)[: len(DIRECTIONS)]
        entries += [None] * (len(DIRECTIONS) - len(entries))
        self.resize(2 * HALF_WIDTH, 2 * HALF_HEIGHT)
        self.centre = QPoint(HALF_WIDTH, HALF_HEIGHT)
        self.more_button: QToolButton | None = None
        for direction, entry in zip(DIRECTIONS, entries, strict=True):
            button: QToolButton | None = None
            if entry is not None:
                action, label = entry if isinstance(entry, tuple) else (entry, "")
                button = self._button(label or action.iconText() or action.text())
                button.setIcon(action.icon())
                button.setToolTip(action.toolTip())
                button.setEnabled(action.isEnabled())
                button.clicked.connect(lambda _checked=False, a=action: self._run(a))
            elif direction == "S" and more is not None:
                button = self.more_button = self._button(self.tr("Weitere …"))
                button.setToolTip(self.tr("Das vollständige Kontextmenü"))
                button.clicked.connect(lambda: self._more(more))
            if button is None:
                continue
            width = max(MIN_WIDTH, min(MAX_WIDTH, button.sizeHint().width()))
            button.setGeometry(slot_rect(direction, width, self.centre))
            self.buttons[direction] = button
        region = QRegion(
            QRect(self.centre - QPoint(CENTRE, CENTRE), QSize(2 * CENTRE, 2 * CENTRE)),
            QRegion.RegionType.Ellipse,
        )
        for button in self.buttons.values():
            region = region.united(QRegion(button.geometry()))
        self.setMask(region)

    def _button(self, text: str) -> QToolButton:
        button = QToolButton(self)
        button.setText(text.replace("&", "").strip())
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setAutoRaise(False)
        button.setStyleSheet(
            "QToolButton { background: palette(base); border: 1px solid palette(mid);"
            " border-radius: 4px; padding: 2px 6px; text-align: left; }"
            " QToolButton:hover { background: palette(highlight);"
            " color: palette(highlighted-text); }"
            " QToolButton:disabled { color: palette(placeholder-text); }"
        )
        return button

    def popup_at(self, global_pos: QPoint) -> None:
        self.move(global_pos - self.centre)
        self.show()

    def _run(self, action: QAction) -> None:
        self.close()
        action.trigger()

    def _more(self, more: Callable[[], object]) -> None:
        self.close()
        more()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(self.palette().color(QPalette.ColorRole.Highlight), 2))
        painter.setBrush(self.palette().color(QPalette.ColorRole.Base))
        painter.drawEllipse(self.centre, CENTRE - 1, CENTRE - 1)
        painter.end()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """The number keys as on the numpad pick a slot: 8 up, 6 right, 2 down …"""
        compass = {
            "8": "N",
            "9": "NE",
            "6": "E",
            "3": "SE",
            "2": "S",
            "1": "SW",
            "4": "W",
            "7": "NW",
        }
        direction = compass.get(event.text())
        button = self.buttons.get(direction) if direction else None
        if button is not None and button.isEnabled():
            button.click()
            return
        super().keyPressEvent(event)
