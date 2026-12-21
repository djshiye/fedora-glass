"""Open apps with the old look, on the results sheet, the footer, the Apps page and the Header bars card: the
box and its states, waiting for Files and calling it off, Go back and Go forward, "Apply and close", the
"new apps" footer line and the "New" pill."""

from __future__ import annotations

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtGui")
pytest.importorskip("PySide6.QtQuick")

from fedoraglass import openapps  # noqa: E402
from fedoraglass.openapps import OpenApp  # noqa: E402

from tests.test_gui_ux_flow import (_Part, _apply, _backend, _items, _open_sheet, _probe,  # noqa: E402
                                    _spin, _spin_until)

FILES = OpenApp("org.gnome.Nautilus", "Files", 1)
EDITOR = OpenApp("org.gnome.TextEditor", "Text Editor", 2)


class World:
    """What the desktop answers: the open apps, what Files is doing and how a restart goes."""

    def __init__(self, monkeypatch):
        self.apps: list = []
        self.doing: str | None = ""
        self.result = "done"
        self.restarts = 0
        monkeypatch.setattr(openapps, "session_bus", lambda: self)
        monkeypatch.setattr(openapps, "stale_apps", lambda *a: list(self.apps))
        monkeypatch.setattr(openapps, "files_busy", lambda bus: self.doing)
        monkeypatch.setattr(openapps, "restart_files", self.restart)

    def restart(self, *a):
        self.restarts += 1
        if self.result == "done":
            self.apps = [a for a in self.apps if a != FILES]
        return self.result


@pytest.fixture
def world(monkeypatch):
    return World(monkeypatch)


@pytest.fixture
def b(qml, monkeypatch, tmp_path, world):
    """The window's own Backend, with its open-apps and Files state cleared afterwards."""
    b = _probe(qml)
    monkeypatch.setattr(b._env, "which", lambda name: f"/usr/bin/{name}")
    yield b
    b.cancelRestartFiles()
    assert b.waitIdle()
    world.apps = []
    b._reset_files_state()
    b._look_up_open_apps()
    b._set_new_apps([])
    b._set_header_note("")
    assert b.waitIdle()


def _look(b):
    b._look_up_open_apps()
    assert b.waitIdle()
    _spin()


def _by_name(sheet, name):
    return next(i for i in _items(sheet.property("contentItem")) if i.objectName() == name)


GTK = {"id": "gtk4", "name": "GTK 4", "status": "applied", "message": ""}


def test_the_box_names_the_apps_and_follows_the_restart_of_files(qml, b, world):
    from PySide6.QtCore import QMetaObject
    win, sheet = _open_sheet(qml, "resultsSheet", results=[GTK])
    box = _by_name(sheet, "resultsAppsNote")
    text = _by_name(sheet, "filesNoteText")
    button = _by_name(sheet, "restartFiles")
    wait = _by_name(sheet, "dontWait")
    assert not box.property("visible")
    assert sheet.property("subtitle") == "Open apps pick up the new look when you reopen them."

    world.apps = [EDITOR]
    _look(b)
    assert box.property("visible") and not button.property("visible")
    assert text.property("text") == ("Text Editor still shows the old look. "
                                     "Close it and open it again to see the new one.")
    assert sheet.property("subtitle") == "Your desktop has the new look."

    world.apps = [FILES, EDITOR]
    _look(b)
    assert text.property("text") == ("Files and Text Editor still show the old look. "
                                     "Close them and open them again to see the new one.")
    assert button.property("visible") and b.property("filesStale")

    world.doing = "Copying Files"
    QMetaObject.invokeMethod(button, "clicked")
    QMetaObject.invokeMethod(button, "clicked")         # twice does nothing twice
    _spin_until(lambda: b.property("filesState") == "waiting")
    _spin()
    assert text.property("text") == ("Files is still busy: Copying Files. It restarts by itself as soon as that is "
                                     "done. Keep this window open until then.")
    assert wait.property("visible") and not button.property("visible") and world.restarts == 0

    QMetaObject.invokeMethod(wait, "clicked")
    _spin()
    assert b.property("filesState") == "" and b.property("filesDoing") == "" and button.property("visible")
    assert not b._files_timer.isActive()

    QMetaObject.invokeMethod(button, "clicked")         # waits again, then restarts by itself
    _spin_until(lambda: b.property("filesState") == "waiting")
    world.doing = ""
    _spin_until(lambda: b.property("filesState") == "done" and not b.property("filesStale"))
    _spin()
    assert world.restarts == 1 and b.property("headerNote") == "restarted"
    assert text.property("text") == "Files is back with the new look, at the same folders."
    others = _by_name(sheet, "filesNoteOthers")
    assert others.property("visible") and others.property("text").startswith("Text Editor still shows")
    sheet.close()


