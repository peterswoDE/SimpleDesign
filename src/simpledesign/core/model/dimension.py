"""Dimensions kept in the model: the distance between two parallel faces.

A dimension refers to faces of parts, not to numbers, so it follows the
model: change a parameter or move a part and the dimension shows the new
distance. It disappears with its parts (and is skipped while one of them is
rotated or the faces are no longer parallel).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simpledesign.core.model.evaluate import Evaluation

type Vec3 = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class FaceRef:
    board_id: str
    axis: int  # world axis of the face normal (0 = X, 1 = Y, 2 = Z)
    high: bool  # the face at the high end of the part's box along ``axis``
    copy: int = 0  # which copy of a part repeated in a row


@dataclass(slots=True)
class Dimension:
    id: str
    first: FaceRef  # the reference face
    second: FaceRef  # the dimension line starts on this face …
    at: tuple[float, float]  # … here, as fractions of its two other axes (0 … 1)

    def board_ids(self) -> set[str]:
        return {self.first.board_id, self.second.board_id}


@dataclass(frozen=True, slots=True)
class DimensionLine:
    start: Vec3  # on the second face
    end: Vec3  # square across to the first face's plane
    value: float  # the distance, mm


def _box(ref: FaceRef, evaluation: Evaluation) -> tuple[Vec3, Vec3] | None:
    state = evaluation.boards.get(ref.board_id)
    if state is None or state.rotated:
        return None
    origins = state.instance_origins()
    if not 0 <= ref.copy < len(origins):
        return None
    lo = origins[ref.copy]
    size = state.size
    return lo, (lo[0] + size[0], lo[1] + size[1], lo[2] + size[2])


def plane(ref: FaceRef, evaluation: Evaluation) -> float | None:
    box = _box(ref, evaluation)
    if box is None:
        return None
    return box[1 if ref.high else 0][ref.axis]


def locate(dimension: Dimension, evaluation: Evaluation) -> DimensionLine | None:
    """Where the dimension is drawn now, and its value (None: cannot be shown)."""
    first, second = dimension.first, dimension.second
    if first.axis != second.axis:
        return None
    reference = plane(first, evaluation)
    box = _box(second, evaluation)
    if reference is None or box is None:
        return None
    lo, hi = box
    axis = second.axis
    start = [0.0, 0.0, 0.0]
    others = [k for k in range(3) if k != axis]
    for k, fraction in zip(others, dimension.at, strict=True):
        start[k] = lo[k] + min(max(fraction, 0.0), 1.0) * (hi[k] - lo[k])
    start[axis] = (hi if second.high else lo)[axis]
    end = list(start)
    end[axis] = reference
    return DimensionLine(
        (start[0], start[1], start[2]),
        (end[0], end[1], end[2]),
        abs(start[axis] - reference),
    )


def fractions(point: Vec3, ref: FaceRef, evaluation: Evaluation) -> tuple[float, float]:
    """``point`` on the face ``ref`` as fractions of the face (for ``Dimension.at``)."""
    box = _box(ref, evaluation)
    if box is None:
        return 0.5, 0.5
    lo, hi = box
    result = []
    for k in (k for k in range(3) if k != ref.axis):
        span = hi[k] - lo[k]
        result.append(min(max((point[k] - lo[k]) / span, 0.0), 1.0) if span > 1e-9 else 0.5)
    return result[0], result[1]
