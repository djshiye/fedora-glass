"""Bug hunt 2 in the settings app: each test failed before its fix, for the reason its
docstring gives."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtGui")
pytest.importorskip("PySide6.QtQuick")

from fedoraglass import looks  # noqa: E402
from fedoraglass import settings as settings_mod  # noqa: E402
from fedoraglass.engine import Engine  # noqa: E402
from fedoraglass.targets.base import Detection, Target, WriteFile  # noqa: E402
from tests.test_gui_day_night import _bump  # noqa: E402
from tests.test_gui_features_looks import _apply, _cfg  # noqa: E402

_keep: list = []


class _Part(Target):
    def __init__(self, tid, home, fail=False):
        super().__init__(id=tid, name=tid.title(), group="Apps", summary=f"{tid} summary")
        self._home, self.fail = home, fail

    def detect(self, env):
        return Detection(True, "")

    def plan(self, ctx):
        if self.fail:
            raise RuntimeError("broken on purpose")
        return [WriteFile(self._home / f"out/{self.id}.css", f"tint {ctx.tokens.chrome.css}\n")]


def _backend(fake_env, tmp_path, *parts):
    from fedoraglass.gui.backend import Backend
    eng = Engine(fake_env, list(parts) or [_Part("alpha", fake_env.home)])
    b = Backend(env=fake_env, engine_factory=lambda: eng, settings_path=_cfg(tmp_path), ui_dark=True, start=False)
    _keep.append(b)
    return b


# ---------------------------------------------------------------- G-1 (leftover c)

def test_the_watchers_day_or_night_look_clears_the_old_applys_part_note(qml, fake_env, tmp_path):
    """An Apply where one part failed says "1 part didn't change" in the footer, with the
    results of that Apply behind "See which". Once the watcher has put the night look on
    the desktop (GNOME went dark), that note and its results were about a look that is no
    longer there, and Undo went back to an even older look instead of staying put."""
    broken = _Part("beta", fake_env.home, fail=True)
    b = _backend(fake_env, tmp_path, _Part("alpha", fake_env.home), broken)
    b.setProperty("frost", 0.9)
    night = b.saveLook("Night")
    b.setProperty("frost", 0.1)
    _apply(b)
    assert b.property("partlyApplied") == 1
    b.setProperty("lookForDark", night)
    path = _cfg(tmp_path)
    # The watcher: GNOME went dark, the night look is saved and applied.
    settings_mod.save(looks.day_night(settings_mod.load(path), True, looks.Library(path.parent / "looks")), path)
    _bump(path)
    b._poll_saved_colours()
    assert b.settings().frost == pytest.approx(0.9), "the app follows the watcher's look"
    assert b.property("partlyApplied") == 0, "the old Apply's note is gone with its look"
    assert b.property("partialResults") == []
    b.discardChanges()
    assert b.settings().frost == pytest.approx(0.9), "Undo has nothing to undo"


# ---------------------------------------------------------------- helpers for the window

def _probe(qml):
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent
    comp = QQmlComponent(qml)
    comp.setData(b"import QtQuick\nimport FedoraGlass.Core\nQtObject { property var b: Backend }", QUrl())
    obj = comp.create()
    _keep.append((comp, obj))
    return obj.property("b")


def _window(qml):
    from pathlib import Path

    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent

    from fedoraglass.gui import app as gui_app
    comp = QQmlComponent(qml, QUrl.fromLocalFile(str(Path(gui_app.QML_DIR) / "Main.qml")))
    win = comp.create()
    assert win is not None, comp.errorString()
    _keep.append(comp)
    return win


def _find(win, name):
    from PySide6.QtCore import QObject
    hit = win.findChild(QObject, name)
    todo = [win.contentItem()]
    while hit is None and todo:
        it = todo.pop()
        if it.objectName() == name:
            hit = it
        todo.extend(it.childItems())
    return hit


def _spin(ms=60):
    from PySide6.QtCore import QCoreApplication, QElapsedTimer
    t = QElapsedTimer()
    t.start()
    while t.elapsed() < ms:
        QCoreApplication.processEvents()


def _close(win):
    win.setProperty("closeAnyway", True)
    win.close()


# ---------------------------------------------------------------- G-2 (leftover a)

def test_weather_card_never_says_the_glass_is_frosted_while_there_is_no_glass(qml):
    """Paused from Quick Settings (or turned off by safe mode) there is no glass on the
    desktop, and the extension keeps its last reading: the card still said "It is 2 °C
    outside: cold, so the glass is frosted."."""
    import time
    b = _probe(qml)
    win = _window(qml)
    frost, why, paused, safe = getattr(b, "_weather_frost", None), getattr(b, "_weather_state", None), b._paused, b._safe
    try:
        win.show()
        win.setProperty("page", "glass")
        _spin(300)
        while getattr(b, "_weather_task", None) is not None:     # the look at GNOME Weather
            _spin(20)
        b._weather_state = "ready"
        b.weatherChanged.emit()
        b._weather_frost = {"status": "ok", "level": "cold", "temp": 2.0, "feels": 2.0, "at": time.time()}
        b.setProperty("weatherFrost", True)
        b.weatherFrostChanged.emit()
        _spin()
        text = _find(win, "weatherStatusText")
        assert "frosted" in text.property("text")       # the glass runs: it is frosted
        b._paused = True
        b.glassPausedChanged.emit()
        _spin()
        said = text.property("text")
        assert "frosted" not in said and "paused" in said, said
        b._paused, b._safe = False, {"reason": "errors", "resetId": ""}
        b.glassPausedChanged.emit()
        b.safeModeChanged.emit()
        _spin()
        said = text.property("text")
        assert "frosted" not in said and "turned itself off" in said, said
    finally:
        b._weather_frost, b._weather_state, b._paused, b._safe = frost, why, paused, safe
        b.weatherChanged.emit()
        b.glassPausedChanged.emit()
        b.safeModeChanged.emit()
        b.discardChanges()
        _close(win)


