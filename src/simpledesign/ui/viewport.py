"""3D viewport: mouse navigation (turntable orbit, pan, zoom), floor grid and axes."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any, Protocol

import pyvista as pv
from PySide6.QtCore import QEasingCurve, QEvent, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent, QKeyEvent
from PySide6.QtWidgets import QWidget
from pyvistaqt import QtInteractor
from vtkmodules.vtkCommonCore import vtkCommand
from vtkmodules.vtkInteractionStyle import vtkInteractorStyleUser
from vtkmodules.vtkRenderingCore import vtkPropPicker, vtkRenderer

from simpledesign.ui.camera import STANDARD_VIEWS, StandardView, Vec3, scale_about, turntable
from simpledesign.ui.library_panel import MIME_TYPE
from simpledesign.ui.view_cube import ViewCube, describe

WHEEL_ZOOM_FACTOR = 1.15
TURN_MS = 300  # the camera turning to a view picked on the view cube

GRID_SIZE_MM = 4000.0
GRID_STEP_MM = 100.0
AXIS_LENGTH_MM = 300.0

# Camera framing when the scene is still empty: a typical piece of furniture.
EMPTY_SCENE_BOUNDS = (0.0, 1000.0, 0.0, 500.0, 0.0, 1000.0)

ORBIT_DEGREES_PER_PX = 0.4
DRAG_TOLERANCE_PX = 3


def slerp(a: Vec3, b: Vec3, t: float) -> Vec3:
    """Unit vector ``t`` of the way from ``a`` to ``b`` along the great circle."""
    dot = max(-1.0, min(1.0, sum(a[i] * b[i] for i in range(3))))
    angle = math.acos(dot)
    if angle < 1e-6:
        return b
    if math.pi - angle < 1e-6:  # opposite: turn about any perpendicular axis
        helper = (0.0, 0.0, 1.0) if abs(a[2]) < 0.9 else (1.0, 0.0, 0.0)
        side = _normalized(_cross(a, helper))
        half = t * math.pi
        return tuple(a[i] * math.cos(half) + side[i] * math.sin(half) for i in range(3))  # type: ignore[return-value]
    sa = math.sin(angle)
    wa, wb = math.sin((1 - t) * angle) / sa, math.sin(t * angle) / sa
    return _normalized(tuple(wa * a[i] + wb * b[i] for i in range(3)))  # type: ignore[arg-type]


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _normalized(v: Vec3) -> Vec3:
    length = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    return (v[0] / length, v[1] / length, v[2] / length) if length > 1e-12 else (0.0, 0.0, 1.0)


def _orthogonal_up(up: Vec3, direction: Vec3) -> Vec3:
    """``up`` made perpendicular to the view direction (VTK wants that)."""
    d = sum(up[i] * direction[i] for i in range(3))
    fixed = (up[0] - d * direction[0], up[1] - d * direction[1], up[2] - d * direction[2])
    if math.sqrt(sum(c * c for c in fixed)) < 1e-6:
        fixed = _cross(direction, (1.0, 0.0, 0.0))
    return _normalized(fixed)


def world_per_pixel(renderer: vtkRenderer, point: Vec3) -> float:
    """Size of one screen pixel in world units at ``point``."""
    camera = renderer.GetActiveCamera()
    height = max(renderer.GetSize()[1], 1)
    if camera.GetParallelProjection():
        return float(2.0 * camera.GetParallelScale() / height)
    position = camera.GetPosition()
    direction = camera.GetDirectionOfProjection()
    depth = sum((point[i] - position[i]) * direction[i] for i in range(3))
    return 2.0 * max(depth, 1e-6) * math.tan(math.radians(camera.GetViewAngle() / 2)) / height


class PointerHandler(Protocol):
    """Receives the mouse events that are not camera navigation."""

    def press(self, x: int, y: int, ctrl: bool) -> bool:
        """Left button down. True if the handler takes the drag (gizmo, part);
        otherwise a drag orbits the camera."""
        ...

    def move(self, x: int, y: int) -> bool:
        """Mouse moved with the left button down. True if consumed."""
        ...

    def release(self, x: int, y: int, ctrl: bool) -> None: ...

    def hover(self, x: int, y: int) -> None:
        """Mouse moved without a button."""
        ...

    def context_menu(self, x: int, y: int) -> None:
        """Right click without moving."""
        ...

    def cancel(self) -> None:
        """Escape: abort a running drag."""
        ...

    def type_key(self, key: int, text: str) -> bool:
        """A key pressed in the view (type a value while dragging). True if used."""
        ...


_RELEASE_BUTTON = {
    "LeftButtonReleaseEvent": "left",
    "MiddleButtonReleaseEvent": "middle",
    "RightButtonReleaseEvent": "right",
}


class FusionInteractorStyle(vtkInteractorStyleUser):
    """Mouse mapping:

    * left drag on empty space   → orbit (turntable, Z stays up) about the point
      under the cursor; with Shift → selection rectangle (``box_update`` /
      ``box_finish`` of the handler, if it has them)
    * left click / drag on a part or gizmo arrow → ``pointer_handler`` (select, move)
    * middle drag                → pan, Shift + middle drag → orbit
    * right drag                 → pan, right click → context menu
    * mouse wheel                → zoom towards the point under the cursor

    Observers registered on the style *replace* VTK's default handlers.
    """

    def __init__(self) -> None:
        super().__init__()
        self._picker = vtkPropPicker()
        self.pointer_handler: PointerHandler | None = None
        # Widgets drawn over the view (view cube): they take clicks and hovers
        # in their area first. Return True if the event was theirs.
        self.overlay_click: Callable[[int, int], bool] | None = None
        self.overlay_hover: Callable[[int, int], bool] | None = None
        self._button: str | None = None  # "left" / "middle" / "right"
        self._mode: str | None = None  # "handler" / "orbit" / "pan" / None (undecided)
        self._press: tuple[int, int] = (0, 0)
        self._last: tuple[int, int] = (0, 0)
        self._pivot: Vec3 = (0.0, 0.0, 0.0)
        for event, handler in (
            (vtkCommand.LeftButtonPressEvent, self._on_left_press),
            (vtkCommand.LeftButtonReleaseEvent, self._on_release),
            (vtkCommand.MiddleButtonPressEvent, self._on_middle_press),
            (vtkCommand.MiddleButtonReleaseEvent, self._on_release),
            (vtkCommand.RightButtonPressEvent, self._on_right_press),
            (vtkCommand.RightButtonReleaseEvent, self._on_release),
            (vtkCommand.MouseMoveEvent, self._on_mouse_move),
            (vtkCommand.MouseWheelForwardEvent, self._on_wheel_forward),
            (vtkCommand.MouseWheelBackwardEvent, self._on_wheel_backward),
            # VTK's built-in key bindings ("q"/"e" quit, "w" wireframe, …) must not fire.
            (vtkCommand.CharEvent, self._ignore),
            (vtkCommand.KeyPressEvent, self._ignore),
        ):
            self.AddObserver(event, handler)

    # ------------------------------------------------------------------ helpers
    def _ignore(self, _obj: Any, _event: str) -> None:
        return

    def _position(self) -> tuple[int, int]:
        x, y = self.GetInteractor().GetEventPosition()
        return int(x), int(y)

    def _renderer(self) -> vtkRenderer | None:
        renderer: vtkRenderer | None = self.GetDefaultRenderer()
        if renderer is None:
            x, y = self._position()
            self.FindPokedRenderer(x, y)
            renderer = self.GetCurrentRenderer()
        return renderer

    def _start(self, button: str, mode: str | None) -> None:
        self._button = button
        self._mode = mode
        self._press = self._last = self._position()
        if mode == "orbit":
            self._pivot = self._pick_pivot(*self._press)

    def _pick_pivot(self, x: int, y: int) -> Vec3:
        renderer = self._renderer()
        if renderer is None:
            return (0.0, 0.0, 0.0)
        if self._picker.Pick(x, y, 0, renderer):
            px, py, pz = self._picker.GetPickPosition()
            return (px, py, pz)
        fx, fy, fz = renderer.GetActiveCamera().GetFocalPoint()
        return (fx, fy, fz)

    # ------------------------------------------------------------------ buttons
    def _on_left_press(self, _obj: Any, _event: str) -> None:
        if self._button is not None:
            return
        x, y = self._position()
        if self.overlay_click is not None and self.overlay_click(x, y):
            self._start("left", "overlay")
            return
        ctrl = bool(self.GetInteractor().GetControlKey())
        owned = self.pointer_handler is not None and self.pointer_handler.press(x, y, ctrl)
        box = not owned and self.GetInteractor().GetShiftKey() and self._box_handler() is not None
        self._start("left", "handler" if owned else "box" if box else None)

    def _box_handler(self) -> Any:
        """The handler if it selects by rectangle (the scene, not a click tool)."""
        handler = self.pointer_handler
        return handler if callable(getattr(handler, "box_finish", None)) else None

    def _on_middle_press(self, _obj: Any, _event: str) -> None:
        if self._button is None:
            self._start("middle", "orbit" if self.GetInteractor().GetShiftKey() else "pan")

    def _on_right_press(self, _obj: Any, _event: str) -> None:
        if self._button is None:
            self._start("right", None)

    def _on_release(self, _obj: Any, event: str) -> None:
        button = _RELEASE_BUTTON.get(event)
        if button is None or button != self._button:
            return
        x, y = self._position()
        mode = self._mode
        self._button = self._mode = None
        handler = self.pointer_handler
        if handler is None or mode == "overlay":
            return
        if mode == "box":
            box = self._box_handler()
            if box is not None:
                ctrl = bool(self.GetInteractor().GetControlKey())
                box.box_finish(self._press, (x, y), ctrl)
            return
        if button == "left" and mode in ("handler", None):
            handler.release(x, y, bool(self.GetInteractor().GetControlKey()))
        elif button == "right" and mode is None:
            handler.context_menu(x, y)

    def _on_mouse_move(self, _obj: Any, _event: str) -> None:
        x, y = self._position()
        handler = self.pointer_handler
        if self._button is None:
            if self.overlay_hover is not None and self.overlay_hover(x, y):
                return
            if handler is not None:
                handler.hover(x, y)
            return
        if self._mode == "overlay":
            return
        if self._mode == "handler":
            if handler is not None:
                handler.move(x, y)
            return
        if self._mode == "box":
            box = self._box_handler()
            if box is not None:
                box.box_update(self._press, (x, y))
            return
        if self._mode is None:
            if max(abs(x - self._press[0]), abs(y - self._press[1])) <= DRAG_TOLERANCE_PX:
                return
            self._mode = "orbit" if self._button == "left" else "pan"
            if self._mode == "orbit":
                self._pivot = self._pick_pivot(*self._press)
        dx, dy = x - self._last[0], y - self._last[1]
        self._last = (x, y)
        if self._mode == "orbit":
            self.orbit(dx, dy)
        elif self._mode == "pan":
            self.pan(dx, dy)

    @property
    def idle(self) -> bool:
        """No mouse button is held."""
        return self._button is None

    def cancel(self) -> None:
        """Escape: end any navigation and abort the handler's drag."""
        self._button = self._mode = None
        if self.pointer_handler is not None:
            self.pointer_handler.cancel()

    # ------------------------------------------------------------------ camera
    def set_pivot(self, pivot: Vec3) -> None:
        self._pivot = pivot

    def orbit(self, dx: float, dy: float) -> None:
        """Turntable orbit about the current pivot by a mouse movement in pixels."""
        renderer = self._renderer()
        if renderer is None:
            return
        camera = renderer.GetActiveCamera()
        position, focal, up = turntable(
            camera.GetPosition(),
            camera.GetFocalPoint(),
            camera.GetViewUp(),
            self._pivot,
            -dx * ORBIT_DEGREES_PER_PX,
            -dy * ORBIT_DEGREES_PER_PX,
        )
        camera.SetPosition(*position)
        camera.SetFocalPoint(*focal)
        camera.SetViewUp(*up)
        camera.OrthogonalizeViewUp()
        self._update(renderer)

    def pan(self, dx: float, dy: float) -> None:
        """Move the view so the scene follows the mouse."""
        renderer = self._renderer()
        if renderer is None:
            return
        camera = renderer.GetActiveCamera()
        focal = camera.GetFocalPoint()
        scale = world_per_pixel(renderer, focal)
        up = camera.GetViewUp()
        direction = camera.GetDirectionOfProjection()
        right = (
            direction[1] * up[2] - direction[2] * up[1],
            direction[2] * up[0] - direction[0] * up[2],
            direction[0] * up[1] - direction[1] * up[0],
        )
        shift = [-(dx * right[i] + dy * up[i]) * scale for i in range(3)]
        position = camera.GetPosition()
        camera.SetFocalPoint(focal[0] + shift[0], focal[1] + shift[1], focal[2] + shift[2])
        camera.SetPosition(position[0] + shift[0], position[1] + shift[1], position[2] + shift[2])
        self._update(renderer)

    def _update(self, renderer: vtkRenderer) -> None:
        renderer.ResetCameraClippingRange()
        self.GetInteractor().Render()

    # ------------------------------------------------------------------ zoom
    def _on_wheel_forward(self, _obj: Any, _event: str) -> None:
        self.zoom_to_cursor(WHEEL_ZOOM_FACTOR)

    def _on_wheel_backward(self, _obj: Any, _event: str) -> None:
        self.zoom_to_cursor(1.0 / WHEEL_ZOOM_FACTOR)

    def zoom_to_cursor(self, factor: float) -> None:
        renderer = self._renderer()
        if renderer is None:
            return
        interactor = self.GetInteractor()
        camera = renderer.GetActiveCamera()
        x, y = interactor.GetEventPosition()

        # Prefer the surface under the cursor; otherwise use the focal-plane depth.
        target: Vec3
        if self._picker.Pick(x, y, 0, renderer):
            px, py, pz = self._picker.GetPickPosition()
            target = (px, py, pz)
        else:
            renderer.SetWorldPoint(*camera.GetFocalPoint(), 1.0)
            renderer.WorldToDisplay()
            depth = renderer.GetDisplayPoint()[2]
            renderer.SetDisplayPoint(x, y, depth)
            renderer.DisplayToWorld()
            wx, wy, wz, w = renderer.GetWorldPoint()
            target = (wx / w, wy / w, wz / w)

        camera.SetPosition(*scale_about(camera.GetPosition(), target, factor))
        camera.SetFocalPoint(*scale_about(camera.GetFocalPoint(), target, factor))
        if camera.GetParallelProjection():
            camera.SetParallelScale(camera.GetParallelScale() / factor)
        self._update(renderer)


