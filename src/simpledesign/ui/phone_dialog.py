"""Show the QR code of the phone link while it runs."""

from __future__ import annotations

import io

import segno
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout, QWidget

from simpledesign.app.phone_link import PhoneLink


def qr_pixmap(text: str, scale: int = 6) -> QPixmap:
    buffer = io.BytesIO()
    segno.make(text, error="m", micro=False).save(buffer, kind="png", scale=scale, border=2)
    pixmap = QPixmap()
    pixmap.loadFromData(buffer.getvalue(), "PNG")
    return pixmap


class PhoneDialog(QDialog):
    """Starts the link when shown, stops it when closed."""

    def __init__(self, link: PhoneLink, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.link = link
        self.setWindowTitle(self.tr("Vom Handy messen"))
        url = link.start()
        self.url = url
        code = QLabel()
        code.setPixmap(qr_pixmap(url))
        code.setAlignment(Qt.AlignmentFlag.AlignCenter)
        steps = QLabel(
            self.tr(
                "<ol style='margin-left:-20px'>"
                "<li>Das Handy ins selbe WLAN wie diesen Computer bringen.</li>"
                "<li>Den Code mit der Handy-Kamera scannen und die Seite öffnen.</li>"
                "<li>Maße eintippen <i>oder</i> den Scan aus einer Scan-App "
                "(Polycam, 3d Scanner App, Scaniverse …) als OBJ/GLB senden.</li></ol>"
            )
        )
        steps.setWordWrap(True)
        address = QLabel(f"<a href='{url}'>{url}</a>")
        address.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        address.setOpenExternalLinks(True)
        address.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status = QLabel(self.tr("Warte auf das Handy …"))
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        note = QLabel(
            self.tr(
                "Die Seite ist nur erreichbar, solange dieses Fenster offen ist. "
                "Fragt die Windows-Firewall, den Zugriff im privaten Netzwerk erlauben."
            )
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: palette(placeholder-text)")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(code)
        layout.addWidget(address)
        layout.addWidget(steps)
        layout.addWidget(self.status)
        layout.addWidget(note)
        layout.addWidget(buttons)
        link.measures_received.connect(self._measures)
        link.scan_received.connect(self._scan)
        self.finished.connect(lambda _result: link.stop())

    def _measures(self, _measures: object) -> None:
        self.status.setText(self.tr("Maße empfangen und eingetragen."))
        self.status.setStyleSheet("color: #2e7d32; font-weight: bold")

    def _scan(self, _path: str) -> None:
        self.status.setText(self.tr("Scan empfangen und ausgewertet."))
        self.status.setStyleSheet("color: #2e7d32; font-weight: bold")
