"""The phone link: a small web page on the local network, reached by a QR code.

No app to install: the phone's browser opens the page, the user types the
measures taken with a tape or laser, or picks a scan that a scanner app
exported (OBJ, GLB, PLY, STL). Both come straight into SimpleDesign.

The server runs only while the user has the link open, answers only under a
random secret path (the QR code holds it) and takes only these two kinds of
data.
"""

from __future__ import annotations

import json
import math
import re
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from PySide6.QtCore import QObject, Signal

from simpledesign.core.geometry.room_scan import SUFFIXES
from simpledesign.core.model.limits import Wall

PAGE = Path(__file__).resolve().parent.parent / "resources" / "phone.html"
MAX_SCAN_BYTES = 300_000_000
MAX_MEASURE = 100_000.0  # mm


def lan_address() -> str:
    """This computer's address in the local network (no packet is sent)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))  # a documentation address: routing only
            address = str(probe.getsockname()[0])
    except OSError:
        return "127.0.0.1"
    return address


def parse_measures(data: object) -> dict[str, object]:
    """Checked measures from the page: width, depth, height (mm) and slope."""
    if not isinstance(data, dict):
        raise ValueError("expected an object")

    def measure(source: dict[str, object], key: str, limit: float = MAX_MEASURE) -> float:
        value = source.get(key)
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ValueError(f"{key} missing")
        number = float(value)
        if not math.isfinite(number) or not 0 < number <= limit:
            raise ValueError(f"{key} out of range")
        return round(number, 1)

    result: dict[str, object] = {key: measure(data, key) for key in ("width", "depth", "height")}
    slope = data.get("slope")
    if slope is not None:
        if not isinstance(slope, dict):
            raise ValueError("slope")
        result["slope"] = (
            Wall(str(slope.get("wall"))),
            measure(slope, "knee"),
            measure(slope, "angle", 89.0),
        )
    else:
        result["slope"] = None
    return result


def safe_name(name: str) -> str:
    stem = Path(name).name
    cleaned = re.sub(r"[^\w.\-]+", "_", stem)[:80]
    return cleaned or "scan"


class PhoneLink(QObject):
    measures_received = Signal(object)  # dict from parse_measures
    scan_received = Signal(str)  # path of the saved scan

    def __init__(self, folder: Path, parent: QObject | None = None) -> None:
        """``folder``: where received scans are kept."""
        super().__init__(parent)
        self.folder = folder
        self.token = secrets.token_urlsafe(16)
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._server is not None

    @property
    def port(self) -> int:
        return self._server.server_address[1] if self._server else 0

    def url(self, host: str | None = None) -> str:
        return f"http://{host or lan_address()}:{self.port}/{self.token}"

    def start(self) -> str:
        if self._server is None:
            self._server = ThreadingHTTPServer(("0.0.0.0", 0), self._handler())
            self._server.daemon_threads = True
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()
        return self.url()

    def stop(self) -> None:
        server, self._server = self._server, None
        if server is not None:
            server.shutdown()
            server.server_close()

    # ------------------------------------------------------------------ requests
    def _handler(self) -> type[BaseHTTPRequestHandler]:
        link = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "SimpleDesign"

            def log_message(self, format: str, *args: object) -> None:
                pass  # quiet

            def _route(self) -> tuple[str, dict[str, list[str]]] | None:
                parts = urlsplit(self.path)
                prefix = f"/{link.token}"
                if parts.path != prefix and not parts.path.startswith(prefix + "/"):
                    return None
                return parts.path[len(prefix) :].strip("/"), parse_qs(parts.query)

            def _answer(self, status: int, text: str, kind: str = "text/plain") -> None:
                body = text.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", f"{kind}; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                route = self._route()
                if route is None or route[0] != "":
                    self._answer(404, "not found")
                    return
                self._answer(200, PAGE.read_text(encoding="utf-8"), "text/html")

            def do_POST(self) -> None:
                route = self._route()
                if route is None:
                    self._answer(404, "not found")
                    return
                path, query = route
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    length = -1
                if path == "measures":
                    self._measures(length)
                elif path == "scan":
                    self._scan(length, query.get("name", ["scan"])[0])
                else:
                    self._answer(404, "not found")

            def _measures(self, length: int) -> None:
                if not 0 < length <= 10_000:
                    self._answer(400, "Ungültige Daten")
                    return
                try:
                    measures = parse_measures(json.loads(self.rfile.read(length)))
                except ValueError, json.JSONDecodeError:
                    self._answer(400, "Ungültige Maße")
                    return
                link.measures_received.emit(measures)
                self._answer(200, "ok")

            def _scan(self, length: int, name: str) -> None:
                name = safe_name(name)
                if Path(name).suffix.lower() not in SUFFIXES:
                    self._answer(400, "Bitte eine OBJ-, GLB-, glTF-, PLY- oder STL-Datei")
                    return
                if not 0 < length <= MAX_SCAN_BYTES:
                    self._answer(400, "Datei leer oder zu groß")
                    return
                link.folder.mkdir(parents=True, exist_ok=True)
                target = link.folder / f"{time.strftime('%Y%m%d-%H%M%S')}_{name}"
                remaining = length
                with target.open("wb") as file:
                    while remaining > 0:
                        chunk = self.rfile.read(min(remaining, 1 << 20))
                        if not chunk:
                            break
                        file.write(chunk)
                        remaining -= len(chunk)
                if remaining:
                    target.unlink(missing_ok=True)
                    self._answer(400, "Übertragung abgebrochen")
                    return
                link.scan_received.emit(str(target))
                self._answer(200, "ok")

        return Handler