class Viewport(QtInteractor):
    """The central 3D view."""

    # A furniture template was dropped: (template key, x, y in widget pixels).
    template_dropped = Signal(str, int, int)
    # Enter or Space with nothing to apply: repeat the last command.
    repeat_requested = Signal()
    # A hint for the status bar (e.g. what a click on the view cube shows).
    hint = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, auto_update=False, multi_samples=8)
        self.setAcceptDrops(True)
        # Not named `style`: that would shadow QWidget.style().
        self.interaction_style = FusionInteractorStyle()
        self.iren.interactor.SetInteractorStyle(self.interaction_style)
        self.interaction_style.SetDefaultRenderer(self.renderer)

        # pyvista is deprecating positional arguments → always pass keywords.
        # The ignores work around pyvista's functools.wraps typing, not our code.
        self.set_background(color="#dfe4ea", top="#ffffff")  # type: ignore[call-arg]
        self.enable_anti_aliasing(aa_type="ssaa")
        self._add_grid()
        self._add_origin_axes()
        self.renderer.AddObserver(vtkCommand.StartEvent, self._fit_clipping_range)
        self.view_cube = ViewCube(self.renderer, self.turn_to)
        self.view_cube.pixel_ratio = self.devicePixelRatioF()
        self.interaction_style.overlay_click = self.view_cube.click
        self.interaction_style.overlay_hover = self._hover_cube
        self._on_cube = False
        self.turn_ms = TURN_MS
        self._turn: QVariantAnimation | None = None
        self.show_view("iso")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        handler = self.interaction_style.pointer_handler
        if event.key() == Qt.Key.Key_Escape:
            escape = getattr(handler, "escape", None)
            if callable(escape) and self.interaction_style.idle:
                escape()  # nothing to stop: Esc clears the selection
            else:
                self.interaction_style.cancel()
            event.accept()
            return
        lock_axis = getattr(handler, "lock_axis", None)
        if callable(lock_axis) and lock_axis(event.key()):
            event.accept()
            return
        if handler is not None and handler.type_key(event.key(), event.text()):
            event.accept()
            return
        repeat = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space)
        if event.key() in repeat and self.interaction_style.idle:
            self.repeat_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)  # type: ignore[no-untyped-call]

    def event(self, event: QEvent) -> bool:
        # While a value is typed its keys ("m" of "60cm", digits, Enter) go to
        # the input, not to the shortcuts of the same keys (M: measure …).
        if event.type() == QEvent.Type.ShortcutOverride and isinstance(event, QKeyEvent):
            wants = getattr(self.interaction_style.pointer_handler, "wants_key", None)
            plain = event.modifiers() & ~Qt.KeyboardModifier.ShiftModifier == (
                Qt.KeyboardModifier.NoModifier
            )
            if plain and callable(wants) and wants(event.key(), event.text()):
                event.accept()
                return True
        return bool(super().event(event))

    def leaveEvent(self, event: QEvent) -> None:
        # the part under the cursor is no longer under it
        clear = getattr(self.interaction_style.pointer_handler, "set_hover_board", None)
        if callable(clear):
            clear(None)
        super().leaveEvent(event)  # type: ignore[no-untyped-call]

    # ------------------------------------------------------------------ drag & drop
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasFormat(MIME_TYPE):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if event.mimeData().hasFormat(MIME_TYPE):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        data = event.mimeData()
        if not data.hasFormat(MIME_TYPE):
            event.ignore()
            return
        key = bytes(data.data(MIME_TYPE).data()).decode("utf-8")
        position = event.position()
        event.acceptProposedAction()
        self.template_dropped.emit(key, round(position.x()), round(position.y()))

    def to_display(self, x: float, y: float) -> tuple[int, int]:
        """Widget (logical) pixels → VTK display pixels (device pixels, y up)."""
        ratio = self.devicePixelRatioF()
        height = self.renderer.GetSize()[1]
        return round(x * ratio), round(height - y * ratio - 1)

    # ------------------------------------------------------------------ scene helpers
    def _add_grid(self) -> None:
        cells = int(GRID_SIZE_MM / GRID_STEP_MM)
        plane = pv.Plane(
            center=(0, 0, 0),
            direction=(0, 0, 1),
            i_size=GRID_SIZE_MM,
            j_size=GRID_SIZE_MM,
            i_resolution=cells,
            j_resolution=cells,
        )
        actor = self.add_mesh(
            plane,
            style="wireframe",
            color="#9aa5b1",
            opacity=0.35,
            pickable=False,
            name="grid",
            reset_camera=False,
        )
        # The grid must not influence "fit view".
        actor.SetUseBounds(False)

    def _add_origin_axes(self) -> None:
        for name, end, color in (
            ("axis_x", (AXIS_LENGTH_MM, 0, 0), "#d64545"),
            ("axis_y", (0, AXIS_LENGTH_MM, 0), "#3fa34d"),
            ("axis_z", (0, 0, AXIS_LENGTH_MM), "#3b6fd6"),
        ):
            actor = self.add_mesh(
                pv.Line(pointa=(0, 0, 0), pointb=end),
                color=color,
                line_width=3,
                pickable=False,
                name=name,
                reset_camera=False,
            )
            actor.SetUseBounds(False)

    def _fit_clipping_range(self, _obj: Any = None, _event: str = "") -> None:
        """Near and far planes around the parts *and* the grid and axes.

        Those don't count for "fit view" (``SetUseBounds(False)``), so VTK's own
        clipping range leaves them out: zoomed out, the far plane cut the grid
        off in a straight line."""
        half = GRID_SIZE_MM / 2
        bounds = [-half, half, -half, half, 0.0, AXIS_LENGTH_MM]
        parts = self.renderer.ComputeVisiblePropBounds()
        if parts[0] <= parts[1]:  # not empty
            for i in range(3):
                bounds[2 * i] = min(bounds[2 * i], parts[2 * i])
                bounds[2 * i + 1] = max(bounds[2 * i + 1], parts[2 * i + 1])
        self.renderer.ResetCameraClippingRange(*bounds)

    # ------------------------------------------------------------------ camera
    def show_view(self, name: str) -> None:
        """Switch to a standard view (``front``, ``top``, ``right``, ``iso`` …) and fit."""
        view = STANDARD_VIEWS[name]
        camera = self.renderer.GetActiveCamera()
        camera.SetFocalPoint(0.0, 0.0, 0.0)
        camera.SetPosition(*view.direction)
        camera.SetViewUp(*view.up)
        self.fit_view()

    def turn_to(self, view: StandardView) -> None:
        """Look from ``view`` (view cube): the camera turns there smoothly about
        the point it looks at, keeping the zoom."""
        camera = self.renderer.GetActiveCamera()
        focal = camera.GetFocalPoint()
        position = camera.GetPosition()
        distance = math.dist(position, focal)
        start = tuple((position[i] - focal[i]) / distance for i in range(3))
        start_up = camera.GetViewUp()
        if self._turn is not None:
            self._turn.stop()

        def step(t: float) -> None:
            direction = slerp(start, view.direction, t)
            up = _orthogonal_up(slerp(start_up, view.up, t), direction)
            camera.SetPosition(*(focal[i] + distance * direction[i] for i in range(3)))
            camera.SetViewUp(*up)
            self.renderer.ResetCameraClippingRange()
            self.render()

        if self.turn_ms <= 0:
            step(1.0)
            return
        animation = self._turn = QVariantAnimation(self)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setDuration(self.turn_ms)
        animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        animation.valueChanged.connect(lambda value: step(float(value)))
        animation.start()

    def _hover_cube(self, x: int, y: int) -> bool:
        view = self.view_cube.pick(x, y)
        on_cube = self.view_cube.contains(x, y)
        if on_cube:
            text = self.tr("Ansicht von {0} (Klick)").format(describe(view)) if view else ""
            self.hint.emit(text)
        elif self._on_cube:
            self.hint.emit("")
        self._on_cube = on_cube
        return on_cube

    def fit_view(self) -> None:
        """Zoom so that all parts are visible (or a default box if empty)."""
        bounds = self.renderer.ComputeVisiblePropBounds()
        if bounds[0] > bounds[1]:  # VTK signals "no visible props" with min > max
            self.renderer.ResetCamera(EMPTY_SCENE_BOUNDS)
        else:
            self.renderer.ResetCamera(bounds)
        self.render()
