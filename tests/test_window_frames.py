"""Every app window gets the same title bar: GNOME's own frames for X11 apps get the normal
bar size, and the Fedora Glass app's own window buttons are drawn like GNOME's."""

from __future__ import annotations

import os
import re

import pytest

from fedoraglass import palette
from fedoraglass.render import headerbar
from fedoraglass.settings import Settings
from fedoraglass.targets import gtk as tg
from fedoraglass.targets.base import Context, WriteFile


def _ctx(env, **kw):
    s = Settings(scheme="dark", **kw)
    d, l = palette.build(s, dark=True), palette.build(s, dark=False)
    return Context(settings=s, tokens=d, dark=d, light=l, env=env)


def _gtk4_css(env, **kw) -> str:
    t = next(t for t in tg.TARGETS if t.id == "gtk4")
    acts = [a for a in t.plan(_ctx(env, **kw)) if isinstance(a, WriteFile)]
    assert {a.path.name for a in acts} == {"gtk.css", "gtk-dark.css"}
    assert acts[0].content == acts[1].content
    return acts[0].content


def _rule(css: str, selector: str) -> str:
    m = re.search(re.escape(selector) + r" \{([^}]*)\}", css)
    assert m, f"no rule for {selector}"
    return m.group(1)


BAR = "window.ssd-frame headerbar.default-decoration"


def test_x11_frames_get_the_normal_bar_with_gnome_settings(fake_env):
    """GNOME draws X11 apps' title bars with libadwaita's small dialog bar (37 px, 30 px
    buttons). With the header bar left at GNOME's size, they still get the 47 px bar and
    34 px buttons every other app has."""
    s = Settings()
    assert not headerbar.active(s)          # the user's header bar settings are untouched...
    css = _gtk4_css(fake_env)               # ...and the frame rules are written anyway
    assert "min-height: 47px" in _rule(css, BAR)
    assert _rule(css, f"{BAR} > windowhandle > box").strip() == "padding: 6px 7px 7px 7px;"
    button = _rule(css, f"{BAR} windowcontrols > button")
    assert "min-height: 24px" in button and "min-width: 24px" in button and "padding: 5px 5px" in button
    assert "padding: 4px" in _rule(css, f"{BAR} windowcontrols > button > image")


@pytest.mark.parametrize("height, pad", [(38, 3), (44, 5), (56, 5)])
def test_x11_frames_follow_the_chosen_header_height(fake_env, height, pad):
    css = _gtk4_css(fake_env, header_height=height)
    assert f"min-height: {height}px" in _rule(css, BAR)
    top, bottom, bpad = headerbar._padding(height)
    assert bpad == pad
    assert _rule(css, f"{BAR} > windowhandle > box").strip() == f"padding: {top}px 7px {bottom}px 7px;"
    # The button plus the bar's padding fills the bar exactly, as on the other apps' bars.
    button = 24 + 2 * bpad
    assert top + button + bottom == height


def test_frame_rules_leave_dialogs_and_other_bars_alone():
    """Only GNOME's frames window carries .ssd-frame: dialogs with only a close button keep
    their small bar, and app header bars are not touched by these rules."""
    css = headerbar.ssd_frame_css(Settings())
    selectors = [line.split(" {")[0] for line in css.splitlines() if "{" in line]
    assert selectors and all(sel.startswith(BAR) for sel in selectors)


# ---- the Fedora Glass app's own window buttons -----------------------------------------------

def _main_window(qml):
    from pathlib import Path

    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent

    from fedoraglass.gui import app as gui_app
    comp = QQmlComponent(qml, QUrl.fromLocalFile(str(Path(gui_app.QML_DIR) / "Main.qml")))
    win = comp.create()
    assert win is not None, comp.errorString()
    return comp, win


def _find(win, name):
    todo = [win.contentItem()]
    while todo:
        it = todo.pop()
        if it.objectName() == name:
            return it
        todo.extend(it.childItems())
    return None


def _spin(ms=40):
    from PySide6.QtCore import QCoreApplication, QElapsedTimer
    t = QElapsedTimer()
    t.start()
    while t.elapsed() < ms:
        QCoreApplication.processEvents()


