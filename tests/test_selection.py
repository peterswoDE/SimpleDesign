"""Selecting in the 3D view: pre-selection, rectangle, Esc, Ctrl+A, double click."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from simpledesign.core.templates import builtin
from simpledesign.ui import selection_box
from simpledesign.ui.main_window import MainWindow
from simpledesign.ui.scene import EDGE_COLOR, HOVER_COLOR, _rgb


@pytest.fixture
def window(qtbot: QtBot) -> Iterator[MainWindow]:
    win = MainWindow()
    win.resize(1200, 800)
    win.show()
    qtbot.waitExposed(win)
    yield win
    win.controller.undo_stack.setClean()
    win.close()
    win.deleteLater()


def _center(window: MainWindow) -> tuple[int, int]:
    width, height = window.viewport.renderer.GetSize()
    return width // 2, height // 2


def _escape(window: MainWindow) -> None:
    event = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
    window.viewport.keyPressEvent(event)


# ------------------------------------------------------------------ pure rules
def test_window_needs_the_whole_part_crossing_a_touch() -> None:
    parts = {"a": [(10.0, 10.0, 20.0, 20.0)], "b": [(15.0, 15.0, 60.0, 60.0)]}
    rect = selection_box.normalized(50, 50, 0, 0)
    assert selection_box.picked(parts, rect, crossing=False) == ["a"]
    assert selection_box.picked(parts, rect, crossing=True) == ["a", "b"]
    assert selection_box.is_crossing(100, 20)
    assert not selection_box.is_crossing(20, 100)


# ------------------------------------------------------------------ in the view
def test_part_under_the_cursor_is_highlighted(window: MainWindow) -> None:
    window.action_add_board.trigger()
    (board,) = window.controller.doc.boards
    window.controller.set_selection([])
    window.viewport.show_view("top")
    scene = window.scene
    x, y = _center(window)
    scene.hover(x, y)
    assert scene.hover_board == board
    edge = scene.instance_actors(board, 0)[1]
    assert edge.GetProperty().GetColor() == pytest.approx(_rgb(HOVER_COLOR))
    window.controller.document_changed.emit()  # a rebuild keeps the highlight
    assert edge.GetProperty().GetColor() == pytest.approx(_rgb(HOVER_COLOR))
    scene.hover(3, 3)
    assert scene.hover_board is None
    assert edge.GetProperty().GetColor() == pytest.approx(_rgb(EDGE_COLOR))


def test_rectangle_selects_by_direction(window: MainWindow) -> None:
    controller = window.controller
    controller.insert_template(builtin.regal())
    window.viewport.show_view("front")
    window.viewport.fit_view()
    scene = window.scene
    rects = scene.screen_rects()
    boards = set(controller.doc.boards)
    # a rectangle around the whole furniture, left to right: everything
    x0 = min(r[0] for rs in rects.values() for r in rs) - 5
    y0 = min(r[1] for rs in rects.values() for r in rs) - 5
    x1 = max(r[2] for rs in rects.values() for r in rs) + 5
    y1 = max(r[3] for rs in rects.values() for r in rs) + 5
    scene.box_update((x0, y0), (x1, y1))
    scene.box_finish((x0, y0), (x1, y1), False)
    assert set(controller.selection) == {b for b in boards if b in rects}
    # a small rectangle over the left side wall: left to right catches nothing
    # whole, right to left the side it touches
    cy = (y0 + y1) / 2
    scene.box_finish((x0, cy - 20), (x0 + 40, cy + 20), False)
    assert controller.selection == []
    scene.box_finish((x0 + 40, cy - 20), (x0, cy + 20), False)
    touched = list(controller.selection)
    assert touched
    # Ctrl adds
    other = next(b for b in boards if b not in touched)
    controller.set_selection([other])
    scene.box_finish((x0 + 40, cy - 20), (x0, cy + 20), True)
    assert set(controller.selection) == {other, *touched}


def test_shift_drag_on_empty_space_draws_the_rectangle(window: MainWindow, qtbot: QtBot) -> None:
    window.action_add_board.trigger()
    window.controller.set_selection([])
    style = window.viewport.interaction_style
    iren = window.viewport.iren.interactor
    iren.SetEventInformation(5, 5, 0, 1)  # ctrl off, shift on
    style._on_left_press(None, "")
    iren.SetEventInformation(400, 400, 0, 1)
    style._on_mouse_move(None, "")
    assert window.scene._rubber.visible
    _escape(window)  # Esc while dragging: the rectangle goes, nothing selected
    assert not window.scene._rubber.visible
    assert window.controller.selection == []


def test_escape_clears_the_selection_and_ctrl_a_selects_all(window: MainWindow) -> None:
    controller = window.controller
    group = controller.insert_template(builtin.regal())
    controller.set_selection([])
    window.action_add_board.trigger()
    loose = controller.selection[0]
    _escape(window)
    assert controller.selection == []
    window.action_select_all.trigger()
    assert set(controller.selection) == {group, loose}


def test_double_click_selects_the_group(window: MainWindow) -> None:
    controller = window.controller
    group = controller.insert_template(builtin.regal())
    window.viewport.show_view("front")
    window.viewport.fit_view()
    scene = window.scene
    rect = max(
        (r for rs in scene.screen_rects().values() for r in rs),
        key=lambda r: (r[2] - r[0]) * (r[3] - r[1]),
    )
    x, y = round((rect[0] + rect[2]) / 2), round((rect[1] + rect[3]) / 2)
    board = scene.board_at(x, y)
    assert board is not None
    doc = controller.doc
    chain = [doc.boards[board].group_id]
    while chain[-1] is not None:
        chain.append(doc.groups[chain[-1]].parent_id)
    assert chain[-2] == group  # the outermost group is the furniture
    for expected in chain[:-1]:  # one level up per double click
        for _ in range(2):
            scene.press(x, y, False)
            scene.release(x, y, False)
        assert controller.selection == [expected]
    # double click on empty space: show everything
    fitted: list[bool] = []
    window.viewport.fit_view = lambda: fitted.append(True)  # type: ignore[method-assign]
    for _ in range(2):
        scene.press(2, 2, False)
        scene.release(2, 2, False)
    assert fitted == [True]
    assert QApplication.doubleClickInterval() > 0


def test_furniture_filter_selects_whole_pieces(window: MainWindow) -> None:
    controller = window.controller
    group = controller.insert_template(builtin.regal())
    controller.set_selection([])
    window.action_add_board.trigger()
    loose = controller.selection[0]
    controller.set_selection([])
    window.viewport.show_view("front")
    window.viewport.fit_view()
    scene = window.scene
    window.action_select_groups.trigger()
    assert scene.select_groups
    rects = scene.screen_rects()
    board = next(b for b in rects if b != loose)
    r = rects[board][0]
    x, y = round((r[0] + r[2]) / 2), round((r[1] + r[3]) / 2)
    if scene.board_at(x, y) != board:  # covered by another part of the same piece
        board = scene.board_at(x, y)
    assert board is not None and board != loose
    # the whole piece lights up under the cursor, a click selects it
    scene.hover(x, y)
    assert set(scene._hover_parts) == set(scene.boards_of(group))
    scene.press(x, y, False)
    scene.release(x, y, False)
    assert controller.selection == [group]
    # a double click drills down to the part
    scene.press(x, y, False)
    scene.release(x, y, False)
    assert controller.selection == [board]
    # rectangle: window needs the whole piece inside, crossing takes it on touch
    scene._last_click = None
    scene.box_finish((r[0] - 2, r[1] - 2), (r[2] + 2, r[3] + 2), False)
    assert group not in controller.selection
    scene.box_finish((x + 4, y - 4), (x - 4, y + 4), False)  # a small one on the part
    assert controller.selection == [group]
    # back to parts
    window.action_select_parts.trigger()
    assert not scene.select_groups
    scene._last_click = None
    scene.press(x, y, False)
    scene.release(x, y, False)
    assert controller.selection == [board]
