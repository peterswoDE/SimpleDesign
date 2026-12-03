# PyInstaller spec: one-folder build of the desktop app (Windows).
# Build with:  uv run --group build python tools/build_app.py
# ruff: noqa
import os
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"
PACKAGE = SRC / "simpledesign"
ICON = PACKAGE / "resources" / "simpledesign.ico"
VERSION = re.search(
    r'__version__ = "([^"]+)"', (PACKAGE / "__init__.py").read_text(encoding="utf-8")
).group(1)
NUMBERS = tuple(int(n) for n in re.findall(r"\d+", VERSION)[:3]) + (0,)

datas = [
    (str(PACKAGE / "i18n"), "simpledesign/i18n"),
    (str(PACKAGE / "resources"), "simpledesign/resources"),
]
datas += collect_data_files("ezdxf")  # fonts and resources
binaries = collect_dynamic_libs("OCP")

# Shown in the Explorer properties of SimpleDesign.exe
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=NUMBERS, prodvers=NUMBERS),
    kids=[
        StringFileInfo(
            [
                StringTable(
                    "040704B0",  # German, Unicode
                    [
                        StringStruct("CompanyName", "Wolfram Petersen"),
                        StringStruct("FileDescription", "SimpleDesign – CAD für Holzmöbel"),
                        StringStruct("FileVersion", VERSION),
                        StringStruct("InternalName", "SimpleDesign"),
                        StringStruct("OriginalFilename", "SimpleDesign.exe"),
                        StringStruct("ProductName", "SimpleDesign"),
                        StringStruct("ProductVersion", VERSION),
                    ],
                )
            ]
        ),
        VarFileInfo([VarStruct("Translation", [0x0407, 1200])]),
    ],
)

a = Analysis(
    [str(PACKAGE / "__main__.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=[
        "vtkmodules.all",
        "vtkmodules.util.data_model",
        "vtkmodules.util.execution_model",
    ],
    excludes=["mypy", "mypyc", "tkinter", "IPython", "pytest", "PyQt5", "PyQt6", "PySide2"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SimpleDesign",
    icon=str(ICON),
    version=version_info,
    console=bool(os.environ.get("SIMPLEDESIGN_CONSOLE")),  # debug builds
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="SimpleDesign", upx=False)
