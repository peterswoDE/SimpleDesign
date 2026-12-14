"""The phone link: the page, measures and scans sent from a phone's browser."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from simpledesign.app.phone_link import PhoneLink, parse_measures, safe_name
from simpledesign.core.model.limits import Wall
from simpledesign.ui.main_window import MainWindow
from simpledesign.ui.phone_dialog import PhoneDialog, qr_pixmap
from simpledesign.ui.room_dialog import RoomDialog
from tests.furniture import build_korpus
from tests.room_scans import scan

# no proxy for the local test server
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _request(url: str, data: bytes | None = None, kind: str = "") -> tuple[int, str]:
    request = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET")
    if kind:
        request.add_header("Content-Type", kind)
    try:
        with OPENER.open(request, timeout=10) as answer:
            return answer.status, answer.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8")


@pytest.fixture
def link(qtbot: QtBot, tmp_path: Path) -> Iterator[PhoneLink]:
    phone = PhoneLink(tmp_path / "scans")
    phone.start()
    yield phone
    phone.stop()


def _url(link: PhoneLink) -> str:
    return link.url("127.0.0.1")


# ------------------------------------------------------------------ rules
def test_measures_are_checked() -> None:
    good = {"width": 4200, "depth": 3100.5, "height": 2500, "slope": None}
    assert parse_measures(good) == {**good, "depth": 3100.5}
    slope = {**good, "slope": {"wall": "back", "knee": 1000, "angle": 40}}
    assert parse_measures(slope)["slope"] == (Wall.BACK, 1000.0, 40.0)
    bad_ones: list[object] = [
        [],
        {**good, "width": 0},
        {**good, "height": "2500"},
        {**good, "depth": float("nan")},
        {**good, "width": True},
        {**good, "slope": {"wall": "ceiling", "knee": 1, "angle": 40}},
        {**good, "slope": {"wall": "back", "knee": 1000, "angle": 95}},
    ]
    for bad in bad_ones:
        with pytest.raises(ValueError):
            parse_measures(bad)


def test_file_names_are_made_safe() -> None:
    assert safe_name("../../etc/passwd") == "passwd"
    assert safe_name("Wohnzimmer Scan (1).obj") == "Wohnzimmer_Scan_1_.obj"
    assert safe_name("") == "scan"


# ------------------------------------------------------------------ server
def test_the_page_needs_the_secret(link: PhoneLink) -> None:
    status, page = _request(_url(link))
    assert status == 200 and "Raum messen" in page
    base = _url(link).rsplit("/", 1)[0]
    assert _request(base + "/")[0] == 404
    assert _request(base + "/wrong-token")[0] == 404
    assert _request(base + "/wrong-token/measures", b"{}", "application/json")[0] == 404


def test_measures_arrive(link: PhoneLink, qtbot: QtBot) -> None:
    body = json.dumps({"width": 1200, "depth": 600, "height": 2400, "slope": None})
    with qtbot.waitSignal(link.measures_received, timeout=5000) as signal:
        assert _request(_url(link) + "/measures", body.encode(), "application/json")[0] == 200
    assert signal.args == [{"width": 1200.0, "depth": 600.0, "height": 2400.0, "slope": None}]
    status, _text = _request(_url(link) + "/measures", b"{nonsense", "application/json")
    assert status == 400


def test_a_scan_arrives(link: PhoneLink, qtbot: QtBot, tmp_path: Path) -> None:
    source = scan(tmp_path / "room.obj")
    with qtbot.waitSignal(link.scan_received, timeout=5000) as signal:
        status, _text = _request(_url(link) + "/scan?name=Mein%20Raum.obj", source.read_bytes())
        assert status == 200
    (saved,) = signal.args
    assert Path(saved).parent == tmp_path / "scans"
    assert Path(saved).name.endswith("_Mein_Raum.obj")
    assert Path(saved).read_bytes() == source.read_bytes()
    assert _request(_url(link) + "/scan?name=virus.exe", b"MZ")[0] == 400


def test_stopped_means_gone(tmp_path: Path) -> None:
    phone = PhoneLink(tmp_path)
    phone.start()
    url = phone.url("127.0.0.1")
    phone.stop()
    assert not phone.running
    with pytest.raises(urllib.error.URLError):
        OPENER.open(url, timeout=2)


# ------------------------------------------------------------------ in the window
@pytest.fixture
def window(qtbot: QtBot) -> Iterator[MainWindow]:
    win = MainWindow()
    win.show()
    qtbot.waitExposed(win)
    win.controller._replace_document(build_korpus(), None)
    yield win
    win.controller.undo_stack.setClean()
    win.close()
    win.deleteLater()


def test_the_phone_fills_the_room_dialog(
    window: MainWindow, qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("simpledesign.ui.room_dialog.scan_folder", lambda: tmp_path / "scans")
    dialog = RoomDialog(window.controller, window)
    phone = dialog.show_phone_link()
    assert isinstance(phone, PhoneDialog) and phone.link.running
    url = phone.link.url("127.0.0.1")
    body = {
        "width": 2400,
        "depth": 620,
        "height": 2300,
        "slope": {"wall": "right", "knee": 900, "angle": 38},
    }
    with qtbot.waitSignal(phone.link.measures_received, timeout=5000):
        _request(url + "/measures", json.dumps(body).encode(), "application/json")
    assert dialog.width_edit.text() == "2400"
    assert dialog.slope_box.isChecked()
    assert dialog.wall_combo.currentIndex() == 1  # right
    assert dialog.angle_edit.text() == "38"
    assert "empfangen" in phone.status.text()
    source = scan(tmp_path / "room.obj")
    with qtbot.waitSignal(phone.link.scan_received, timeout=5000):
        _request(url + "/scan?name=room.obj", source.read_bytes())
    assert dialog.width_edit.text() == "4200"  # the scan wins
    assert dialog.scan is not None
    dialog.accept()
    assert not phone.link.running  # closing the room dialog stops the link
    assert window.controller.doc.limits is not None


def test_the_qr_code_is_drawn(qtbot: QtBot) -> None:
    pixmap = qr_pixmap("http://192.168.1.20:5000/abc")
    assert not pixmap.isNull() and pixmap.width() > 100
