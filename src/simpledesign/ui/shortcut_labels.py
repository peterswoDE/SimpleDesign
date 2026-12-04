"""Tooltips of toolbar commands name the command and its shortcut.

"Messen (M)" in the first line, then what the command does, as in Fusion or
Shapr3D: the button itself stays short. The tooltip follows when the
shortcut is changed later (shortcuts dialog). Menus show shortcuts themselves.
"""

from __future__ import annotations

from PySide6.QtGui import QAction, QKeySequence
from shiboken6 import isValid

_TIP = "_shortcut_label_tip"  # the description, without name and shortcut

# Qt's English modifier names in the German UI
_GERMAN = (("Ctrl", "Strg"), ("Shift", "Umschalt"), ("Del", "Entf"))


def shortcut_text(sequence: QKeySequence) -> str:
    text = sequence.toString(QKeySequence.SequenceFormat.NativeText)
    for english, german in _GERMAN:
        text = text.replace(english, german)
    return text


def plain_name(action: QAction) -> str:
    return action.text().replace("&&", "\0").replace("&", "").replace("\0", "&").removesuffix("…")


def show_shortcut(action: QAction) -> None:
    """Name and shortcut in the first line of the action's tooltip."""
    if action.property(_TIP) is not None:
        return
    tip = action.toolTip()
    names = {action.iconText(), action.text(), plain_name(action)}
    action.setProperty(_TIP, "" if tip in names else tip)
    _update(action)
    action.changed.connect(lambda: _update(action))


def _update(action: QAction) -> None:
    if not isValid(action):  # signal while the window is torn down
        return
    keys = shortcut_text(action.shortcut())
    name = plain_name(action)
    head = f"{name} ({keys})" if keys else name
    tip = str(action.property(_TIP))
    full_tip = f"{head}\n{tip}" if tip else head
    if action.toolTip() != full_tip:  # setting it emits changed again
        action.setToolTip(full_tip)
