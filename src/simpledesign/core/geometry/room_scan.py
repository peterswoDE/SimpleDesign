"""Measures of a real room from a 3D scan (phone apps with LiDAR or photos:
Polycam, 3d Scanner App, Scaniverse … export OBJ, glTF/GLB, PLY or STL).

The scan is turned upright (Z up), scaled to mm and turned about Z so that
its walls run along X and Y. Walls, floor and ceiling are found as the outer
planes that hold much surface - a window reveal, a door opening or a piece of
furniture in the scan holds little and does not count. A sloped ceiling
(Dachschräge) is found from the surfaces that face down at an angle.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from simpledesign.core.model.limits import ScanRef, Wall

SUFFIXES = (".obj", ".glb", ".gltf", ".ply", ".stl")
BIN_MM = 10.0  # resolution of the plane search
STRONG = 0.25  # a plane counts with at least this share of the largest one
Y_UP_SUFFIXES = (".obj", ".glb", ".gltf")  # usual in phone scans (ARKit, glTF)


@dataclass(frozen=True, slots=True)
class ScanFit:
    """What :func:`analyse` found: how to place the scan and the room's measures."""

    scan: ScanRef
    width: float  # mm
    depth: float
    height: float
    slope: tuple[Wall, float, float] | None = None  # wall, knee height, pitch (°)


