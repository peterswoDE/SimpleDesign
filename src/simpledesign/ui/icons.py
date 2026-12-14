"""The toolbar icons: small line drawings in one style.

Each icon is the body of a 24 × 24 SVG drawn in the text colour of
the current palette (``C`` where it fills); ``A`` stands for the accent colour (the thing the
command is about), ``W`` for a warning red. So the icons fit light and dark
themes alike.
"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

ACCENT = "#3d8bdb"
WARNING = "#e0503c"

_CUBE = "M12 3 20 7.5V16.5L12 21 4 16.5V7.5Z"
_CUBE_EDGES = "M4 7.5 12 12 20 7.5M12 12V21"

SHAPES: dict[str, str] = {
    # ---------------------------------------------------------------- file
    "new": '<path d="M6 3h8l4 4v14H6Z"/><path d="M14 3v4h4M12 11v6M9 14h6"/>',
    "open": '<path d="M3 6h6l2 2h10v11H3Z" fill="A"/>',
    "save": '<path d="M4 4h13l3 3v13H4Z"/><path d="M8 4v5h8V4M7 20v-6h10v6"/>',
    "undo": '<path d="M9 14 4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/>',
    "redo": '<path d="M15 14l5-5-5-5"/><path d="M20 9H9a5 5 0 0 0 0 10h3"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/>',
    # -------------------------------------------------------------- insert
    "board": '<path d="M2.5 11 13 5.5l8.5 4.5L11 15.5Z" fill="A"/>'
    '<path d="M2.5 11v3l8.5 4.5 10.5-5.5v-3M11 15.5v3"/>',
    "sketch": '<path d="M5 21V4c5 0 6 3 6 7s3 5 8 5v5Z" fill="A"/>',
    "template": '<rect x="5" y="3" width="14" height="18" rx="1" fill="A"/>'
    '<path d="M5 9h14M5 15h14"/>',
    "group": '<rect x="3" y="3" width="18" height="18" rx="2" stroke-dasharray="3 2.5"/>'
    '<rect x="7" y="7" width="5" height="5" fill="A"/><rect x="12" y="12" width="5" height="5" '
    'fill="A"/>',
    "parameter": '<path d="M11 4c-2.5 0-3.5 1-3.5 3.5V20M4.5 10H11"/>'
    '<path d="M13.5 12l6 8M19.5 12l-6 8"/>',
    # ----------------------------------------------------------------- fit
    "divider": '<rect x="4" y="4" width="16" height="16"/><rect x="11" y="4" width="2" height="16" '
    'fill="A"/>',
    "shelf": '<rect x="4" y="4" width="16" height="16"/><rect x="4" y="11" width="16" height="2" '
    'fill="A"/>',
    "back": '<rect x="8" y="3" width="13" height="13" fill="A"/>'
    '<path d="M3 8h13v13H3ZM3 8l5-5M16 8l5-5M16 21l5-5"/>',
    "door": '<rect x="5" y="3" width="14" height="18" fill="A"/><path d="M15.5 11v2"/>',
    "drawer": '<rect x="4" y="4" width="16" height="16"/><rect x="4" y="9.5" width="16" height="5" '
    'fill="A"/><path d="M10 7h4M10 12h4M10 17h4"/>',
    "split": '<rect x="2.5" y="8" width="7.5" height="8" fill="A"/>'
    '<rect x="14" y="8" width="7.5" height="8" fill="A"/>'
    '<path d="M12 3v18" stroke-dasharray="2 2"/>',
    "duplicate": '<rect x="8" y="8" width="13" height="13" rx="1" fill="A"/>'
    '<path d="M16 8V4a1 1 0 0 0-1-1H4a1 1 0 0 0-1 1v11a1 1 0 0 0 1 1h4"/>',
    "delete": '<path d="M4 6h16M9 6V3.5h6V6M6 6l1 15h10l1-15"/><path d="M10 10v7M14 10v7"/>',
    "visible": '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/>'
    '<circle cx="12" cy="12" r="3" fill="A"/>',
    # ----------------------------------------------------------- selection
    "select_parts": '<path d="M2.5 9 11 5l7 3.5-8.5 4.5Z" fill="A"/>'
    '<path d="M2.5 9v2.5l7 3.5 8.5-4.5V8.5"/><path d="M14 13l7 3-3 1.2-1.2 3Z" fill="C"/>',
    "select_groups": '<rect x="3" y="3" width="11" height="15" fill="A"/>'
    '<path d="M3 8h11M3 13h11"/><path d="M14 13l7 3-3 1.2-1.2 3Z" fill="C"/>',
    # -------------------------------------------------------------- modify
    "rotate": '<path d="M20 12a8 8 0 1 1-2.6-5.9"/><path d="M18.5 2.5v4h-4"/>'
    '<rect x="9" y="9" width="6" height="6" fill="A"/>',
    "distance": '<rect x="2.5" y="4" width="3" height="16" fill="A"/>'
    '<rect x="18.5" y="4" width="3" height="16" fill="A"/>'
    '<path d="M8 12h8M10.5 9.5 8 12l2.5 2.5M13.5 9.5 16 12l-2.5 2.5"/>',
    "extend": '<rect x="2.5" y="9" width="9" height="6" fill="A"/>'
    '<path d="M11.5 12h6M15 9.5l2.5 2.5-2.5 2.5M21 4v16"/>',
    "arrange": '<path d="M4 3v18"/><rect x="4" y="6" width="13" height="4" fill="A"/>'
    '<rect x="4" y="14" width="8" height="4" fill="A"/>',
    "joint": '<rect x="3" y="3" width="5" height="18" fill="A"/>'
    '<rect x="8" y="16" width="13" height="5" fill="A"/>'
    '<path d="M5.5 18.5h8" stroke-dasharray="1.5 1.5"/>',
    "array": '<rect x="3" y="3" width="5" height="5" fill="A"/><rect x="10" y="3" width="5" '
    'height="5"/><rect x="17" y="3" width="4" height="5"/><path d="M3 13h18M18 10.5l3 2.5-3 2.5"/>',
    # --------------------------------------------------------------- check
    "measure": '<path d="M3 16 16 3l5 5L8 21Z" fill="A"/><path d="M7 12l2 2M10 9l2 2M13 6l2 2"/>',
    "measure_points": '<circle cx="5" cy="18" r="2" fill="A"/>'
    '<circle cx="19" cy="6" r="2" fill="A"/>'
    '<path d="M7 16.5 17 7.5" stroke-dasharray="2 2"/>',
    "room": '<path d="M3 20V9l9-6 9 6v11Z" fill="A"/><rect x="9" y="12" width="6" height="8" '
    'fill="W"/>',
    "room_scan": '<rect x="7" y="2" width="10" height="20" rx="2"/>'
    '<path d="M3 7V3h4M21 7V3h-4M3 17v4h4M21 17v4h-4"/><path d="M9 12h6" stroke-width="2.5"/>',
    "room_shown": '<path d="M3 20V9l9-6 9 6v11Z"/><path d="M6 16c2-2.5 4-3.5 6-3.5s4 1 6 3.5'
    'c-2 2.5-4 3.5-6 3.5s-4-1-6-3.5Z"/><circle cx="12" cy="16" r="1.8" fill="A"/>',
    "dimension": '<rect x="3" y="14" width="18" height="7" fill="A"/>'
    '<path d="M3 4v7M21 4v7M3 7.5h18M6 5.5 3 7.5l3 2M18 5.5l3 2-3 2"/>',
    "dimensions_shown": '<path d="M3 5v6M21 5v6M3 8h18"/><rect x="8" y="5" width="8" height="6" '
    'fill="W"/><path d="M2 17c3-3.5 7-5 10-5s7 1.5 10 5c-3 3.5-7 5-10 5s-7-1.5-10-5Z"/>'
    '<circle cx="12" cy="17" r="2.5" fill="A"/>',
    "collisions": '<rect x="3" y="3" width="12" height="12"/>'
    '<rect x="9" y="9" width="12" height="12"/>'
    '<rect x="9" y="9" width="6" height="6" fill="W"/>',
    "simulation": '<path d="M4 3v18"/><path d="M4 4l9 3v15l-9-1Z" fill="A"/>'
    '<path d="M15 5a11 11 0 0 1 5 7" stroke-dasharray="2 2"/><path d="M17.5 12.5H20V10"/>',
    "hardware": '<path d="M8 4h8v3H8ZM10 7v11l2 2.5 2-2.5V7"/>'
    '<path d="M10 10.5l4 1.5M10 14l4 1.5"/>',
    # ---------------------------------------------------------------- view
    "view_iso": f'<path d="{_CUBE}" fill="A" fill-opacity=".35"/><path d="{_CUBE_EDGES}"/>',
    "view_front": f'<path d="M4 7.5 12 12V21L4 16.5Z" fill="A"/><path d="{_CUBE}"/>'
    f'<path d="{_CUBE_EDGES}"/>',
    "view_top": f'<path d="M12 3 20 7.5 12 12 4 7.5Z" fill="A"/><path d="{_CUBE}"/>'
    f'<path d="{_CUBE_EDGES}"/>',
    "view_right": f'<path d="M20 7.5V16.5L12 21V12Z" fill="A"/><path d="{_CUBE}"/>'
    f'<path d="{_CUBE_EDGES}"/>',
    "fit": '<path d="M3 8V3h5M16 3h5v5M21 16v5h-5M8 21H3v-5"/>'
    '<rect x="8" y="8" width="8" height="8" fill="A"/>',
    "isolate": '<rect x="8" y="8" width="8" height="8" fill="A"/>'
    '<rect x="2.5" y="2.5" width="4" height="4" stroke-dasharray="1.5 1.5"/>'
    '<rect x="17.5" y="17.5" width="4" height="4" stroke-dasharray="1.5 1.5"/>'
    '<rect x="17.5" y="2.5" width="4" height="4" stroke-dasharray="1.5 1.5"/>',
    "xray": '<rect x="3" y="8" width="13" height="13" fill="A" fill-opacity=".35"/>'
    '<path d="M8 3h13v13H8Z" stroke-dasharray="2 1.5"/><path d="M3 8l5-5M16 8l5-5M16 21l5-5"/>',
    "explode": '<rect x="9" y="9" width="6" height="6" fill="A"/>'
    '<path d="M3 3l4 4M21 3l-4 4M3 21l4-4M21 21l-4-4M3 3h3.5M3 3v3.5M21 3h-3.5M21 3v3.5'
    'M3 21h3.5M3 21v-3.5M21 21h-3.5M21 21v-3.5"/>',
    "section": f'<path d="{_CUBE}"/><path d="M4 12 12 7.5 20 12 12 16.5Z" fill="A"/>',
    # -------------------------------------------------------------- output
    "drawing": '<path d="M5 3h10l4 4v14H5Z"/><path d="M15 3v4h4M8 17h8M8 15.5v3M16 15.5v3"/>'
    '<rect x="8" y="9" width="6" height="3.5" fill="A"/>',
    "labels": '<path d="M3 12V3h9l9 9-9 9Z" fill="A"/><circle cx="7.5" cy="7.5" r="1.5"/>',
    "assembly": '<rect x="3" y="3" width="8" height="8" fill="A"/><rect x="3" y="13" width="8" '
    'height="8"/><path d="M14 7h7M14 17h7"/>',
    "cutlist": '<rect x="4" y="3" width="16" height="18"/><rect x="4" y="3" width="16" height="5" '
    'fill="A"/><path d="M4 13h16M4 17h16M10 8v13"/>',
    "export": '<path d="M3 10.5 9 7.5l6 3v7l-6 3-6-3Z" fill="A"/><path d="M13 4h8v8M21 4l-8 8"/>',
}


def _svg(name: str, color: str, accent: str = ACCENT, warning: str = WARNING) -> bytes:
    body = SHAPES[name].replace('"A"', f'"{accent}"').replace('"W"', f'"{warning}"')
    body = body.replace('"C"', f'"{color}"')
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
        f"{body}</svg>"
    ).encode()


def _pixmap(svg: bytes, size: int, ratio: float) -> QPixmap:
    pixmap = QPixmap(round(size * ratio), round(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def icon(name: str) -> QIcon:
    """The icon ``name`` in the colours of the current palette."""
    palette = QApplication.palette()
    normal = palette.color(QPalette.ColorGroup.Active, QPalette.ColorRole.WindowText).name()
    disabled = palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText)
    window = palette.color(QPalette.ColorRole.Window)
    tint = QColor(  # greyed out: the accent only as a light tint of the grey
        (disabled.red() + 2 * window.red()) // 3,
        (disabled.green() + 2 * window.green()) // 3,
        (disabled.blue() + 2 * window.blue()) // 3,
    ).name()
    app = QApplication.instance()
    ratio = app.devicePixelRatio() if isinstance(app, QApplication) else 1.0
    result = QIcon()
    for size in (16, 24, 32):
        result.addPixmap(_pixmap(_svg(name, normal), size, ratio), QIcon.Mode.Normal)
        result.addPixmap(
            _pixmap(_svg(name, disabled.name(), tint, tint), size, ratio), QIcon.Mode.Disabled
        )
    return result
