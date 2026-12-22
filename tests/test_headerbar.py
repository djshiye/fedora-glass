from __future__ import annotations

import json
import re

import pytest

from fedoraglass import palette, settings as settings_mod
from fedoraglass.color import Color
from fedoraglass.render import gtk3, headerbar
from fedoraglass.settings import Settings
from fedoraglass.targets import gtk as tg
from fedoraglass.targets import terminal as tt
from fedoraglass.targets.base import Context, WriteFile
from tests.gtk3sheet import LIGHT_HALF, written_out

from test_gtk import balanced


def both(s: Settings):
    return palette.build(s, dark=True), palette.build(s, dark=False)


def ctx_for(env, **kw):
    s = Settings(scheme="dark", **kw)
    d, l = both(s)
    return Context(settings=s, tokens=d, dark=d, light=l, env=env)


def gtk_css(env, target_id, **kw):
    target = next(t for t in tg.TARGETS if t.id == target_id)
    return next(a for a in target.plan(ctx_for(env, **kw)) if isinstance(a, WriteFile)).content


def test_defaults_leave_gnome_alone():
    s = Settings()
    assert s.header_height == headerbar.GNOME_HEIGHT and s.header_opacity is None
    assert headerbar.gtk4_css(s, *both(s)) == ""
    assert headerbar.gtk3_css(s, both(s)[0]) == ""


@pytest.mark.parametrize("raw,height", [(10, 36), (200, 64), ("x", 47), (float("nan"), 47), (52.6, 52)])
def test_height_is_clamped(raw, height):
    assert Settings(header_height=raw).normalized().header_height == height


@pytest.mark.parametrize("raw,opacity", [(0.0, 0.1), (2.0, 1.0), (float("nan"), None), (None, None), (0.4, 0.4)])
def test_opacity_is_clamped(raw, opacity):
    assert Settings(header_opacity=raw).normalized().header_opacity == opacity


@pytest.mark.parametrize("height", range(36, 65))
def test_height_rules_add_up(height):
    """Padding plus button height always gives exactly the requested bar."""
    top, bottom, bpad = headerbar._padding(height)
    button = 24 + 2 * bpad
    assert top >= 0 and bottom >= 0 and abs(top - bottom) <= 1
    assert top + bottom + button == height
    css = headerbar.gtk4_css(Settings(header_height=height), *both(Settings()))
    if height != 47:
        assert f"min-height: {height}px" in css and balanced(css)


def test_gnome_height_matches_libadwaita():
    # libadwaita 1.9: headerbar > windowhandle > box { padding: 6px 7px 7px 7px } around 34 px buttons
    assert headerbar._padding(47) == (6, 7, 5)


def test_slim_bars_slim_the_buttons():
    css = headerbar.gtk4_css(Settings(header_height=38), *both(Settings()))
    assert "padding-top: 3px; padding-bottom: 3px" in css
    assert ".default-decoration" in css   # title-only dialog bars are left out


def test_see_through_paints_a_header_band_per_scheme():
    s = Settings(header_opacity=0.3, header_height=44)
    css = headerbar.gtk4_css(s, *both(s))
    assert balanced(css)
    assert css.count("--lg-header-bg:") == 2
    assert "@media (prefers-color-scheme: dark)" in css and "@media (prefers-color-scheme: light)" in css
    assert "var(--lg-header-bg) 44px, var(--window-bg-color) 44px" in css
    assert ",0.300)" in css


def test_reduce_transparency_wins():
    s = Settings(header_opacity=0.2, reduce_transparency=True)
    assert headerbar.gtk4_css(s, *both(s)) == ""
    s = Settings(header_opacity=0.2, header_height=40, reduce_transparency=True)
    assert "--lg-header-bg" not in headerbar.gtk4_css(s, *both(s))


