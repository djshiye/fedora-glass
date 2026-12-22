"""An older app that asks for the dark style by itself, on a light desktop (GIMP, Lutris).

GTK 3 gives it the dark half of the theme and the same gtk.css as every other app. Up to 1.7.20
that was a light sheet: white text on white glass. The light sheet now works out from the theme
which half it lies on (render/halves.py). These tests read it as GTK 3 does; that GTK 3 itself
calculates like this was checked with the real one, 3.24.52, on 87 colours and 90 pictures.
"""
from __future__ import annotations

import re

import pytest

from fedoraglass import palette
from fedoraglass.color import BLACK, WHITE, Color
from fedoraglass.render import gtk3, halves
from fedoraglass.render.halves import over
from fedoraglass.settings import PRESETS, Settings, apply_preset
from fedoraglass.targets import gtk as tg
from fedoraglass.targets.base import Context, WriteFile
from tests.gtk3sheet import DARK_HALF, LIGHT_HALF, colour, style, written_out

IFACE = ("org.gnome.desktop.interface", None)
LOOKS = [(look, style, contrast) for look in PRESETS for style in ("soft", "shiny", "flat")
         for contrast in (False, True)]


def ctx_for(env, s=None, dark=False, contrast=False):
    s = s or Settings()
    d, l = (palette.build(s, dark=x, high_contrast=contrast) for x in (True, False))
    return Context(settings=s, tokens=d if dark else l, dark=d, light=l, env=env, high_contrast=contrast)


def sheet(env, *args, **kw) -> str:
    return next(a for a in tg.Gtk3().plan(ctx_for(env, *args, **kw)) if isinstance(a, WriteFile)).content


def test_the_two_sums():
    for light, dark, behind in (("#1a1b20", "#f4f5f9", "#292a30"), ("#d32f3f", "#ff6b6b", "#292a30"),
                                ("#ffffff", "#121217", "#808080"), ("#000000", "#ffffff", "#000000")):
        light, dark, behind = map(Color.hex, (light, dark, behind))
        for a in (1.0, 0.655, 0.08):
            expr = halves.either(light.with_alpha(a), dark.with_alpha(a), behind)
            css = halves._HALF
            assert colour(css, expr, LIGHT_HALF).css == light.with_alpha(a).css
            assert colour(css, expr, DARK_HALF).css == dark.with_alpha(a).css
    # As solid as the light one, so another colour that looks the same over what lies behind it.
    light, dark, behind = WHITE.with_alpha(0.7), WHITE.with_alpha(0.15), Color.hex("#292a30")
    got = colour(halves._HALF, halves.either(light, dark, behind), DARK_HALF)
    assert got.a == pytest.approx(0.7) and got.r < 0.5
    for a, b in zip(over(got, behind)._bytes(), over(dark, behind)._bytes()):
        assert abs(a - b) <= 1
    assert halves.either(BLACK.with_alpha(0.2), BLACK.with_alpha(0.4), behind) == "rgba(0,0,0,0.200)", "a shadow"


@pytest.mark.parametrize("look,buttons,contrast", LOOKS)
def test_an_app_that_asks_for_nothing_gets_the_very_light_sheet(fake_env, look, buttons, contrast):
    s = apply_preset(Settings(button_style=buttons, header_opacity=0.5), look)
    ctx = ctx_for(fake_env, s, contrast=contrast)
    both = sheet(fake_env, s, contrast=contrast)
    assert both.count("@define-color lg_either_") > 25, "the two halves were joined"
    assert written_out(both, LIGHT_HALF) == tg.gtk3_sheet(ctx, ctx.light, False, 0.0, ctx.light)
    # Which is the plain light sheet, but for the names a theme says its text colour with.
    plain = tg.gtk3_sheet(ctx, ctx.light, False, 0.0)
    left_out = re.compile(rf"@define-color (?:{'|'.join(gtk3.TEXT_NAMES)}) .*\n")
    assert written_out(both, LIGHT_HALF) == left_out.sub("", plain) and len(left_out.findall(plain)) == 4


