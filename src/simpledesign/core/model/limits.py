"""Limits: the real room (or niche) the furniture has to fit in.

The room is a box from the origin ``(0, 0, 0)`` - the left front corner on
the floor - to width × depth × height, optionally with a sloped ceiling
(Dachschräge) that comes down towards one wall. Its measures are ordinary
parameters (``Raum_B``, ``Raum_T``, ``Raum_H`` …), so formulas can use them
(``Korpus.y = Raum_T - Korpus.T``), variants can hold several rooms and undo
works as for every other value. :func:`check` tells which parts stick out.

A room can come from a scan of the real room (see ``core/geometry/room_scan``):
the scan file is kept as a reference and drawn over the model.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import TYPE_CHECKING

import numpy as np

from simpledesign.core.geometry.placement import to_world

if TYPE_CHECKING:
    from simpledesign.core.model.document import Document
    from simpledesign.core.model.evaluate import Evaluation

type Vec3 = tuple[float, float, float]

TOLERANCE = 0.05  # mm a part may stick out before it counts (rounding)
# Names of the room parameters (made unique if taken).
PARAMETER_NAMES = {
    "width": "Raum_B",
    "depth": "Raum_T",
    "height": "Raum_H",
    "knee": "Raum_Kniestock",
    "angle": "Raum_Neigung",
}


class Wall(StrEnum):
    """A wall of the room, seen from the front (Y points to the back)."""

    LEFT = "left"  # x = 0
    RIGHT = "right"  # x = width
    FRONT = "front"  # y = 0
    BACK = "back"  # y = depth


@dataclass(frozen=True, slots=True)
class Slope:
    wall: Wall  # the sloped ceiling comes down towards this wall …
    knee: str  # … to this height there (parameter id; Kniestock)
    angle: str  # roof pitch in degrees from the horizontal (parameter id)


@dataclass(frozen=True, slots=True)
class ScanRef:
    """A scanned room shown as a reference: the file and how it is placed.

    Model point = rotate_z(angle) · (scale · upright(file point)) + offset,
    where ``upright`` turns a Y-up file to Z-up (``up == "y"``)."""

    path: str
    up: str = "y"  # "y" or "z": the file's up axis
    scale: float = 1000.0  # file units -> mm
    angle: float = 0.0  # degrees about Z, so the walls run along X and Y
    offset: Vec3 = (0.0, 0.0, 0.0)  # mm, puts the room corner on the origin


@dataclass(frozen=True, slots=True)
class Limits:
    width: str  # parameter ids
    depth: str
    height: str
    slope: Slope | None = None
    scan: ScanRef | None = None

    def parameter_ids(self) -> set[str]:
        ids = {self.width, self.depth, self.height}
        if self.slope is not None:
            ids |= {self.slope.knee, self.slope.angle}
        return ids

    def without_missing(self, parameters: Iterable[str]) -> Limits | None:
        """The limits once parameters were deleted (None: no room left)."""
        existing = set(parameters)
        if not {self.width, self.depth, self.height} <= existing:
            return None
        slope = self.slope
        if slope is not None and not {slope.knee, slope.angle} <= existing:
            return replace(self, slope=None)
        return self


class Side(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    FRONT = "front"
    BACK = "back"
    FLOOR = "floor"
    CEILING = "ceiling"
    SLOPE = "slope"


# ====================================================================== geometry
@dataclass(frozen=True, slots=True)
class Room:
    """The limits with numbers: what :func:`check` and the view work with."""

    width: float
    depth: float
    height: float
    slope_wall: Wall | None = None
    knee: float = 0.0  # height of the ceiling at the slope wall
    angle: float = 0.0  # degrees

    @property
    def hi(self) -> Vec3:
        return (self.width, self.depth, self.height)

    def wall_distance(self, x: float, y: float) -> float:
        """Distance of a point from the slope wall (measured on the floor)."""
        match self.slope_wall:
            case Wall.LEFT:
                return x
            case Wall.RIGHT:
                return self.width - x
            case Wall.FRONT:
                return y
            case Wall.BACK:
                return self.depth - y
        return math.inf

    def ceiling(self, x: float, y: float) -> float:
        """Height of the ceiling above a point of the floor."""
        if self.slope_wall is None:
            return self.height
        rise = math.tan(math.radians(self.angle))
        return min(self.height, self.knee + self.wall_distance(x, y) * rise)

    def planes(self) -> list[tuple[Side, Vec3, Vec3]]:
        """The room's boundary planes: side, a point on it, outward unit normal."""
        w, d, h = self.hi
        result: list[tuple[Side, Vec3, Vec3]] = [
            (Side.LEFT, (0.0, 0.0, 0.0), (-1.0, 0.0, 0.0)),
            (Side.RIGHT, (w, 0.0, 0.0), (1.0, 0.0, 0.0)),
            (Side.FRONT, (0.0, 0.0, 0.0), (0.0, -1.0, 0.0)),
            (Side.BACK, (0.0, d, 0.0), (0.0, 1.0, 0.0)),
            (Side.FLOOR, (0.0, 0.0, 0.0), (0.0, 0.0, -1.0)),
            (Side.CEILING, (0.0, 0.0, h), (0.0, 0.0, 1.0)),
        ]
        if self.slope_wall is not None:
            t = math.tan(math.radians(self.angle))
            point, normal = {
                Wall.LEFT: ((0.0, 0.0, self.knee), (-t, 0.0, 1.0)),
                Wall.RIGHT: ((w, 0.0, self.knee), (t, 0.0, 1.0)),
                Wall.FRONT: ((0.0, 0.0, self.knee), (0.0, -t, 1.0)),
                Wall.BACK: ((0.0, d, self.knee), (0.0, t, 1.0)),
            }[self.slope_wall]
            length = math.sqrt(sum(c * c for c in normal))
            unit = (normal[0] / length, normal[1] / length, normal[2] / length)
            result.append((Side.SLOPE, point, unit))
        return result

    def slope_end(self) -> float:
        """How far from the slope wall the slope meets the flat ceiling
        (clipped to the room)."""
        span = self.width if self.slope_wall in (Wall.LEFT, Wall.RIGHT) else self.depth
        rise = math.tan(math.radians(self.angle))
        if self.slope_wall is None or rise <= 1e-9:
            return 0.0
        return min(max((self.height - self.knee) / rise, 0.0), span)


