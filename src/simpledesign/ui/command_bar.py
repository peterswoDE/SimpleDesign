"""The command bar of the main window: which commands, in which tab and group,
with which icon and short label. See ribbon for the widget itself."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QToolBar

from simpledesign.ui import icons
from simpledesign.ui.ribbon import Ribbon, RibbonPage
from simpledesign.ui.shortcut_labels import show_shortcut

if TYPE_CHECKING:
    from simpledesign.ui.main_window import MainWindow


def build(window: MainWindow) -> tuple[Ribbon, dict[str, QToolBar]]:
    """The command bar: quick access, tabs with icon groups, search.

    Returns the bar and its button groups by name."""
    for action, name, short in (
        (window.action_new, "new", ""),
        (window.action_open, "open", ""),
        (window.action_save, "save", ""),
        (window.action_undo, "undo", ""),
        (window.action_redo, "redo", ""),
        (window.action_command_search, "search", window.tr("Befehl suchen   Strg+K")),
        (window.tree_panel.action_duplicate, "duplicate", ""),
        (window.tree_panel.action_delete, "delete", ""),
        (window.tree_panel.action_toggle_visible, "visible", ""),
        (window.tree_panel.action_group, "group", ""),
        (window.action_select_parts, "select_parts", window.tr("Teile")),
        (window.action_select_groups, "select_groups", window.tr("Möbel")),
        (window.action_add_board, "board", ""),
        (window.action_add_sketch_part, "sketch", window.tr("Skizzenteil")),
        (window.action_insert_template, "template", window.tr("Vorlage")),
        (window.action_add_group, "group", ""),
        (window.action_add_parameter, "parameter", ""),
        (window.action_insert_divider, "divider", window.tr("Trennwand")),
        (window.action_insert_shelf, "shelf", window.tr("Fachboden")),
        (window.action_insert_back, "back", window.tr("Rückwand")),
        (window.action_insert_door, "door", window.tr("Tür")),
        (window.action_insert_drawer, "drawer", window.tr("Schublade")),
        (window.action_split, "split", window.tr("Auftrennen")),
        (window.action_rotate_mode, "rotate", window.tr("Drehen")),
        (window.action_set_distance, "distance", window.tr("Abstand")),
        (window.action_extend, "extend", window.tr("Bis Fläche")),
        (window.action_array, "array", window.tr("Reihe")),
        (window.action_measure, "measure", window.tr("Messen")),
        (window.action_measure_points, "measure_points", window.tr("Punkte")),
        (window.action_dimension, "dimension", window.tr("Bemaßen")),
        (window.action_room, "room", window.tr("Raum")),
        (window.action_room_scan, "room_scan", window.tr("Scan")),
        (window.action_show_room, "room_shown", window.tr("Raum zeigen")),
        (window.action_show_dimensions, "dimensions_shown", window.tr("Maße")),
        (window.action_collisions, "collisions", window.tr("Kollisionen")),
        (window.action_simulation, "simulation", window.tr("Simulation")),
        (window.action_hardware, "hardware", window.tr("Beschläge")),
        (window.view_actions["front"], "view_front", ""),
        (window.view_actions["top"], "view_top", ""),
        (window.view_actions["right"], "view_right", ""),
        (window.view_actions["iso"], "view_iso", window.tr("Iso")),
        (window.action_fit, "fit", window.tr("Alles")),
        (window.action_isolate, "isolate", window.tr("Isolieren")),
        (window.action_xray, "xray", window.tr("Röntgen")),
        (window.action_explode, "explode", window.tr("Explosion")),
        (window.action_section, "section", window.tr("Schnitt")),
        (window.action_drawing, "drawing", window.tr("Zeichnung")),
        (window.action_labels, "labels", window.tr("Etiketten")),
        (window.action_assembly, "assembly", window.tr("Montage")),
        (window.cutlist_panel.export_action, "cutlist", window.tr("Zuschnittliste")),
        (window.cutlist_panel.cnc_action, "export", window.tr("CNC (DXF)")),
        (window.action_export, "export", window.tr("3D-Modell")),
    ):
        action.setIcon(icons.icon(name))
        if short:
            action.setIconText(short)
        show_shortcut(action)
    # menus as buttons: arranging and joints have too many variants
    window.action_arrange_menu = QAction(icons.icon("arrange"), window.tr("Anordnen"), window)
    window.action_arrange_menu.setToolTip(window.tr("Ausrichten und verteilen (ab zwei Teilen)"))
    window.action_arrange_menu.setMenu(window.arrange_menu)
    window.action_joint_menu = QAction(icons.icon("joint"), window.tr("Verbindung"), window)
    window.action_joint_menu.setToolTip(
        window.tr("Dübel, Schrauben, Nut, Beschläge zwischen den gewählten Teilen")
    )
    window.action_joint_menu.setMenu(window.joint_menu)

    ribbon = Ribbon()
    ribbon.quick.addActions([window.action_new, window.action_open, window.action_save])
    ribbon.quick.addSeparator()
    ribbon.quick.addActions([window.action_undo, window.action_redo])
    ribbon.set_search_action(window.action_command_search)
    toolbars: dict[str, QToolBar] = {"quick": ribbon.quick}
    model = ribbon.add_page(window.tr("Modell"))
    check = ribbon.add_page(window.tr("Prüfen"))
    view = ribbon.add_page(window.tr("Ansicht"))
    output = ribbon.add_page(window.tr("Ausgabe"))
    groups: list[tuple[RibbonPage, str, str, list[QAction]]] = [
        (
            model,
            "insert",
            window.tr("Einfügen"),
            [
                window.action_add_board,
                window.action_add_sketch_part,
                window.action_insert_template,
                window.action_add_group,
                window.action_add_parameter,
            ],
        ),
        (
            model,
            "fit",
            window.tr("Einpassen"),
            [
                window.action_insert_divider,
                window.action_insert_shelf,
                window.action_insert_back,
                window.action_insert_door,
                window.action_insert_drawer,
                window.action_split,
            ],
        ),
        (
            model,
            "modify",
            window.tr("Ändern"),
            [
                window.action_rotate_mode,
                window.action_set_distance,
                window.action_extend,
                window.action_array,
                window.action_arrange_menu,
                window.action_joint_menu,
            ],
        ),
        (
            model,
            "select",
            window.tr("Auswahl"),
            [window.action_select_parts, window.action_select_groups],
        ),
        (
            check,
            "measure",
            window.tr("Messen"),
            [window.action_measure, window.action_measure_points, window.action_dimension],
        ),
        (
            check,
            "room",
            window.tr("Raum"),
            [window.action_room, window.action_room_scan, window.action_show_room],
        ),
        (
            check,
            "check",
            window.tr("Prüfen"),
            [window.action_collisions, window.action_simulation, window.action_hardware],
        ),
        (
            view,
            "views",
            window.tr("Blickrichtung"),
            [*window.view_actions.values(), window.action_fit],
        ),
        (
            view,
            "display",
            window.tr("Darstellung"),
            [
                window.action_isolate,
                window.action_xray,
                window.action_explode,
                window.action_section,
                window.action_show_dimensions,
            ],
        ),
        (
            output,
            "plans",
            window.tr("Pläne"),
            [window.action_drawing, window.action_labels, window.action_assembly],
        ),
        (
            output,
            "production",
            window.tr("Fertigung"),
            [window.cutlist_panel.export_action, window.cutlist_panel.cnc_action],
        ),
        (output, "export", window.tr("Export"), [window.action_export]),
    ]
    for page, name, title, actions in groups:
        toolbars[name] = page.add_group(title, actions)
    ribbon.restore()
    bar = window.addToolBar(window.tr("Befehlsleiste"))
    bar.setObjectName("toolbar_ribbon")
    bar.setMovable(False)
    bar.setFloatable(False)
    bar.addWidget(ribbon)
    return ribbon, toolbars
