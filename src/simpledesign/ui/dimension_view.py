"""Dimensions kept in the model, drawn over the parts: a line with end ticks
between the two faces and the value on a label that always faces the viewer.
A click on the label selects the dimension (Entf deletes it)."""

from __future__ import annotations

from collections.abc import Callable

from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkRenderingCore import (
    vtkActor,
    vtkBillboardTextActor3D,
    vtkPolyDataMapper,
    vtkRenderer,
)

from simpledesign.core.model.dimension import DimensionLine, locate
from simpledesign.core.model.document import Document
from simpledesign.core.model.evaluate import Evaluation
from simpledesign.ui.texts import number

type Vec3 = tuple[float, float, float]

LINE_COLOR = (0.13, 0.15, 0.18)
SELECTED_COLOR = (0.18, 0.49, 0.88)
LABEL_SIZE = 13  # font size, points
HIT_PX = (28, 12)  # half width and height of a label for clicks


def tick_points(line: DimensionLine) -> list[tuple[Vec3, Vec3]]:
    """The dimension line and a short tick across it at both ends."""
    axis = next(k for k in range(3) if abs(line.start[k] - line.end[k]) > 1e-9) if line.value else 0
    across = 2 if axis != 2 else 0  # ticks upright, or along X for vertical lines
    half = min(max(line.value * 0.04, 6.0), 25.0)
    segments: list[tuple[Vec3, Vec3]] = [(line.start, line.end)]
    for point in (line.start, line.end):
        a, b = list(point), list(point)
        a[across] -= half
        b[across] += half
        segments.append(((a[0], a[1], a[2]), (b[0], b[1], b[2])))
    return segments


class DimensionView:
    def __init__(self, renderer: vtkRenderer) -> None:
        """``renderer``: drawn over the parts (the gizmo layer)."""
        self.renderer = renderer
        self.visible = True
        self._points = vtkPoints()
        self._lines = vtkCellArray()
        data = vtkPolyData()
        data.SetPoints(self._points)
        data.SetLines(self._lines)
        self._data = data
        mapper = vtkPolyDataMapper()
        mapper.SetInputData(data)
        self.lines = vtkActor()
        self.lines.SetMapper(mapper)
        prop = self.lines.GetProperty()
        prop.SetColor(*LINE_COLOR)
        prop.SetLineWidth(1.5)
        prop.LightingOff()
        self.lines.PickableOff()
        renderer.AddActor(self.lines)
        self.labels: dict[str, vtkBillboardTextActor3D] = {}
        self.anchors: dict[str, Vec3] = {}  # label positions (line middles)
        self.values: dict[str, float] = {}

    def update(self, doc: Document, evaluation: Evaluation, selected: str | None) -> None:
        self._points.Reset()
        self._lines.Reset()
        shown: set[str] = set()
        self.anchors, self.values = {}, {}
        if self.visible:
            for dimension in doc.dimensions.values():
                line = locate(dimension, evaluation)
                if line is None:
                    continue
                for a, b in tick_points(line):
                    first = self._points.InsertNextPoint(*a)
                    second = self._points.InsertNextPoint(*b)
                    self._lines.InsertNextCell(2)
                    self._lines.InsertCellPoint(first)
                    self._lines.InsertCellPoint(second)
                middle = tuple((line.start[k] + line.end[k]) / 2 for k in range(3))
                anchor = (middle[0], middle[1], middle[2])
                self._label(dimension.id, number(line.value), anchor, dimension.id == selected)
                self.anchors[dimension.id] = anchor
                self.values[dimension.id] = line.value
                shown.add(dimension.id)
        self._points.Modified()
        self._lines.Modified()
        self._data.Modified()
        for dimension_id in list(self.labels):
            if dimension_id not in shown:
                self.renderer.RemoveViewProp(self.labels.pop(dimension_id))

    def _label(self, dimension_id: str, text: str, at: Vec3, selected: bool) -> None:
        label = self.labels.get(dimension_id)
        if label is None:
            label = self.labels[dimension_id] = vtkBillboardTextActor3D()
            prop = label.GetTextProperty()
            prop.SetFontSize(LABEL_SIZE)
            prop.SetJustificationToCentered()
            prop.SetVerticalJustificationToCentered()
            prop.SetBackgroundOpacity(0.9)
            prop.FrameOn()
            label.PickableOff()
            self.renderer.AddViewProp(label)
        prop = label.GetTextProperty()
        if selected:
            prop.SetColor(1.0, 1.0, 1.0)
            prop.SetBackgroundColor(*SELECTED_COLOR)
            prop.SetFrameColor(*SELECTED_COLOR)
        else:
            prop.SetColor(*LINE_COLOR)
            prop.SetBackgroundColor(1.0, 1.0, 1.0)
            prop.SetFrameColor(*LINE_COLOR)
        label.SetInput(text)
        label.SetPosition(*at)

    def hit(
        self, x: float, y: float, to_display: Callable[[Vec3], tuple[float, float]]
    ) -> str | None:
        """The dimension whose label is at display position ``x``, ``y``."""
        if not self.visible:
            return None
        best: tuple[float, str] | None = None
        for dimension_id, anchor in self.anchors.items():
            sx, sy = to_display(anchor)
            dx, dy = abs(sx - x), abs(sy - y)
            if dx <= HIT_PX[0] and dy <= HIT_PX[1]:
                distance = dx + dy
                if best is None or distance < best[0]:
                    best = (distance, dimension_id)
        return best[1] if best else None
