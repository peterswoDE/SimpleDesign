"""Window layout: the cut list and cut plan take the room of the 3D view."""

from __future__ import annotations

from pytestqt.qtbot import QtBot


def test_lists_take_the_room_of_the_3d_view(qtbot: QtBot) -> None:
    from simpledesign.ui.main_window import MainWindow

    win = MainWindow()
    try:
        win.resize(1400, 900)
        win.show()
        qtbot.waitExposed(win)
        win.parameters_dock.raise_()
        qtbot.wait(50)
        assert not win.lists_maximized()
        normal_view = win.viewport.height()
        normal_dock = win.parameters_dock.height()
        assert normal_view > 300
        win.cutplan_dock.raise_()
        qtbot.waitUntil(lambda: win.cutplan_dock.height() > normal_dock + normal_view - 30)
        assert win.lists_maximized()
        assert not win.viewport.geometry().intersects(win.rect())  # no strip of 3D left
        assert not win.properties_dock.isVisible()  # side panels make room too
        win.cutlist_dock.raise_()
        qtbot.waitUntil(lambda: win.cutlist_dock.height() > normal_dock + normal_view - 30)
        # from one list tab to the other: no 3D view in between
        win.cutplan_dock.raise_()
        qtbot.wait(100)
        assert win.lists_maximized()
        assert win.cutplan_dock.height() > normal_dock + normal_view - 30
        assert not win.viewport.geometry().intersects(win.rect())
        assert not win.properties_dock.isVisible()
        # back to the parameters: the 3D view gets its room back
        win.parameters_dock.raise_()
        qtbot.waitUntil(lambda: not win.lists_maximized())
        assert win.viewport.geometry().intersects(win.rect())
        assert win.viewport.height() > normal_view - 10
        assert win.properties_dock.isVisible()
        assert win.viewport.minimumSize().toTuple() == (320, 200)  # never squeezed away
        assert abs(win.parameters_dock.height() - normal_dock) < 10
        # a floating list leaves the 3D view in place
        win.cutplan_dock.setFloating(True)
        win.cutplan_dock.raise_()
        qtbot.wait(50)
        assert not win.lists_maximized()
        assert win.viewport.height() > normal_view - 10
    finally:
        win.close()
        win.deleteLater()


def test_joints_never_squeeze_the_properties(qtbot: QtBot) -> None:
    """A selected joint showed all parameter rows for a moment: the dock kept
    their height, the window grew beyond the screen and the properties panel
    was squeezed to one line."""
    from simpledesign.core.templates import builtin
    from simpledesign.ui.main_window import MainWindow

    win = MainWindow()
    try:
        win.resize(1400, 900)
        win.show()
        qtbot.waitExposed(win)
        win.apply_default_layout()
        win.controller.insert_template(builtin.korpus())
        win.controller.set_selection([next(iter(win.controller.doc.boards))])
        qtbot.wait(50)
        assert win.joints_panel.current_id() is not None  # details shown
        assert win.height() <= 900
        assert win.joints_dock.minimumSizeHint().height() < 250
        assert win.properties_dock.height() > win.joints_dock.height()
        # dimensions come right after the general box
        panel = win.properties_panel
        length = panel.fields["length"].mapTo(
            panel.board_page, panel.fields["length"].rect().topLeft()
        )
        edges = panel.fields["x"].mapTo(panel.board_page, panel.fields["x"].rect().topLeft())
        assert length.y() < edges.y() < 400
    finally:
        win.controller.undo_stack.setClean()
        win.close()
        win.deleteLater()