def room(limits: Limits, evaluation: Evaluation) -> Room | None:
    """The room as numbers (None while a measure is invalid)."""
    try:
        width, depth, height = (
            evaluation.value(limits.width),
            evaluation.value(limits.depth),
            evaluation.value(limits.height),
        )
    except KeyError:
        return None
    if min(width, depth, height) <= 0:
        return None
    if limits.slope is None:
        return Room(width, depth, height)
    try:
        knee = evaluation.value(limits.slope.knee)
        angle = evaluation.value(limits.slope.angle)
    except KeyError:
        return Room(width, depth, height)
    if not 0 < angle < 90 or knee < 0:
        return Room(width, depth, height)
    return Room(width, depth, height, limits.slope.wall, min(knee, height), angle)


# ====================================================================== checks
@dataclass(frozen=True, slots=True)
class Violation:
    board_id: str
    side: Side
    amount: float  # mm the part sticks out


def overhang(room_: Room, corners: np.ndarray) -> dict[Side, float]:
    """How far a part with these world corners (n, 3) sticks out, per side."""
    lo, hi = corners.min(axis=0), corners.max(axis=0)
    result = {
        Side.LEFT: -lo[0],
        Side.RIGHT: hi[0] - room_.width,
        Side.FRONT: -lo[1],
        Side.BACK: hi[1] - room_.depth,
        Side.FLOOR: -lo[2],
        Side.CEILING: hi[2] - room_.height,
    }
    if room_.slope_wall is not None:
        # under the slope; the room is convex, so the corners tell it all
        result[Side.SLOPE] = max(
            (
                float(z) - ceiling
                for x, y, z in corners
                if (ceiling := room_.ceiling(float(x), float(y))) < room_.height - 1e-9
            ),
            default=0.0,
        )
    return {side: float(amount) for side, amount in result.items() if amount > TOLERANCE}


def part_corners(origin: Vec3, size: Vec3, rotation: tuple[int, float] | None) -> np.ndarray:
    local = np.array(
        [[x, y, z] for x in (0, size[0]) for y in (0, size[1]) for z in (0, size[2])],
        dtype=float,
    )
    return to_world(local, origin, rotation)


def check(doc: Document, evaluation: Evaluation) -> list[Violation]:
    """The parts that do not fit in the room (worst side first per part)."""
    if doc.limits is None:
        return []
    room_ = room(doc.limits, evaluation)
    if room_ is None:
        return []
    violations: list[Violation] = []
    for board_id, shapes in evaluation.machining.parts.items():
        board = doc.boards.get(board_id)
        if board is None or not doc.is_visible(board):
            continue
        worst: dict[Side, float] = {}
        for shape in shapes:
            for side, amount in overhang(
                room_, part_corners(shape.origin, shape.size, shape.rotation)
            ).items():
                worst[side] = max(worst.get(side, 0.0), amount)
        for side, amount in sorted(worst.items(), key=lambda item: -item[1]):
            violations.append(Violation(board_id, side, amount))
    return violations
