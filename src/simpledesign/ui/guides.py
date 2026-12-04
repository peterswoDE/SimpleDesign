"""Visual aids while moving a part, as SketchUp's inference and Fusion's
snap lines show them:

* the axis a move is locked to (arrow keys): a line in the axis colour
  through the grab point;
* the face a move snapped to: a translucent plane across the model, in the
  colour of the axis it snapped along.
"""

from __future__ import annotations

from collections.abc import Mapping

from vtkmodules.vtkFiltersSources import vtkLineSource, vtkPlaneSource
from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper, vtkRenderer

from simpledesign.core.model.part import Axis

type Vec3 = tuple[float, float, float]
type Bounds = tuple[Vec3, Vec3]

AXES = (Axis.X, Axis.Y, Axis.Z)
PLANE_OPACITY = 0.12
MARGIN = 0.15  # planes reach this much (of the model size) beyond the model


def _rgb(color: str) -> tuple[float, float, float]:
    color = color.lstrip("#")
    r, g, b = (int(color[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return r, g, b


def plane_corners(axis: Axis, value: float, bounds: Bounds) -> tuple[Vec3, Vec3, Vec3]:
    """Origin and two edge end points of the plane ``axis = value`` over ``bounds``."""
    lo, hi = bounds
    size = max(hi[i] - lo[i] for i in range(3)) or 1000.0
    lo2 = [lo[i] - MARGIN * size for i in range(3)]
    hi2 = [hi[i] + MARGIN * size for i in range(3)]
    i = axis.position
    u, v = [j for j in range(3) if j != i]
    origin = list(lo2)
    origin[i] = value
    p1, p2 = list(origin), list(origin)
    p1[u] = hi2[u]
    p2[v] = hi2[v]
    return (
        (origin[0], origin[1], origin[2]),
        (p1[0], p1[1], p1[2]),
        (p2[0], p2[1], p2[2]),
    )


class Guides:
    def __init__(self, renderer: vtkRenderer, colors: Mapping[Axis, str]) -> None:
        self.renderer = renderer
        self.colors = colors
        self._planes: dict[Axis, tuple[vtkPlaneSource, vtkActor]] = {}
        for axis in AXES:
            source = vtkPlaneSource()
            mapper = vtkPolyDataMapper()
            mapper.SetInputConnection(source.GetOutputPort())
            actor = vtkActor()
            actor.SetMapper(mapper)
            prop = actor.GetProperty()
            prop.SetColor(*_rgb(colors[axis]))
            prop.SetOpacity(PLANE_OPACITY)
            prop.EdgeVisibilityOn()
            prop.SetEdgeColor(*_rgb(colors[axis]))
            prop.LightingOff()
            actor.PickableOff()
            actor.VisibilityOff()
            renderer.AddActor(actor)
            self._planes[axis] = (source, actor)
        self._line = vtkLineSource()
        mapper = vtkPolyDataMapper()
        mapper.SetInputConnection(self._line.GetOutputPort())
        self.lock_line = vtkActor()
        self.lock_line.SetMapper(mapper)
        self.lock_line.GetProperty().SetLineWidth(2.0)
        self.lock_line.GetProperty().LightingOff()
        self.lock_line.PickableOff()
        self.lock_line.VisibilityOff()
        renderer.AddActor(self.lock_line)
        self.locked: Axis | None = None

    def show_snaps(self, planes: Mapping[Axis, float], bounds: Bounds | None) -> None:
        """One plane per axis a move snapped along (``axis = value``)."""
        for axis, (source, actor) in self._planes.items():
            value = planes.get(axis)
            if value is None or bounds is None:
                actor.VisibilityOff()
                continue
            origin, p1, p2 = plane_corners(axis, value, bounds)
            source.SetOrigin(*origin)
            source.SetPoint1(*p1)
            source.SetPoint2(*p2)
            actor.VisibilityOn()

    def snap_planes(self) -> dict[Axis, bool]:
        return {axis: bool(actor.GetVisibility()) for axis, (_s, actor) in self._planes.items()}

    def show_lock(self, axis: Axis | None, through: Vec3, length: float) -> None:
        self.locked = axis
        if axis is None:
            self.lock_line.VisibilityOff()
            return
        i = axis.position
        a, b = list(through), list(through)
        a[i] -= length
        b[i] += length
        self._line.SetPoint1(*a)
        self._line.SetPoint2(*b)
        self.lock_line.GetProperty().SetColor(*_rgb(self.colors[axis]))
        self.lock_line.VisibilityOn()

    def hide(self) -> None:
        self.show_snaps({}, None)
        self.show_lock(None, (0.0, 0.0, 0.0), 0.0)
