"""Rectangle selection in the 3D view (Shift + drag on empty space).

As in Fusion, SketchUp or AutoCAD the drag direction decides:

* left to right (*window*, blue): parts lying completely inside the rectangle;
* right to left (*crossing*, green): also parts the rectangle only touches.

Parts are tested by the screen rectangle of their projected bounding box.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkRenderingCore import (
    vtkActor2D,
    vtkPolyDataMapper2D,
    vtkRenderer,
)

type ScreenRect = tuple[float, float, float, float]  # x0, y0, x1, y1 (x0 <= x1, y0 <= y1)

WINDOW_COLOR = (0.18, 0.49, 0.88)
CROSSING_COLOR = (0.16, 0.62, 0.30)


def normalized(x0: float, y0: float, x1: float, y1: float) -> ScreenRect:
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def is_crossing(start_x: float, end_x: float) -> bool:
    """Dragged from right to left: touching is enough."""
    return end_x < start_x


def screen_rect(points: Iterable[tuple[float, float]]) -> ScreenRect:
    xs, ys = zip(*points, strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def inside(inner: ScreenRect, outer: ScreenRect) -> bool:
    return (
        outer[0] <= inner[0]
        and inner[2] <= outer[2]
        and outer[1] <= inner[1]
        and inner[3] <= outer[3]
    )


def touches(a: ScreenRect, b: ScreenRect) -> bool:
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def picked(
    parts: Mapping[str, Iterable[ScreenRect]], rect: ScreenRect, crossing: bool
) -> list[str]:
    """Parts (one entry per id, any of its copies counts) caught by ``rect``."""
    test = touches if crossing else inside
    return [part for part, rects in parts.items() if any(test(r, rect) for r in rects)]


class RubberBand:
    """The rectangle drawn while dragging (2D, on top of everything)."""

    def __init__(self, renderer: vtkRenderer) -> None:
        # an own top layer: in the 3D layers the parts would hide the lines
        window = renderer.GetRenderWindow()
        layer = window.GetNumberOfLayers()
        window.SetNumberOfLayers(layer + 1)
        self.renderer = vtkRenderer()
        self.renderer.SetLayer(layer)
        self.renderer.InteractiveOff()
        window.AddRenderer(self.renderer)
        self._points = vtkPoints()
        self._points.SetNumberOfPoints(4)
        lines = vtkCellArray()
        lines.InsertNextCell(5)
        for i in (0, 1, 2, 3, 0):
            lines.InsertCellPoint(i)
        data = vtkPolyData()
        data.SetPoints(self._points)
        data.SetLines(lines)
        quad = vtkCellArray()
        quad.InsertNextCell(4)
        for i in range(4):
            quad.InsertCellPoint(i)
        fill_data = vtkPolyData()
        fill_data.SetPoints(self._points)
        fill_data.SetPolys(quad)
        self._data = (data, fill_data)
        # a translucent fill and a clear outline, as in Fusion
        self.fill = vtkActor2D()
        fill_mapper = vtkPolyDataMapper2D()
        fill_mapper.SetInputData(fill_data)
        self.fill.SetMapper(fill_mapper)
        self.fill.GetProperty().SetOpacity(0.15)
        self.actor = vtkActor2D()
        mapper = vtkPolyDataMapper2D()
        mapper.SetInputData(data)
        self.actor.SetMapper(mapper)
        self.actor.GetProperty().SetLineWidth(2.0)
        for actor in (self.fill, self.actor):
            actor.VisibilityOff()
            self.renderer.AddViewProp(actor)

    def show(self, x0: float, y0: float, x1: float, y1: float) -> None:
        for i, (x, y) in enumerate(((x0, y0), (x1, y0), (x1, y1), (x0, y1))):
            self._points.SetPoint(i, x, y, 0.0)
        self._points.Modified()
        color = CROSSING_COLOR if is_crossing(x0, x1) else WINDOW_COLOR
        for actor, data in zip((self.actor, self.fill), self._data, strict=True):
            data.Modified()
            actor.GetProperty().SetColor(*color)
            actor.VisibilityOn()

    def hide(self) -> None:
        self.actor.VisibilityOff()
        self.fill.VisibilityOff()

    @property
    def visible(self) -> bool:
        return bool(self.actor.GetVisibility())
