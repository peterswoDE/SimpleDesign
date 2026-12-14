"""The controller owns the document and is the *only* place that changes it.

Every change runs through :meth:`Controller.execute`:

1. the change is applied to a *copy* of the document - if it raises (bad
   formula, duplicate name …) the real document is untouched;
2. a snapshot before and after is pushed onto the undo stack;
3. everything is re-evaluated and ``document_changed`` is emitted.

Snapshots (the ``.sdz`` dict) make undo trivially correct for every kind of
change. A document of a few hundred parts is a few hundred kB - no problem.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Literal, TypeVar, override

from PySide6.QtCore import QObject, QStandardPaths, QTimer, Signal
from PySide6.QtGui import QUndoCommand, QUndoStack

from simpledesign.core.io import sdz
from simpledesign.core.materials.edgeband import BandEdge, EdgeBand
from simpledesign.core.materials.library import LibraryError, MaterialLibrary
from simpledesign.core.model import (
    arrange,
    backpanel,
    fit,
    front,
    limits,
    split,
    transform,
    variants,
)
from simpledesign.core.model.dimension import FaceRef
from simpledesign.core.model.document import Document, ref_key
from simpledesign.core.model.evaluate import Evaluation, Evaluator
from simpledesign.core.model.fitting import FittingKind
from simpledesign.core.model.joint import JointKind
from simpledesign.core.model.limits import ScanRef, Wall
from simpledesign.core.model.part import Axis, Orientation, SketchCut
from simpledesign.core.model.settings import CutSettings
from simpledesign.core.params.errors import ErrorCode, FormulaError
from simpledesign.core.params.expression import evaluate, format_number, parse
from simpledesign.core.sketch.model import Sketch
from simpledesign.core.templates import template as tpl
from simpledesign.core.templates.library import TemplateLibrary

T = TypeVar("T")

AUTOSAVE_INTERVAL_MS = 120_000
RECOVERY_FILE = "recovery.sdz"
LIBRARY_FILE = "materials.json"
TEMPLATES_FOLDER = "templates"
# Gap between furniture placed next to each other (inserting a template).
PLACEMENT_GAP = 200.0
_MERGE_COMMAND_ID = 1
# Edits of one field closer together than this are one undo step.
MERGE_SECONDS = 2.0


class SnapshotCommand(QUndoCommand):
    def __init__(
        self,
        controller: Controller,
        text: str,
        before: sdz.Json,
        after: sdz.Json,
        merge_key: str | None,
    ) -> None:
        super().__init__(text)
        self._controller = controller
        self.before = before
        self.after = after
        self.merge_key = merge_key
        self.changed_at = time.monotonic()
        self._applied = True  # the change is already done when pushed

    def redo(self) -> None:
        if self._applied:
            self._applied = False
            return
        self._controller.restore_snapshot(self.after)

    def undo(self) -> None:
        self._controller.restore_snapshot(self.before)

    def id(self) -> int:
        return _MERGE_COMMAND_ID if self.merge_key else -1

    @override
    def mergeWith(self, other: QUndoCommand) -> bool:
        """Quick repeated edits of one field (spin box steps, typing) are one
        undo step; the same field edited again later is a new one."""
        if (
            isinstance(other, SnapshotCommand)
            and other.merge_key == self.merge_key
            and other.changed_at - self.changed_at <= MERGE_SECONDS
        ):
            self.after = other.after
            self.changed_at = other.changed_at
            return True
        return False


def default_recovery_dir() -> Path:
    location = QStandardPaths.StandardLocation.AppDataLocation
    return Path(QStandardPaths.writableLocation(location))


class Controller(QObject):
    document_changed = Signal()
    selection_changed = Signal()
    file_state_changed = Signal()
    library_changed = Signal()

    def __init__(
        self,
        parent: QObject | None = None,
        recovery_dir: Path | None = None,
        library_path: Path | None = None,
        templates_dir: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self.undo_stack = QUndoStack(self)
        self.undo_stack.cleanChanged.connect(self.file_state_changed)
        self.doc = Document()
        self.evaluator = Evaluator()
        self.evaluation: Evaluation = self.evaluator.evaluate(self.doc)
        self.selection: list[str] = []
        self.file_path: Path | None = None
        self.recovery_path = (recovery_dir or default_recovery_dir()) / RECOVERY_FILE

        # The user's material library (shared by all documents). A broken file
        # is not overwritten until the user saves the library again.
        self.library_path = library_path or default_recovery_dir() / LIBRARY_FILE
        self.library_error: str | None = None
        try:
            self.library = MaterialLibrary.load(self.library_path)
        except LibraryError as error:
            self.library = MaterialLibrary()
            self.library_error = str(error)

        base = recovery_dir or default_recovery_dir()
        self.templates = TemplateLibrary(templates_dir or base / TEMPLATES_FOLDER)

        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(AUTOSAVE_INTERVAL_MS)
        self.autosave_timer.timeout.connect(self.autosave)
        self.autosave_timer.start()
        # Size formulas of new boards (length, width, thickness); see preferences.
        self.new_board_size = ("600", "300", "18")
        self.groove = fit.GrooveSettings()  # back panels in a groove
        self.front_settings = front.FrontSettings()  # doors and drawers

    # ================================================================== state
    @property
    def modified(self) -> bool:
        return not self.undo_stack.isClean()

    def _refresh(self) -> None:
        self.evaluation = self.evaluator.evaluate(self.doc)
        self.document_changed.emit()

    def _replace_document(self, doc: Document, path: Path | None) -> None:
        self.doc = doc
        self.evaluator = Evaluator()
        self.file_path = path
        self.undo_stack.clear()
        self.selection = []
        self._refresh()
        self.selection_changed.emit()
        self.file_state_changed.emit()

    def restore_snapshot(self, snapshot: sdz.Json) -> None:
        self.doc = sdz.from_dict(snapshot)
        self._refresh()
        kept = [i for i in self.selection if self._exists(i)]
        if kept != self.selection:
            self.selection = kept
            self.selection_changed.emit()

    def _exists(self, obj_id: str) -> bool:
        return obj_id in self.doc.boards or obj_id in self.doc.groups

    # ================================================================== changes
    def execute(
        self, text: str, change: Callable[[Document], T], merge_key: str | None = None
    ) -> T:
        """Apply ``change`` as one undoable step. Exceptions leave the document as it was."""
        before = sdz.to_dict(self.doc)
        work = sdz.from_dict(before)
        result = change(work)
        after = sdz.to_dict(work)
        if after != before:
            self.doc = work
            self.undo_stack.push(SnapshotCommand(self, text, before, after, merge_key))
            self._refresh()
        return result

    def set_selection(self, ids: Iterable[str]) -> None:
        ids = [i for i in dict.fromkeys(ids) if self._exists(i)]
        if ids != self.selection:
            self.selection = ids
            self.selection_changed.emit()

    def set_expression(self, owner_id: str, prop: str | None, text: str) -> None:
        self.execute(self.tr("Formel ändern"), lambda d: d.set_expression(owner_id, prop, text))

    def rename(self, obj_id: str, name: str) -> None:
        self.execute(self.tr("Umbenennen"), lambda d: d.rename(obj_id, name.strip()))

    def add_board(self, group_id: str | None = None) -> str:
        board_id = self.execute(
            self.tr("Brett hinzufügen"),
            lambda d: self._new_board(d, group_id),
        )
        self.set_selection([board_id])
        return board_id

    def _new_board(self, d: Document, group_id: str | None) -> str:
        board = d.add_board(group_id=group_id, material_id=self.library.default())
        for prop, text in zip(("length", "width", "thickness"), self.new_board_size, strict=True):
            d.set_expression(board.id, prop, text)
        return board.id

    def set_autosave_minutes(self, minutes: int) -> None:
        self.autosave_timer.setInterval(max(1, minutes) * 60_000)

    def add_group(self, parent_id: str | None = None, members: Iterable[str] = ()) -> str:
        members = list(members)

        def change(d: Document) -> str:
            group = d.add_group(parent_id=parent_id)
            if members:
                d.move_to_group(members, group.id)
            return group.id

        group_id = self.execute(self.tr("Gruppe hinzufügen"), change)
        self.set_selection([group_id])
        return group_id

    def add_parameter(self, group_id: str | None = None) -> str:
        def change(d: Document) -> str:
            name = d.unique_name("p_1", is_parameter=True, group_id=group_id)
            return d.add_parameter(name, "100", group_id).id

        return self.execute(self.tr("Parameter hinzufügen"), change)

    def set_material(self, board_ids: Iterable[str], material_id: str) -> None:
        """Assign a material from the library (or one only the document has)."""
        ids = list(board_ids)
        material = self.library.get(material_id) or material_id

        def change(d: Document) -> None:
            for board_id in ids:
                d.set_material(board_id, material)

        self.execute(self.tr("Material ändern"), change)

    def set_edge_band(
        self, board_ids: Iterable[str], edges: Iterable[BandEdge], band: EdgeBand | str | None
    ) -> None:
        """Band the given edges (None: remove the banding)."""
        ids = [i for i in board_ids if i in self.doc.boards]
        edges = list(edges)

        def change(d: Document) -> None:
            for board_id in ids:
                d.set_edge_band(board_id, edges, band)

        self.execute(self.tr("Umleimer ändern"), change)

    def set_grain_group(self, board_ids: Iterable[str], join: bool) -> str | None:
        """Put the boards into one new grain group (``join``) or take them out
        of theirs. Returns the group name when joining."""
        ids = [i for i in board_ids if i in self.doc.boards]
        name = self.doc.new_grain_group() if join else None

        def change(d: Document) -> None:
            for board_id in ids:
                d.boards[board_id].grain_group = name

        text = "Maserung durchlaufend" if join else "Maserungsgruppe auflösen"
        self.execute(self.tr(text), change)
        return name

    def set_ignore_grain(self, board_ids: Iterable[str], ignore: bool) -> None:
        ids = [i for i in board_ids if i in self.doc.boards]

        def change(d: Document) -> None:
            for board_id in ids:
                d.boards[board_id].ignore_grain = ignore

        self.execute(self.tr("Faserrichtung ändern"), change)

    # ------------------------------------------------------------------ joints
    def add_joint(self, kind: JointKind, main_id: str, attached_id: str) -> str:
        return self.execute(
            self.tr("Verbindung anlegen"), lambda d: d.add_joint(kind, main_id, attached_id).id
        )

    def set_joint_param(self, joint_id: str, name: str, value: float) -> None:
        self.execute(
            self.tr("Verbindung ändern"),
            lambda d: d.set_joint_param(joint_id, name, value),
            merge_key=f"joint:{joint_id}:{name}",
        )

    def swap_joint(self, joint_id: str) -> None:
        self.execute(self.tr("Haupt-/Anschlussteil tauschen"), lambda d: d.swap_joint(joint_id))

    def delete_joints(self, joint_ids: Iterable[str]) -> None:
        ids = [i for i in joint_ids if i in self.doc.joints]

        def change(d: Document) -> None:
            for joint_id in ids:
                del d.joints[joint_id]

        self.execute(self.tr("Verbindung löschen"), change)

    # ------------------------------------------------------------------ fittings
    def add_fitting(
        self, kind: FittingKind, part_id: str, carrier_id: str | None = None, side: int = 1
    ) -> str:
        return self.execute(
            self.tr("Beschlag anlegen"),
            lambda d: d.add_fitting(kind, part_id, carrier_id, side).id,
        )

    def set_fitting_param(self, fitting_id: str, name: str, value: float) -> None:
        self.execute(
            self.tr("Beschlag ändern"),
            lambda d: d.set_fitting_param(fitting_id, name, value),
            merge_key=f"fitting:{fitting_id}:{name}",
        )

    def delete_fittings(self, fitting_ids: Iterable[str]) -> None:
        ids = [i for i in fitting_ids if i in self.doc.fittings]

        def change(d: Document) -> None:
            for fitting_id in ids:
                del d.fittings[fitting_id]

        self.execute(self.tr("Beschlag löschen"), change)

    # ------------------------------------------------------------------ dimensions
    def add_dimension(self, first: FaceRef, second: FaceRef, at: tuple[float, float]) -> str:
        return self.execute(
            self.tr("Bemaßung anlegen"), lambda d: d.add_dimension(first, second, at).id
        )

    def delete_dimensions(self, dimension_ids: Iterable[str]) -> None:
        ids = [i for i in dimension_ids if i in self.doc.dimensions]
        if not ids:
            return

        def change(d: Document) -> None:
            for dimension_id in ids:
                del d.dimensions[dimension_id]

        self.execute(self.tr("Bemaßung löschen"), change)

    # ------------------------------------------------------------------ room
    def set_room(
        self,
        width: str,
        depth: str,
        height: str,
        slope: tuple[Wall, str, str] | None = None,
        scan: ScanRef | Literal["keep"] | None = "keep",
    ) -> bool:
        """Set the room (limits); False if a measure is not a valid formula."""
        try:
            self.execute(
                self.tr("Raum festlegen"),
                lambda d: d.set_room(width, depth, height, slope, scan),
            )
        except FormulaError:
            return False
        return True

    def set_room_scan(self, scan: ScanRef | None) -> None:
        self.execute(self.tr("Raumscan"), lambda d: d.set_room_scan(scan))

    def remove_room(self) -> None:
        if self.doc.limits is not None:
            values = dict(self.evaluation.values)
            self.execute(self.tr("Raum entfernen"), lambda d: d.remove_room(values))

    def room(self) -> limits.Room | None:
        if self.doc.limits is None:
            return None
        return limits.room(self.doc.limits, self.evaluation)

    def room_violations(self) -> list[limits.Violation]:
        return limits.check(self.doc, self.evaluation)

    # ------------------------------------------------------------------ variants
    def add_variant(self, name: str) -> bool:
        """New variant from the current values (it becomes active). False if
        the name is empty or taken."""
        try:
            self.execute(self.tr("Variante anlegen"), lambda d: variants.add(d, name))
        except ValueError:
            return False
        return True

    def switch_variant(self, name: str) -> None:
        self.execute(self.tr("Variante „{0}“").format(name), lambda d: variants.switch(d, name))

    def rename_variant(self, old: str, new: str) -> bool:
        try:
            self.execute(self.tr("Variante umbenennen"), lambda d: variants.rename(d, old, new))
        except ValueError:
            return False
        return True

    def remove_variant(self, name: str) -> None:
        self.execute(self.tr("Variante löschen"), lambda d: variants.remove(d, name))

    def set_cut_settings(self, settings: CutSettings) -> None:
        def change(d: Document) -> None:
            d.cut_settings = settings

        self.execute(self.tr("Zuschnitt-Einstellungen ändern"), change, merge_key="cut_settings")

    def insert_board(self, plan: fit.InsertPlan, material_id: str, thickness_formula: str) -> str:
        """Add a board planned by the insert tool (linked to the parts around)."""
        group_id = self._group_of(plan)
        groove = self.groove

        def change(d: Document) -> str:
            board_id = fit.create(d, plan, group_id, material_id, thickness_formula, groove)
            if d.boards[board_id].back_panel:
                backpanel.stop_at_back(d, Evaluator().evaluate(d), [board_id])
            return board_id

        board_id = self.execute(self.tr("{0} einpassen").format(fit.BASE_NAMES[plan.kind]), change)
        self.set_selection([board_id])
        return board_id

    def insert_front(self, plan: front.FrontPlan) -> list[str]:
        """Add a door or drawer planned by the front tool."""
        groups = {self.doc.boards[i].group_id for i in plan.board_ids}
        group_id = groups.pop() if len(groups) == 1 else None
        if plan.kind == front.FrontKind.DOOR:
            text = self.tr("Tür einpassen")
        else:
            text = self.tr("Schublade einpassen")
        ids = self.execute(text, lambda d: front.create(d, plan, group_id))
        self.set_selection(ids[:1])
        return ids

    def _group_of(self, plan: fit.InsertPlan) -> str | None:
        """The group of the parts the new board is joined to (if they share one)."""
        groups = {self.doc.boards[main].group_id for _kind, main in plan.joints}
        return groups.pop() if len(groups) == 1 else None

    def seat_in_groove(self, panel_id: str, groove: fit.GrooveSettings) -> bool:
        """Fit a panel into grooves of the parts around it; False if not surrounded."""
        evaluation = self.evaluation

        def change(d: Document) -> None:
            fit.seat_in_groove(d, evaluation, panel_id, groove)
            if d.boards[panel_id].back_panel:
                backpanel.stop_at_back(d, Evaluator().evaluate(d), [panel_id])

        try:
            self.execute(self.tr("In Nut setzen"), change)
        except ValueError:
            return False
        return True

    # ------------------------------------------------------------------ back panels
    def set_back_panel(self, board_id: str, on: bool) -> None:
        """Mark a board as back panel; parts reaching into it stop at its front."""

        def change(d: Document) -> None:
            d.boards[board_id].back_panel = on
            if on:
                backpanel.stop_at_back(d, Evaluator().evaluate(d), [board_id])

        self.execute(self.tr("Rückwand festlegen"), change)

    def set_back_distance(self, panel_id: str, distance: float) -> bool:
        """Distance of the back panel from the rear edge; False if not joined."""
        evaluation = self.evaluation

        def change(d: Document) -> None:
            backpanel.set_back_distance(d, evaluation, panel_id, distance)
            backpanel.stop_at_back(d, Evaluator().evaluate(d), [panel_id])

        try:
            self.execute(self.tr("Abstand der Rückwand ändern"), change)
        except ValueError:
            return False
        return True

    def set_through_back(self, board_id: str, on: bool) -> bool:
        """Let a part go through the back panel (splitting it) or stop at it
        again (joining the halves). False if that is not possible here."""
        evaluation = self.evaluation

        def change(d: Document) -> None:
            if on:
                backpanel.pass_through(d, evaluation, board_id)
            else:
                backpanel.join_back(d, evaluation, board_id)
            d.boards[board_id].through_back = on

        try:
            self.execute(self.tr("Durch die Rückwand führen"), change)
        except ValueError:
            return False
        return True

    # ================================================================== library
    def set_library(self, library: MaterialLibrary) -> None:
        """Store a new library. Raises OSError if it cannot be saved."""
        library.save(self.library_path)
        self.library = library
        self.library_error = None
        self.library_changed.emit()

    def outdated_materials(self) -> list[str]:
        """Document materials whose library version differs from the document copy."""
        return [
            material_id
            for material_id, material in self.doc.materials.items()
            if (library_version := self.library.get(material_id)) is not None
            and library_version != material
        ]

    def update_materials(self, material_ids: Iterable[str]) -> None:
        """Replace the document copies by the current library versions."""
        materials = [
            m
            for i in material_ids
            if (m := self.library.get(i)) is not None and i in self.doc.materials
        ]

        def change(d: Document) -> None:
            for material in materials:
                d.update_material(material)

        self.execute(self.tr("Material aktualisieren"), change)

    # ================================================================== sketches
    def formula_value(self, owner_id: str | None, text: str) -> float:
        """Value of user input in the scope of ``owner_id`` (current evaluation).

        Raises FormulaError for invalid input or names without a value.
        """
        scope = self.doc.scope_of(owner_id) if owner_id is not None else None
        stored = self.doc.to_stored(text, scope)
        values = self.evaluation.values
        try:
            return evaluate(parse(stored), lambda ref: values[ref_key(ref)])
        except KeyError as missing:
            raise FormulaError(ErrorCode.UNKNOWN_NAME, name=text) from missing

    def sketch_formulas(self, board_id: str, sketch: Sketch) -> dict[str, str]:
        """Dimension formulas of a stored sketch as the user sees them."""
        board = self.doc.boards[board_id]
        scope = self.doc.scope_of(board_id)
        return {
            c.id: self.doc.to_display(board.expressions[c.formula_key], scope)
            for c in sketch.dimensions()
            if c.formula_key in board.expressions
        }

    def expression_text(self, owner_id: str, prop: str) -> str:
        board = self.doc.boards[owner_id]
        return self.doc.to_display(board.expressions.get(prop, ""), self.doc.scope_of(owner_id))

    def add_profile_board(
        self, orientation: Orientation, sketch: Sketch, formulas: Mapping[str, str]
    ) -> str:
        """New part with a sketched outline, placed at a free spot."""
        x, y, z = self.free_position()

        def change(d: Document) -> str:
            board = d.add_board(material_id=self.library.default(), orientation=orientation)
            for axis, value in zip("xyz", (x, y, z), strict=True):
                board.expressions[axis] = format_number(value)
            d.set_profile(board.id, sketch, formulas)
            return board.id

        board_id = self.execute(self.tr("Skizzenteil hinzufügen"), change)
        self.set_selection([board_id])
        return board_id

    def set_profile(
        self, board_id: str, sketch: Sketch | None, formulas: Mapping[str, str] | None = None
    ) -> None:
        values = dict(self.evaluation.values)
        text = self.tr("Profil ändern") if sketch is not None else self.tr("Profil entfernen")
        self.execute(text, lambda d: d.set_profile(board_id, sketch, formulas, values))

    def set_cut(
        self, board_id: str, cut: SketchCut, formulas: Mapping[str, str], depth: str
    ) -> None:
        self.execute(
            self.tr("Ausschnitt ändern"), lambda d: d.set_cut(board_id, cut, formulas, depth)
        )

    def delete_cut(self, board_id: str, cut_id: str) -> None:
        self.execute(self.tr("Ausschnitt löschen"), lambda d: d.delete_cut(board_id, cut_id))

    def set_orientation(self, board_id: str, orientation: Orientation) -> None:
        def change(d: Document) -> None:
            d.boards[board_id].orientation = orientation

        self.execute(self.tr("Lage ändern"), change)

    def set_pattern_axis(self, board_id: str, axis: Axis) -> None:
        def change(d: Document) -> None:
            d.boards[board_id].pattern_axis = axis

        self.execute(self.tr("Anordnung ändern"), change)

    def set_rotation_axis(self, board_id: str, axis: Axis) -> None:
        def change(d: Document) -> None:
            d.boards[board_id].rotation_axis = axis

        self.execute(self.tr("Drehachse ändern"), change)

    def set_visible(self, ids: Iterable[str], visible: bool) -> None:
        ids = list(ids)

        def change(d: Document) -> None:
            for obj_id in ids:
                (d.boards.get(obj_id) or d.groups[obj_id]).visible = visible

        self.execute(self.tr("Einblenden") if visible else self.tr("Ausblenden"), change)

    def set_transparent(self, board_ids: Iterable[str], transparent: bool) -> None:
        ids = [i for i in board_ids if i in self.doc.boards]

        def change(d: Document) -> None:
            for board_id in ids:
                d.boards[board_id].transparent = transparent

        self.execute(self.tr("Transparenz ändern"), change)

    def move_to_group(self, ids: Iterable[str], group_id: str | None) -> None:
        ids = list(ids)
        self.execute(self.tr("In Gruppe verschieben"), lambda d: d.move_to_group(ids, group_id))

    def duplicate(self, ids: Iterable[str]) -> list[str]:
        ids = list(ids)
        copies = self.execute(self.tr("Duplizieren"), lambda d: d.duplicate(ids))
        self.set_selection(copies)
        return copies

    def array_copy(
        self, ids: Iterable[str], count: int, step: tuple[float, float, float]
    ) -> list[str]:
        """``count`` copies in a row, each ``step`` further; one undo step."""
        ids = list(ids)
        if not ids or count < 1:
            return []

        def change(d: Document) -> list[str]:
            copies: list[str] = []
            for k in range(1, count + 1):
                made = d.duplicate(ids)
                d.translate(made, (step[0] * k, step[1] * k, step[2] * k))
                copies += made
            return copies

        copies = self.execute(self.tr("Reihe kopieren"), change)
        self.set_selection(copies)
        return copies

    def split_at(self, cutter_ids: Iterable[str]) -> list[str]:
        """Split the parts the given parts pass through ("Auftrennen"); one undo
        step. The given parts stay whole. Returns the new pieces."""
        cutters = list(cutter_ids)
        evaluation = self.evaluation
        pieces = self.execute(
            self.tr("Auftrennen"), lambda d: split.split_at(d, evaluation, cutters)
        )
        return pieces

    def delete(self, ids: Iterable[str]) -> None:
        """Delete; formulas elsewhere that use the deleted objects get fixed values."""
        ids = list(ids)
        values = dict(self.evaluation.values)
        self.execute(self.tr("Löschen"), lambda d: d.delete(ids, values))
        self.set_selection(i for i in self.selection if i not in ids)

    def move_board(self, board_id: str, axis: Axis, formula: str, value: float) -> None:
        """Set one position formula (gizmo); see ``place_board``."""
        self.place_board(board_id, {axis: (formula, value)})

    def place_board(self, board_id: str, moves: dict[Axis, tuple[str, float]]) -> None:
        """Set position formulas ``{axis: (formula, value)}`` in one undo step.

        A snap formula can create a cycle (the target already depends on this
        board) - then the plain ``value`` is used instead.
        """
        if not moves:
            return

        def change(d: Document) -> None:
            for axis, (formula, _value) in moves.items():
                d.set_expression(board_id, axis.value, formula)
            evaluation = Evaluator().evaluate(d)
            for axis, (_formula, value) in moves.items():
                error = evaluation.error(board_id, axis.value)
                if error is not None and error.code == ErrorCode.CYCLE:
                    d.set_expression(board_id, axis.value, format_number(value))

        self.execute(self.tr("Verschieben"), change)

    def translate(self, ids: Iterable[str], delta: tuple[float, float, float]) -> None:
        """Move boards and groups (with their contents) by ``delta`` in one undo step."""
        ids = list(ids)
        if not ids or all(abs(v) < 1e-9 for v in delta):
            return
        self.execute(self.tr("Verschieben"), lambda d: d.translate(ids, delta))

    def align(self, ids: Iterable[str], axis: Axis, mode: arrange.AlignMode) -> None:
        """Align to the first object, one undo step."""
        ids = list(ids)
        self.execute(self.tr("Ausrichten"), lambda d: arrange.align(d, ids, axis, mode))

    def distribute(self, ids: Iterable[str], axis: Axis) -> None:
        """Equal gaps between the objects, one undo step."""
        ids = list(ids)
        self.execute(self.tr("Verteilen"), lambda d: arrange.distribute(d, ids, axis))

    def resize_board(self, board_id: str, axis: Axis, side: int, delta: float) -> bool:
        """Move one face of a board (drag handle); False if not possible."""
        evaluation = self.evaluation
        try:
            self.execute(
                self.tr("Größe ändern"),
                lambda d: transform.resize(d, evaluation, board_id, axis, side, delta),
            )
        except ValueError:
            return False
        return True

    def extend_board(
        self, board_id: str, axis: Axis, side: int, target_id: str, value: float
    ) -> str | None:
        """Pull a face of ``board_id`` to the face of ``target_id`` at ``value``
        and link it there (Bis Fläche ziehen). Returns the formula used ("" if
        it had to be a plain number because of a cycle), None if not possible."""
        evaluation = self.evaluation
        target = transform.face_formula(self.doc, evaluation, target_id, axis, value)
        if target is None:
            target = format_number(value)
        used = [target]

        def change(d: Document) -> None:
            transform.extend_to(d, evaluation, board_id, axis, side, target, value)
            after = Evaluator().evaluate(d)
            dim = evaluation.boards[board_id].orientation.dimension_along(axis)
            if any(
                (e := after.error(board_id, prop)) is not None and e.code == ErrorCode.CYCLE
                for prop in (dim, axis.value)
            ):
                transform.extend_to_number(d, evaluation, board_id, axis, side, value)
                used[0] = ""

        try:
            self.execute(self.tr("Bis Fläche ziehen"), change)
        except ValueError:
            return None
        return used[0]

    def rotate_board(self, board_id: str, axis: Axis, degrees: float) -> bool:
        """Turn a board about its centre (rotate ring); False if not possible."""
        evaluation = self.evaluation
        try:
            self.execute(
                self.tr("Drehen"),
                lambda d: transform.rotate(d, evaluation, board_id, axis, degrees),
            )
        except ValueError:
            return False
        return True

    # ================================================================== templates
    def free_position(self) -> tuple[float, float, float]:
        """Where new furniture goes: right of everything that exists."""
        right = [
            origin[0] + state.size[0]
            for state in self.evaluation.boards.values()
            for origin in state.instance_origins()
        ]
        return (max(right) + PLACEMENT_GAP, 0.0, 0.0) if right else (0.0, 0.0, 0.0)

    def insert_template(
        self,
        template: tpl.Template,
        parameters: dict[str, str] | None = None,
        parent_id: str | None = None,
        position: tuple[float, float, float] | None = None,
    ) -> str:
        """Insert a template as a new group at ``position`` (default: right of
        the existing parts) and select it."""
        offset = self.free_position() if position is None else position
        group_id = self.execute(
            self.tr("Vorlage einfügen"),
            lambda d: tpl.insert(d, template, parent_id, parameters, offset),
        )
        self.set_selection([group_id])
        return group_id

    def save_group_as_template(self, group_id: str, name: str, description: str = "") -> Path:
        values = dict(self.evaluation.values)
        template = tpl.from_group(self.doc, group_id, values, name, description)
        return self.templates.add(template)

    # ================================================================== files
    def new_document(self) -> None:
        self._replace_document(Document(), None)

    def open(self, path: Path) -> None:
        """Raises :class:`sdz.FileFormatError` or :class:`OSError`."""
        self._replace_document(sdz.load(path), path)

    def save(self, path: Path) -> None:
        sdz.save(self.doc, path)
        self.file_path = path
        self.undo_stack.setClean()
        self.discard_recovery()
        self.file_state_changed.emit()

    # ================================================================== autosave
    def autosave(self) -> None:
        if not self.modified:
            return
        self.recovery_path.parent.mkdir(parents=True, exist_ok=True)
        source = str(self.file_path) if self.file_path else None
        sdz.save(self.doc, self.recovery_path, extra={"source_path": source})

    def recovery_available(self) -> bool:
        return self.recovery_path.exists()

    def restore_recovery(self) -> None:
        data = sdz.load_json(self.recovery_path)
        source = data.pop("source_path", None)
        self._replace_document(sdz.from_dict(data), Path(source) if source else None)
        self.undo_stack.resetClean()  # restored work is unsaved
        self.file_state_changed.emit()

    def discard_recovery(self) -> None:
        self.recovery_path.unlink(missing_ok=True)