# ====================================================================== files
def load_scan(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Points (n, 3) and triangles (m, 3) of a mesh file. Raises ValueError."""
    import pyvista as pv

    if path.suffix.lower() not in SUFFIXES:
        raise ValueError(f"unsupported file type {path.suffix}")
    try:
        data = pv.read(str(path))
    except Exception as error:  # readers raise all kinds of errors
        raise ValueError(f"cannot read {path.name}: {error}") from error
    if isinstance(data, pv.MultiBlock):
        data = data.combine()
    mesh = data.extract_surface(algorithm="dataset_surface").triangulate().clean()
    if mesh.n_cells == 0:
        raise ValueError(f"{path.name} holds no surfaces")
    faces = np.asarray(mesh.faces).reshape(-1, 4)[:, 1:]
    return np.asarray(mesh.points, dtype=float), faces.astype(np.int64)


def upright(points: np.ndarray, up: str) -> np.ndarray:
    """Turn a Y-up mesh Z-up (x stays, y becomes -z, z becomes y)."""
    if up == "z":
        return points.astype(float)
    return np.column_stack((points[:, 0], -points[:, 2], points[:, 1]))


def place_scan(points: np.ndarray, scan: ScanRef) -> np.ndarray:
    """File points -> model points (mm), as the scan reference says."""
    p = upright(points, scan.up) * scan.scale
    c, s = math.cos(math.radians(scan.angle)), math.sin(math.radians(scan.angle))
    x, y = p[:, 0] * c - p[:, 1] * s, p[:, 0] * s + p[:, 1] * c
    placed: np.ndarray = np.column_stack((x, y, p[:, 2])) + np.asarray(scan.offset)
    return placed


# ====================================================================== guesses
def guess_up(points: np.ndarray, suffix: str) -> str:
    """The file's up axis: the one along which the scan is as high as a room
    (if exactly one is), else what the file type usually has."""
    extent = points.max(axis=0) - points.min(axis=0)
    scale = guess_scale(points)
    room_like = [axis for axis, i in (("y", 1), ("z", 2)) if 1700 <= extent[i] * scale <= 4000]
    if len(room_like) == 1:
        return room_like[0]
    return "y" if suffix.lower() in Y_UP_SUFFIXES else "z"


def guess_scale(points: np.ndarray) -> float:
    """File units -> mm: metres (phone scans), centimetres or millimetres."""
    extent = float((points.max(axis=0) - points.min(axis=0)).max())
    if extent < 50:
        return 1000.0
    if extent < 2000:
        return 10.0
    return 1.0


# ====================================================================== analysis
def _triangles(points: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, ...]:
    a, b, c = points[faces[:, 0]], points[faces[:, 1]], points[faces[:, 2]]
    cross = np.cross(b - a, c - a)
    length = np.linalg.norm(cross, axis=1)
    keep = length > 1e-12
    normals = cross[keep] / length[keep, None]
    return normals, length[keep] / 2, (a[keep] + b[keep] + c[keep]) / 3


def wall_angle(normals: np.ndarray, areas: np.ndarray) -> float:
    """Direction of the walls in degrees (-45 … 45): the turn about Z that
    lines them up with X and Y."""
    vertical = np.abs(normals[:, 2]) < 0.3
    if not vertical.any():
        return 0.0
    theta = np.arctan2(normals[vertical, 1], normals[vertical, 0])
    weights = areas[vertical]
    # walls are 90° apart: fold the angles four times round the circle
    folded = np.exp(4j * theta)
    histogram = np.zeros(360, dtype=complex)
    bins = ((np.angle(folded) + np.pi) / (2 * np.pi) * 360).astype(int) % 360
    np.add.at(histogram, bins, weights * folded)
    peak = int(np.argmax(np.abs(histogram)))
    near = np.abs(((bins - peak + 180) % 360) - 180) <= 8
    mean = np.sum(weights[near] * folded[near])
    return float(math.degrees(np.angle(mean) / 4))


def _planes(coords: np.ndarray, weights: np.ndarray) -> tuple[float, float] | None:
    """The lowest and the highest plane holding much surface."""
    if coords.size == 0:
        return None
    lo = math.floor(coords.min() / BIN_MM)
    bins = (np.floor(coords / BIN_MM) - lo).astype(int)
    histogram = np.bincount(bins, weights=weights)
    # neighbour bins belong to the same plane (scan noise)
    smooth = (
        histogram + np.concatenate(([0.0], histogram[:-1])) + np.concatenate((histogram[1:], [0.0]))
    )
    strong = np.nonzero(smooth >= STRONG * smooth.max())[0]
    if strong.size == 0:
        return None

    def centre(index: int) -> float:
        """The plane's position: mean of the surface near this bin."""
        near = np.abs(bins - index) <= 1
        return float(np.average(coords[near], weights=weights[near] + 1e-12))

    return centre(int(strong[0])), centre(int(strong[-1]))


def _quantiles(coords: np.ndarray) -> tuple[float, float]:
    return float(np.quantile(coords, 0.005)), float(np.quantile(coords, 0.995))


def analyse(
    points: np.ndarray,
    faces: np.ndarray,
    path: str,
    up: str | None = None,
    scale: float | None = None,
) -> ScanFit:
    """Find the room in a scan. ``up`` and ``scale`` are guessed if not given."""
    if len(points) < 4 or len(faces) == 0:
        raise ValueError("the scan holds no surfaces")
    up = up or guess_up(points, Path(path).suffix)
    scale = scale or guess_scale(points)
    p = upright(points, up) * scale
    normals, areas, centres = _triangles(p, faces)
    if areas.size == 0:
        raise ValueError("the scan holds no surfaces")
    angle = -wall_angle(normals, areas)
    turned = ScanRef(path, up, scale, angle)
    p = place_scan(points, turned)
    normals, areas, centres = _triangles(p, faces)

    bounds: list[tuple[float, float]] = []
    for axis in range(3):
        facing = np.abs(normals[:, axis]) > 0.95
        found = _planes(centres[facing, axis], areas[facing])
        if found is None or found[1] - found[0] < 100:
            found = _quantiles(p[:, axis])
        bounds.append(found)
    offset = (-bounds[0][0], -bounds[1][0], -bounds[2][0])
    width, depth, height = (hi - lo for lo, hi in bounds)
    scan = ScanRef(path, up, scale, round(angle, 3), offset)
    shifted = centres + np.asarray(offset)
    slope = _slope(normals, areas, shifted, (width, depth, height))
    return ScanFit(scan, round(width), round(depth), round(height), slope)


def _slope(
    normals: np.ndarray,
    areas: np.ndarray,
    centres: np.ndarray,
    size: tuple[float, float, float],
) -> tuple[Wall, float, float] | None:
    """A sloped ceiling: surfaces facing down at an angle, high up, much of them."""
    width, depth, height = size
    # scans do not agree on which way their surfaces face: make all face down
    normals = normals * np.where(normals[:, 2] > 0, -1.0, 1.0)[:, None]
    tilted = (normals[:, 2] < -0.2) & (normals[:, 2] > -0.95) & (centres[:, 2] > 0.3 * height)
    ceiling = ((normals[:, 2] <= -0.95) & (centres[:, 2] > 0.5 * height)) | tilted
    if not tilted.any() or areas[tilted].sum() < 0.15 * areas[ceiling].sum():
        return None
    w = areas[tilted]
    nx, ny = np.average(normals[tilted, 0], weights=w), np.average(normals[tilted, 1], weights=w)
    # the surface faces away from the wall it comes down to
    if abs(nx) >= abs(ny):
        wall = Wall.LEFT if nx > 0 else Wall.RIGHT
    else:
        wall = Wall.FRONT if ny > 0 else Wall.BACK
    pitch = float(np.degrees(np.arccos(np.average(-normals[tilted, 2], weights=w))))
    x, y, z = centres[tilted, 0], centres[tilted, 1], centres[tilted, 2]
    distance = {Wall.LEFT: x, Wall.RIGHT: width - x, Wall.FRONT: y, Wall.BACK: depth - y}[wall]
    knee = float(np.average(z - distance * math.tan(math.radians(pitch)), weights=w))
    return wall, round(min(max(knee, 0.0), height)), round(pitch * 2) / 2
