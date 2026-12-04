"""The view cube in the corner of the 3D view (as in Fusion or Onshape).

It turns with the camera and shows from where one looks. A click on a face
looks straight at that side, a click on an edge or a corner looks at it at
an angle (26 directions in all); the camera turns there smoothly.
"""

from __future__ import annotations

import math
from collections.abc import Callable

from vtkmodules.vtkCommonCore import vtkCommand
from vtkmodules.vtkRenderingAnnotation import vtkAnnotatedCubeActor
from vtkmodules.vtkRenderingCore import vtkRenderer

from simpledesign.ui.camera import StandardView, Vec3

SIZE_PX = 120  # the cube's square in the corner
MARGIN_PX = 6
# Picks this close to a cube edge (half size 1) count as edge or corner.
EDGE_ZONE = 0.6

# Face labels: Z up, X right, Y backwards (plan section 3).
LABELS = {
    "x_plus": "Rechts",
    "x_minus": "Links",
    "y_plus": "Hinten",
    "y_minus": "Vorne",
    "z_plus": "Oben",
    "z_minus": "Unten",
}


def view_for_pick(point: Vec3) -> StandardView:
    """The view for a click at ``point`` on the cube (half size 1, centred at 0):
    a face, edge or corner, depending on how many coordinates lie near ±1."""
    signs = [0.0 if abs(c) < EDGE_ZONE else math.copysign(1.0, c) for c in point]
    if not any(signs):  # inside the face area of the largest coordinate
        i = max(range(3), key=lambda j: abs(point[j]))
        signs[i] = math.copysign(1.0, point[i])
    length = math.sqrt(sum(s * s for s in signs))
    direction = (signs[0] / length, signs[1] / length, signs[2] / length)
    looks_vertical = signs[0] == signs[1] == 0.0
    up: Vec3 = (0.0, 1.0, 0.0) if looks_vertical else (0.0, 0.0, 1.0)
    return StandardView(direction, up)


def ray_box_hit(start: Vec3, direction: Vec3, half: float = 0.5) -> Vec3 | None:
    """First point where the ray hits the cube ``[-half, half]³`` (slab method)."""
    near, far = -math.inf, math.inf
    for i in range(3):
        if abs(direction[i]) < 1e-12:
            if abs(start[i]) > half:
                return None
            continue
        t1 = (-half - start[i]) / direction[i]
        t2 = (half - start[i]) / direction[i]
        near, far = max(near, min(t1, t2)), min(far, max(t1, t2))
    if near > far or far < 0:
        return None
    t = max(near, 0.0)
    return (
        start[0] + t * direction[0],
        start[1] + t * direction[1],
        start[2] + t * direction[2],
    )


def describe(view: StandardView) -> str:
    """ "Vorne", "Oben Rechts", "Vorne Links Oben" …"""
    names = (("x_plus", "x_minus"), ("y_plus", "y_minus"), ("z_plus", "z_minus"))
    parts = [
        LABELS[plus if c > 0 else minus]
        for (plus, minus), c in zip(names, view.direction, strict=True)
        if abs(c) > 1e-9
    ]
    order = {"Vorne": 0, "Hinten": 0, "Links": 1, "Rechts": 1, "Oben": 2, "Unten": 2}
    return " ".join(sorted(parts, key=order.__getitem__))


