"""Synthetic room scans as phone apps export them: metres, Y up, turned."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pyvista as pv


def room_body(
    width: float, depth: float, height: float, slope: tuple[float, float] | None
) -> pv.PolyData:
    """The room's inner surface (mm, Z up, corner at 0); ``slope`` = (knee,
    pitch°) coming down to the back wall."""
    body = pv.Box(bounds=(0, width, 0, depth, 0, height), level=6, quads=False)
    if slope is not None:
        knee, pitch = slope
        t = math.tan(math.radians(pitch))
        normal = np.array([0.0, -t, -1.0]) / math.hypot(t, 1.0)  # into the room
        body = body.clip_closed_surface(normal=tuple(normal), origin=(0, depth, knee))
    result: pv.PolyData = body.triangulate()
    result.flip_faces(inplace=True)  # a scan sees the room from inside
    return result


def scan(
    path: Path,
    width: float = 4200.0,
    depth: float = 3100.0,
    height: float = 2500.0,
    slope: tuple[float, float] | None = (1000.0, 40.0),
    turn: float = 17.0,
    clutter: bool = True,
) -> Path:
    """Write a scan of such a room (with a window reveal and a table in it)."""
    parts = [room_body(width, depth, height, slope)]
    if clutter:
        # a window reveal: 250 mm deep, outside the left wall
        parts.append(pv.Box(bounds=(-250, 0, 900, 2100, 900, 2000)).triangulate())
        parts.append(pv.Box(bounds=(1500, 2700, 1000, 1800, 0, 750)).triangulate())  # table
    mesh = parts[0].merge(parts[1:])
    points = np.asarray(mesh.points, dtype=float)
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    x = points[:, 0] * c - points[:, 1] * s + 812.0
    y = points[:, 0] * s + points[:, 1] * c - 433.0
    z = points[:, 2] + 37.0
    # Z up -> Y up (x, y, z) -> (x, z, -y), mm -> m
    mesh.points = np.column_stack((x, z, -y)) / 1000.0
    if path.suffix == ".obj":
        _obj(path, mesh)
    else:
        mesh.save(str(path))
    return path


def _obj(path: Path, mesh: pv.PolyData) -> None:
    faces = np.add(np.asarray(mesh.faces).reshape(-1, 4)[:, 1:], 1)
    lines = [f"v {p[0]:.5f} {p[1]:.5f} {p[2]:.5f}" for p in mesh.points]
    lines += [f"f {a} {b} {c}" for a, b, c in faces]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def scan_glb(path: Path, **kwargs: object) -> Path:
    """The same scan as glTF binary (what Polycam's free plan exports)."""
    obj = scan(path.with_suffix(".obj"), **kwargs)  # type: ignore[arg-type]
    plotter = pv.Plotter(off_screen=True)
    plotter.add_mesh(pv.read(str(obj)))
    plotter.export_gltf(str(path), rotate_scene=False)  # glTF is Y up, like the scan
    plotter.close()
    return path