def test_targets_append_header_rules(fake_env):
    css4 = gtk_css(fake_env, "gtk4", header_height=56, header_opacity=0.5)
    assert css4.rstrip().endswith("}") and "min-height: 56px" in css4 and "--lg-header-bg" in css4
    css3 = gtk_css(fake_env, "gtk3", header_height=40, header_opacity=0.5)
    assert "min-height: 40px" in css3 and "headerbar, .titlebar, headerbar:backdrop" in css3
    assert "min-height: 56px" not in gtk_css(fake_env, "gtk4")


def test_old_settings_files_still_load(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({"frost": 0.3}))
    s = settings_mod.load(p)
    assert s.header_height == 47 and s.header_opacity is None
    settings_mod.save(Settings(header_height=40, header_opacity=0.25), p)
    s = settings_mod.load(p)
    assert (s.header_height, s.header_opacity) == (40, 0.25)


def test_ptyxis_titlebar_matches_header_glass():
    s = Settings(header_opacity=0.8)
    t = both(s)[0]
    c = headerbar.ptyxis_titlebar(s, t, 0.5)
    # bar over a 50% window lands on the 80% header: 1 - (1 - 0.8) / (1 - 0.5)
    assert c.a == pytest.approx(0.6)
    assert 1 - (1 - c.a) * (1 - 0.5) == pytest.approx(0.8)
    # never negative: a header clearer than the terminal window just shows the window glass
    assert headerbar.ptyxis_titlebar(Settings(header_opacity=0.2), t, 0.8).a == 0.0
    assert headerbar.ptyxis_titlebar(Settings(), t, 1.0).a == 0.0


def test_ptyxis_palette_carries_titlebar(fake_env):
    target = next(t for t in tt.TARGETS if t.id == "ptyxis")
    ctx = ctx_for(fake_env, header_opacity=0.9)
    pal = next(a for a in target.plan(ctx) if isinstance(a, WriteFile)).content
    assert pal.count("TitlebarBackground=#") == 2 and pal.count("TitlebarForeground=#") == 2
    for line in pal.splitlines():
        if line.startswith("TitlebarBackground="):
            assert len(line.split("=")[1]) == 9   # #rrggbbaa


def test_terminal_colors_are_opt_in(tmp_path):
    assert Settings().terminal_colors is False
    assert Settings(terminal_colors=1).normalized().terminal_colors is True


def test_clear_dark_header_keeps_white_text_readable():
    # A very clear dark header bar used to show a bright wallpaper almost as it is
    # (3.8:1 on orange). Its fill never drops below what keeps 5:1 under the window ceiling.
    s = Settings(header_opacity=0.1)
    dark, light = both(s)
    floor = headerbar.readable_alpha(dark)
    assert 0.2 < floor < dark.window.a
    assert headerbar.header_color(s, dark).a == floor
    # the user's own choice wins when it is already more solid
    assert headerbar.header_color(Settings(header_opacity=0.4), dark).a == 0.4
    # light glass has no ceiling, so its header is left as chosen
    assert headerbar.header_color(s, light).a == 0.1
    # and Ptyxis's bar lands on the same header alpha
    c = headerbar.ptyxis_titlebar(s, dark, 0.2)
    assert 1 - (1 - c.a) * (1 - 0.2) == pytest.approx(floor, abs=1e-3)


_HEADER_FILL = r"headerbar, \.titlebar, headerbar:backdrop, \.titlebar:backdrop \{ background-color: (rgba?\([^)]*\))"


def _kept_gtk3(env, theme: str, desktop_dark: bool, **kw):
    """(the header bar's fill, the tokens of the sheet) for a GTK 3 theme the user kept."""
    if theme == "Paper":            # a light theme, known by the colour of its windows
        (d := env.home / ".themes/Paper/gtk-3.0").mkdir(parents=True, exist_ok=True)
        (d / "gtk.css").write_text("@define-color theme_bg_color #fafafa;")
    env.gs[("org.gnome.desktop.interface", None)]["gtk-theme"] = f"'{theme}'"
    s = Settings(scheme="dark" if desktop_dark else "light", **kw)
    d, l = both(s)
    ctx = Context(settings=s, tokens=d if desktop_dark else l, dark=d, light=l, env=env)
    css = next(a for a in tg.Gtk3().plan(ctx) if isinstance(a, WriteFile)).content
    m = re.search(_HEADER_FILL, written_out(css, LIGHT_HALF))
    assert m, "no see-through rule for the header bar"
    r, g, b, *a = (float(n) for n in re.findall(r"[\d.]+", m[1]))
    dark = tg.kept_theme_is_dark(env)
    return Color(r / 255, g / 255, b / 255, a[0] if a else 1.0), (d if (desktop_dark if dark is None else dark) else l)


