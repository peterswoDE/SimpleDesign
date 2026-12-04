"""Command search (Strg+K)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from pytestqt.qtbot import QtBot

from simpledesign.ui.command_palette import fold
from simpledesign.ui.main_window import MainWindow


@pytest.fixture
def window(qtbot: QtBot) -> Iterator[MainWindow]:
    win = MainWindow()
    win.show()
    qtbot.waitExposed(win)
    yield win
    win.controller.undo_stack.setClean()
    win.close()
    win.deleteLater()


def test_fold_ignores_case_umlauts_and_ampersands() -> None:
    assert fold("T&ür einpassen") == "tur einpassen"
    assert fold("Maße") == "masse"


def names(palette: object) -> list[str]:
    return [c.name for c in palette.shown()]  # type: ignore[attr-defined]


def test_finds_commands_by_name_menu_and_tooltip(window: MainWindow, qtbot: QtBot) -> None:
    palette = window.show_command_palette()
    QTest.keyClicks(palette.field, "tur")
    assert names(palette)[0] == "Tür einpassen"
    palette.field.clear()
    QTest.keyClicks(palette.field, "pdf")  # only in tooltips
    assert "Zeichnung" in names(palette)
    palette.field.clear()
    QTest.keyClicks(palette.field, "xyz-gibt-es-nicht")
    assert names(palette) == []
    assert "Befehl suchen" not in names(window.show_command_palette())


def test_enter_runs_the_command_and_remembers_it(window: MainWindow, qtbot: QtBot) -> None:
    palette = window.show_command_palette()
    QTest.keyClicks(palette.field, "brett")
    assert names(palette)[0] == "Brett"
    QTest.keyClick(palette.field, Qt.Key.Key_Return)
    assert len(window.controller.doc.boards) == 1
    assert not palette.isVisible()
    # the last used command comes first next time
    assert names(window.show_command_palette())[0] == "Brett"


def test_disabled_commands_come_last_and_do_not_run(window: MainWindow, qtbot: QtBot) -> None:
    palette = window.show_command_palette()
    palette.field.setText("bündig")  # aligning needs two selected parts (no umlauts in QTest)
    assert names(palette)
    assert palette.current() is not None
    assert not palette.current().action.isEnabled()  # type: ignore[union-attr]
    assert not palette.run_current()
    assert "Auswahl" in palette.hint.text()
    QTest.keyClick(palette.field, Qt.Key.Key_Down)
    assert palette.results.currentItem() is not palette.results.topLevelItem(0)


def test_shows_and_opens_the_place_on_the_command_bar(window: MainWindow, qtbot: QtBot) -> None:
    window.ribbon.tabs.setCurrentIndex(2)  # "Ansicht"
    palette = window.show_command_palette()
    QTest.keyClicks(palette.field, "fachboden")
    command = palette.current()
    assert command is not None and command.action is window.action_insert_shelf
    assert command.bar == "Modell \N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK} Einpassen"
    assert (
        palette.results.currentItem().text(1)
        == "Modell \N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK} Einpassen"
    )  # type: ignore[union-attr]
    assert not palette.results.currentItem().icon(0).isNull()  # type: ignore[union-attr]
    QTest.keyClick(palette.field, Qt.Key.Key_Return)
    assert window.ribbon.tabs.currentIndex() == 0  # the tab with the command
    button = window.toolbars["fit"].widgetForAction(window.action_insert_shelf)
    assert "highlight" in button.styleSheet()  # flashed, to be found next time
    window.scene.end_tool()
    # found by the name of its group on the bar, too
    palette = window.show_command_palette()
    QTest.keyClicks(palette.field, "darstellung")
    assert window.action_xray in [c.action for c in palette.shown()]
