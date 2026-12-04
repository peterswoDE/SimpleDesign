"""The view cube in the corner of the 3D view."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from pytestqt.qtbot import QtBot

from simpledesign.ui.main_window import MainWindow
from simpledesign.ui.view_cube import describe, ray_box_hit, view_for_pick
from simpledesign.ui.viewport import slerp

S = 0.5**0.5
T = 3**-0.5


@pytest.mark.parametrize(
    ("point", "direction", "name"),
    [
        ((0.1, -1.0, 0.2), (0.0, -1.0, 0.0), "Vorne"),  # middle of a face
        ((0.0, 0.0, 1.0), (0.0, 0.0, 1.0), "Oben"),
        ((0.9, -1.0, 0.0), (S, -S, 0.0), "Vorne Rechts"),  # near an edge
        ((-1.0, -0.8, 0.95), (-T, -T, T), "Vorne Links Oben"),  # near a corner
    ],
)
def test_where_a_click_on_the_cube_looks_from(
    point: tuple[float, float, float], direction: tuple[float, float, float], name: str
) -> None:
    view = view_for_pick(point)
    assert view.direction == pytest.approx(direction)
    assert describe(view) == name
    # looking straight down, "up" on screen is backwards; otherwise Z is up
    assert view.up == ((0.0, 1.0, 0.0) if direction[:2] == (0.0, 0.0) else (0.0, 0.0, 1.0))


def test_ray_hits_the_nearest_face() -> None:
    assert ray_box_hit((0.1, -5.0, 0.2), (0.0, 1.0, 0.0)) == pytest.approx((0.1, -0.5, 0.2))
    assert ray_box_hit((2.0, -5.0, 0.0), (0.0, 1.0, 0.0)) is None
    half = slerp((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), 0.5)
    assert half == pytest.approx((S, S, 0.0))
    turned = slerp((0.0, -1.0, 0.0), (0.0, 1.0, 0.0), 0.5)  # opposite: still a unit vector
    assert sum(c * c for c in turned) == pytest.approx(1.0)


@pytest.fixture
def window(qtbot: QtBot) -> Iterator[MainWindow]:
    win = MainWindow()
    win.show()
    qtbot.waitExposed(win)
    win.viewport.turn_ms = 0
    yield win
    win.controller.undo_stack.setClean()
    win.close()
    win.deleteLater()


def _cube_center(window: MainWindow) -> tuple[int, int]:
    width, height = window.viewport.renderer.GetRenderWindow().GetSize()
    x0, y0, x1, y1 = window.viewport.view_cube.renderer.GetViewport()
    return round((x0 + x1) / 2 * width), round((y0 + y1) / 2 * height)


def test_click_on_the_cube_turns_the_view(window: MainWindow) -> None:
    viewport = window.viewport
    viewport.show_view("right")
    camera = viewport.renderer.GetActiveCamera()
    x, y = _cube_center(window)
    # the face looking at us is "Rechts": clicking it keeps the view
    assert describe(viewport.view_cube.pick(x, y)) == "Rechts"  # type: ignore[arg-type]
    viewport.show_view("iso")
    camera.Azimuth(20)  # somewhere near iso: the click turns to an exact view
    zoom = camera.GetDistance()
    x, y = _cube_center(window)
    target = viewport.view_cube.pick(x, y)
    assert target is not None and len(describe(target).split()) >= 2  # edge or corner
    style = viewport.interaction_style
    iren = viewport.iren.interactor
    iren.SetEventInformation(x, y, 0, 0)
    style._on_left_press(None, "")
    style._on_release(None, "LeftButtonReleaseEvent")
    direction = camera.GetDirectionOfProjection()
    assert (-direction[0], -direction[1], -direction[2]) == pytest.approx(target.direction)
    assert camera.GetDistance() == pytest.approx(zoom)  # the zoom stays
    # a click on the cube is not a click into the model
    assert window.controller.selection == []


def test_hovering_the_cube_tells_what_a_click_does(window: MainWindow, qtbot: QtBot) -> None:
    viewport = window.viewport
    viewport.show_view("front")
    x, y = _cube_center(window)
    with qtbot.waitSignal(viewport.hint) as blocker:
        viewport.interaction_style.overlay_hover(x, y)  # type: ignore[misc]
    assert blocker.args == ["Ansicht von Vorne (Klick)"]