def _over(c: Color, glass: Color) -> Color:
    return Color(*(f * c.a + g * (1 - c.a) for f, g in zip((c.r, c.g, c.b), (glass.r, glass.g, glass.b))), 1.0)


@pytest.mark.parametrize("theme,desktop_dark,glass", [
    # a dark theme kept on a light desktop: white title, light glass, at worst a white wallpaper
    ("Orchis-Dark", False, Color(1.0, 1.0, 1.0)),
    # a light theme kept on a dark desktop: dark title, the dark glass of a dark wallpaper
    ("Paper", True, Color(0.12, 0.12, 0.13)),
])
@pytest.mark.parametrize("frost", (0.0, 0.4, 1.0))
@pytest.mark.parametrize("chosen", (0.1, 0.5))
def test_gtk3_header_bar_of_a_kept_theme_unlike_the_desktop_stays_readable(fake_env, theme, desktop_dark, glass,
                                                                         frost, chosen):
    """A see-through header bar took the sheet's colour at the chosen strength, with a floor
    worked out for glass as dark as the sheet. With Orchis-Dark kept on a light desktop that
    was a 29 % dark bar with a white title over light glass (1.7:1), with a light theme on a
    dark desktop a 10 % light bar with a dark title over dark glass (1.4:1)."""
    fill, sheet = _kept_gtk3(fake_env, theme, desktop_dark, frost=frost, header_opacity=chosen)
    assert sheet.fg.contrast(_over(fill, glass)) >= 4.5
    # no clearer than the window under it, which has its own floor for this (0.82 dark on light)
    body = gtk3.named_colors(sheet, sheet.dark and not desktop_dark)["window_bg_color"].a
    assert fill.a == pytest.approx(max(chosen, body), abs=1e-3)


@pytest.mark.parametrize("theme,desktop_dark", [("Orchis-Dark", False), ("Paper", True)])
def test_gtk3_header_bar_of_a_kept_theme_unlike_the_desktop_can_still_be_more_solid(fake_env, theme, desktop_dark):
    fill, _sheet = _kept_gtk3(fake_env, theme, desktop_dark, header_opacity=1.0)
    assert fill.a == 1.0


@pytest.mark.parametrize("theme,desktop_dark", [("Orchis-Dark", True), ("Adwaita", False), ("Adwaita", True),
                                                ("Missing", True), ("Missing", False)])
def test_gtk3_header_bar_keeps_the_chosen_see_through_when_the_theme_is_like_the_desktop(fake_env, theme, desktop_dark):
    """Orchis-Dark on a dark desktop, GTK's own theme on either, and a theme nothing is known
    about (its sheet follows the desktop): the bar is as see-through as chosen, as before."""
    s = Settings(header_opacity=0.1)
    d, l = both(s)
    fill, _sheet = _kept_gtk3(fake_env, theme, desktop_dark, header_opacity=0.1)
    assert fill.a == pytest.approx(headerbar.header_alpha(s.normalized(), d if desktop_dark else l), abs=1e-3)
    assert fill.a < (d if desktop_dark else l).window.a


def test_gtk3_header_bar_floor_is_only_for_the_see_through_rule():
    """Height alone writes no colour rule, whatever floor is passed."""
    s = Settings(header_height=40)
    assert "background-color" not in headerbar.gtk3_css(s, both(s)[0], 0.82)
    assert headerbar.gtk3_css(Settings(), both(Settings())[0], 0.82) == ""