def test_app_window_buttons_are_flat_until_hovered(qml):
    """Like GNOME's title bar buttons with Fedora Glass: no tile at rest, the same 34 px
    size, and all three in the window's top-right corner."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtQuick")
    comp, win = _main_window(qml)
    try:
        row = _find(win, "windowButtons")
        assert row is not None
        buttons = [c for c in row.childItems() if c.property("width") == 34]
        assert len(buttons) == 3
        for b in buttons:
            assert b.property("height") == 34
            tile = b.property("background")
            assert tile.property("color").alpha() == 0, "a window button shows a tile while not hovered"
            assert tile.property("radius") == 17, "the hover tile is a circle, like GNOME's window buttons"
        assert [b.property("modelData")["act"] for b in buttons] == ["min", "max", "close"]
    finally:
        # The whole app window goes again, so its bindings on the shared Backend can't
        # take part in the tests that run after this one in the same process.
        win.close()
        win.deleteLater()
        comp.deleteLater()
        _spin()


def test_window_buttons_default_to_round_and_unknown_styles_fall_back():
    assert Settings().window_buttons == "round"
    assert Settings(window_buttons="bubbles").normalized().window_buttons == "round"
    for style in ("round", "square", "sharp", "dots"):
        assert Settings(window_buttons=style).normalized().window_buttons == style


@pytest.mark.parametrize("gtk3", (False, True))
def test_window_button_styles_in_gtk(gtk3):
    """square: the sheet's own rounded square tile (nothing added); round: a circle; sharp: a plain square;
    dots: a coloured dot per button, glyph on hover, grey while the window isn't focused."""
    css = {st: headerbar.window_buttons_css(Settings(window_buttons=st), gtk3=gtk3) for st in ("round", "square", "sharp", "dots")}
    assert css["square"] == ""
    assert "border-radius: 9999px" in css["round"] and "#ff5f57" not in css["round"]
    assert "border-radius: 0;" in css["sharp"] and "9999px" not in css["sharp"] and "#ff5f57" not in css["sharp"]
    for cls, colour in headerbar.DOT_COLOURS.items():
        assert f".{cls}" in css["dots"] and colour in css["dots"]
    assert "color: transparent" in css["dots"] and "rgba(0, 0, 0, 0.6)" in css["dots"]
    assert ":backdrop:not(:hover)" in css["dots"]
    from test_gtk import balanced
    assert all(balanced(c) for c in css.values())


@pytest.mark.parametrize("style", ("round", "square", "sharp", "dots"))
def test_both_gtk_sheets_carry_the_picked_style(fake_env, style):
    """GTK 4 (and so GNOME's frames for X11 apps) and GTK 3 get the same style."""
    css4 = _gtk4_css(fake_env, window_buttons=style)
    assert css4.endswith(headerbar.window_buttons_css(Settings(window_buttons=style)))
    t = next(t for t in tg.TARGETS if t.id == "gtk3")
    css3 = next(a.content for a in t.plan(_ctx(fake_env, window_buttons=style))
                if isinstance(a, WriteFile) and a.path.name == "gtk.css")
    assert css3.endswith(headerbar.window_buttons_css(Settings(window_buttons=style), gtk3=True))


def test_app_window_buttons_follow_the_picked_style(qml):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtQuick")
    from test_gui_polish import _backend
    b = _backend(qml)
    before = b.property("windowButtons")
    comp, win = _main_window(qml)
    try:
        row = _find(win, "windowButtons")
        buttons = [c for c in row.childItems() if c.property("width") == 34]
        b.setProperty("windowButtons", "square")
        _spin()
        assert all(x.property("background").property("radius") == 8 for x in buttons)
        b.setProperty("windowButtons", "sharp")
        _spin()
        assert all(x.property("background").property("radius") == 0 for x in buttons)
        b.setProperty("windowButtons", "dots")
        _spin()
        dots = [d for d in _all(win) if d.objectName() == "windowButtonDot"]
        assert len(dots) == 3 and all(d.property("visible") for d in dots)
        assert sorted(x.property("dotColour").name() for x in buttons) == ["#28c840", "#febc2e", "#ff5f57"]
        if not win.isActive():      # grey dots while the window isn't focused
            assert all(d.property("color").alphaF() < 0.3 for d in dots)
    finally:
        b.setProperty("windowButtons", before)
        b.discardChanges()
        win.close()
        win.deleteLater()
        comp.deleteLater()
        _spin()


def _all(win):
    todo, out = [win.contentItem()], []
    while todo:
        it = todo.pop()
        out.append(it)
        todo.extend(it.childItems())
    return out
