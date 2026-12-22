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

from fedoraglass import engine as engine_mod  # noqa: E402
from fedoraglass import openapps  # noqa: E402
from fedoraglass.openapps import OpenApp  # noqa: E402

from tests.test_gui_ux_flow import (_Part, _apply, _backend, _items, _open_sheet, _probe,  # noqa: E402
                                    _spin, _spin_until)
from tests.words import said

FILES = OpenApp("org.gnome.Nautilus", "Files", 1)
EDITOR = OpenApp("org.gnome.TextEditor", "Text Editor", 2)


class World:
    """What the desktop answers: the open apps, what Files is doing and how a restart goes."""

    def __init__(self, monkeypatch):
        self.apps: list | None = []
        self.doing: str | None = ""
        self.result = "done"
        self.restarts = 0
        monkeypatch.setattr(openapps, "session_bus", lambda: self)
        monkeypatch.setattr(openapps, "stale_apps", lambda *a: None if self.apps is None else list(self.apps))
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
    wait = _by_name(sheet, "dontRestart")
    assert not box.property("visible")
    assert sheet.property("subtitle") == "Open apps pick up the new look when you reopen them."

    world.apps = [EDITOR]
    _look(b)
    assert box.property("visible") and not button.property("visible")
    assert said(text) == ("Text Editor still shows the old look. "
                                     "Close it and open it again to see the new one.")
    assert sheet.property("subtitle") == "Your desktop has the new look."

    world.apps = [FILES, EDITOR]
    _look(b)
    assert said(text) == ("Files and Text Editor still show the old look. For Files, press Restart "
                                     "Files. Close Text Editor and open it again to see the new one.")
    assert button.property("visible") and b.property("filesStale")

    world.doing = "Copying Files"
    QMetaObject.invokeMethod(button, "clicked")
    QMetaObject.invokeMethod(button, "clicked")         # twice does nothing twice
    _spin_until(lambda: b.property("filesState") == "waiting")
    _spin()
    assert said(text) == ("Files is still busy: Copying Files. It restarts by itself as soon as that is "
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
    assert said(text) == "Files is back with the new look, at the same folders."
    others = _by_name(sheet, "filesNoteOthers")
    assert others.property("visible") and said(others).startswith("Text Editor still shows")
    sheet.close()


@pytest.mark.parametrize("doing, result, state, words", [
    (None, "unknown", "unknown", "Fedora Glass can't tell whether Files is still copying, so it only closed its "
                                 "windows. Files takes the new look once it is done."),
    ("", "unknown", "unknown", "Fedora Glass can't tell"),
    ("", "stuck", "failed", "Could not restart Files. Close all its windows instead."),
])
def test_files_that_cannot_be_restarted_says_so(qml, b, world, doing, result, state, words):
    world.apps, world.doing, world.result = [FILES], doing, result
    _look(b)
    assert b.restartFiles()
    assert b.waitIdle()
    assert b.property("filesState") == state and b.property("headerNote") != "restarted"
    win, sheet = _open_sheet(qml, "resultsSheet", results=[GTK])
    assert said(_by_name(sheet, "filesNoteText")).startswith(words)
    sheet.close()
    world.apps = []                                     # its windows are gone
    _look(b)
    # "only closed its windows" stays to be read; a failure is over once Files is closed
    assert b.property("filesState") == ("" if state == "failed" else state)


def test_a_copy_that_starts_just_then_goes_back_to_waiting(qml, b, world):
    world.apps, world.result = [FILES], "busy"
    _look(b)
    b.restartFiles()
    assert b.waitIdle()
    assert b.property("filesState") == "waiting" and b.property("filesDoing") == "working"     # never empty


@pytest.mark.parametrize("names, said", [
    ([FILES], "Files still shows the old look. Press Restart Files to see the new one."),
    ([FILES, EDITOR, OpenApp("x.Terminal", "Terminal", 3)],
     "Files, Text Editor and Terminal still show the old look. For Files, press Restart Files. "
     "Close the others and open them again to see the new one."),
])
def test_for_files_the_line_points_to_the_button(qml, b, world, names, said):
    world.apps = names
    _look(b)
    assert b.property("staleAppsText") == said


def test_go_back_only_when_this_apply_replaced_a_look(qml, fake_env, tmp_path):
    late = _Part("discord", fake_env.home, available=False)
    b = _backend(fake_env, [_Part("alpha", fake_env.home), late], tmp_path)
    b.setProperty("frost", 0.1)
    _apply(b)
    assert not b.property("applyChangedLook")
    b.setProperty("frost", 0.5)
    _apply(b)
    assert b.property("applyChangedLook")
    late._available = True                      # an Apply that only gives a new app the same look
    b.refreshTargets()
    assert b.waitIdle()
    _apply(b)
    assert b.property("hasPrevious") and not b.property("applyChangedLook")


def test_an_apply_with_nothing_to_change_is_told_apart(qml, fake_env, tmp_path):
    late = _Part("discord", fake_env.home, available=False)
    part = _Part("alpha", fake_env.home)
    b = _backend(fake_env, [part, late], tmp_path)
    seen = []

    def same() -> bool:
        _apply(b)
        seen.append(b.property("applySameLook"))
        return seen[-1]
    assert not same()                           # the first one
    assert same()
    b.setProperty("frost", 0.5)
    assert not same() and same()
    late._available = True                      # a new app gets the look
    b.refreshTargets()
    assert b.waitIdle()
    assert not same() and same()
    engine_mod.applied_version_path(fake_env).write_text("1.0.0\n")      # files of another version
    assert not same() and same()
    b.revert()
    assert b.waitIdle() and not b.property("applySameLook")
    assert not same()                           # nothing of it was left after Restore


def test_the_results_say_so_when_there_was_nothing_to_change(qml, b, world):
    world.apps = []
    _look(b)
    for same, title, subtitle in (
            (True, "Your look is applied", "Your desktop already had this look."),
            (False, "Your new look is applied", "Open apps pick up the new look when you reopen them.")):
        b._set_apply_same_look(same)
        win, sheet = _open_sheet(qml, "resultsSheet", results=[GTK])
        assert (sheet.property("title"), sheet.property("subtitle")) == (title, subtitle)
        sheet.close()


def test_restore_and_apply_say_they_are_done_without_a_wait(qml, fake_env, tmp_path, world, monkeypatch):
    """"Close when done" closes as soon as nothing runs: the problems must have arrived by then."""
    b = _backend(fake_env, [_Part("alpha", fake_env.home)], tmp_path)
    order: list = []
    look = b._look_up_open_apps
    monkeypatch.setattr(b, "_look_up_open_apps", lambda: (order.append("look"), look()))
    b.revertFinished.connect(lambda p: order.append("restored"))
    b.busyChanged.connect(lambda: order.append("busy" if b.busy else "idle"))
    b.revert()
    assert b.waitIdle()
    assert order.index("restored") < order.index("look")
    assert world.apps == []
    applied: list = []
    b.applyFinished.connect(lambda r: applied.append(b._open_task))
    _apply(b)
    assert applied == [None] and b.property("staleKnown")       # known already, nothing left running


def test_without_a_style_sheet_it_cannot_tell(qml, b, world):
    from tests.test_gui_pass_sheets import _window
    world.apps = None
    b._set_header_note("pending")
    _look(b)
    win = _window(qml)
    win.setProperty("page", "windows")
    _spin()
    note = next(i for i in _items(win.contentItem()) if i.objectName() == "headerNote")
    button = next(i for i in _items(note) if i.objectName() == "restartFiles")
    assert not b.property("staleKnown") and note.property("shown") and button.property("visible")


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
            b._apply_changed_look = True
            b.previousChanged.emit()
            win, sheet = _open_sheet(qml, "resultsSheet", results=[GTK])
            button = _by_name(sheet, "resultsGoBack")
            main = _by_name(sheet, "resultsDone")
            assert button.property("visible") and button.property("text") == label
            assert (sheet.property("title") == "Your previous look is back") is forward
            assert (sheet.property("subtitle") == "Go forward puts the newer one on again.") is forward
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
        b._apply_changed_look = False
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
        assert button.property("tip") == f"Gives {'it' if len(names) == 1 else 'them'} your look (Ctrl+Enter)"
    assert mark.property("visible") and button.property("kind") == "primary"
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
    assert said(named("newHint")) == ("Installed since your last Apply. "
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
    # An app takes the look when it is opened, open ones too: neither "at once" nor by themselves.
    assert "Apps take the look when you open them, the glass after one log out." in welcome
