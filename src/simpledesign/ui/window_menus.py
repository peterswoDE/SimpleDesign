"""The menu bar and the context menu of the 3D view."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QMenu

from simpledesign.ui.marking_menu import MarkingMenu, Slot

if TYPE_CHECKING:
    from simpledesign.ui.main_window import MainWindow


def create_menus(window: MainWindow) -> None:
    menu_bar = window.menuBar()

    file_menu = menu_bar.addMenu(window.tr("&Datei"))
    file_menu.addActions(
        [window.action_new, window.action_open, window.action_save, window.action_save_as]
    )
    file_menu.addSeparator()
    file_menu.addAction(window.action_export)
    file_menu.addAction(window.action_drawing)
    file_menu.addAction(window.cutlist_panel.export_action)
    file_menu.addAction(window.cutlist_panel.variants_action)
    file_menu.addAction(window.cutlist_panel.cnc_action)
    file_menu.addAction(window.action_labels)
    file_menu.addAction(window.action_assembly)
    file_menu.addSeparator()
    file_menu.addAction(window.action_quit)

    edit_menu = menu_bar.addMenu(window.tr("&Bearbeiten"))
    edit_menu.addActions([window.action_undo, window.action_redo, window.action_repeat])
    edit_menu.addSeparator()
    edit_menu.addActions([window.action_select_all, window.action_select_none])
    edit_menu.addActions(window.selection_filter.actions())
    edit_menu.addSeparator()
    tree = window.tree_panel
    edit_menu.addActions(
        [tree.action_rename, tree.action_duplicate, tree.action_delete, tree.action_group]
    )
    edit_menu.addAction(window.action_array)
    edit_menu.addAction(window.action_split)
    edit_menu.addAction(window.action_set_distance)
    edit_menu.addAction(window.action_extend)
    edit_menu.addSeparator()
    edit_menu.addActions([window.action_grain_join, window.action_grain_split])

    insert_menu = menu_bar.addMenu(window.tr("&Einfügen"))
    insert_menu.addActions(
        [
            window.action_add_board,
            window.action_add_sketch_part,
            window.action_add_group,
            window.action_add_parameter,
            window.action_insert_template,
        ]
    )
    insert_menu.addAction(tree.action_save_template)
    insert_menu.addSeparator()
    insert_menu.addActions(
        [
            window.action_insert_divider,
            window.action_insert_shelf,
            window.action_insert_back,
            window.action_insert_door,
            window.action_insert_drawer,
        ]
    )
    insert_menu.addAction(window.action_seat_groove)
    insert_menu.addAction(window.action_split)
    insert_menu.addSeparator()
    insert_menu.addActions([window.action_room, window.action_room_scan])

    window.arrange_menu = menu_bar.addMenu(window.tr("An&ordnen"))
    fill_arrange_menu(window, window.arrange_menu)

    joint_menu = window.joint_menu = menu_bar.addMenu(window.tr("&Verbindung"))
    joint_menu.addActions(list(window.joints_panel.add_actions.values()))
    joint_menu.addSeparator()
    joint_menu.addActions(list(window.joints_panel.fitting_actions.values()))
    joint_menu.addAction(window.action_shelf_pins)

    view_menu = menu_bar.addMenu(window.tr("&Ansicht"))
    view_menu.addActions(list(window.view_actions.values()))
    view_menu.addAction(window.action_fit)
    view_menu.addSeparator()
    view_menu.addActions([tree.action_toggle_visible, tree.action_transparent])
    view_menu.addAction(window.action_snap)
    view_menu.addAction(window.action_rotate_mode)
    view_menu.addActions(
        [window.action_measure, window.action_measure_points, window.action_dimension]
    )
    view_menu.addAction(window.action_show_dimensions)
    view_menu.addAction(window.action_show_room)
    view_menu.addActions([window.action_simulation, window.action_hardware])
    view_menu.addSeparator()
    view_menu.addActions(
        [
            window.action_isolate,
            window.action_xray,
            window.action_explode,
            window.action_section,
            window.action_collisions,
        ]
    )
    view_menu.addSeparator()
    for dock in (
        window.library_dock,
        window.parts_dock,
        window.properties_dock,
        window.joints_dock,
        window.parameters_dock,
        window.cutlist_dock,
        window.cutplan_dock,
    ):
        view_menu.addAction(dock.toggleViewAction())

    extras_menu = menu_bar.addMenu(window.tr("E&xtras"))
    extras_menu.addAction(window.action_materials)
    extras_menu.addSeparator()
    extras_menu.addAction(window.action_shortcuts)
    extras_menu.addAction(window.action_settings)

    help_menu = menu_bar.addMenu(window.tr("&Hilfe"))
    help_menu.addAction(window.action_command_search)
    help_menu.addAction(window.action_shortcuts)
    help_menu.addSeparator()
    help_menu.addAction(window.action_about)


def fill_arrange_menu(window: MainWindow, menu: QMenu) -> None:
    for index, (action, _minimum) in enumerate(window.align_actions):
        if index and index % 3 == 0:
            menu.addSeparator()
        menu.addAction(action)


def context_menu(window: MainWindow, x: int, y: int) -> QMenu:
    """Context menu of the 3D view (right click)."""
    menu = QMenu(window)
    tree = window.tree_panel
    if window.action_repeat.isEnabled():
        menu.addAction(window.action_repeat)
        menu.addSeparator()
    if window.controller.selection:
        menu.addActions([tree.action_rename, tree.action_duplicate, tree.action_delete])
        menu.addAction(window.action_array)
        menu.addAction(window.action_split)
        menu.addAction(window.action_isolate)
        menu.addSeparator()
        menu.addActions([tree.action_toggle_visible, tree.action_transparent])
        menu.addAction(tree.action_group)
        if len(window.controller.selection) >= 2:
            fill_arrange_menu(window, menu.addMenu(window.tr("Anordnen")))
        if window.single_board() is not None:
            menu.addAction(window.action_seat_groove)
        menu.addSeparator()
    menu.addAction(window.action_add_board)
    menu.addAction(window.action_insert_template)
    menu.addSeparator()
    menu.addAction(window.action_fit)
    views = menu.addMenu(window.tr("Ansicht"))
    views.addActions(list(window.view_actions.values()))
    menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    menu.popup(window.viewport.mapToGlobal(QPoint(x, y)))
    return menu


def marking_menu(window: MainWindow, x: int, y: int) -> MarkingMenu:
    """The ring of commands at a right click (``x``, ``y``: viewport pixels).

    The same direction always holds the same command: up repeats the last
    tool, down opens the full context menu; the rest depends on whether
    something is selected."""
    tree = window.tree_panel
    repeat = window.action_repeat
    slots: list[Slot]  # N, NE, E, SE, S, SW, W, NW
    first = repeat if repeat.isEnabled() else (repeat, window.tr("Wiederholen"))
    if window.controller.selection:
        slots = [
            first,
            (tree.action_duplicate, window.tr("Duplizieren")),
            window.action_set_distance,
            window.action_isolate,
            None,
            (tree.action_toggle_visible, window.tr("Ein-/Ausblenden")),
            (tree.action_delete, window.tr("Löschen")),
            (tree.action_group, window.tr("Gruppieren")),
        ]
    else:
        slots = [
            first,
            window.action_add_board,
            window.action_measure,
            window.action_fit,
            None,
            (window.view_actions["iso"], window.tr("Iso-Ansicht")),
            window.action_insert_template,
            (window.action_command_search, window.tr("Befehl suchen")),
        ]
    ring = MarkingMenu(slots, more=lambda: context_menu(window, x, y), parent=window)
    ring.popup_at(window.viewport.mapToGlobal(QPoint(x, y)))
    return ring
