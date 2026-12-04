"""The installer's pieces fit together: one version, the icon, the script."""

from __future__ import annotations

import importlib.util
import tomllib
from pathlib import Path

from PySide6.QtGui import QIcon, QImage
from pytestqt.qtbot import QtBot

from simpledesign import __version__
from simpledesign.ui import app

ROOT = Path(__file__).resolve().parent.parent


def test_one_version_everywhere() -> None:
    with (ROOT / "pyproject.toml").open("rb") as file:
        assert tomllib.load(file)["project"]["version"] == __version__
    path = ROOT / "tools" / "build_installer.py"
    spec = importlib.util.spec_from_file_location("build_installer", path)
    assert spec is not None and spec.loader is not None
    build_installer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build_installer)
    assert build_installer.version() == __version__


def test_the_app_and_the_installer_have_an_icon(qtbot: QtBot) -> None:
    assert not QIcon(str(app.ICON)).isNull()
    ico = ROOT / "packaging" / "simpledesign.ico"
    assert not QImage(str(ico)).isNull()


def test_the_installer_script_installs_what_pyinstaller_builds() -> None:
    script = (ROOT / "packaging" / "simpledesign.iss").read_text(encoding="utf-8-sig")
    spec = (ROOT / "packaging" / "simpledesign.spec").read_text(encoding="utf-8")
    assert 'name="SimpleDesign"' in spec and "simpledesign.ico" in spec
    assert r'Source: "..\dist\SimpleDesign\*"' in script
    assert '#define AppExe "SimpleDesign.exe"' in script
    assert "SetupIconFile=simpledesign.ico" in script
    assert r"Software\Classes\.sdz" in script  # .sdz opens with SimpleDesign
