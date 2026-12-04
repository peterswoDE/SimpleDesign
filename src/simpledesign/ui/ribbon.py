"""The command bar above the 3D view, organised like Fusion's toolbar.

* Left: quick access (new, open, save, undo, redo), always visible.
* Tabs for the phases of the work (model, check, view, output); each tab
  shows its commands as large icons with a short name, in titled groups.
* Right: the command search (Ctrl+K), for everything not on the bar.

The full name, the shortcut and a sentence on what the command does are in
the tooltip, as in Fusion or Shapr3D, so the buttons stay short.
"""

from __future__ import annotations

from collections.abc import Iterable
from functools import partial

from PySide6.QtCore import QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QTabBar,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

ICON_SIZE = 24
QUICK_ICON_SIZE = 18
_SETTING = "ribbon/tab"
FLASH_MS = 1500
FLASH_STYLE = (
    "background: palette(highlight); color: palette(highlighted-text); border-radius: 3px;"
)


def _unflash(button: QWidget) -> None:
    if isValid(button):
        button.setStyleSheet("")


class RibbonPage(QWidget):
    """One tab's content: groups of buttons side by side."""

    def __init__(self) -> None:
        super().__init__()
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(4, 0, 4, 0)
        self._layout.setSpacing(6)
        self._layout.addStretch(1)

    def add_group(self, title: str, actions: Iterable[QAction]) -> QToolBar:
        if self._layout.count() > 1:
            line = QFrame()
            line.setFrameShape(QFrame.Shape.VLine)
            line.setFrameShadow(QFrame.Shadow.Sunken)
            self._layout.insertWidget(self._layout.count() - 1, line)
        group = QWidget()
        column = QVBoxLayout(group)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        bar = QToolBar(title)
        bar.setObjectName("ribbon_group")
        bar.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        bar.setStyleSheet("QToolBar { border: none; } QToolButton { padding: 1px 3px; }")
        for action in actions:
            bar.addAction(action)
            button = bar.widgetForAction(action)
            if isinstance(button, QToolButton) and action.menu() is not None:
                button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        column.addWidget(bar)
        label = QLabel(title)
        label.setObjectName("ribbon_group_title")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet("color: gray; font-size: 8pt;")
        column.addWidget(label)
        self._layout.insertWidget(self._layout.count() - 1, group)
        return bar


class Ribbon(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ribbon")
        self.quick = QToolBar(self.tr("Schnellzugriff"))
        self.quick.setIconSize(QSize(QUICK_ICON_SIZE, QUICK_ICON_SIZE))
        self.quick.setStyleSheet("QToolBar { border: none; }")
        self.tabs = QTabBar()
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        self.tabs.setDocumentMode(True)
        self.search = QToolButton()
        self.search.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.search.setAutoRaise(True)
        self.pages = QStackedWidget()

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 4, 0)
        top.setSpacing(8)
        top.addWidget(self.quick)
        top.addWidget(self.tabs)
        top.addStretch(1)
        top.addWidget(self.search)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 2)
        layout.setSpacing(0)
        layout.addLayout(top)
        layout.addWidget(self.pages)
        self.tabs.currentChanged.connect(self.pages.setCurrentIndex)

    def set_search_action(self, action: QAction) -> None:
        self.search.setDefaultAction(action)

    def add_page(self, title: str) -> RibbonPage:
        page = RibbonPage()
        self.pages.addWidget(page)
        self.tabs.addTab(title)
        return page

    def place_of(self, action: QAction) -> tuple[int, QToolBar] | None:
        """The tab index and button group holding ``action``, None if not on the bar."""
        for index in range(self.pages.count()):
            page = self.pages.widget(index)
            if page is None:
                continue
            for bar in page.findChildren(QToolBar):
                if action in bar.actions():
                    return index, bar
        return None

    def location(self, action: QAction) -> str:
        """``"Modell \u203a Einpassen"`` for a command on the bar, else ``""``."""
        place = self.place_of(action)
        if place is None:
            return ""
        index, bar = place
        return f"{self.tabs.tabText(index)} \u203a {bar.windowTitle()}"

    def show_action(self, action: QAction) -> bool:
        """Open the tab with ``action`` and flash its button briefly, so a command
        found by the search is found on the bar next time."""
        place = self.place_of(action)
        if place is None:
            return False
        index, bar = place
        self.tabs.setCurrentIndex(index)
        button = bar.widgetForAction(action)
        if button is not None:
            button.setStyleSheet(FLASH_STYLE)
            QTimer.singleShot(FLASH_MS, partial(_unflash, button))
        return True

    def restore(self) -> None:
        """Open the tab used last; from now on remember the open tab."""
        index = QSettings().value(_SETTING, 0, type=int)
        if isinstance(index, int) and 0 <= index < self.tabs.count():
            self.tabs.setCurrentIndex(index)
        self.tabs.currentChanged.connect(lambda i: QSettings().setValue(_SETTING, i))
