"""The room (limits) in the 3D view.

Walls, floor and ceiling are drawn faintly from the inside only (back faces
culled), as in room planners: from outside one looks through the near walls
and sees the far ones behind the furniture. The room's edges are lines, what
a part sticks out of the room is red, a scan of the real room is shown as a
grey reference.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pyvista as pv
from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper, vtkRenderer

from simpledesign.core.geometry.placement import Rotation
from simpledesign.core.geometry.room_scan import load_scan, place_scan
from simpledesign.core.model.limits import Room, ScanRef, Side, part_corners

WALL_COLOR = (0.62, 0.66, 0.72)
EDGE_COLOR = (0.85, 0.42, 0.1)  # orange: not a part
OVER_COLOR = (0.9, 0.12, 0.12)
SCAN_COLOR = (0.8, 0.8, 0.78)

type PartBox = tuple[tuple[float, float, float], tuple[float, float, float], Rotation]


def room_mesh(room: Room) -> pv.PolyData:
    """The room as a closed body (box, cut by the slope)."""
    body = pv.Box(bounds=(0.0, room.width, 0.0, room.depth, 0.0, room.height))
    for side, point, normal in room.planes():
        if side == Side.SLOPE:
            inward = (-normal[0], -normal[1], -normal[2])
            body = body.clip_closed_surface(normal=inward, origin=point)
    result: pv.PolyData = body.triangulate()
    return result


def overhang_mesh(room: Room, parts: Sequence[PartBox], sides: set[Side]) -> pv.PolyData | None:
    """What the parts stick out of the room, as closed pieces."""
    pieces: list[pv.PolyData] = []
    planes = [plane for plane in room.planes() if plane[0] in sides]
    for origin, size, rotation in parts:
        corners = part_corners(origin, size, rotation)
        box = pv.PolyData(corners).delaunay_3d().extract_surface(algorithm="dataset_surface")
        for _side, point, normal in planes:
            piece = box.clip_closed_surface(normal=normal, origin=point)
            if piece.n_cells:
                pieces.append(piece)
    if not pieces:
        return None
    merged = pieces[0].merge(pieces[1:]) if len(pieces) > 1 else pieces[0]
    return merged.extract_surface(algorithm="dataset_surface")


class RoomView:
    def __init__(self, renderer: vtkRenderer, overlay: vtkRenderer) -> None:
        """``renderer``: the parts' layer; ``overlay``: drawn on top (overhangs)."""
        self.visible = True
        self.walls = self._actor(renderer, WALL_COLOR, 0.16)
        self.walls.GetProperty().BackfaceCullingOn()
        self.edges = self._actor(renderer, EDGE_COLOR, 1.0)
        self.edges.GetProperty().SetLineWidth(2.0)
        self.edges.GetProperty().LightingOff()
        self.over = self._actor(overlay, OVER_COLOR, 0.55)
        self.scan = self._actor(renderer, SCAN_COLOR, 0.3)
        self.scan.GetProperty().BackfaceCullingOn()
        self._scan_key: tuple[str, float, str, float] | None = None
        self.scan_error = ""

    @staticmethod
    def _actor(
        renderer: vtkRenderer, color: tuple[float, float, float], opacity: float
    ) -> vtkActor:
        actor = vtkActor()
        actor.SetMapper(vtkPolyDataMapper())
        prop = actor.GetProperty()
        prop.SetColor(*color)
        prop.SetOpacity(opacity)
        actor.PickableOff()
        actor.VisibilityOff()
        renderer.AddActor(actor)
        return actor

    @staticmethod
    def _show(actor: vtkActor, data: pv.PolyData | None) -> None:
        if data is None or not data.n_points:
            actor.VisibilityOff()
            return
        mapper = actor.GetMapper()
        assert isinstance(mapper, vtkPolyDataMapper)
        mapper.SetInputData(data)
        actor.VisibilityOn()

    def update(
        self,
        room: Room | None,
        over_parts: Sequence[PartBox] = (),
        over_sides: set[Side] | None = None,
        scan: ScanRef | None = None,
    ) -> None:
        if room is None or not self.visible:
            for actor in (self.walls, self.edges, self.over, self.scan):
                actor.VisibilityOff()
            return
        body = room_mesh(room)
        inside = body.copy()
        inside.flip_faces(inplace=True)  # seen from inside: the far walls
        self._show(self.walls, inside)
        self._show(self.edges, body.extract_feature_edges(feature_angle=20.0))
        over = overhang_mesh(room, over_parts, over_sides or set()) if over_parts else None
        self._show(self.over, over)
        self._update_scan(scan)

    def _update_scan(self, scan: ScanRef | None) -> None:
        if scan is None:
            self._scan_key = None
            self.scan_error = ""
            self.scan.VisibilityOff()
            return
        path = Path(scan.path)
        try:
            mtime = path.stat().st_mtime
        except OSError:
            self.scan_error = scan.path
            self.scan.VisibilityOff()
            return
        key = (scan.path, mtime, scan.up, scan.scale)
        if key != self._scan_key:
            try:
                points, faces = load_scan(path)
            except OSError, ValueError:
                self.scan_error = scan.path
                self.scan.VisibilityOff()
                return
            self._scan_points, self._scan_faces = points, faces
            self._scan_key = key
        self.scan_error = ""
        placed = place_scan(self._scan_points, scan)
        cells = np.hstack([np.full((len(self._scan_faces), 1), 3), self._scan_faces]).ravel()
        self._show(self.scan, pv.PolyData(placed, cells))