# ---------------------------------------------------------------- G-3 (leftover b)

def _on_desktop(b, dtp: bool) -> None:
    """The installed extensions are known: Dash to Panel on or not."""
    b._targets_ready = True
    b._has_dtp = dtp
    b.targetsChanged.emit()
    b.settingsChanged.emit()


@pytest.mark.parametrize("dtp", [False, True])
def test_an_imported_looks_dash_to_panel_settings_are_no_change_on_gnomes_own_top_bar(qml, fake_env, tmp_path, dtp):
    """A look shared by someone with Dash to Panel carries its panel's shape. On GNOME's
    own top bar those settings have no control and do nothing, yet picking the look said
    "3 changes not applied yet", and See changes listed a Panel, a Panel margin and a
    Gliding highlight that can't be found or put back anywhere in the app."""
    import json
    b = _backend(fake_env, tmp_path)
    _apply(b)
    _on_desktop(b, dtp)
    s = b.settings()
    shared = {**looks.pick(s), "panel_style": "docked", "panel_margin": 0, "hover_glide": not s.hover_glide}
    src = tmp_path / "shared.json"
    src.write_text(json.dumps({"format": looks.FORMAT, "version": 1, "name": "Shared", "settings": shared}))
    look_id = b.importLook(str(src))
    assert look_id
    b.useLook(look_id)
    keys = {r["key"] for r in b.property("changeList")}
    if dtp:
        assert keys == {"panel_style", "panel_margin", "hover_glide"} and b.property("dirty")
    else:
        assert keys == set() and not b.property("dirty") and b.property("changeCount") == 0, keys
        assert b.settings().panel_style == "docked", "the look's own values are kept for a later Apply"


# ---------------------------------------------------------------- G-4 (leftover d)

def test_your_looks_are_as_wide_as_the_built_in_looks_when_those_sit_in_two_rows(qml):
    """In a small window (or German) the five built-in looks sit 3 and 2, so every name is
    whole; the saved looks under them kept a fifth of the row, two tile sizes on one card,
    and cut their names short ("Abendl…", "Evenin…")."""
    b = _probe(qml)
    win = _window(qml)
    ids = []
    try:
        for name in ("Abendlicht warm", "Evening blue"):
            ids.append(b.saveLook(name))
        # Narrow enough for the English names to sit 3 and 2, as the German ones do in the
        # smallest window (the test runs in English).
        win.setWidth(900)
        win.setHeight(736)
        win.show()
        _spin(150)
        win.setProperty("page", "home")
        _spin(500)
        row = _find(win, "presetRow")
        assert row.property("narrow") is True, "the built-in looks sit in two rows here"
        tile = _find(win, "savedLook_" + ids[0])
        assert tile is not None and tile.property("visible")
        assert abs(tile.width() - row.property("tileW")) < 0.5, (tile.width(), row.property("tileW"))
    finally:
        for i in ids:
            if i:
                b.deleteLook(i)
        b.discardChanges()
        _close(win)


# ---------------------------------------------------------------- G-5 (the cut-off preview)

@pytest.mark.parametrize("dtp", [False, True])
@pytest.mark.parametrize("page,size", [("home", (1316, 856)), ("glass", (1316, 856)),
                                       ("windows", (1316, 856)), ("home", (1036, 736)), ("glass", (1036, 736))])
