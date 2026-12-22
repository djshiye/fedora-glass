"""A day or night look reaches open apps on the first switch: it takes today's wallpaper
colours, and after picking or updating one the app says there is something to apply."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from fedoraglass import __main__ as cli
from fedoraglass import looks, palette
from fedoraglass import settings as settings_mod
from fedoraglass import wallcolour
from fedoraglass.engine import Engine
from fedoraglass.render import gtk4
from fedoraglass.settings import Settings
from fedoraglass.targets.gtk import Gtk4
from tests.test_day_night_open_apps import IFACE, _context, _desktop, _gtk_css, _scheme_blocks
from tests.test_gui_ux_flow import _apply, _backend

BLUE = [(20, 40, 220)] * 64


def _wallpaper(env, tmp_path, monkeypatch) -> str:
    """A blue wallpaper; returns its wallpaper_match, as noted in light."""
    pic = tmp_path / "blue.png"
    pic.write_bytes(b"blue")
    env.gs[("org.gnome.desktop.background", None)] = {"picture-uri": f"'{pic.as_uri()}'",
                                                      "picture-uri-dark": f"'{pic.as_uri()}'"}
    monkeypatch.setattr(wallcolour, "pixbuf_pixels_apart", lambda path: BLUE)
    wallcolour._pixels_once.cache_clear()
    return wallcolour.mark(wallcolour.picture_key(str(pic)), False)


@pytest.mark.parametrize("day_follows", [True, False])
def test_a_look_that_follows_the_wallpaper_takes_todays_colours(fake_env, tmp_path, monkeypatch, day_follows):
    match = _wallpaper(fake_env, tmp_path, monkeypatch)
    red = dict(tint="#ff0000", accent="red", tint_strength=0.6, tint_from_wallpaper=True,
               accent_from_wallpaper=True, wallpaper_match="old|light")
    today = dict(tint=wallcolour.as_tint(BLUE[0]), accent=wallcolour.as_accent(BLUE[0]))
    day = Settings(frost=0.2, **red) if day_follows else Settings(frost=0.2, tint="#00ff00", tint_strength=0.6)
    shown = dict(today, wallpaper_match=match) if day_follows else {}
    s = _desktop(fake_env, False, day, Settings(frost=0.9, **red), **shown)
    before = _gtk_css(_context(fake_env, s))
    want = gtk4.scheme_vars(palette.build(Settings(frost=0.9, tint_strength=0.6, **today), dark=True))
    assert want in _scheme_blocks(before, "dark")
    # The bytes written now are the bytes the evening switch writes.
    fake_env.gs[IFACE]["color-scheme"] = "'prefer-dark'"
    watcher = cli.Watcher(Engine(fake_env, []))
    watcher.read_pixels = lambda path: BLUE
    night = watcher.day_night(s)
    night = watcher.rematch(wallcolour.unmatched(night)) or night
    assert (night.tint, night.accent) == (today["tint"], today["accent"])
    assert gtk4.scheme_vars(_context(fake_env, night).dark) in _scheme_blocks(before, "dark")


def _app(env, tmp_path):
    env.gs.setdefault(IFACE, {})["color-scheme"] = "'default'"
    b = _backend(env, [Gtk4()], tmp_path)
    b._path = settings_mod.settings_path()      # where the engine reads the saved looks
    b._library = looks.Library(looks.looks_dir())
    b._system_dark = False     # as the desktop above
    return b


def test_picking_or_updating_a_night_look_is_something_to_apply(qml, fake_env, tmp_path):
    b = _app(fake_env, tmp_path)
    b.setProperty("frost", 0.2)
    _apply(b)
    css = fake_env.config / "gtk-4.0/gtk.css"
    night = Settings(tint="#0000ff", tint_strength=0.6, frost=0.9)
    look_id = looks.Library(looks.looks_dir()).save("Night", night)
    b._looks_changed()
    before = css.read_bytes()
    assert not b.property("otherStyleStale")

    def holds(s):
        return gtk4.scheme_vars(palette.build(s, dark=True)) in _scheme_blocks(css.read_text(), "dark")

    b.setProperty("lookForDark", look_id)
    assert b.property("otherStyleStale") and not b.property("dirty")
    assert css.read_bytes() == before       # the desktop only changes at Apply
    _apply(b)
    assert holds(night) and not b.property("otherStyleStale")

    b.setProperty("tintStrength", 0.3)      # the editor's look goes into the picked one
    b.setProperty("tint", "#00ff00")
    assert b.updateLook(look_id) and b.property("otherStyleStale")
    _apply(b)
    assert not b.property("otherStyleStale")

    b.setProperty("lookForDark", "")        # unpicked: the file still holds it
    b.setProperty("frost", 0.5)
    _apply(b)
    assert not b.property("otherStyleStale")


def test_the_footer_says_so_until_apply():
    qml = (__import__("pathlib").Path(cli.__file__).parent / "gui/qml/Main.qml").read_text(encoding="utf-8")
    assert 'phase: Backend.dirty || Backend.otherStyleStale ? "dirty"' in qml
