"""Values typed into the 3D view (distance, size, angle).

Like SketchUp's measurements box or Fusion's input field the value may be a
small calculation with units:

* ``600/2``, ``2*18 + 5``, ``(800-36)/3`` – the safe formula parser, no names;
* ``60cm``, ``0,5m``, ``2"`` / ``2in``, ``1'`` / ``1ft`` – converted to mm;
* decimal comma or point.

While typing, an incomplete input (``600/``) has no value yet.
"""

from __future__ import annotations

import re

from simpledesign.core.params.errors import FormulaError
from simpledesign.core.params.expression import Ref, evaluate, parse

UNITS = {
    "mm": 1.0,
    "cm": 10.0,
    "dm": 100.0,
    "m": 1000.0,
    "in": 25.4,
    '"': 25.4,
    "ft": 304.8,
    "'": 304.8,
}
_NUMBER_UNIT = re.compile(r"(\d+(?:\.\d*)?|\.\d+)\s*(mm|cm|dm|m|in|ft|\"|')")
OPERATORS = "+-*/()"
UNIT_CHARS = set("".join(UNITS))
DIGITS = "0123456789.,"


class _NamesError(Exception):
    pass


def _no_names(_ref: Ref) -> float:
    raise _NamesError


def value(text: str) -> float | None:
    """The value of a typed input in mm (or degrees), None if incomplete."""
    text = text.strip().replace(",", ".")
    if not text:
        return None
    text = _NUMBER_UNIT.sub(lambda m: f"{float(m[1]) * UNITS[m[2]]:.6f}", text)
    try:
        return evaluate(parse(text), _no_names)
    except FormulaError, _NamesError, RecursionError:
        return None


def accepts(typed: str, char: str) -> bool:
    """May ``char`` be added to the input ``typed``?

    Digits and operators always; unit letters only after a number, so that
    letters still reach their shortcuts while nothing is typed.
    """
    if not char or len(char) != 1:
        return False
    if char in DIGITS or char in OPERATORS or char == " ":
        return char != " " or bool(typed)
    return char.lower() in UNIT_CHARS and any(c.isdigit() for c in typed)


def add(typed: str, char: str) -> str:
    """``typed`` with ``char`` added (a decimal comma becomes a point)."""
    return typed + ("." if char == "," else char.lower())


def describe(typed: str, unit: str = "mm") -> str:
    """``600/2`` -> ``600/2 = 300 mm``; a plain number stays as typed."""
    result = value(typed)
    if result is None:
        return f"{typed}…"
    shown = f"{round(result, 2):g}"
    plain = typed.strip().replace(",", ".")
    try:
        same = float(plain) == result
    except ValueError:
        same = False
    return f"{typed} {unit}" if same else f"{typed} = {shown} {unit}"
