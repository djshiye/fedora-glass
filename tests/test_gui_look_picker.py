"""The app open while the Glass menu in Quick Settings (or `fedora-glass apply` in a terminal)
puts another look on the desktop: the app must not keep showing the old look as applied,
nor put it back with its next Apply, and its Go back must lead where the menu's does."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtGui")
pytest.importorskip("PySide6.QtQuick")

from fedoraglass import __main__ as cli  # noqa: E402
from fedoraglass import settings as settings_mod  # noqa: E402
from fedoraglass.engine import note_file_styles  # noqa: E402
from tests.test_gui_day_night import _bump  # noqa: E402
from tests.test_gui_features_looks import _apply, _backend, _cfg  # noqa: E402


@pytest.fixture
def app_and_menu(qml, fake_env, tmp_path, monkeypatch, capsys):
    """The app, with a look it applied (frost 0.3) and a saved look (frost 0.8), and the
    command line the menu runs, on the same settings and the same desktop."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    assert settings_mod.settings_path() == _cfg(tmp_path)
    b = _backend(fake_env, tmp_path)
    monkeypatch.setattr(cli, "_engine", lambda: b._test_engine)
    b.setProperty("frost", 0.8)
    night = b.saveLook("Abend Violett")
    b.setProperty("frost", 0.3)
    _apply(b)
    assert not b.property("dirty") and b.property("activeLook") == ""

    def menu(*args):
        code = cli.main(["apply", *args])
        _bump(_cfg(tmp_path))
        capsys.readouterr()
        return code
    return b, night, menu


def test_the_app_takes_a_look_the_menu_applied(app_and_menu):
    b, night, menu = app_and_menu
    assert menu("--look", night) == 0
    b.windowActivated()          # the window comes to the front again: looked at at once
    assert b.settings().frost == pytest.approx(0.8), "the editor shows the look on the desktop"
    assert b._saved.frost == pytest.approx(0.8), "and calls it the applied one"
    assert b.property("dirty") is False and b.property("activeLook") == night
    # Go back in the app leads where the menu's does: the look before the menu's Apply.
    assert b.property("hasPrevious") and not b.property("previousIsForward")
    b.goToPrevious()
    for _ in range(4):
        b.waitIdle()
    assert settings_mod.load().frost == pytest.approx(0.3)
    assert settings_mod.load_previous().forward is True
    # And the menu's Go forward undoes the app's Go back.
    assert menu("--forward") == 0
    b._poll_saved_colours()
    assert b.settings().frost == pytest.approx(0.8) and b.property("previousIsForward") is False


def test_the_apps_next_apply_keeps_the_menus_look_under_unapplied_changes(app_and_menu):
    b, night, menu = app_and_menu
    b.setProperty("radius", 5)              # the user is busy with something in the app
    assert menu("--look", night) == 0
    b._poll_saved_colours()
    assert b.settings().frost == pytest.approx(0.8), "the new look under the user's change"
    assert b.settings().radius == 5, "the user's change is kept"
    assert {r["key"] for r in b.property("changeList")} == {"radius"}, "frost is no change: Apply keeps it"
    _apply(b)
    s = settings_mod.load()
    assert s.frost == pytest.approx(0.8) and s.radius == 5
    p = settings_mod.load_previous()
    assert p.settings.frost == pytest.approx(0.8), "Go back leads to the menu's look, not the one before"


def test_a_look_in_the_file_but_not_on_the_desktop_waits_for_the_engines_note(app_and_menu, fake_env, tmp_path):
    """The command line saves settings.json before it applies: the app looks in between and
    must not take it yet (should the Apply stop, the file goes back), but takes it once the
    engine's note says it is on the desktop."""
    b, night, _menu = app_and_menu
    from fedoraglass import looks
    s = looks.use_look(settings_mod.load(), looks.Library(looks.looks_dir()).get(night)["settings"])
    settings_mod.save(s)
    _bump(_cfg(tmp_path))
    b._poll_saved_colours()
    assert b._saved.frost == pytest.approx(0.3), "not applied yet"
    note_file_styles(fake_env, s)
    st = (fake_env.state / "liquid-glass/file-styles.json").stat()
    os.utime(fake_env.state / "liquid-glass/file-styles.json", ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000))
    b._poll_saved_colours()
    assert b._saved.frost == pytest.approx(0.8), "on the desktop now"


def test_an_apply_that_stopped_leaves_the_app_as_it_was(app_and_menu):
    b, night, menu = app_and_menu
    eng = b._test_engine
    eng.crash = True
    try:
        assert menu("--look", night) == 1
    finally:
        eng.crash = False
    b._poll_saved_colours()
    assert b._saved.frost == pytest.approx(0.3) and b.settings().frost == pytest.approx(0.3)
    assert not b.property("hasPrevious")
