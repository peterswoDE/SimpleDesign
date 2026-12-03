"""Draw the application icon and write it as a multi-size Windows .ico.

Usage: ``uv run python tools/make_icon.py``. Output:
``src/simpledesign/resources/simpledesign.ico`` (window icon, EXE and installer).
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen

ROOT = Path(__file__).resolve().parent.parent
ICON = ROOT / "src" / "simpledesign" / "resources" / "simpledesign.ico"
SIZES = (16, 24, 32, 48, 64, 128, 256)

BACKGROUND = QColor("#2f5d8a")
WOOD = QColor("#d9a86c")
WOOD_DARK = QColor("#a8763e")
HANDLE = QColor("#3a3a3a")


def draw(size: int) -> QImage:
    """A cabinet front with two doors on a rounded blue tile."""
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 256  # all coordinates below are for 256 px
    p.scale(s, s)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(BACKGROUND)
    p.drawRoundedRect(QRectF(8, 8, 240, 240), 44, 44)
    # carcass with plinth
    p.setBrush(WOOD_DARK)
    p.drawRect(QRectF(52, 40, 152, 176))
    p.drawRect(QRectF(64, 216, 128, 12))
    # two doors
    p.setBrush(WOOD)
    p.drawRect(QRectF(62, 50, 64, 156))
    p.drawRect(QRectF(130, 50, 64, 156))
    pen = QPen(HANDLE, max(10, 3 / s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.drawLine(112, 112, 112, 144)
    p.drawLine(144, 112, 144, 144)
    p.end()
    return image


def png_bytes(image: QImage) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data().data())


def ico_bytes(images: list[QImage]) -> bytes:
    """ICO container with PNG-compressed entries (Windows Vista and later)."""
    pngs = [png_bytes(i) for i in images]
    header = struct.pack("<HHH", 0, 1, len(pngs))
    offset = len(header) + 16 * len(pngs)
    entries = b""
    for image, png in zip(images, pngs, strict=True):
        side = image.width() % 256  # 0 means 256
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
    return header + entries + b"".join(pngs)


def main() -> int:
    _app = QGuiApplication(sys.argv)
    ICON.parent.mkdir(parents=True, exist_ok=True)
    ICON.write_bytes(ico_bytes([draw(size) for size in SIZES]))
    print(ICON)
    return 0


if __name__ == "__main__":
    sys.exit(main())
