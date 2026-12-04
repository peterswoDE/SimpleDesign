"""Display modes of the 3D view: isolate, X-ray, exploded, section, collisions.

Each is a checkable action; explosion and section have their controls in
the status bar while they are on. The actions follow the scene when a mode
is switched off elsewhere (e.g. Esc, a new document).
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QSlider, QWidget

from simpledesign.core.geometry.section import SectionPlane

if TYPE_CHECKING:
    from simpledesign.ui.main_window import MainWindow


def _status_box(title: str, widgets: list[QWidget]) -> QWidget:
    box = QWidget()
    layout = QHBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(QLabel(title))
    for widget in widgets:
        layout.addWidget(widget)
    box.hide()
    return box


class ViewModes(QObject):
    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window
        self.scene = window.scene
        self.controller = window.controller
        status = window.statusBar()

        self.isolate = self._action(
            self.tr("Auswahl &isolieren"),
            "I",
            self.tr("Nur die Auswahl zeigen (noch einmal: wieder alles)"),
        )
        self.isolate.toggled.connect(self._isolate)
        self.xray = self._action(
            self.tr("&Röntgenansicht"),
            "Alt+X",
            self.tr("Alle nicht ausgewählten Teile durchsichtig"),
        )
        self.xray.toggled.connect(lambda on: setattr(self.scene, "xray", on))

        self.explode = self._action(
            self.tr("E&xplosionsansicht"),
            "X",
            self.tr("Teile auseinandergezogen zeigen (Abstand mit dem Regler unten)"),
        )
        self.explode.toggled.connect(self._explode)
        self.explode_slider = QSlider(Qt.Orientation.Horizontal)
        self.explode_slider.setRange(5, 150)
        self.explode_slider.setValue(60)
        self.explode_slider.setFixedWidth(140)
        self.explode_slider.setToolTip(self.tr("Abstand der Teile in der Explosionsansicht"))
        self.explode_slider.valueChanged.connect(self._explode_amount)
        self.explode_box = _status_box(self.tr("Explosion:"), [self.explode_slider])
        status.addPermanentWidget(self.explode_box)

        self.section = self._action(
            self.tr("S&chnittansicht"),
            "C",
            self.tr("Modell an einer Ebene aufschneiden, Schnittflächen schraffiert"),
        )
        self.section.toggled.connect(self._section)
        self.section_axis = QComboBox()
        self.section_axis.addItems(["X", "Y", "Z"])
        self.section_axis.setToolTip(self.tr("Richtung, quer zu der geschnitten wird"))
        self.section_axis.currentIndexChanged.connect(self._section_axis_changed)
        self.section_slider = QSlider(Qt.Orientation.Horizontal)
        self.section_slider.setFixedWidth(160)
        self.section_slider.setToolTip(self.tr("Lage der Schnittebene"))
        self.section_slider.valueChanged.connect(self._apply_section)
        self.section_value = QLabel()
        self.section_value.setMinimumWidth(60)
        self.section_flip = QCheckBox(self.tr("Umkehren"))
        self.section_flip.setToolTip(self.tr("Die andere Seite des Schnitts zeigen"))
        self.section_flip.toggled.connect(self._apply_section)
        self.section_box = _status_box(
            self.tr("Schnitt:"),
            [self.section_axis, self.section_slider, self.section_value, self.section_flip],
        )
        status.addPermanentWidget(self.section_box)

        self.collisions = self._action(
            self.tr("&Kollisionen"),
            "K",
            self.tr(
                "Überschneidende Teile rot anzeigen (Verbindungen wie Nut oder Zapfen zählen nicht)"
            ),
        )
        self.collisions.toggled.connect(lambda on: setattr(self.scene, "show_collisions", on))
        self.scene.collisions_changed.connect(self._report_collisions)
        self.scene.view_mode_changed.connect(self._sync)

    def _action(self, text: str, shortcut: str, tip: str) -> QAction:
        action = QAction(text, self.window)
        action.setCheckable(True)
        action.setShortcut(QKeySequence(shortcut))
        action.setToolTip(tip)
        return action

    def _message(self, text: str, timeout: int = 5000) -> None:
        self.window.statusBar().showMessage(text, timeout)

    # ------------------------------------------------------------------ slots
    def _isolate(self, on: bool) -> None:
        if on == self.scene.isolated:
            return
        boards = self.scene.selected_boards() if on else None
        if on and not boards:
            self._message(self.tr("Zum Isolieren erst Teile auswählen"))
        self.scene.isolate(boards)

    def _explode(self, on: bool) -> None:
        self.explode_box.setVisible(on)
        self.scene.explode = self.explode_slider.value() / 100 if on else 0.0

    def _explode_amount(self, value: int) -> None:
        if self.explode.isChecked():
            self.scene.explode = value / 100

    def _section(self, on: bool) -> None:
        self.section_box.setVisible(on)
        if on:
            self._section_range(centre=self.section_slider.maximum() == 0)
        self._apply_section()

    def _section_range(self, centre: bool) -> None:
        """Slider over the shown model along the cut axis."""
        axis = self.section_axis.currentIndex()
        box = self.scene.bounds(set(self.controller.doc.boards))
        lo, hi = (box[0][axis], box[1][axis]) if box else (0.0, 1000.0)
        slider = self.section_slider
        slider.blockSignals(True)
        slider.setRange(math.floor(lo), max(math.ceil(hi), math.floor(lo) + 1))
        if centre or not slider.minimum() < slider.value() < slider.maximum():
            slider.setValue(round((lo + hi) / 2))
        slider.blockSignals(False)
        if centre:
            # keep the half away from the camera: the cut faces look at you
            camera = self.scene.renderer.GetActiveCamera().GetPosition()
            self.section_flip.blockSignals(True)
            self.section_flip.setChecked(camera[axis] < (lo + hi) / 2)
            self.section_flip.blockSignals(False)

    def _section_axis_changed(self) -> None:
        if self.section.isChecked():
            self._section_range(centre=True)
            self._apply_section()

    def _apply_section(self) -> None:
        position = self.section_slider.value()
        self.section_value.setText(f"{position} mm")
        if not self.section.isChecked():
            self.scene.section = None
            return
        self.scene.section = SectionPlane(
            self.section_axis.currentIndex(), float(position), self.section_flip.isChecked()
        )

    def _report_collisions(self) -> None:
        if not self.scene.show_collisions:
            return
        found = self.scene.collisions
        if not found:
            self._message(self.tr("Keine Überschneidungen"))
            return
        boards = self.controller.doc.boards
        pairs = sorted({f"{boards[c.first].name} ↔ {boards[c.second].name}" for c in found})
        text = ", ".join(pairs[:4]) + (" …" if len(pairs) > 4 else "")
        self._message(self.tr("Überschneidungen ({0}): {1}").format(len(found), text), 0)

    def _sync(self) -> None:
        for action, on in (
            (self.isolate, self.scene.isolated),
            (self.xray, self.scene.xray),
            (self.explode, self.scene.exploded),
            (self.section, self.scene.section is not None),
            (self.collisions, self.scene.show_collisions),
        ):
            action.blockSignals(True)
            action.setChecked(on)
            action.blockSignals(False)
        self.explode_box.setVisible(self.scene.exploded)
        self.section_box.setVisible(self.scene.section is not None)