class ViewCube:
    def __init__(
        self,
        main: vtkRenderer,
        on_view: Callable[[StandardView], None],
    ) -> None:
        """``main``: the 3D view's renderer, followed by the cube; ``on_view``
        is called with the view a click asks for."""
        self.main = main
        self.on_view = on_view
        window = main.GetRenderWindow()
        layer = window.GetNumberOfLayers()
        window.SetNumberOfLayers(layer + 1)
        self.renderer = vtkRenderer()
        self.renderer.SetLayer(layer)
        self.renderer.InteractiveOff()
        window.AddRenderer(self.renderer)
        self.actor = vtkAnnotatedCubeActor()
        self.actor.SetXPlusFaceText(LABELS["x_plus"])
        self.actor.SetXMinusFaceText(LABELS["x_minus"])
        self.actor.SetYPlusFaceText(LABELS["y_plus"])
        self.actor.SetYMinusFaceText(LABELS["y_minus"])
        self.actor.SetZPlusFaceText(LABELS["z_plus"])
        self.actor.SetZMinusFaceText(LABELS["z_minus"])
        self.actor.SetFaceTextScale(0.17)
        # the side labels read upright with Z up
        self.actor.SetXFaceTextRotation(0)
        self.actor.SetYFaceTextRotation(0)
        self.actor.SetZFaceTextRotation(90)
        cube = self.actor.GetCubeProperty()
        cube.SetColor(0.93, 0.94, 0.96)
        cube.SetAmbient(0.35)
        cube.EdgeVisibilityOn()
        cube.SetEdgeColor(0.6, 0.63, 0.68)
        self.actor.GetTextEdgesProperty().SetColor(0.45, 0.47, 0.5)
        self.actor.GetTextEdgesProperty().SetLineWidth(1.0)
        for prop in (
            self.actor.GetXPlusFaceProperty(),
            self.actor.GetXMinusFaceProperty(),
            self.actor.GetYPlusFaceProperty(),
            self.actor.GetYMinusFaceProperty(),
            self.actor.GetZPlusFaceProperty(),
            self.actor.GetZMinusFaceProperty(),
        ):
            prop.SetColor(0.2, 0.24, 0.3)
            prop.SetInterpolationToFlat()
        self.renderer.AddViewProp(self.actor)
        camera = self.renderer.GetActiveCamera()
        camera.ParallelProjectionOn()
        camera.SetParallelScale(0.95)
        self.pixel_ratio = 1.0  # device pixels per logical pixel (set by the view)
        main.AddObserver(vtkCommand.StartEvent, self._follow)

    # ------------------------------------------------------------------ layout
    def _place(self) -> None:
        width, height = self.main.GetRenderWindow().GetSize()
        if width <= 0 or height <= 0:
            return
        side = SIZE_PX * self._ratio()
        margin = MARGIN_PX * self._ratio()
        self.renderer.SetViewport(
            margin / width,
            margin / height,
            min(1.0, (margin + side) / width),
            min(1.0, (margin + side) / height),
        )

    def _ratio(self) -> float:
        """Device pixels per logical pixel (the render window counts device pixels)."""
        return self.pixel_ratio

    def _follow(self, _obj: object = None, _event: str = "") -> None:
        """Turn the cube with the main camera (before every frame)."""
        self._place()
        main = self.main.GetActiveCamera()
        dop = main.GetDirectionOfProjection()
        camera = self.renderer.GetActiveCamera()
        camera.SetFocalPoint(0.0, 0.0, 0.0)
        camera.SetPosition(-4 * dop[0], -4 * dop[1], -4 * dop[2])
        camera.SetViewUp(*main.GetViewUp())
        self.renderer.ResetCameraClippingRange()

    # ------------------------------------------------------------------ mouse
    def contains(self, x: int, y: int) -> bool:
        """``x``, ``y`` in render window pixels (VTK: origin bottom left)."""
        width, height = self.main.GetRenderWindow().GetSize()
        x0, y0, x1, y1 = self.renderer.GetViewport()
        return x0 * width <= x <= x1 * width and y0 * height <= y <= y1 * height

    def pick(self, x: int, y: int) -> StandardView | None:
        """The view a click at ``x``, ``y`` asks for (None: not on the cube)."""
        if not self.contains(x, y):
            return None
        self._follow()
        near, far = self._world(x, y, 0.0), self._world(x, y, 1.0)
        direction = (far[0] - near[0], far[1] - near[1], far[2] - near[2])
        hit = ray_box_hit(near, direction)
        if hit is None:
            return None
        return view_for_pick((2 * hit[0], 2 * hit[1], 2 * hit[2]))  # the cube spans ±0.5

    def _world(self, x: float, y: float, depth: float) -> Vec3:
        self.renderer.SetDisplayPoint(x, y, depth)
        self.renderer.DisplayToWorld()
        wx, wy, wz, w = self.renderer.GetWorldPoint()
        return (wx / w, wy / w, wz / w)

    def click(self, x: int, y: int) -> bool:
        """Handle a left click; False if it is not on the cube."""
        if not self.contains(x, y):
            return False
        view = self.pick(x, y)
        if view is not None:
            self.on_view(view)
        return True  # a click next to the cube in its square does nothing