@pytest.mark.parametrize("doing, result, state, said", [
    (None, "done", "unknown", "Fedora Glass can't tell whether Files is still copying, so it left Files alone. "
                              "Close its windows when it is done."),
    ("", "unknown", "unknown", "Fedora Glass can't tell"),
    ("", "stuck", "failed", "Could not restart Files. Close all its windows instead."),
])
def test_files_that_cannot_be_restarted_says_so(qml, b, world, doing, result, state, said):
    world.apps, world.doing, world.result = [FILES], doing, result
    _look(b)
    assert b.restartFiles()
    assert b.waitIdle()
    assert b.property("filesState") == state and b.property("headerNote") != "restarted"
    win, sheet = _open_sheet(qml, "resultsSheet", results=[GTK])
    assert _by_name(sheet, "filesNoteText").property("text").startswith(said)
    sheet.close()
    world.apps = []                                     # closed by hand
    _look(b)
    assert b.property("filesState") == ""


def test_a_copy_that_starts_just_then_goes_back_to_waiting(qml, b, world):
    world.apps, world.result = [FILES], "busy"
    _look(b)
    b.restartFiles()
    assert b.waitIdle()
    assert b.property("filesState") == "waiting"


def test_no_box_while_a_log_out_is_due(qml, b, world):
    world.apps = [EDITOR]
    _look(b)
    b._set_restart_needed(True)
    try:
        win, sheet = _open_sheet(qml, "resultsSheet", results=[GTK])
        assert not _by_name(sheet, "resultsAppsNote").property("visible")
        sheet.close()
    finally:
        b._set_restart_needed(False)


def test_go_back_then_go_forward(qml, b, world, monkeypatch):
    from PySide6.QtCore import QMetaObject

    from fedoraglass.settings import Previous, Settings
    went: list = []
    monkeypatch.setattr(type(b), "apply", lambda self: went.append(self._apply_step))
    before = b._previous, b._s
    try:
        for forward, label, icon, tip in (
                (False, "Go back", "back", "Puts back the look you had before this Apply"),
                (True, "Go forward", "forward", "Applies the look you just went back from")):
            b._previous = Previous(Settings(), 1.0, forward)
            b.previousChanged.emit()
            win, sheet = _open_sheet(qml, "resultsSheet", results=[GTK])
            button = _by_name(sheet, "resultsGoBack")
            main = _by_name(sheet, "resultsDone")
            assert button.property("visible") and button.property("text") == label
            assert button.property("iconName") == icon and button.property("tip") == tip
            assert button.property("kind") == "flat" and main.property("kind") == "primary"
            assert button.mapToScene(button.boundingRect().topLeft()).x() < \
                main.mapToScene(main.boundingRect().topLeft()).x()
            QMetaObject.invokeMethod(button, "clicked")
            _spin(400)
            assert not sheet.property("opened")
            sheet.setProperty("results", [dict(GTK, status="skipped")])     # nothing applied: no way back
            sheet.open()
            _spin(400)
            assert not button.property("visible")
            sheet.close()
    finally:
        b._previous, b._s = before
        b._apply_step = ""
        b.previousChanged.emit()
        b.settingsChanged.emit()
    assert went == ["back", "forward"]


@pytest.mark.parametrize("apps, closes", [([FILES], False), ([EDITOR], True)])
def test_apply_and_close_stays_only_for_an_open_files(qml, b, world, apps, closes):
    from PySide6.QtCore import QObject

    from tests.test_gui_pass_sheets import _window
    world.apps = apps
    _look(b)
    win = _window(qml)
    win.setProperty("closeAfterApply", True)
    b.applyFinished.emit([GTK])
    _spin(100)
    assert win.property("closeAnyway") is closes
    assert win.findChild(QObject, "resultsSheet").property("visible") is not closes


