"""The room dialog: enter the real room's measures, or take them from a scan.

The measures become parameters (``Raum_B``, ``Raum_T``, ``Raum_H`` …) that
formulas can use. The origin is the left front corner on the floor.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from simpledesign.app.controller import Controller, default_recovery_dir
from simpledesign.app.phone_link import PhoneLink
from simpledesign.core.geometry.room_scan import SUFFIXES, ScanFit, analyse, load_scan
from simpledesign.core.model.limits import ScanRef, Side, Wall
from simpledesign.ui.phone_dialog import PhoneDialog
from simpledesign.ui.texts import number

WALLS = (Wall.LEFT, Wall.RIGHT, Wall.FRONT, Wall.BACK)


def scan_folder() -> Path:
    """Where scans sent from a phone are kept."""
    return default_recovery_dir() / "scans"


UPS = (None, "y", "z")
SCALES = (None, 1000.0, 10.0, 1.0)


def wall_names() -> dict[Wall, str]:
    tr = QApplication.translate
    return {
        Wall.LEFT: tr("RoomDialog", "linke Wand"),
        Wall.RIGHT: tr("RoomDialog", "rechte Wand"),
        Wall.FRONT: tr("RoomDialog", "vordere Wand"),
        Wall.BACK: tr("RoomDialog", "hintere Wand"),
    }


def side_names() -> dict[Side, str]:
    """How far a part sticks out, by side: "… mm rechts heraus"."""
    tr = QApplication.translate
    return {
        Side.LEFT: tr("RoomDialog", "links heraus"),
        Side.RIGHT: tr("RoomDialog", "rechts heraus"),
        Side.FRONT: tr("RoomDialog", "vorne heraus"),
        Side.BACK: tr("RoomDialog", "hinten in die Wand"),
        Side.FLOOR: tr("RoomDialog", "unter den Boden"),
        Side.CEILING: tr("RoomDialog", "über die Decke"),
        Side.SLOPE: tr("RoomDialog", "in die Dachschräge"),
    }


class RoomDialog(QDialog):
    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle(self.tr("Raum (Limits)"))
        doc = controller.doc
        limits = doc.limits
        self.scan: ScanRef | None = limits.scan if limits else None
        self._scan_points: tuple[np.ndarray, np.ndarray] | None = None  # (points, faces)
        self._scan_path = ""

        intro = QLabel(
            self.tr(
                "Die echten Maße des Raums oder der Nische, in die das Möbel passen muss. "
                "Ursprung ist die linke vordere Ecke am Boden. In Formeln heißen die Maße "
                "<b>Raum_B</b>, <b>Raum_T</b> und <b>Raum_H</b>, z. B. "
                "<i>Korpus.y = Raum_T - Korpus.T</i>."
            )
        )
        intro.setWordWrap(True)

        def field(param_id: str | None, default: str) -> QLineEdit:
            edit = QLineEdit(doc.display_expression(param_id) if param_id else default)
            edit.setMinimumWidth(160)
            return edit

        self.width_edit = field(limits.width if limits else None, "3000")
        self.depth_edit = field(limits.depth if limits else None, "600")
        self.height_edit = field(limits.height if limits else None, "2500")
        form = QFormLayout()
        form.addRow(self.tr("Breite (X, mm)"), self.width_edit)
        form.addRow(self.tr("Tiefe (Y, mm)"), self.depth_edit)
        form.addRow(self.tr("Höhe (Z, mm)"), self.height_edit)

        slope = limits.slope if limits else None
        self.slope_box = QGroupBox(self.tr("Dachschräge"))
        self.slope_box.setCheckable(True)
        self.slope_box.setChecked(slope is not None)
        self.wall_combo = QComboBox()
        names = wall_names()
        for wall in WALLS:
            self.wall_combo.addItem(names[wall], wall)
        if slope is not None:
            self.wall_combo.setCurrentIndex(WALLS.index(slope.wall))
        else:
            self.wall_combo.setCurrentIndex(WALLS.index(Wall.BACK))
        self.knee_edit = field(slope.knee if slope else None, "1000")
        self.angle_edit = field(slope.angle if slope else None, "45")
        slope_form = QFormLayout(self.slope_box)
        slope_form.addRow(self.tr("Kommt herunter an der"), self.wall_combo)
        slope_form.addRow(self.tr("Kniestock (Höhe dort, mm)"), self.knee_edit)
        slope_form.addRow(self.tr("Dachneigung (Grad)"), self.angle_edit)

        scan_box = QGroupBox(self.tr("Raumscan"))
        self.scan_label = QLabel()
        self.scan_label.setWordWrap(True)
        self.scan_button = QPushButton(self.tr("Aus Scan übernehmen …"))
        self.scan_button.setToolTip(
            self.tr(
                "Einen 3D-Scan des Raums laden (OBJ, GLB/glTF, PLY oder STL, z. B. aus "
                "Polycam, 3d Scanner App oder Scaniverse): Wände, Höhe und Dachschräge "
                "werden daraus bestimmt, der Scan wird im Modell gezeigt"
            )
        )
        self.scan_button.clicked.connect(self.choose_scan)
        self.phone_button = QPushButton(self.tr("Vom Handy …"))
        self.phone_button.setToolTip(
            self.tr(
                "Ein QR-Code öffnet eine Seite auf dem Handy: Maße eintippen oder den "
                "Scan einer Scan-App direkt hierher senden (ohne App-Installation)"
            )
        )
        self.phone_button.clicked.connect(self.show_phone_link)
        self.phone_dialog: PhoneDialog | None = None
        self.drop_scan_button = QPushButton(self.tr("Scan entfernen"))
        self.drop_scan_button.clicked.connect(self._drop_scan)
        self.up_combo = QComboBox()
        self.up_combo.addItems(
            [self.tr("Oben: automatisch"), self.tr("Oben: Y (Handy-Apps)"), self.tr("Oben: Z")]
        )
        self.unit_combo = QComboBox()
        self.unit_combo.addItems(
            [self.tr("Einheit: automatisch"), self.tr("Meter"), self.tr("Zentimeter"), "mm"]
        )
        self.up_combo.currentIndexChanged.connect(self._reanalyse)
        self.unit_combo.currentIndexChanged.connect(self._reanalyse)
        buttons_row = QHBoxLayout()
        buttons_row.addWidget(self.scan_button)
        buttons_row.addWidget(self.phone_button)
        buttons_row.addWidget(self.drop_scan_button)
        buttons_row.addStretch()
        options_row = QHBoxLayout()
        options_row.addWidget(self.up_combo)
        options_row.addWidget(self.unit_combo)
        options_row.addStretch()
        scan_layout = QVBoxLayout(scan_box)
        scan_layout.addWidget(self.scan_label)
        scan_layout.addLayout(buttons_row)
        scan_layout.addLayout(options_row)

        self.error_label = QLabel()
        self.error_label.setStyleSheet("color: #c62828")
        self.error_label.hide()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.remove_button = buttons.addButton(
            self.tr("Raum entfernen"), QDialogButtonBox.ButtonRole.DestructiveRole
        )
        self.remove_button.setVisible(limits is not None)
        self.remove_button.clicked.connect(self._remove)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addLayout(form)
        layout.addWidget(self.slope_box)
        layout.addWidget(scan_box)
        layout.addWidget(self.error_label)
        layout.addWidget(buttons)
        self._show_scan()

    # ------------------------------------------------------------------ scan
    def _show_scan(self) -> None:
        if self.scan is None:
            self.scan_label.setText(self.tr("Kein Scan. Maße von Hand eintragen oder scannen."))
        else:
            self.scan_label.setText(self.tr("Scan: {0}").format(Path(self.scan.path).name))
        self.drop_scan_button.setEnabled(self.scan is not None)
        loaded = self._scan_points is not None
        self.up_combo.setEnabled(loaded)
        self.unit_combo.setEnabled(loaded)

    def choose_scan(self) -> None:
        patterns = " ".join(f"*{suffix}" for suffix in SUFFIXES)
        path, _filter = QFileDialog.getOpenFileName(
            self,
            self.tr("Raumscan laden"),
            "",
            self.tr("3D-Scans ({0});;Alle Dateien (*)").format(patterns),
        )
        if path:
            self.load_scan(Path(path))

    def load_scan(self, path: Path) -> bool:
        """Read a scan file and take the room from it; False on an error."""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            points, faces = load_scan(path)
        except ValueError as error:
            self._error(self.tr("Der Scan lässt sich nicht lesen: {0}").format(error))
            return False
        finally:
            QApplication.restoreOverrideCursor()
        self._scan_points = (points, faces)
        self._scan_path = str(path)
        self.up_combo.blockSignals(True)
        self.unit_combo.blockSignals(True)
        self.up_combo.setCurrentIndex(0)
        self.unit_combo.setCurrentIndex(0)
        self.up_combo.blockSignals(False)
        self.unit_combo.blockSignals(False)
        return self._reanalyse()

    def _reanalyse(self, _index: int = 0) -> bool:
        if self._scan_points is None:
            return False
        points, faces = self._scan_points
        try:
            fit = analyse(
                points,
                faces,
                self._scan_path,
                UPS[self.up_combo.currentIndex()],
                SCALES[self.unit_combo.currentIndex()],
            )
        except ValueError as error:
            self._error(self.tr("Im Scan ist kein Raum zu finden: {0}").format(error))
            return False
        self.take(fit)
        return True

    def take(self, fit: ScanFit) -> None:
        """Fill in what the scan says."""
        self.scan = fit.scan
        self.width_edit.setText(number(fit.width))
        self.depth_edit.setText(number(fit.depth))
        self.height_edit.setText(number(fit.height))
        self.slope_box.setChecked(fit.slope is not None)
        if fit.slope is not None:
            wall, knee, angle = fit.slope
            self.wall_combo.setCurrentIndex(WALLS.index(wall))
            self.knee_edit.setText(number(knee))
            self.angle_edit.setText(number(angle))
        self.error_label.hide()
        self._show_scan()
        up = "Y" if fit.scan.up == "y" else "Z"
        unit = {1000.0: "m", 10.0: "cm", 1.0: "mm"}.get(fit.scan.scale, "?")
        self.scan_label.setText(
            self.tr("Scan: {0} (oben {1}, Einheit {2}, um {3}° gedreht)").format(
                Path(fit.scan.path).name, up, unit, number(round(-fit.scan.angle, 1))
            )
        )

    def show_phone_link(self) -> PhoneDialog:
        if self.phone_dialog is None:
            link = PhoneLink(scan_folder(), self)
            link.measures_received.connect(self.take_measures)
            link.scan_received.connect(lambda path: self.load_scan(Path(path)))
            self.phone_dialog = PhoneDialog(link, self)
            self.finished.connect(lambda _result: link.stop())
        self.phone_dialog.show()
        self.phone_dialog.raise_()
        return self.phone_dialog

    def take_measures(self, measures: dict[str, object]) -> None:
        """Measures typed on the phone (mm)."""
        for edit, key in (
            (self.width_edit, "width"),
            (self.depth_edit, "depth"),
            (self.height_edit, "height"),
        ):
            value = measures[key]
            assert isinstance(value, float)
            edit.setText(number(value))
        slope = measures.get("slope")
        self.slope_box.setChecked(slope is not None)
        if isinstance(slope, tuple):
            wall, knee, angle = slope
            self.wall_combo.setCurrentIndex(WALLS.index(wall))
            self.knee_edit.setText(number(knee))
            self.angle_edit.setText(number(angle))
        self.error_label.hide()
        self.raise_()

    def _drop_scan(self) -> None:
        self.scan = None
        self._scan_points = None
        self._show_scan()

    # ------------------------------------------------------------------ result
    def _error(self, text: str) -> None:
        self.error_label.setText(text)
        self.error_label.show()

    def slope(self) -> tuple[Wall, str, str] | None:
        if not self.slope_box.isChecked():
            return None
        wall = WALLS[self.wall_combo.currentIndex()]
        return wall, self.knee_edit.text(), self.angle_edit.text()

    def accept(self) -> None:
        ok = self.controller.set_room(
            self.width_edit.text(),
            self.depth_edit.text(),
            self.height_edit.text(),
            self.slope(),
            self.scan,
        )
        if not ok:
            self._error(self.tr("Bitte gültige Maße eintragen (Zahlen oder Formeln)."))
            return
        super().accept()

    def _remove(self) -> None:
        self.controller.remove_room()
        super().accept()
