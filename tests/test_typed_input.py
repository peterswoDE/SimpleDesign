"""Typed values in the 3D view: arithmetic, units, correcting the last drag,
the label at the cursor, repeating the last tool."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from pytestqt.qtbot import QtBot

from simpledesign.core.model.part import Axis
from simpledesign.ui import typed_value
from simpledesign.ui.main_window import MainWindow
from simpledesign.ui.tools import SetDistanceTool


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("250", 250.0),
        ("18,5", 18.5),
        ("600/2", 300.0),
        ("2*18 + 5", 41.0),
        ("(800-36)/2", 382.0),
        ("60cm", 600.0),
        ("0,5m", 500.0),
        ("2in", 50.8),
        ('1"', 25.4),
        ("1m - 2cm", 980.0),
        ("-40", -40.0),
        ("600/", None),
        ("", None),
        ("abc", None),
        ("3/0", None),
    ],
)
def test_value(text: str, expected: float | None) -> None:
    result = typed_value.value(text)
    assert result == (pytest.approx(expected) if expected is not None else None)


def test_letters_only_after_a_number() -> None:
    assert typed_value.accepts("", "5")
    assert typed_value.accepts("", "(")
    assert not typed_value.accepts("", "m")  # still the shortcut M (measure)
    assert typed_value.accepts("60", "c")
    assert typed_value.accepts("60c", "m")
    assert not typed_value.accepts("60", "x")
    assert typed_value.describe("600/2") == "600/2 = 300 mm"
    assert typed_value.describe("250") == "250 mm"


# ------------------------------------------------------------------ in the view
@pytest.fixture
def window(qtbot: QtBot) -> Iterator[MainWindow]:
    win = MainWindow()
    win.show()
    qtbot.waitExposed(win)
    win.scene.snapping_enabled = False
    yield win
    win.controller.undo_stack.setClean()
    win.close()
    win.deleteLater()


def _board(window: MainWindow) -> str:
    window.action_add_board.trigger()  # 600 × 300 × 18, selected
    (board_id,) = window.controller.doc.boards
    window.viewport.show_view("iso")
    window.viewport.fit_view()
    window.viewport.render()
    return board_id


def _screen(window: MainWindow, point: tuple[float, float, float]) -> tuple[int, int]:
    x, y = window.scene.to_display(point)
    return round(x), round(y)


def _arrow_y(window: MainWindow) -> tuple[int, int]:
    scene = window.scene
    origin = scene.gizmo_origin()
    assert origin is not None
    tip = (origin[0], origin[1] + scene._gizmo_scale(origin) * 0.6, origin[2])
    return _screen(window, tip)


NO_MODIFIER = Qt.KeyboardModifier.NoModifier


def _key(window: MainWindow, key: Qt.Key, text: str = "") -> QKeyEvent:
    event = QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text)
    window.viewport.keyPressEvent(event)
    return event


def _type(window: MainWindow, text: str) -> None:
    for char in text:
        _key(window, Qt.Key.Key_unknown, char)
    _key(window, Qt.Key.Key_Return, "\r")


def test_arithmetic_and_units_while_dragging(window: MainWindow) -> None:
    board_id = _board(window)
    scene = window.scene
    sx, sy = _arrow_y(window)
    assert scene.press(sx, sy, False) is True
    scene.move(sx + 30, sy - 30)
    for char in "60cm/2":
        _key(window, Qt.Key.Key_unknown, char)
    assert scene.cursor_label.text == "60cm/2 = 300 mm"
    _key(window, Qt.Key.Key_Return, "\r")
    assert window.controller.evaluation.boards[board_id].y == pytest.approx(300)
    assert not scene.cursor_label.visible


def test_a_value_typed_after_a_drag_corrects_it(window: MainWindow) -> None:
    """As in SketchUp: drag roughly, release, type the exact value."""
    board_id = _board(window)
    controller = window.controller
    scene = window.scene
    sx, sy = _arrow_y(window)
    count = controller.undo_stack.count()
    assert scene.press(sx, sy, False) is True
    for step in range(1, 6):
        scene.move(sx + 8 * step, sy - 8 * step)
    scene.release(sx + 40, sy - 40, False)
    rough = controller.evaluation.boards[board_id].y
    assert rough != pytest.approx(0, abs=1)
    _type(window, "125")
    assert controller.evaluation.boards[board_id].y == pytest.approx(125)
    assert controller.undo_stack.count() == count + 1  # one step, not two
    _type(window, "(300-50)/2")  # once more: corrected again
    assert controller.evaluation.boards[board_id].y == pytest.approx(125)
    controller.undo_stack.undo()
    assert controller.evaluation.boards[board_id].y == pytest.approx(0)


def test_correction_ends_with_other_changes(window: MainWindow) -> None:
    board_id = _board(window)
    scene = window.scene
    sx, sy = _arrow_y(window)
    scene.press(sx, sy, False)
    scene.move(sx + 40, sy - 40)
    scene.release(sx + 40, sy - 40, False)
    assert scene.typeable()
    window.controller.set_expression(board_id, "length", "700")
    assert not scene.typeable()  # the document changed since: nothing to correct
    assert not scene.type_key(Qt.Key.Key_unknown, "5")


def test_esc_drops_a_typed_correction(window: MainWindow) -> None:
    board_id = _board(window)
    scene = window.scene
    sx, sy = _arrow_y(window)
    scene.press(sx, sy, False)
    scene.move(sx + 40, sy - 40)
    scene.release(sx + 40, sy - 40, False)
    y = window.controller.evaluation.boards[board_id].y
    _key(window, Qt.Key.Key_unknown, "7")
    assert scene.cursor_label.visible
    _key(window, Qt.Key.Key_Escape)
    assert not scene.cursor_label.visible
    assert window.controller.evaluation.boards[board_id].y == pytest.approx(y)
    assert window.controller.selection == [board_id]  # first Esc: only the input


def test_unit_letters_win_over_shortcuts_while_typing(window: MainWindow) -> None:
    _board(window)
    scene = window.scene
    sx, sy = _arrow_y(window)
    scene.press(sx, sy, False)
    scene.move(sx + 40, sy - 40)
    override = QKeyEvent(
        QEvent.Type.ShortcutOverride, Qt.Key.Key_M, Qt.KeyboardModifier.NoModifier, "m"
    )
    window.viewport.event(override)
    assert not override.isAccepted()  # nothing typed yet: M stays "measure"
    _key(window, Qt.Key.Key_6, "6")
    override = QKeyEvent(
        QEvent.Type.ShortcutOverride, Qt.Key.Key_M, Qt.KeyboardModifier.NoModifier, "m"
    )
    window.viewport.event(override)
    assert override.isAccepted()  # "6m": the unit
    scene.cancel()


def test_enter_repeats_the_last_tool(window: MainWindow) -> None:
    assert not window.action_repeat.isEnabled()
    window.action_measure.trigger()
    assert window.scene.tool is not None
    window.scene.end_tool()
    assert window.action_repeat.isEnabled()
    assert "Messen" in window.action_repeat.text()
    _key(window, Qt.Key.Key_Return, "\r")
    assert window.scene.tool is not None
    assert window.action_measure.isChecked()
    window.scene.end_tool()
    _key(window, Qt.Key.Key_Space, " ")
    assert window.scene.tool is not None
    window.scene.end_tool()


def test_tool_distance_takes_arithmetic(window: MainWindow) -> None:
    tool = SetDistanceTool(window.scene)
    tool.typed = ""
    assert not tool.wants_key(0, "5")  # no faces picked yet
    tool.target = object()  # type: ignore[assignment]
    for char in "60cm/3":
        assert tool.wants_key(0, char)
        tool.typed = typed_value.add(tool.typed, char)
    assert typed_value.value(tool.typed) == pytest.approx(200)


def _grab_part(window: MainWindow, board_id: str) -> tuple[int, int]:
    """Press on the part itself (not on the move arrows) and start dragging it."""
    scene = window.scene
    window.controller.set_selection([])  # no arrows in the way
    window.viewport.render()
    rect = scene.screen_rects()[board_id][0]
    x = round(rect[0] + 0.25 * (rect[2] - rect[0]))
    y = round(rect[1] + 0.5 * (rect[3] - rect[1]))
    assert scene.board_at(x, y) == board_id
    assert scene.press(x, y, False) is True
    scene.move(x + 25, y)  # past the click tolerance: the drag starts
    return x, y


def test_arrow_keys_lock_a_move_to_an_axis(window: MainWindow) -> None:
    board_id = _board(window)
    scene = window.scene
    x, y = _grab_part(window, board_id)
    assert scene._drag is not None and scene._drag.axis is None  # a free move
    _key(window, Qt.Key.Key_Up)  # up: only Z (as in SketchUp)
    drag = scene._drag
    assert drag is not None and drag.axis == Axis.Z and drag.locked
    assert scene.guides.lock_line.GetVisibility()
    scene.move(x + 40, y - 60)
    assert drag.delta[0] == drag.delta[1] == 0.0
    assert scene.typeable()  # a locked move takes a typed distance
    _type(window, "120")
    state = window.controller.evaluation.boards[board_id]
    assert (state.x, state.y, state.z) == pytest.approx((0, 0, 120))
    assert not scene.guides.lock_line.GetVisibility()


def test_the_same_arrow_again_frees_the_move(window: MainWindow) -> None:
    board_id = _board(window)
    scene = window.scene
    _grab_part(window, board_id)
    axes = []
    for key in (Qt.Key.Key_Right, Qt.Key.Key_Left, Qt.Key.Key_Left):
        _key(window, key)  # another arrow: another axis; the same again: free
        assert scene._drag is not None
        axes.append(scene._drag.axis)
    assert axes == [Axis.X, Axis.Y, None]
    assert not scene.guides.lock_line.GetVisibility()
    scene.cancel()


def test_a_snap_shows_the_face_it_snapped_to(window: MainWindow) -> None:
    board_id = _board(window)
    scene = window.scene
    scene.snapping_enabled = True
    x, y = _grab_part(window, board_id)
    scene.move(x + 3, y + 1)  # hardly moved: flush with where it was (0)
    drag = scene._drag
    assert drag is not None and drag.snaps
    shown = scene.guides.snap_planes()
    assert all(shown[axis] for axis in drag.snaps)
    assert "bündig" in scene.cursor_label.text
    scene.release(x + 3, y + 1, False)
    assert not any(scene.guides.snap_planes().values())
