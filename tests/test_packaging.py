"""Packaging: app icon and installer script."""

from __future__ import annotations

import re
from pathlib import Path

from pytestqt.qtbot import QtBot

from simpledesign import __version__

ROOT = Path(__file__).resolve().parent.parent
ISS = ROOT / "packaging" / "simpledesign.iss"


def test_app_icon_has_all_sizes(qtbot: QtBot) -> None:
    from PySide6.QtGui import QIcon

    from simpledesign.ui.app import APP_ICON

    sizes = {s.width() for s in QIcon(str(APP_ICON)).availableSizes()}
    assert {16, 32, 48, 256} <= sizes


def test_installer_script_points_at_existing_files() -> None:
    text = ISS.read_text(encoding="utf-8-sig")
    assert r"dist\SimpleDesign\*" in text
    icon = re.search(r"SetupIconFile=\{#Root\}[\\/](.+)", text)
    assert icon is not None
    assert (ROOT / icon.group(1).strip()).is_file()
    assert re.match(r"\d+\.\d+\.\d+", __version__)  # Inno's VersionInfoVersion needs digits