def test_the_header_card_shows_nothing_when_nothing_is_stale(qml, b, world):
    from tests.test_gui_pass_sheets import _window
    win = _window(qml)
    win.setProperty("page", "windows")
    _look(b)
    note = next(i for i in _items(win.contentItem()) if i.objectName() == "headerNote")
    b._set_header_note("pending")
    _spin()
    assert note.property("shown") is False      # the apps could be asked, and none is old
    world.apps = [FILES]
    _look(b)
    assert note.property("shown") is True


def test_the_footer_offers_new_apps_the_look(qml, b, world, monkeypatch):
    from PySide6.QtCore import QObject

    from tests.test_gui_pass_sheets import _window
    monkeypatch.setattr(b, "_has_backup", True)
    b.targetsChanged.emit()
    win = _window(qml)
    status, button, mark = (win.findChild(QObject, n) for n in ("statusText", "applyButton", "newMark"))
    assert status.property("text") == "Up to date" and button.property("kind") == "secondary"
    for names, said in ((["Discord"], "Discord can have your look too"),
                        (["Discord", "Firefox"], "Discord and Firefox can have your look too"),
                        (["Discord", "Firefox", "Spawn"], "3 apps can have your look too")):
        b._set_new_apps(names)
        _spin()
        assert status.property("text") == said
    assert mark.property("visible") and button.property("kind") == "primary"
    assert button.property("tip") == "Gives them your look"
    assert not win.findChild(QObject, "statusDot").property("visible")


def test_new_parts_are_those_installed_on_and_without_the_look(qml, fake_env, tmp_path):
    from fedoraglass.engine import Backup
    old, late = _Part("alpha", fake_env.home), _Part("discord", fake_env.home, available=False)
    off = _Part("firefox", fake_env.home, available=False)
    b = _backend(fake_env, [old, late, off], tmp_path)
    b.setTargetEnabled("firefox", False)
    b.refreshTargets()
    assert b.waitIdle() and b.property("newApps") == []     # no look applied yet
    _apply(b)
    assert Backup(fake_env).targets_with_changes() == {"alpha"} and b.property("newApps") == []
    late._available = off._available = True                 # installed while the window is open
    b._checked_at = time.monotonic() - 30
    b.windowActivated()
    assert b.waitIdle()
    assert b.property("newApps") == ["Discord"]
    rows = {t["id"]: t["isNew"] for g in b.property("installedTargets") for t in g["items"]}
    assert rows == {"alpha": False, "discord": True, "firefox": False}
    seen: list = []
    b.targetsChanged.connect(lambda: seen.append(1))
    b._checked_at = time.monotonic() - 30
    b.windowActivated()                                     # nothing changed: the pages stay as they are
    assert b.waitIdle() and not seen
    _apply(b)
    assert b.property("newApps") == []
    b.revert()
    assert b.waitIdle() and b.property("newApps") == []


def test_the_new_pill_on_the_apps_row(qml):
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent
    part = QQmlComponent(qml)
    part.setData(b'import QtQuick\nimport FedoraGlass\nTargetRow { width: 600 }', QUrl())
    row = part.create()
    assert row is not None, part.errorString()
    named = lambda n: next(i for i in _items(row) if i.objectName() == n)
    row.setProperty("item", {"id": "discord", "name": "Discord", "available": True, "isNew": True, "notes": []})
    _spin()
    assert named("newPill").property("visible") and named("newHint").property("visible")
    assert named("newHint").property("text") == ("Installed since your last Apply. "
                                                 "Press Apply to give it your look.")
    accent = named("statusMark").property("color")
    row.setProperty("item", {"id": "discord", "name": "Discord", "available": True, "isNew": False, "notes": []})
    _spin()
    assert not named("newPill").property("visible") and named("statusMark").property("color") != accent
    row.deleteLater()


def test_the_new_texts_promise_no_more_than_happens():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    assert "straight\n" not in (root / "README.md").read_text()
    welcome = (root / "fedoraglass/gui/qml/FedoraGlass/WelcomeSheet.qml").read_text()
    assert "Apps you open from now on have it at once." in welcome
