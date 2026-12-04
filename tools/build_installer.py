"""Build the Windows installer: the app with PyInstaller, then Inno Setup.

Usage (on Windows, with Inno Setup 6 installed)::

    uv run --group build python tools/build_installer.py [--skip-app] [--zip]

Output: ``dist/SimpleDesign-<version>-Setup.exe`` (and with ``--zip`` also a
portable ``dist/SimpleDesign-<version>-portable.zip`` that runs unpacked,
without installing). ISCC is looked up in ``$ISCC``, on the PATH and in the
usual install folders.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "packaging" / "simpledesign.iss"
APP = ROOT / "dist" / "SimpleDesign"


def version() -> str:
    """The version from pyproject.toml (the one place it is kept)."""
    with (ROOT / "pyproject.toml").open("rb") as file:
        return str(tomllib.load(file)["project"]["version"])


def find_iscc() -> Path | None:
    candidates = [
        os.environ.get("ISCC", ""),
        shutil.which("ISCC") or "",
        shutil.which("iscc") or "",
    ]
    for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        folder = os.environ.get(base)
        if folder:
            sub = "Programs" if base == "LOCALAPPDATA" else ""
            candidates.append(str(Path(folder, sub, "Inno Setup 6", "ISCC.exe")))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def build_app() -> None:
    sys.path.insert(0, str(ROOT / "tools"))
    import build_app as app_build

    if app_build.main() != 0:
        raise SystemExit("PyInstaller build failed")


def portable_zip(app_version: str) -> Path:
    base = ROOT / "dist" / f"SimpleDesign-{app_version}-portable"
    return Path(shutil.make_archive(str(base), "zip", APP.parent, APP.name))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--skip-app", action="store_true", help="use the app in dist/ as it is")
    parser.add_argument("--zip", action="store_true", help="also pack a portable zip")
    args = parser.parse_args(argv)
    if sys.platform != "win32":
        print("The installer is for Windows: build it on Windows (or in CI).", file=sys.stderr)
        return 2
    iscc = find_iscc()
    if iscc is None:
        print(
            "Inno Setup 6 not found: install it (https://jrsoftware.org/isinfo.php,"
            " or 'winget install JRSoftware.InnoSetup') or set ISCC.",
            file=sys.stderr,
        )
        return 2
    app_version = version()
    if not args.skip_app:
        build_app()
    if not (APP / "SimpleDesign.exe").is_file():
        print(f"{APP} holds no SimpleDesign.exe: build the app first.", file=sys.stderr)
        return 1
    subprocess.run([str(iscc), f"/DAppVersion={app_version}", str(SCRIPT)], check=True)
    setup = ROOT / "dist" / f"SimpleDesign-{app_version}-Setup.exe"
    print(f"{setup}: {setup.stat().st_size / 1e6:.0f} MB")
    if args.zip:
        archive = portable_zip(app_version)
        print(f"{archive}: {archive.stat().st_size / 1e6:.0f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
