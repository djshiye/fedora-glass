"""The settings app wears the style the applied look fixes, as every other app does: its glass is in that
style too, and with GNOME dark and Light applied its white words lay on light glass."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6.QtGui")

from fedoraglass.gui.backend import Backend
from tests.conftest import FakeEnv
from tests.test_gui_backend import _KEEP, FakeEngine, FakeTarget, app  # noqa: F401 (a fixture)


@pytest.fixture
def make(app, tmp_path, monkeypatch):
    for var in ("CONFIG", "STATE", "DATA"):
        monkeypatch.setenv(f"XDG_{var}_HOME", str(tmp_path / var.lower()))
    made = []

    def make(gnome_dark: bool) -> Backend:
        env = FakeEnv(home=tmp_path)
        monkeypatch.setattr(type(env), "prefers_dark", lambda self: gnome_dark)
        targets = [FakeTarget("alpha", "Desktop", path=tmp_path / "out/alpha.css")]
        b = Backend(env=env, engine_factory=lambda: FakeEngine(env, targets),
                    settings_path=tmp_path / "config/liquid-glass/settings.json", start=False)
        made.append(b)
        _KEEP.append(b)
        return b
    yield make
    for b in made:
        b.waitIdle()


def _apply(b, scheme):
    b.setProperty("scheme", scheme)
    b.apply()
    assert b.waitIdle()


@pytest.mark.parametrize("gnome_dark, scheme, dark", [
    (True, "light", False), (True, "dark", True), (True, "auto", True),
    (False, "light", False), (False, "dark", True), (False, "auto", False),
])
def test_the_app_wears_the_applied_style(make, gnome_dark, scheme, dark):
    b = make(gnome_dark)
    told = []
    b.uiChanged.connect(lambda: told.append(b.property("uiDark")))
    b.setProperty("scheme", scheme)
    assert b.property("uiDark") is gnome_dark, "picked, not applied"
    _apply(b, scheme)
    assert b.property("uiDark") is dark
    assert told == ([] if dark is gnome_dark else [dark]), "told once, when it changes"
    assert make(gnome_dark).property("uiDark") is dark, "and at the next start"


def test_restore_original_gives_gnomes_style_back(make):
    b = make(True)
    _apply(b, "light")
    assert b.property("uiDark") is False
    b.revert()
    assert b.waitIdle()
    assert b.property("uiDark") is True
    assert make(True).property("uiDark") is True


def test_the_apps_buttons_and_veils_are_in_the_style_it_wears(make):
    b, dark = make(True), make(True)
    _apply(b, "light")
    assert b.property("uiButtons") != dark.property("uiButtons")
    light = make(False)
    assert b.property("uiButtons") == light.property("uiButtons")
    assert b.property("windowVeil") == light.property("windowVeil")
    assert b.property("uiAccentText") == light.property("uiAccentText")


def test_a_look_that_went_back_and_failed_says_nothing_about_the_next_apply(make, monkeypatch):
    """Go back that did not work out left its mark, and a new look applied after it was announced as
    "Your previous look is back"."""
    b = make(True)
    _apply(b, "light")
    _apply(b, "dark")
    monkeypatch.setattr(type(b), "apply", lambda self: None)
    b.goToPrevious()
    assert b._apply_step == "back" and b.settings().scheme == "light"
    b.setProperty("frost", 0.9)
    assert b._apply_step == ""
