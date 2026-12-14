"""Limits: the real room the furniture must fit in - by hand or from a scan."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from pytestqt.qtbot import QtBot

from simpledesign.app.snapping import snap_targets
from simpledesign.core.geometry import room_scan
from simpledesign.core.io import sdz
from simpledesign.core.model import limits
from simpledesign.core.model.evaluate import Evaluator
from simpledesign.core.model.limits import Room, ScanRef, Side, Wall
from simpledesign.core.model.part import Axis
from simpledesign.ui.main_window import MainWindow
from simpledesign.ui.room_dialog import RoomDialog
from tests.furniture import board_id, build_korpus, param_id
from tests.room_scans import scan, scan_glb


def _names(doc: object, violations: list[limits.Violation]) -> set[tuple[str, Side]]:
    return {(doc.name_of(v.board_id), v.side) for v in violations}  # type: ignore[attr-defined]


# ------------------------------------------------------------------ the room
def test_the_room_is_made_of_parameters() -> None:
    doc = build_korpus()
    room_limits = doc.set_room("1200", "450", "2000")
    names = {doc.parameters[i].name for i in room_limits.parameter_ids()}
    assert names == {"Raum_B", "Raum_T", "Raum_H"}
    doc.set_room("1300", "450", "2000")  # the same parameters, new values
    assert doc.display_expression(param_id(doc, "Raum_B")) == "1300"
    assert sum(p.name.startswith("Raum") for p in doc.parameters.values()) == 3
    room = limits.room(doc.limits, Evaluator().evaluate(doc))  # type: ignore[arg-type]
    assert room == Room(1300, 450, 2000)


def test_parts_that_stick_out() -> None:
    doc = build_korpus()  # 800 × 400 × 1800
    doc.set_room("900", "450", "1700")
    found = limits.check(doc, Evaluator().evaluate(doc))
    assert ("Deckel", Side.CEILING) in _names(doc, found)
    assert ("Boden", Side.CEILING) not in _names(doc, found)
    assert {round(v.amount) for v in found} == {100}
    doc.set_expression(param_id(doc, "Raum_H"), None, "1800")
    assert limits.check(doc, Evaluator().evaluate(doc)) == []  # flush fits


def test_a_room_measure_can_be_a_formula() -> None:
    doc = build_korpus()
    doc.set_room("B + 2*50", "T + 10", "H")  # the back panel sits 3 mm behind
    assert limits.check(doc, Evaluator().evaluate(doc)) == []
    doc.set_expression(param_id(doc, "B"), None, "1000")  # the room grows along
    assert limits.check(doc, Evaluator().evaluate(doc)) == []


def test_the_sloped_ceiling() -> None:
    room = Room(1000, 450, 2400, Wall.RIGHT, 1000, 45)
    assert room.ceiling(1000, 0) == pytest.approx(1000)  # at the wall: knee height
    assert room.ceiling(800, 0) == pytest.approx(1200)
    assert room.ceiling(0, 0) == pytest.approx(2000)
    assert Room(1000, 450, 1500, Wall.RIGHT, 1000, 45).ceiling(0, 0) == 1500  # flat part
    doc = build_korpus()
    doc.set_room("1000", "450", "2400", (Wall.RIGHT, "1000", "45"))
    found = limits.check(doc, Evaluator().evaluate(doc))
    right = [v for v in found if doc.name_of(v.board_id) == "Seite_rechts"]
    # its outer top corner: x = 800, 200 from the wall -> ceiling 1200, top 1800
    assert [(v.side, round(v.amount)) for v in right] == [(Side.SLOPE, 600)]
    assert "Seite_links" not in {doc.name_of(v.board_id) for v in found}


def test_slope_planes_point_out_of_the_room() -> None:
    room = Room(1000, 450, 2400, Wall.BACK, 1000, 30)
    (_side, point, normal), *_ = [p for p in room.planes() if p[0] == Side.SLOPE]
    inside = np.array([500.0, 100.0, 1000.0])
    assert np.dot(inside - np.array(point), normal) < 0


def test_no_slope_any_more_drops_its_parameters() -> None:
    doc = build_korpus()
    doc.set_room("1000", "450", "2400", (Wall.BACK, "900", "40"))
    assert len(doc.limits.parameter_ids()) == 5  # type: ignore[union-attr]
    doc.set_room("1000", "450", "2400")
    names = {p.name for p in doc.parameters.values()}
    assert "Raum_Kniestock" not in names and "Raum_Neigung" not in names


def test_deleting_a_room_parameter_removes_the_room() -> None:
    doc = build_korpus()
    doc.set_room("1000", "450", "2400")
    doc.delete([param_id(doc, "Raum_B")], {})
    assert doc.limits is None


def test_remove_room_freezes_formulas_that_use_it() -> None:
    doc = build_korpus()
    doc.set_room("1000", "500", "2400")
    left = board_id(doc, "Seite_links")
    doc.set_expression(left, "y", "Raum_T - T")
    doc.remove_room({param_id(doc, "Raum_T"): 500.0})
    assert doc.limits is None
    assert doc.display_expression(left, "y") == "500 - T"


def test_the_room_is_saved() -> None:
    doc = build_korpus()
    doc.set_room("1000", "450", "2400", (Wall.LEFT, "900", "35"))
    doc.set_room_scan(ScanRef("C:/scans/room.obj", "y", 1000.0, -12.5, (10.0, 20.0, -5.0)))
    data = sdz.to_dict(doc)
    loaded = sdz.from_dict(data)
    assert loaded.limits == doc.limits
    assert sdz.to_dict(loaded) == data


def test_a_version_7_file_has_no_room() -> None:
    data = sdz.to_dict(build_korpus())
    data["format_version"] = 7
    del data["limits"]
    assert sdz.from_dict(data).limits is None


def test_a_room_with_unknown_parameters_is_rejected() -> None:
    doc = build_korpus()
    doc.set_room("1000", "450", "2400")
    data = sdz.to_dict(doc)
    data["limits"]["width"] = "0" * 32
    with pytest.raises(sdz.FileFormatError):
        sdz.from_dict(data)


def test_parts_snap_to_the_far_walls() -> None:
    doc = build_korpus()
    doc.set_room("1000", "600", "2400")
    evaluation = Evaluator().evaluate(doc)
    left = board_id(doc, "Seite_links")
    targets = snap_targets(doc, evaluation, left, Axis.Y)
    wall = [t for t in targets if t.formula.startswith("Raum_T")]
    assert len(wall) == 1
    assert wall[0].value == pytest.approx(200)  # 600 deep room, 400 deep side
    assert wall[0].plane == pytest.approx(600)


# ------------------------------------------------------------------ scans
@pytest.mark.parametrize(
    ("kwargs", "slope"),
    [
        ({}, (Wall.BACK, 1000, 40.0)),
        ({"slope": None}, None),
        ({"turn": -30.0}, (Wall.BACK, 1000, 40.0)),
        ({"turn": 44.0, "clutter": False}, (Wall.BACK, 1000, 40.0)),
        ({"slope": (1200.0, 30.0)}, (Wall.BACK, 1200, 30.0)),
    ],
)
def test_a_scan_gives_the_room(
    tmp_path: Path, kwargs: dict[str, object], slope: tuple[Wall, float, float] | None
) -> None:
    path = scan(tmp_path / "room.obj", **kwargs)  # type: ignore[arg-type]
    fit = room_scan.analyse(*room_scan.load_scan(path), str(path))
    assert (fit.width, fit.depth, fit.height) == (4200, 3100, 2500)
    assert fit.slope == slope
    assert (fit.scan.up, fit.scan.scale) == ("y", 1000.0)


def test_scan_noise_costs_little(tmp_path: Path) -> None:
    path = scan(tmp_path / "room.obj")
    points, faces = room_scan.load_scan(path)
    noisy = points + np.random.default_rng(1).normal(0, 0.004, points.shape)  # 4 mm
    fit = room_scan.analyse(noisy, faces, str(path))
    assert fit.width == pytest.approx(4200, abs=15)
    assert fit.depth == pytest.approx(3100, abs=15)
    assert fit.height == pytest.approx(2500, abs=15)
    assert fit.slope is not None and fit.slope[0] == Wall.BACK
    assert fit.slope[2] == pytest.approx(40, abs=2)


def test_the_placed_scan_lines_up_with_the_room(tmp_path: Path) -> None:
    path = scan(tmp_path / "room.obj", slope=None, clutter=False)
    points, faces = room_scan.load_scan(path)
    fit = room_scan.analyse(points, faces, str(path))
    placed = room_scan.place_scan(points, fit.scan)
    assert placed.min(axis=0) == pytest.approx((0, 0, 0), abs=1)
    assert placed.max(axis=0) == pytest.approx((4200, 3100, 2500), abs=1)


def test_glb_scans(tmp_path: Path) -> None:
    path = scan_glb(tmp_path / "room.glb")
    fit = room_scan.analyse(*room_scan.load_scan(path), str(path))
    assert (fit.width, fit.depth, fit.height) == (4200, 3100, 2500)
    assert fit.slope == (Wall.BACK, 1000, 40.0)


def test_z_up_millimetre_files(tmp_path: Path) -> None:
    obj = scan(tmp_path / "room.obj", slope=None, turn=0.0)
    points, faces = room_scan.load_scan(obj)
    zup = np.column_stack((points[:, 0], -points[:, 2], points[:, 1])) * 1000  # mm, Z up
    assert room_scan.guess_up(zup, ".stl") == "z"
    assert room_scan.guess_scale(zup) == 1.0
    fit = room_scan.analyse(zup, faces, "room.stl")
    assert (fit.width, fit.depth, fit.height) == (4200, 3100, 2500)


def test_unreadable_scans(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        room_scan.load_scan(tmp_path / "room.usdz")
    broken = tmp_path / "room.obj"
    broken.write_text("nothing here\n", encoding="utf-8")
    with pytest.raises(ValueError):
        room_scan.load_scan(broken)


# ------------------------------------------------------------------ in the window
@pytest.fixture
def window(qtbot: QtBot) -> Iterator[MainWindow]:
    win = MainWindow()
    win.resize(1200, 800)
    win.show()
    qtbot.waitExposed(win)
    win.controller._replace_document(build_korpus(), None)
    yield win
    win.controller.undo_stack.setClean()
    win.close()
    win.deleteLater()


def test_the_room_dialog_takes_a_scan(window: MainWindow, tmp_path: Path) -> None:
    path = scan(tmp_path / "room.obj")
    dialog = RoomDialog(window.controller, window)
    assert dialog.load_scan(path)
    assert dialog.width_edit.text() == "4200"
    assert dialog.slope_box.isChecked()
    assert dialog.wall_combo.currentData() == Wall.BACK
    dialog.accept()
    limits_ = window.controller.doc.limits
    assert limits_ is not None and limits_.scan is not None
    assert limits_.scan.path == str(path)
    assert window.scene.room_view.scan.GetVisibility()
    assert window.room_info.text() == "Raum: passt"
    window.controller.undo_stack.undo()  # one step
    assert window.controller.doc.limits is None
    assert not window.room_info.isVisible()


def test_parts_outside_turn_red(window: MainWindow) -> None:
    assert window.controller.set_room("900", "450", "1700")
    scene = window.scene
    assert scene.room_view.over.GetVisibility()
    assert "ragen heraus" in window.room_info.text()
    assert "über die Decke" in window.room_info.toolTip()
    window.action_show_room.setChecked(False)
    assert not scene.room_view.walls.GetVisibility()
    window.action_show_room.setChecked(True)
    assert scene.room_view.walls.GetVisibility()


def test_bad_measures_keep_the_dialog_open(window: MainWindow) -> None:
    dialog = RoomDialog(window.controller, window)
    dialog.width_edit.setText("3000 +")
    dialog.accept()
    assert dialog.error_label.isVisibleTo(dialog)
    assert window.controller.doc.limits is None
    dialog.width_edit.setText("3000")
    dialog.accept()
    assert window.controller.doc.limits is not None


def test_remove_the_room(window: MainWindow) -> None:
    window.controller.set_room("1000", "500", "2400")
    dialog = RoomDialog(window.controller, window)
    assert dialog.remove_button.isVisible() or not dialog.isVisible()
    dialog._remove()
    assert window.controller.doc.limits is None
    assert "Raum_B" not in {p.name for p in window.controller.doc.parameters.values()}
