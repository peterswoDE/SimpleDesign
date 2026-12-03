"""Build the one-folder desktop app with PyInstaller and, optionally, its installer.

Usage::

    uv run --group build python tools/build_app.py              # dist/SimpleDesign
    uv run --group build python tools/build_app.py --installer  # + dist/SimpleDesign-<v>-Setup.exe

The installer needs Inno Setup 6 (https://jrsoftware.org/isinfo.php).
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PyInstaller.__main__ import run

from simpledesign import __version__

ROOT = Path(__file__).resolve().parent.parent
ISS = ROOT / "packaging" / "simpledesign.iss"


def folder_size(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def find_iscc() -> Path | None:
    """The Inno Setup compiler: on PATH or in its usual install folders."""
    found = shutil.which("iscc")
    if found:
        return Path(found)
    for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        root = os.environ.get(base)
        if not root:
            continue
        for sub in ("Inno Setup 6", r"Programs\Inno Setup 6"):
            candidate = Path(root) / sub / "ISCC.exe"
            if candidate.is_file():
                return candidate
    return None


def build_app() -> Path:
    run(
        [
            str(ROOT / "packaging" / "simpledesign.spec"),
            "--noconfirm",
            "--clean",
            "--distpath",
            str(ROOT / "dist"),
            "--workpath",
            str(ROOT / "build"),
        ]
    )
    out = ROOT / "dist" / "SimpleDesign"
    print(f"{out}: {folder_size(out) / 1e6:.0f} MB")
    return out


def build_installer() -> Path:
    iscc = find_iscc()
    if iscc is None:
        raise SystemExit(
            "Inno Setup 6 nicht gefunden. Installieren mit:\n"
            "  winget install --id JRSoftware.InnoSetup -e"
        )
    subprocess.run([str(iscc), f"/DAppVersion={__version__}", str(ISS)], check=True)
    setup = ROOT / "dist" / f"SimpleDesign-{__version__}-Setup.exe"
    print(f"{setup}: {setup.stat().st_size / 1e6:.0f} MB")
    return setup


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--installer", action="store_true", help="also build the Setup.exe")
    parser.add_argument(
        "--installer-only", action="store_true", help="Setup.exe from the existing build"
    )
    args = parser.parse_args()
    if not args.installer_only:
        build_app()
    if args.installer or args.installer_only:
        build_installer()
    return 0


if __name__ == "__main__":
    sys.exit(main())
