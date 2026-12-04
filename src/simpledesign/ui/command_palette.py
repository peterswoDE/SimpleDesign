"""Command search (Strg+K): type a few letters, Enter runs the command.

Like the command search of Fusion ("S") or the command palettes of modern
editors: every command of the menus can be found by its name, its menu or
words of its tooltip, without knowing where it lives. Umlauts and case do not
matter ("tur" finds "Tür"); the last used commands come first.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QAction, QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMenuBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from simpledesign.ui.shortcut_labels import shortcut_text

RECENT_KEY = "commands/recent"
RECENT_COUNT = 8
MAX_RESULTS = 60
_TIP = "_shortcut_label_tip"  # the tooltip without the shortcut (shortcut_labels)
COL_NAME, COL_PATH, COL_KEYS = range(3)


def fold(text: str) -> str:
    """Lower case without accents and menu ampersands: "&Tür…" -> "tur…"."""
    text = text.replace("&&", "\0").replace("&", "").replace("\0", "&")
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c)).replace("ß", "ss")


def clean_text(action: QAction) -> str:
    text = action.text().replace("&&", "\0").replace("&", "").replace("\0", "&")
    return text.removesuffix("…").removesuffix("...").strip()


@dataclass(slots=True)
class Command:
    action: QAction
    name: str
    path: str  # menu path, e.g. "Einfügen"
    tip: str
    bar: str = ""  # place on the command bar, e.g. "Modell > Einpassen"

    @property
    def key(self) -> str:
        return f"{self.path}/{self.name}"

    def score(self, words: list[str]) -> int | None:
        """Higher is better; None: does not match all words."""
        name, rest = fold(self.name), fold(f"{self.path} {self.bar} {self.tip}")
        score = 0
        for word in words:
            if name.startswith(word):
                score += 30
            elif any(part.startswith(word) for part in name.split()):
                score += 20
            elif word in name:
                score += 10
            elif any(part.startswith(word) for part in rest.split()):
                score += 2  # tooltip words: only from their start ("tür" ≠ "Kontur")
            else:
                return None
        return score


def collect_commands(
    menu_bar: QMenuBar,
    extra: Iterable[QAction] = (),
    locate: Callable[[QAction], str] = lambda _action: "",
) -> list[Command]:
    """All commands of the menu bar (submenus included), each once.

    ``locate`` names where a command sits on the command bar."""
    commands: list[Command] = []
    seen: set[int] = set()

    def visit(menu: QMenu, path: str) -> None:
        for action in menu.actions():
            if action.isSeparator():
                continue
            sub = action.menu()
            title = clean_text(action)
            if isinstance(sub, QMenu):
                visit(sub, f"{path} \u203a {title}" if path else title)
                continue
            if id(action) in seen or not title:
                continue
            seen.add(id(action))
            tip = action.property(_TIP)
            tip_text = str(tip) if tip is not None else action.toolTip()
            tip_text = "" if tip_text == title else tip_text
            commands.append(Command(action, title, path, tip_text, locate(action)))

    for action in menu_bar.actions():
        menu = action.menu()
        if isinstance(menu, QMenu):
            visit(menu, clean_text(action))
    for action in extra:
        if id(action) not in seen:
            seen.add(id(action))
            commands.append(
                Command(action, clean_text(action), "", action.toolTip(), locate(action))
            )
    return commands


def recent_commands() -> list[str]:
    value = QSettings().value(RECENT_KEY, [])
    if isinstance(value, str):  # QSettings returns a single entry as a string
        return [value]
    return [str(v) for v in value] if isinstance(value, list) else []


def remember_command(command: Command) -> None:
    recent = [command.key, *(k for k in recent_commands() if k != command.key)]
    QSettings().setValue(RECENT_KEY, recent[:RECENT_COUNT])


def search(commands: list[Command], query: str) -> list[Command]:
    """Matching commands, best first; without a query the recent ones first."""
    words = fold(query).split()
    recent = {key: i for i, key in enumerate(recent_commands())}
    if not words:
        first = sorted((c for c in commands if c.key in recent), key=lambda c: recent[c.key])
        return first + [c for c in commands if c.key not in recent]
    scored: list[tuple[int, int, int, Command]] = []
    for index, command in enumerate(commands):
        score = command.score(words)
        if score is not None:
            bonus = 5 if command.key in recent else 0
            enabled = 1 if command.action.isEnabled() else 0
            scored.append((-enabled, -(score + bonus), index, command))
    scored.sort(key=lambda entry: entry[:3])
    return [entry[3] for entry in scored[:MAX_RESULTS]]


class CommandPalette(QDialog):
    """Search field with the matching commands below it."""

    ran = Signal(object)  # the Command just run

    def __init__(self, commands: list[Command], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.commands = commands
        self.field = QLineEdit()
        self.field.setPlaceholderText(self.tr("Befehl suchen … (z. B. „tür“, „messen“, „pdf“)"))
        self.field.setClearButtonEnabled(True)
        self.field.textChanged.connect(self.update_results)
        self.field.installEventFilter(self)
        self.results = QTreeWidget()
        self.results.setColumnCount(3)
        self.results.setHeaderHidden(True)
        self.results.setRootIsDecorated(False)
        self.results.setUniformRowHeights(True)
        self.results.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.results.itemActivated.connect(lambda _item, _col: self.run_current())
        self.results.itemClicked.connect(lambda _item, _col: self.run_current())
        self.results.currentItemChanged.connect(self._update_hint)
        self.hint = QLabel()
        self.hint.setStyleSheet("color: palette(placeholder-text); padding: 2px 4px;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(self.field)
        layout.addWidget(self.results)
        layout.addWidget(self.hint)
        self.resize(620, 420)
        self.update_results("")

    def shown(self) -> list[Command]:
        return [item.data(COL_NAME, Qt.ItemDataRole.UserRole) for item in self._items]

    def update_results(self, query: str) -> None:
        self.results.clear()
        self._items: list[QTreeWidgetItem] = []
        for command in search(self.commands, query):
            if not isValid(command.action) or not command.action.isVisible():
                continue
            keys = shortcut_text(command.action.shortcut())
            item = QTreeWidgetItem([command.name, command.bar or command.path, keys])
            item.setIcon(COL_NAME, command.action.icon())
            item.setData(COL_NAME, Qt.ItemDataRole.UserRole, command)
            item.setToolTip(COL_NAME, command.tip)
            item.setForeground(COL_PATH, self.palette().placeholderText())
            if not command.action.isEnabled():
                for column in range(3):
                    item.setForeground(column, self.palette().placeholderText())
            if command.action.isCheckable() and command.action.isChecked():
                item.setText(COL_NAME, f"✓ {command.name}")
            self.results.addTopLevelItem(item)
            self._items.append(item)
        for column in (COL_NAME, COL_PATH, COL_KEYS):
            self.results.resizeColumnToContents(column)
        if self._items:
            self.results.setCurrentItem(self._items[0])
        self._update_hint()

    def _update_hint(self, *_args: object) -> None:
        command = self.current()
        if command is None:
            self.hint.setText(self.tr("Kein Befehl gefunden"))
        elif not command.action.isEnabled():
            self.hint.setText(
                self.tr("Gerade nicht möglich – meist fehlt die passende Auswahl. {0}").format(
                    command.tip
                )
            )
        else:
            self.hint.setText(command.tip or self.tr("Enter: ausführen · Esc: schließen"))

    def current(self) -> Command | None:
        item = self.results.currentItem()
        if item is None:
            return None
        command: Command = item.data(COL_NAME, Qt.ItemDataRole.UserRole)
        return command

    def run_current(self) -> bool:
        command = self.current()
        if command is None or not command.action.isEnabled():
            return False
        remember_command(command)
        self.accept()
        command.action.trigger()
        self.ran.emit(command)
        return True

    def _move(self, step: int) -> None:
        if not self._items:
            return
        item = self.results.currentItem()
        row = self._items.index(item) if item in self._items else -1
        self.results.setCurrentItem(self._items[(row + step) % len(self._items)])

    def eventFilter(self, watched: object, event: object) -> bool:
        if (
            watched is self.field
            and isinstance(event, QKeyEvent)
            and event.type() == QKeyEvent.Type.KeyPress
        ):
            key = event.key()
            if key == Qt.Key.Key_Down:
                self._move(1)
                return True
            if key == Qt.Key.Key_Up:
                self._move(-1)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.run_current()
                return True
        return super().eventFilter(watched, event)  # type: ignore[arg-type]
