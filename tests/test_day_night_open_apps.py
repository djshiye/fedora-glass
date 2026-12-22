"""Day and night looks in apps that are open when GNOME switches: the files that hold both
styles (GTK 4, Discord, Firefox ...) carry each style's own look already."""

from __future__ import annotations

import dataclasses
import re

import pytest

from fedoraglass import __main__ as cli
from fedoraglass import looks, palette
from fedoraglass.engine import Engine
from fedoraglass.render import apps as ra
from fedoraglass.render import buttons, gtk3, gtk4, headerbar
from fedoraglass.settings import Settings
from fedoraglass.targets import gtk as tg
from fedoraglass.targets import terminal as tt

IFACE = ("org.gnome.desktop.interface", None)
DAY = Settings(tint="#ff0000", tint_strength=0.6, frost=0.2, accent="red")
NIGHT = Settings(tint="#0000ff", tint_strength=0.6, frost=0.9, accent="green")


def _desktop(env, dark: bool, day: Settings = DAY, night: Settings = NIGHT, **mine) -> Settings:
    """Both looks saved and picked, and the look of the style shown now on the desktop."""
    env.gs.setdefault(IFACE, {})["color-scheme"] = "'prefer-dark'" if dark else "'default'"
    lib = looks.Library(looks.looks_dir())
    picks = {"look_for_light": lib.save("Day", day), "look_for_dark": lib.save("Night", night)}
    return dataclasses.replace(night if dark else day, **picks, **mine)


def _context(env, s):
    return Engine(env, []).context(s)


def _gtk_css(ctx) -> str:
    return next(a.content for a in tg.Gtk4().plan(ctx) if a.path.name == "gtk.css")


def _scheme_blocks(css: str, name: str) -> str:
    """Everything in the file's @media blocks for one style."""
    return "".join(b.split("\n}\n", 1)[0] for b in css.split(f"@media (prefers-color-scheme: {name}) {{")[1:])


@pytest.mark.parametrize("dark", [False, True])
def test_gtk4_holds_each_styles_own_look(fake_env, dark):
    ctx = _context(fake_env, _desktop(fake_env, dark))
    css = _gtk_css(ctx)
    assert gtk4.scheme_vars(palette.build(NIGHT, dark=True)) in _scheme_blocks(css, "dark")
    assert gtk4.scheme_vars(palette.build(DAY, dark=False)) in _scheme_blocks(css, "light")
    # The style shown keeps today's settings and tokens.
    shown = NIGHT if dark else DAY
    assert ctx.settings.tint == shown.tint and ctx.tokens == palette.build(shown, dark=dark)


def test_the_corner_radius_stays_that_of_the_look_shown(fake_env):
    day = dataclasses.replace(DAY, radius=4)
    ctx = _context(fake_env, _desktop(fake_env, False, day, dataclasses.replace(NIGHT, radius=24)))
    shown, night = palette.build(day, dark=False), ctx.dark
    assert night.window_radius == 24
    assert gtk4.rules(shown) in _gtk_css(ctx) and gtk4.rules(night) not in _gtk_css(ctx)
    for render in (ra.discord_css, ra.obsidian_css):
        css = render(*ctx.switching(), shown=ctx.tokens)
        assert css == render(*ctx.switching(), shown=shown) != render(*ctx.switching())


def test_the_header_bars_see_through_differs_by_style_and_the_height_does_not(fake_env):
    night = dataclasses.replace(NIGHT, header_height=60, header_opacity=0.5)
    ctx = _context(fake_env, _desktop(fake_env, False, dataclasses.replace(DAY, header_height=40), night))
    css = _gtk_css(ctx)
    bar = headerbar.header_color(night, ctx.dark)
    assert f"--lg-header-bg: {bar.css};" in _scheme_blocks(css, "dark")
    # The day look leaves the bar alone: the plain window glass there.
    assert f"--lg-header-bg: {ctx.light.window.css};" in _scheme_blocks(css, "light")
    assert "min-height: 40px" in css and "min-height: 60px" not in css


def test_no_looks_picked_is_byte_for_byte_one_look(fake_env):
    s = dataclasses.replace(DAY, header_opacity=0.4, header_height=52)
    ctx = _context(fake_env, s)
    dark, light = palette.build(s, dark=True), palette.build(s, dark=False)
    assert (ctx.dark, ctx.light) == (dark, light)
    assert _gtk_css(ctx) == (gtk4.render(dark, light) + headerbar.gtk4_css(s, dark, light)
                             + headerbar.ssd_frame_css(s) + headerbar.window_buttons_css(s))
    assert ra.discord_css(dark, light, shown=ctx.tokens) == ra.discord_css(dark, light)
    assert ra.obsidian_css(dark, light, shown=ctx.tokens) == ra.obsidian_css(dark, light)