def test_the_close_up_never_cuts_through_the_files_windows_names(qml, page, size, dtp):
    """With no start menu open in the preview (GNOME's own top bar without ArcMenu, or the
    menu closed), the close-up looked at the middle of the desktop, so its left edge fell
    inside the Files window: its names read "ktop", "eos" on Home, and "okumente" under a
    header "her Ordner" in German beside the cards. The view now starts where the
    window's content starts, or before the window."""
    b = _probe(qml)
    win = _window(qml)
    was = b._targets_ready, b._has_dtp, b._has_menu
    try:
        b._targets_ready, b._has_dtp, b._has_menu = True, dtp, False
        b.targetsChanged.emit()
        win.setWidth(size[0])
        win.setHeight(size[1])
        win.show()
        _spin(150)
        win.setProperty("page", page)
        _spin(400)
        pane, preview = _find(win, "previewPane"), _find(win, "preview")
        preview.setProperty("showMenu", False)
        _spin(60)
        assert preview.property("menuOpen") is False
        left = pane.property("camX") / pane.property("scale_")      # on the 1920 px desktop
        # PreviewDesktop's Files window: x 120, a 250 px sidebar, then its header and folders.
        assert left <= 120 or abs(left - 370) < 1, left
    finally:
        b._targets_ready, b._has_dtp, b._has_menu = was
        b.targetsChanged.emit()
        _close(win)


# ---------------------------------------------------------------- G-6 (Copy bug report)

def test_the_bug_report_takes_out_the_wallpaper_however_a_log_spells_it(fake_env, monkeypatch):
    """GNOME keeps the wallpaper as a URI, with %20 for each space; a log line names the
    file as a path, spaces and all. The report only knew the URI's spelling, so a line
    such as "could not read ~/Pictures/Secret Holiday.jpg" went into the report with the
    picture's name, although the button promises no file paths."""
    import json
    import socket

    from fedoraglass import report
    from fedoraglass.env import RunResult
    home = fake_env.home
    monkeypatch.setattr(report, "_user_name", lambda: "zelda")
    monkeypatch.setattr(socket, "gethostname", lambda: "hyrule-pc")
    uri = f"file://{home}/Pictures/Secret%20Holiday.jpg"
    fake_env.gs[("org.gnome.desktop.background", None)] = {"picture-uri": f"'{uri}'", "picture-uri-dark": f"'{uri}'"}
    line = json.dumps({"MESSAGE": f"liquid-glass@djshiye.github.io: could not read {home}/Pictures/Secret Holiday.jpg",
                       "SYSLOG_IDENTIFIER": "gnome-shell", "__REALTIME_TIMESTAMP": "1700000000000000"})
    real_run = fake_env.run
    fake_env.run = lambda argv, timeout=30: (RunResult(0, line + "\n", "") if argv[0] == "journalctl"
                                             else real_run(argv, timeout))
    text = report.build(fake_env)
    assert "could not read" in text
    assert "Secret" not in text and "Holiday" not in text, text


# ---------------------------------------------------------------- the list of changes, once per tick

def _counting_rows(monkeypatch):
    from fedoraglass.gui import backend as bm
    calls = [0]
    rows = bm.changes_mod.change_rows

    def counted(*a, **k):
        calls[0] += 1
        return rows(*a, **k)
    monkeypatch.setattr(bm.changes_mod, "change_rows", counted)
    return calls


def test_a_slider_tick_works_the_changes_out_once_with_the_list_of_changes_on_screen(qml, monkeypatch):
    """QML hears a signal before any Python slot connected to it. The kept results were
    dropped by a slot on settingsChanged, after the bindings had already worked them out
    for the new look, so a binding on the list of changes itself (See changes open, the
    weather card's hint) worked them all out a second time on every slider tick. On GitHub
    this failed the tick test once a window an earlier test left behind showed that list."""
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent
    b = _probe(qml)
    comp = QQmlComponent(qml)
    comp.setData(b"import QtQuick\nimport FedoraGlass.Core\nItem {\n"
                 b"  property bool a: Backend.changedPages.indexOf('glass') >= 0\n"
                 b"  property int n: Backend.changeCount\n"
                 b"  property int m: Backend.changeList.length\n}", QUrl())
    obj = comp.create()
    assert obj is not None, comp.errorString()
    try:
        calls = _counting_rows(monkeypatch)
        before = b.property("frost")
        b.setProperty("frost", 0.41 if before != 0.41 else 0.42)
        assert calls[0] == 1
        assert obj.property("m") == obj.property("n") == b.property("changeCount") >= 1
    finally:
        b.discardChanges()
        obj.deleteLater()
        _spin(20)


def test_saved_looks_read_for_the_first_time_are_no_change_to_work_out_again(qml, monkeypatch):
    """The saved looks are read from disk when first wanted. Read for the first time in the
    middle of a change (by a binding that only reads them while there are changes), that
    counted as the looks having changed, and the list of changes was worked out again."""
    b = _probe(qml)
    b._looks_changed()                     # read again when next wanted
    calls = _counting_rows(monkeypatch)
    try:
        before = b.property("frost")
        b.setProperty("frost", 0.43 if before != 0.43 else 0.44)
        n = b.property("changeCount")
        assert b.property("savedLooks") is not None        # the first read since
        assert b.property("changedPages") and b.property("changeCount") == n
        assert calls[0] == 1
    finally:
        b.discardChanges()
