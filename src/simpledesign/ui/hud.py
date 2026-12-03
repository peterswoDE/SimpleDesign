"""Heads-up display in the 3D view: text next to the cursor.

Like Fusion's input box at the gizmo or SketchUp's measurement next to the
pointer, the value of a drag or a typed input is shown where the eyes are,
not only in the status bar.
"""

from __future__ import annotations

from vtkmodules.vtkRenderingCore import vtkRenderer, vtkTextActor

OFFSET_PX = (18, -30)  # right of and below the cursor (VTK: y up)


def top_layer(renderer: vtkRenderer) -> vtkRenderer:
    """A new 2D renderer above all layers of ``renderer``'s window."""
    window = renderer.GetRenderWindow()
    layer = window.GetNumberOfLayers()
    window.SetNumberOfLayers(layer + 1)
    top = vtkRenderer()
    top.SetLayer(layer)
    top.InteractiveOff()
    window.AddRenderer(top)
    return top


class CursorLabel:
    def __init__(self, renderer: vtkRenderer) -> None:
        self.actor = vtkTextActor()
        prop = self.actor.GetTextProperty()
        prop.SetFontSize(15)
        prop.SetColor(0.1, 0.1, 0.12)
        prop.SetBackgroundColor(1.0, 1.0, 0.92)
        prop.SetBackgroundOpacity(0.92)
        prop.SetFrame(True)
        prop.SetFrameColor(0.18, 0.49, 0.88)
        prop.SetFrameWidth(1)
        self.actor.VisibilityOff()
        renderer.AddViewProp(self.actor)

    def show(self, text: str, x: float, y: float) -> None:
        self.actor.SetInput(f" {text} ")
        self.actor.SetDisplayPosition(round(x + OFFSET_PX[0]), round(y + OFFSET_PX[1]))
        self.actor.VisibilityOn()

    def hide(self) -> None:
        self.actor.VisibilityOff()

    @property
    def visible(self) -> bool:
        return bool(self.actor.GetVisibility())

    @property
    def text(self) -> str:
        return str(self.actor.GetInput()).strip() if self.visible else ""