@pytest.mark.parametrize("damage", ["gone", "junk"])
def test_a_look_that_cant_be_read_leaves_the_one_look(fake_env, damage):
    s = _desktop(fake_env, False)
    night = looks.looks_dir() / f"{s.look_for_dark}.json"
    night.unlink() if damage == "gone" else night.write_bytes(b"\x00{not a look")
    ctx = _context(fake_env, s)
    assert ctx.dark == palette.build(s, dark=True)


def test_an_error_while_reading_a_look_never_stops_apply(fake_env, monkeypatch):
    s = _desktop(fake_env, False)

    def broken(self, look_id):
        raise RuntimeError("boom")
    monkeypatch.setattr(looks.Library, "get", broken)
    assert _context(fake_env, s).dark == palette.build(s, dark=True)


def test_a_fixed_style_uses_one_look(fake_env):
    s = _desktop(fake_env, False, scheme="dark")
    ctx = _context(fake_env, s)
    assert ctx.dark == palette.build(s, dark=True) and ctx.switching() == (ctx.tokens, ctx.tokens)


@pytest.mark.parametrize("dark", [False, True])
def test_high_contrast_holds_for_both_looks(fake_env, monkeypatch, dark):
    s = _desktop(fake_env, dark)
    monkeypatch.setattr(type(fake_env), "high_contrast", lambda self: True)
    ctx = _context(fake_env, s)
    for t in (ctx.dark, ctx.light):
        assert t.window.a == pytest.approx(0.97) and t.blur_radius == 0
        # A line all round every button, whatever style is picked.
        assert buttons.of(t).style == "flat" and buttons.of(t).edge == t.outline and t.outline.a >= 0.4
    assert all(x.reduce_transparency for x in ctx.switching_settings())


def test_high_contrast_has_clear_outlines_with_transparency_off_too(fake_env, monkeypatch):
    s = dataclasses.replace(_desktop(fake_env, True), reduce_transparency=True, button_style="flat")
    assert buttons.of(_context(fake_env, s).dark).edge.a == 0
    monkeypatch.setattr(type(fake_env), "high_contrast", lambda self: True)
    assert buttons.of(_context(fake_env, s).dark).edge.a >= 0.4


def test_discord_obsidian_and_firefox_hold_each_styles_own_look(fake_env):
    ctx = _context(fake_env, _desktop(fake_env, False))
    dark, light = palette.build(NIGHT, dark=True), palette.build(DAY, dark=False)
    discord = ra.discord_css(*ctx.switching(), shown=ctx.tokens)
    assert f".theme-dark {{\n{ra._discord_vars(dark)}\n}}" in discord
    assert f".theme-light {{\n{ra._discord_vars(light)}\n}}" in discord
    obsidian = ra.obsidian_css(*ctx.switching(), shown=ctx.tokens)
    assert ra._obsidian_vars(dark) in obsidian and ra._obsidian_vars(light) in obsidian
    # The hue differs between the looks, so each style names its own.
    assert re.search(rf"\.theme-dark \{{[^}}]*--accent-h: {ra._hsl_h(dark.accent)};", obsidian)
    assert re.search(rf"\.theme-light \{{[^}}]*--accent-h: {ra._hsl_h(light.accent)};", obsidian)
    for render in (ra.firefox_chrome_css, ra.firefox_content_css):
        assert render(*ctx.switching()) == render(dark, light)


def test_ptyxis_titlebars_follow_each_styles_own_look(fake_env):
    night = dataclasses.replace(NIGHT, header_opacity=0.8)
    ctx = _context(fake_env, _desktop(fake_env, False, night=night))
    bars = tt.Ptyxis()._titlebars(ctx, 0.5)
    assert bars["dark"] == headerbar.ptyxis_titlebar(night, palette.build(night, dark=True), 0.5)
    assert bars["light"] == headerbar.ptyxis_titlebar(DAY, palette.build(DAY, dark=False), 0.5)


def test_a_kept_dark_gtk3_theme_keeps_the_look_shown(fake_env, monkeypatch):
    """GTK 3 has one style in its file: a dark theme on the light desktop gets the day look."""
    ctx = _context(fake_env, _desktop(fake_env, False))
    monkeypatch.setattr(tg, "find_adw_gtk3", lambda env: None)
    fake_env.gs[IFACE]["gtk-theme"] = "'Orchis-Dark'"
    css = next(a.content for a in tg.Gtk3().plan(ctx) if a.path.name == "gtk.css")
    assert css.startswith(gtk3.render(palette.build(DAY, dark=True), True))


def test_the_switch_rewrites_nothing_in_gtk4_when_the_looks_differ_only_in_colours(fake_env):
    day = Settings(tint="#ff0000", accent="red", tint_strength=0.6)
    night = Settings(tint="#0000ff", accent="green", tint_strength=0.3)
    s = _desktop(fake_env, False, day, night)
    before = _gtk_css(_context(fake_env, s))
    fake_env.gs[IFACE]["color-scheme"] = "'prefer-dark'"
    watcher = cli.Watcher(Engine(fake_env, []))
    after = watcher.day_night(s)
    assert after is not None and after.tint == night.tint
    assert _gtk_css(_context(fake_env, after)) == before
