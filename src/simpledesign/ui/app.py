"""Application bootstrap."""

from __future__ import annotations

import ctypes
import sys
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from simpledesign import __version__
from simpledesign.core.geometry import mesh
from simpledesign.core.io import sdz
from simpledesign.ui.i18n import SOURCE_LANGUAGE, install_translators
from simpledesign.ui.main_window import MainWindow

ORGANIZATION = "SimpleDesign"
APPLICATION = "SimpleDesign"
APP_ICON = Path(__file__).resolve().parent.parent / "resources" / "simpledesign.ico"
# Windows groups taskbar buttons by this ID; without it a run from source
# shows the Python icon there instead of the app's.
APP_USER_MODEL_ID = "SimpleDesign.SimpleDesign"


def configure_application(app: QApplication) -> None:
    app.setOrganizationName(ORGANIZATION)
    app.setApplicationName(APPLICATION)
    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon(str(APP_ICON)))
    language = str(QSettings().value("ui/language", SOURCE_LANGUAGE))
    # Keep a reference on the app object so the translators are not garbage collected.
    app.setProperty("_translators", install_translators(app, language))


def run(argv: Sequence[str] | None = None) -> int:
    mesh.preload()  # import the geometry kernel while the window opens
    args = list(argv) if argv is not None else sys.argv
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    app = QApplication(args)
    configure_application(app)
    window = MainWindow()
    window.show()
    window.show_library_error()
    window.offer_recovery()
    files = [Path(a) for a in args[1:] if a.lower().endswith(sdz.FILE_SUFFIX)]
    if files:
        window.open_path(files[0])
    return app.exec()
