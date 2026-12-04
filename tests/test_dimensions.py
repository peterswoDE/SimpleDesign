"""Dimensions kept in the model: they follow the parts, are saved, can be
picked and deleted in the 3D view."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from pytestqt.qtbot import QtBot

from simpledesign.core.io import sdz
from simpledesign.core.model.dimension import Dimension, FaceRef, fractions, locate
from simpledesign.core.model.document import Document
from simpledesign.core.model.evaluate import Evaluator
from simpledesign.ui.main_window import MainWindow
from simpledesign.ui.tools import DimensionTool, FaceMeasureTool, PickedFace
from tests.furniture import board_id, build_korpus, param_id


def _width_dimension() -> tuple[Document, Dimension]:
    """The korpus and a dimension over its outer width (left face to right face)."""
    doc = build_korpus()
    left, right = board_id(doc, "Seite_links"), board_id(doc, "Seite_rechts")
    dimension = doc.add_dimension(FaceRef(left, 0, False), FaceRef(right, 0, True), (0.5, 1.0))
    return doc, dimension


# ------------------------------------------------------------------ the model
def test_a_dimension_follows_the_parameters() -> None:
    doc, dimension = _width_dimension()
    line = locate(dimension, Evaluator().evaluate(doc))
    assert line is not None
    assert line.value == pytest.approx(800)
    assert line.start[0] == pytest.approx(800) and line.end[0] == pytest.approx(0)
    # in the middle of the face's depth (Y), at its top (Z)
    assert line.start[1] == pytest.approx(200) and line.start[2] == pytest.approx(1800)
    doc.set_expression(param_id(doc, "B"), None, "950")
    line = locate(dimension, Evaluator().evaluate(doc))
    assert line is not None and line.value == pytest.approx(950)


def test_fractions_place_the_line_on_the_face() -> None:
    doc, dimension = _width_dimension()
    evaluation = Evaluator().evaluate(doc)
    at = fractions((800.0, 100.0, 450.0), dimension.second, evaluation)
    assert at == pytest.approx((0.25, 0.25))
    assert fractions((800.0, -50.0, 9999.0), dimension.second, evaluation) == (0.0, 1.0)


def test_faces_that_are_not_parallel_show_nothing() -> None:
    doc, dimension = _width_dimension()
    dimension.first = FaceRef(dimension.first.board_id, 2, True)
    assert locate(dimension, Evaluator().evaluate(doc)) is None


def test_deleting_a_part_deletes_its_dimensions() -> None:
    doc, dimension = _width_dimension()
    doc.delete([dimension.first.board_id], {})
    assert dimension.id not in doc.dimensions


def test_dimensions_are_saved() -> None:
    doc, dimension = _width_dimension()
    data = sdz.to_dict(doc)
    loaded = sdz.from_dict(data)
    assert loaded.dimensions == {dimension.id: dimension}
    assert sdz.to_dict(loaded) == data


def test_a_version_6_file_opens_without_dimensions() -> None:
    data = sdz.to_dict(build_korpus())
    data["format_version"] = 6
    del data["dimensions"]
    assert sdz.from_dict(data).dimensions == {}


def test_a_dimension_of_a_missing_part_is_rejected() -> None:
    doc, _dimension = _width_dimension()
    data = sdz.to_dict(doc)
    data["dimensions"][0]["first"]["board_id"] = "0" * 32
    with pytest.raises(sdz.FileFormatError):
        sdz.from_dict(data)


# ------------------------------------------------------------------ in the view
@pytest.fixture
def window(qtbot: QtBot) -> Iterator[MainWindow]:
    win = MainWindow()
    win.resize(1200, 800)
    win.show()
    qtbot.waitExposed(win)
    win.controller._replace_document(build_korpus(), None)
    win.viewport.show_view("front")
    win.viewport.fit_view()
    yield win
    win.controller.undo_stack.setClean()
    win.close()
    win.deleteLater()


def _faces(window: MainWindow) -> tuple[PickedFace, PickedFace]:
    doc = window.controller.doc
    left, right = board_id(doc, "Seite_links"), board_id(doc, "Seite_rechts")
    rect = ((0.0, 0.0, 0.0), (0.0, 400.0, 1800.0))
    first = PickedFace(left, 0, -1, 0.0, (0.0, 200.0, 900.0), rect)
    second = PickedFace(right, 0, +1, 800.0, (800.0, 200.0, 900.0), rect)
    return first, second


def _add(window: MainWindow) -> str:
    first, second = _faces(window)
    return window.controller.add_dimension(
        FaceRef(first.board_id, 0, False), FaceRef(second.board_id, 0, True), (0.5, 0.5)
    )


def _key(window: MainWindow, key: Qt.Key, text: str = "") -> QKeyEvent:
    event = QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text)
    window.viewport.keyPressEvent(event)
    return event


def test_the_dimension_tool_keeps_the_distance(window: MainWindow) -> None:
    window.action_dimension.trigger()
    tool = window.scene.tool
    assert isinstance(tool, DimensionTool)
    first, second = _faces(window)
    tool.complete(first, second)
    (dimension,) = window.controller.doc.dimensions.values()
    assert dimension.first == FaceRef(first.board_id, 0, False)
    assert dimension.second == FaceRef(second.board_id, 0, True)
    assert dimension.at == pytest.approx((0.5, 0.5))
    assert list(window.scene.dimensions.values.values()) == [pytest.approx(800)]
    window.controller.undo_stack.undo()
    assert not window.controller.doc.dimensions
    assert not window.scene.dimensions.labels


def test_enter_keeps_a_measurement(window: MainWindow) -> None:
    window.action_measure.trigger()
    tool = window.scene.tool
    assert isinstance(tool, FaceMeasureTool)
    assert not tool.wants_key(Qt.Key.Key_Return, "\r")  # nothing measured yet
    tool.complete(*_faces(window))
    assert not window.controller.doc.dimensions  # measuring alone keeps nothing
    _key(window, Qt.Key.Key_Return, "\r")
    assert len(window.controller.doc.dimensions) == 1
    assert window.scene.tool is tool  # the tool goes on


def test_a_click_on_the_label_selects_and_entf_deletes(window: MainWindow) -> None:
    scene = window.scene
    _add(window)
    (dimension_id,) = window.controller.doc.dimensions
    left = board_id(window.controller.doc, "Seite_links")
    window.controller.set_selection([left])
    window.viewport.render()
    x, y = scene.to_display(scene.dimensions.anchors[dimension_id])
    assert scene.press(round(x), round(y), False) is True
    scene.release(round(x), round(y), False)
    assert scene.selected_dimension == dimension_id
    assert window.controller.selection == []  # parts and a dimension: one or the other
    override = QKeyEvent(
        QEvent.Type.ShortcutOverride, Qt.Key.Key_Delete, Qt.KeyboardModifier.NoModifier
    )
    window.viewport.event(override)
    assert override.isAccepted()  # Entf: the dimension, not the parts
    _key(window, Qt.Key.Key_Delete)
    assert not window.controller.doc.dimensions
    assert left in window.controller.doc.boards
    assert scene.selected_dimension is None


def test_esc_deselects_the_dimension(window: MainWindow) -> None:
    scene = window.scene
    _add(window)
    (dimension_id,) = window.controller.doc.dimensions
    scene.select_dimension(dimension_id)
    _key(window, Qt.Key.Key_Escape)
    assert scene.selected_dimension is None
    assert window.controller.doc.dimensions  # still there


def test_dimensions_can_be_hidden(window: MainWindow) -> None:
    scene = window.scene
    _add(window)
    assert scene.dimensions.labels
    window.action_show_dimensions.setChecked(False)
    assert not scene.dimensions.labels
    assert scene.dimensions.hit(0, 0, scene.to_display) is None
    window.action_show_dimensions.setChecked(True)
    assert scene.dimensions.labels