@pytest.mark.parametrize("look,buttons,contrast", LOOKS)
def test_an_app_that_asks_for_dark_can_be_read(fake_env, look, buttons, contrast):
    s = apply_preset(Settings(button_style=buttons), look)
    css = sheet(fake_env, s, contrast=contrast)

    def seen(value: str, behind: Color) -> Color:
        return over(colour(css, value, DARK_HALF), behind)
    fg = colour(css, "@lg_fg", DARK_HALF)
    # The desktop is light, and so is the window glass GNOME draws below the window. The window's own
    # fill can be no more solid than it is in the light half, which in the two clearest looks is half.
    glass = colour(css, "@window_bg_color", LIGHT_HALF).with_alpha(1)
    window = seen("@window_bg_color", glass)
    grounds = {"window": window, "bar": seen("@headerbar_bg_color", glass), "view": seen("@view_bg_color", window),
               "side bar": seen("@sidebar_bg_color", window),
               "dialog": seen("@dialog_bg_color", glass), "menu": seen("@popover_bg_color", glass)}
    for name, ground in grounds.items():
        assert fg.contrast(ground) >= 4.5, name
        clearest = look in ("Liquid", "Clear") and name in ("window", "bar")
        assert fg.contrast(seen("@lg_glass_hi", ground)) >= (3.5 if clearest else 4.5), f"a picked row in the {name}"
    for name in ("dialog", "menu"):
        for link in ("*:link", "*:visited"):
            c = colour(css, style(css, "dialog.background", link.replace("*", "link"))["color"], DARK_HALF)
            assert c.contrast(grounds[name]) >= 4.5, (name, link)
    # A button in the accent colour is the same one on either half.
    button = ("window.background", "button.suggested-action")
    for part in ("background-color", "background-image", "box-shadow"):
        for name in re.findall(r"@lg_either_\d+", style(css, *button)[part]):
            assert colour(css, name, DARK_HALF) == colour(css, name, LIGHT_HALF), part


def test_the_sheet_leaves_the_text_colour_to_the_theme(fake_env):
    """It is worked out from it. Our own name for one of these would be asked first, and by way of
    adw-gtk3 (theme_text_color is @view_fg_color there) lead back to itself."""
    css = sheet(fake_env)
    for name in gtk3.TEXT_NAMES:
        assert f"@define-color {name} " not in css
    assert re.findall(r"@(?:theme|view|window)_(?:fg|text)_color", css) == ["@theme_text_color"]


@pytest.mark.parametrize("theme,files,joined", [
    ("Adwaita", {}, True), ("Default", {"gtk-keys.css": "* { color: red; }"}, True), ("Gone", {}, True),
    ("Emacs", {"gtk-keys.css": "* { color: red; }"}, True),         # keys only: GTK takes its own theme
    ("Paper", {"gtk.css": "@define-color theme_bg_color #fafafa; @define-color theme_text_color #222;"}, True),
    ("Paper", {"gtk.css": "@import url('main.css');", "main.css": "@define-color theme_text_color #222;"}, True),
    ("Yaru", {"gtk.css": '@import url("resource:///com/ubuntu/themes/Yaru/3.0/gtk.css");'}, True),
    ("Bare", {"gtk.css": "window { background-color: #fafafa; }"}, False),
])
def test_only_over_a_theme_that_names_its_text_colour(fake_env, theme, files, joined):
    """GTK would know none of the sheet's colours otherwise."""
    fake_env.gs[IFACE]["gtk-theme"] = f"'{theme}'"
    for name, text in files.items():
        (d := fake_env.home / ".themes" / theme / "gtk-3.0").mkdir(parents=True, exist_ok=True)
        (d / name).write_text(text)
    css = sheet(fake_env)
    assert ("@theme_text_color" in css) == joined
    if not joined:
        ctx = ctx_for(fake_env)
        assert css == tg.gtk3_sheet(ctx, ctx.light, False, 0.0)


def test_with_adw_gtk3_whatever_theme_was_there_before(fake_env):
    (fake_env.data / "themes/adw-gtk3/gtk-3.0").mkdir(parents=True)
    (bare := fake_env.home / ".themes/Bare/gtk-3.0").mkdir(parents=True)
    (bare / "gtk.css").write_text("window { background-color: #fafafa; }")
    fake_env.gs[IFACE]["gtk-theme"] = "'Bare'"
    assert "@theme_text_color" in sheet(fake_env)


@pytest.mark.parametrize("theme,dark", [("Adwaita", True), ("Orchis-Dark", True), ("Orchis-Dark", False)])
def test_a_dark_sheet_is_dark_in_every_app(fake_env, theme, dark):
    """On a dark desktop most apps ask for nothing and run with the light half of GTK's own theme."""
    fake_env.gs[IFACE]["gtk-theme"] = f"'{theme}'"
    css = sheet(fake_env, dark=dark)
    assert "lg_half" not in css and "lg_either" not in css
    assert colour(css, "@lg_fg").luminance() > 0.8


def test_two_sheets_that_do_not_match_are_not_mixed():
    light = "a { color: rgb(1,2,3); }"
    assert halves.join(light, "a { color: rgb(9,9,9); border-color: rgb(9,9,9); }", lambda c: BLACK) == light
