"""GNOME Shell targets: CSS renderer, the glass extension, extension settings."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from everglass import palette
from everglass.color import BLACK, WHITE, Color
from everglass.engine import Engine
from everglass.render import glass as rg
from everglass.render import shell as rs
from everglass.render.kvantum import over
from everglass.settings import Settings, apply_preset
from everglass.targets import shell as ts
from everglass.targets.base import GReset, GSet, ListEdit, WriteFile

GRID = [(f, d) for f in (0.0, 0.5, 1.0) for d in (True, False)]

def tokens(frost: float, dark: bool, **kw):
    return palette.build(Settings(frost=frost, **kw), dark=dark)


# ---- CSS ---------------------------------------------------------------------------------
@pytest.mark.parametrize("frost,dark", GRID)
def test_css_renders_cleanly(frost, dark):
    css = rs.render_css(tokens(frost, dark))
    assert css.count("{") == css.count("}") > 100
    assert f"gnome-shell-{'dark' if dark else 'light'}.css" in css.splitlines()[4]
    for bad in ("None", "$", "nan", "inf"):
        assert bad not in css
    # every colour we emit is a valid CSS colour
    for m in re.finditer(r"rgba\(([^)]*)\)", css):
        r, g, b, a = (float(x) for x in m.group(1).split(","))
        assert 0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255 and 0 <= a <= 1


@pytest.mark.parametrize("frost,dark", GRID)
def test_a_border_has_one_colour_all_round(frost, dark):
    """With a lighter top (up to 1.7.20), St drew the straight sides of a card or a dialog in that
    colour and its lower corners in the other: a line that broke off at both, plain to see."""
    css = rs.render_css(tokens(frost, dark))
    assert not re.findall(r"border-(?:top|right|bottom|left)-color", css)


@pytest.mark.parametrize("frost,dark", GRID)
def test_css_never_asks_for_multiple_shadows(frost, dark):
    """St draws one box-shadow per node; a comma-separated list would be dropped."""
    css = rs.render_css(tokens(frost, dark))
    for m in re.finditer(r"box-shadow:([^;}]*)", css):
        depth, value = 0, m.group(1)
        for ch in value:
            depth += ch == "("
            depth -= ch == ")"
            assert not (ch == "," and depth == 0), value


GLASS_SURFACES = (".popup-menu-content", ".quick-settings", ".notification-banner", ".osd-window",
                  ".switcher-list", ".arcmenu-menu .popup-menu-content",
                  ".spawn-menu-popup .popup-menu-content", ".spawn-context-menu .popup-menu-content")


# How strong a wallpaper's colour is once the glass has lightened itself to its floor: grey, and
# GNOME's own blue, green, purple, orange and brown.
HUES = ("#808080", "#1a5fb4", "#26a269", "#613583", "#c64600", "#63452c")


@pytest.mark.parametrize("preset", ["Liquid", "Clear", "Balanced", "Frosted"])
def test_clear_light_glass_has_a_brightness_floor(fake_env, preset):
    """Light glass carries dark text: over a vivid or dark wallpaper it lightens itself up to a floor
    at which even the small print on it reads: weekdays had 3.3:1 over GNOME's blue wallpaper. Under
    the print lie the theme's veil and, over the glass, the menu's own shadow."""
    s = apply_preset(Settings(), preset)
    t = palette.build(s, dark=False)
    cfg = rg.config(s, t)
    css = rs.values(t)
    dim, hint = rs.small_print(t)
    assert (css["fg_dim"], css["fg_hint"]) == (dim.css, hint.css)
    for name in ("panel", "calendar", "quicksettings", "arcmenu"):
        look = cfg["parts"][name]["look"]
        floor, veil = look["floor"], Color(*look["veil"])
        assert 0 < floor < 0.9
        for hue in map(Color.hex, HUES):
            glass = hue
            while glass.luminance() < floor:
                glass = glass.mix(WHITE, 0.01)
            paper = over(veil, over(BLACK.with_alpha(look.get("shade", 0.0)), glass))
            for ink in (t.fg, dim, hint):
                assert over(ink, paper).contrast(paper) >= 5.2, (name, hue.hex6, ink.css)
    assert cfg["menus"]["look"]["floor"] == cfg["parts"]["quicksettings"]["look"]["floor"]
    # dark glass gets a ceiling instead, and no floor
    dark = rg.config(s, context(fake_env, dark=True).tokens)
    assert all("floor" not in dark["parts"][n]["look"] for n in ("panel", "calendar"))


@pytest.mark.parametrize("dark", [True, False])
def test_glass_surfaces_keep_their_css_shadow_tight(dark):
    """St cuts a wide box-shadow blur off sharply (a hard line on a smooth wallpaper,
    seen above ArcMenu). The glass pane draws the wide soft shadow, so the CSS one on a
    glass surface stays within 6 px blur and 2 px offset."""
    css = re.sub(r"/\*.*?\*/", "", rs.render_css(tokens(0.5, dark)), flags=re.S)
    seen = set()
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        sels = {x.strip() for x in m.group(1).split(",")}
        hit = sels & set(GLASS_SURFACES)
        sh = re.search(r"box-shadow:\s*(?!inset)(-?\d+)(?:px)?\s+(-?\d+)(?:px)?\s+(\d+)px", m.group(2))
        if hit and sh:
            seen |= hit
            assert int(sh.group(2)) <= 2 and int(sh.group(3)) <= 6, f"{hit}: {sh.group(0)}"
    assert {".popup-menu-content", ".quick-settings", ".notification-banner"} <= seen


def test_css_uses_token_colours_and_radius():
    t = tokens(0.3, True, radius=22)
    css = rs.render_css(t)
    assert rs.surfaces(t)["popover"].css in css
    assert t.accent.css in css
    assert f"border-radius: {rs.radii(t)['r_m']}px" in css
    assert "border-radius: 20px" in css  # the m step of a 22 px base: 16 * 22 / 18


def test_shell_surfaces_are_thinner_than_tokens_only_when_blur_is_real():
    t = tokens(0.0, True)
    assert rs.surfaces(t)["popover"].a < t.popover.a
    solid = palette.build(Settings(frost=0, reduce_transparency=True), dark=True)
    assert rs.surfaces(solid)["popover"].a == solid.popover.a


def test_extension_rules_outrank_extension_stylesheets():
    css = rs.render_css(tokens(0.5, True))
    for sel in ("#uiGroup .popup-menu-content.wg-menu", "#uiGroup #dashtopanelScrollview .overview-tile:hover .dtp-container"):
        assert sel in css
    # core theme rules are not boosted
    assert "\n.popup-menu-content, .candidate-popup-content {" in css


@pytest.mark.parametrize("frost,dark", GRID)
def test_extension_stylesheet_carries_the_popup_rules_behind_ui_group(frost, dark):
    """GNOME ranks extension stylesheets above the Shell theme, so Just Perfection's theme
    painted Alt+Tab and the volume pop-up near-black over the glass (1.5.2). The glass
    extension's own stylesheet repeats those rules, where #uiGroup outranks it."""
    t = tokens(frost, dark)
    css = rs.render_extension_css(t)
    assert css.count("{") == css.count("}") > 5
    assert "$" not in css
    rules = re.findall(r"([^{}]+)\{", re.sub(r"/\*.*?\*/", "", css, flags=re.S))
    sels = [s.strip() for r in rules for s in r.split(",")]
    assert sels and all(s.startswith("#uiGroup ") for s in sels), sels
    for sel in ("#uiGroup .switcher-list", "#uiGroup .osd-window", "#uiGroup .switcher-list .item-box:selected"):
        assert sel in sels
    # The same fill as the theme gives them (thin, so the glass shows).
    theme = rs.render_css(t)
    fill = re.search(r"\n\.switcher-list \{[^}]*background-color: ([^;]+);", theme).group(1)
    assert f"background-color: {fill};" in css


@pytest.mark.parametrize("frost,dark", GRID)
def test_paused_stylesheet_makes_the_theme_surfaces_solid_in_its_own_colours(frost, dark):
    """Paused from Quick Settings or in safe mode, the glass under the panel, menus and pop-ups
    is gone but the theme still painted them about 30 % see-through: text behind showed sharp
    through them. The paused sheet gives them the theme's own colours, light or dark, nearly
    solid, each selector behind #uiGroup so other extensions' sheets do not win."""
    t = tokens(frost, dark)
    css = rs.render_paused_css(t)
    assert css.count("{") == css.count("}") >= 8 and "$" not in css
    rules = dict(re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", css, flags=re.S)))
    sels = {s.strip(): body for r, body in rules.items() for s in r.split(",")}
    assert all(s.startswith("#uiGroup ") for s in sels), sels
    surf = rs.surfaces(t)
    want = {"#panel": surf["chrome"], ".quick-settings": surf["popover"], ".popup-menu-content": surf["popover"],
            ".switcher-list": surf["osd"], ".osd-window": surf["osd"], ".modal-dialog": surf["dialog"]}
    for sel, color in want.items():
        body = sels[f"#uiGroup {sel}"]
        fill = re.search(r"background-color: ([^;!]+)", body).group(1).strip()
        # A surface the theme paints near solid already (full frost, light) stays as it is.
        assert fill == (color if color.a >= rs.PAUSED_ALPHA else color.with_alpha(rs.PAUSED_ALPHA)).css, (sel, fill)
        if frost == 0.5:
            assert color.a < 0.9, "the theme paints it see-through, which is the point"
    assert "!important" in sels["#uiGroup #panel"], "the theme's own #panel rule is !important"
    assert "transparent" in sels["#uiGroup #panel:overview"]
    # Every fill is nearly solid, but the snap preview: it marks where a dragged window will
    # go, over the windows there, so it is a half see-through tinted box (as GNOME's own).
    tile = sels.pop("#uiGroup .tile-preview")
    sels.pop("#uiGroup .tile-preview.everglass-tile")
    assert re.search(r"background-color: rgba\(\d+,\d+,\d+,0\.350\)", tile)
    for body in sels.values():
        for m in re.finditer(r"rgba\(\d+,\d+,\d+,([\d.]+)\)", body):
            assert float(m.group(1)) >= rs.PAUSED_ALPHA


_PREVIEW_RULE = (r"#uiGroup #preview-menu #dashtopanelPreviewScrollview \{\s*background-color: ([^;]+);"
                 r"\s*border-radius: (\d+)px; \}")


@pytest.mark.parametrize("frost,dark", GRID)
@pytest.mark.parametrize("panel", ({"panel_style": "floating"}, {"panel_style": "docked"},
                                   {"panel_style": "floating", "radius": 0}, {"panel_style": "floating", "radius": 40}))
def test_paused_stylesheet_makes_dash_to_panels_window_previews_solid(frost, dark, panel):
    """Dash to Panel paints the box of its window previews itself, as an inline style no sheet
    can beat, in the panel's colour and as see-through as a menu. While the glass is paused
    nothing blurs the windows under it, and they showed sharp through the previews. The scroll
    view that fills the box has no style of its own: it takes the solid fill, with the box's
    corners."""
    t = palette.build(Settings(frost=frost, **panel), dark=dark)
    m = re.search(_PREVIEW_RULE, rs.render_paused_css(t))
    assert m, "no rule for the window previews"
    chrome = rs.surfaces(t)["chrome"]
    assert m[1] == (chrome if chrome.a >= rs.PAUSED_ALPHA else chrome.with_alpha(rs.PAUSED_ALPHA)).css
    # It is the colour Dash to Panel paints there, which Apply sets as see-through as a menu.
    values = rs.dtp_values(t)
    assert values["trans-bg-color"] == f"'{chrome.hex6}'" and values["preview-use-custom-opacity"] == "true"
    if frost == 0.5:
        assert int(values["preview-custom-opacity"]) < 90, "the previews are see-through, which is the point"
    # The corners of the box. With a radius set for the whole panel, Dash to Panel's own sheet
    # rounds the box by it (#uiGroup.br20 #preview-menu: steps of 4 px, !important); with none,
    # the theme's rule for the box does.
    step = int(values["global-border-radius"])
    theme = re.search(r"#preview-menu \{\s*border-radius: (\d+)px", rs.render_css(t))
    assert int(m[2]) == (step * 4 if step else int(theme[1]))
    if panel == {"panel_style": "docked"}:
        assert step == 0
    if panel == {"panel_style": "floating"}:
        assert step > 0


def test_paused_stylesheet_leaves_the_previews_alone_when_dash_to_panels_part_is_off():
    """With the Dash to Panel part off, Apply never made the previews see-through, and their
    colour is the user's own: no fill of ours goes over it."""
    s = Settings(targets={"dash-to-panel": False})
    t = palette.build(s, dark=True)
    assert not re.search(_PREVIEW_RULE, rs.render_paused_css(t, dash_to_panel=False))
    assert not re.search(_PREVIEW_RULE, rg.config(s, t)["pausedCss"])
    assert re.search(_PREVIEW_RULE, rg.config(Settings(), palette.build(Settings(), dark=True))["pausedCss"])


def test_paused_stylesheet_follows_light_and_dark():
    dark, light = rs.render_paused_css(tokens(0.5, True)), rs.render_paused_css(tokens(0.5, False))
    assert dark != light
    panel = lambda css: re.search(r"#uiGroup #panel \{\s*background-color: rgba\((\d+),", css).group(1)
    assert int(panel(dark)) < 128 < int(panel(light))


def test_glass_target_sends_the_popup_stylesheet_in_the_config(fake_env):
    """The pop-up rules go in shell-glass.json, never as the extension's stylesheet.css:
    GNOME re-reads that file whenever the theme reloads, so Restore original deleting it
    left the Shell logging errors."""
    acts = ts.GlassEffects().plan(context(fake_env))
    d = fake_env.data / "gnome-shell/extensions" / rg.UUID
    writes = {a.path: a.content for a in acts if isinstance(a, WriteFile)}
    assert d / "stylesheet.css" not in writes
    assert "popupstyle.js" in {p.name for p in writes}
    cfg = json.loads(writes[ts.GlassEffects().config_path(fake_env)])
    assert "#uiGroup .switcher-list" in cfg["popupCss"]
    assert len(cfg["popupCss"].encode()) < 16 * 1024   # popupstyle.js refuses anything bigger
    # And the solid sheet for a paused glass, with the same limits (config.js cleanPopupCss).
    assert "#uiGroup .quick-settings" in cfg["pausedCss"]
    assert len(cfg["pausedCss"].encode()) < 16 * 1024 and not re.search(r"@|url\s*\(|\\\\", cfg["pausedCss"])
    assert cfg["pausedAlpha"] == rs.PAUSED_ALPHA
    assert "paused.js" in {p.name for p in writes}


def test_frost_changes_the_css():
    assert rs.render_css(tokens(0, True)) != rs.render_css(tokens(1, True))
    assert rs.render_css(tokens(0.5, True)) != rs.render_css(tokens(0.5, False))


# Extensions Apply never switches on itself: installed here means installed and switched on,
# as on a real desktop that uses them (one only installed counts as not there, see Env.extension_on).
THEIRS = (ts.DASH_TO_PANEL, ts.ACTIONBAR, ts.ARCMENU, ts.SPAWN, ts.JUST_PERFECTION)


def install(env, *uuids, refraction=True, on=True):
    for u in uuids:
        d = env.data / "gnome-shell/extensions" / u
        d.mkdir(parents=True, exist_ok=True)
        (d / "metadata.json").write_text("{}")
        if u == ts.BLUR and refraction:
            (d / "effects/refraction").mkdir(parents=True)
        if on and u in THEIRS:
            switch_on(env, u)


def switch_on(env, *uuids):
    from everglass.engine import format_strv, parse_strv
    gs = env.gs.setdefault(("org.gnome.shell", None), {})
    have = parse_strv(gs.get("enabled-extensions"))
    gs["enabled-extensions"] = format_strv(have + [u for u in uuids if u not in have])


def context(env, frost=0.5, dark=True, **kw):
    e = Engine(env, ts.TARGETS)
    return e.context(Settings(frost=frost, scheme="dark" if dark else "light", **kw))


def test_targets_order_and_ids():
    assert [t.id for t in ts.TARGETS] == ["shell", "glass", "dash-to-panel", "actionbar", "arcmenu", "spawn"]
    assert [t.group for t in ts.TARGETS] == ["Desktop", "Desktop", "Panel", "Panel", "Panel", "Panel"]


def test_detect_needs_the_extension(fake_env):
    for t in ts.TARGETS:
        assert t.detect(fake_env).available == (t.id == "glass")   # ours ships with Everglass
    install(fake_env, ts.USER_THEME, ts.BLUR, ts.DASH_TO_PANEL, ts.ACTIONBAR, ts.ARCMENU, ts.SPAWN)
    for t in ts.TARGETS:
        assert t.detect(fake_env).available


def test_spawn_and_arcmenu_are_detected_on_their_own(fake_env):
    install(fake_env, ts.SPAWN)
    assert ts.Spawn().detect(fake_env).available
    arc = ts.ArcMenu().detect(fake_env)
    assert not arc.available and "gnome-shell-extension-arcmenu" in arc.detail
    (fake_env.data / "gnome-shell/extensions" / ts.SPAWN / "metadata.json").unlink()
    gone = ts.Spawn().detect(fake_env)
    assert not gone.available and "gnome-shell-extension-spawn" in gone.detail


def test_shell_target_writes_theme_and_enables_user_themes(fake_env):
    install(fake_env, ts.USER_THEME)
    fake_env.gs[("org.gnome.shell", None)] = {
        "enabled-extensions": "['arcmenu@arcmenu.com']",
        "disabled-extensions": f"['{ts.USER_THEME}', 'other@x']",
    }
    acts = ts.GnomeShell().plan(context(fake_env))
    write = next(a for a in acts if isinstance(a, WriteFile))
    assert write.path == fake_env.data / "themes/Everglass/gnome-shell/gnome-shell.css"
    sets = {(a.schema, a.key): a.value for a in acts if isinstance(a, GSet)}
    edits = {(a.schema, a.key): (a.add, a.remove) for a in acts if isinstance(a, ListEdit)}
    assert edits[("org.gnome.shell", "enabled-extensions")] == ((ts.USER_THEME,), ())
    assert edits[("org.gnome.shell", "disabled-extensions")] == ((), (ts.USER_THEME,))
    assert sets[("org.gnome.shell.extensions.user-theme", "name")] == "'Everglass'"
    # Through the engine: only our item is added/removed, and revert undoes only that.
    gs = fake_env.gs[("org.gnome.shell", None)]
    Engine(fake_env, [ts.GnomeShell()]).apply(Settings())
    assert gs["enabled-extensions"] == f"['arcmenu@arcmenu.com', '{ts.USER_THEME}']"
    assert gs["disabled-extensions"] == "['other@x']"
    gs["enabled-extensions"] = f"['arcmenu@arcmenu.com', '{ts.USER_THEME}', 'later@x']"   # user enables one more
    Engine(fake_env, [ts.GnomeShell()]).revert()
    assert gs["enabled-extensions"] == "['arcmenu@arcmenu.com', 'later@x']"
    assert gs["disabled-extensions"] == f"['other@x', '{ts.USER_THEME}']"


def test_shell_target_leaves_extension_lists_alone_when_already_enabled(fake_env):
    install(fake_env, ts.USER_THEME)
    fake_env.gs[("org.gnome.shell", None)] = {"enabled-extensions": f"['{ts.USER_THEME}']", "disabled-extensions": "@as []"}
    Engine(fake_env, [ts.GnomeShell()]).apply(Settings())
    assert fake_env.gs[("org.gnome.shell", None)] == {"enabled-extensions": f"['{ts.USER_THEME}']",
                                                     "disabled-extensions": "@as []"}
    Engine(fake_env, [ts.GnomeShell()]).revert()
    assert fake_env.gs[("org.gnome.shell", None)]["enabled-extensions"] == f"['{ts.USER_THEME}']"


def test_shell_target_bounces_the_theme_name_only_when_css_changed(fake_env):
    install(fake_env, ts.USER_THEME)
    schema = ("org.gnome.shell.extensions.user-theme", None)
    fake_env.gs[schema] = {"name": "'Everglass'"}
    target, ctx = ts.GnomeShell(), context(fake_env)
    names = lambda: [a.value for a in target.plan(ctx) if isinstance(a, GSet) and a.key == "name"]  # noqa: E731
    assert names() == ["''", "'Everglass'"]       # new CSS: bounce so User Themes reloads it
    path = target.css_path(fake_env)
    path.parent.mkdir(parents=True)
    path.write_text(rs.render_css(ctx.tokens))
    assert names() == ["'Everglass'"]             # same CSS: nothing to reload


def test_glass_target_installs_extension_and_config(fake_env):
    acts = ts.GlassEffects().plan(context(fake_env, frost=0.0))
    d = fake_env.data / "gnome-shell/extensions" / rg.UUID
    writes = {a.path: a.content for a in acts if isinstance(a, WriteFile)}
    for name in rg.FILES:
        assert d / name in writes
    meta = json.loads(writes[d / "metadata.json"])
    assert meta["uuid"] == rg.UUID and "50" in meta["shell-version"]
    cfg = json.loads(writes[fake_env.config / "liquid-glass/shell-glass.json"])
    assert cfg["panel"]["enabled"] and cfg["menus"]["behind"] == "windows"
    assert cfg["look"]["bend"] > 0 and cfg["look"]["refraction"] > 0
    edits = {(a.schema, a.key): (a.add, a.remove) for a in acts if isinstance(a, ListEdit)}
    assert edits[("org.gnome.shell", "enabled-extensions")] == ((rg.UUID,), ())
    # Without Blur my Shell there is nothing of it to switch off.
    assert not [a for a in acts if isinstance(a, GSet)]


def blur_my_shell_keys(env):
    """The "blur" switches of Blur my Shell's parts that overlap our glass, as Blur my Shell
    77 has them (Dash to Panel's part has only blur-original-panel)."""
    for part in ts.GlassEffects.BLUR_OVERLAP:
        keys = {"blur-original-panel": "true"} if part == "dash-to-panel" else {"blur": "true"}
        env.gs.setdefault((f"{ts.GlassEffects.BLUR_SCHEMA}.{part}", None), {}).update(keys)


def test_glass_target_switches_off_overlapping_blur_my_shell_parts(fake_env):
    install(fake_env, ts.BLUR)
    blur_my_shell_keys(fake_env)
    acts = ts.GlassEffects().plan(context(fake_env))
    offs = {a.schema.rsplit(".", 1)[1] for a in acts if isinstance(a, GSet) and a.key == "blur" and a.value == "false"}
    assert {"panel", "popup", "overview", "applications"} <= offs


def test_glass_config_follows_frost_and_settings(fake_env):
    liquid = rg.config(Settings(frost=0.0), context(fake_env, frost=0.0).tokens)
    frosted = rg.config(Settings(frost=1.0), context(fake_env, frost=1.0).tokens)
    assert liquid["look"]["bend"] > frosted["look"]["bend"]
    assert liquid["look"]["blur"] < frosted["look"]["blur"]
    assert liquid["look"]["dispersion"] > frosted["look"]["dispersion"]
    s = Settings(glass_panel=False, glass_see_windows=False, blur_app_windows=False)
    cfg = rg.config(s, context(fake_env, glass_panel=False, glass_see_windows=False, blur_app_windows=False).tokens)
    assert not cfg["panel"]["enabled"] and cfg["menus"]["behind"] == "wallpaper" and not cfg["windows"]["enabled"]
    calm = Settings(reduce_transparency=True)
    cfg = rg.config(calm, context(fake_env, reduce_transparency=True).tokens)
    assert not any(cfg[k]["enabled"] for k in ("panel", "menus", "windows", "overview"))
    assert "steam" in cfg["windows"]["skip"]


def test_window_glass_has_a_lens_and_no_bleed(fake_env):
    cfg = rg.config(Settings(), context(fake_env).tokens)
    win = cfg["windows"]
    assert win["behind"] == "windows"
    assert win["look"]["refraction"] > 0 and win["look"]["bend"] > 0 and win["look"]["highlight"] > 0
    assert win["look"]["bleed"] == 0 and win["terminalLook"]["bleed"] == 0
    # Windows get a narrower lens than the menus, and their own part controls drive it.
    assert win["look"]["refraction"] < cfg["parts"]["quicksettings"]["look"]["refraction"]
    s = Settings(parts={"windows": {"refraction": 0.0, "reflections": 0.0}, "terminal": {"reflections": 1.0}})
    own = rg.config(s, context(fake_env, parts=s.parts).tokens)["windows"]
    assert own["look"]["bend"] == 0 and own["look"]["highlight"] == 0
    assert own["terminalLook"]["highlight"] > win["terminalLook"]["highlight"]
    seen = rg.config(Settings(glass_see_windows=False), context(fake_env, glass_see_windows=False).tokens)
    assert seen["windows"]["behind"] == "wallpaper"


def test_content_views_let_a_little_glass_through():
    from everglass.render.gtk4 import view_color
    for dark in (True, False):
        for f in (0.0, 0.45, 1.0):
            t = palette.build(Settings(frost=f), dark=dark)
            layer = view_color(t)
            total = 1 - (1 - t.window.a) * (1 - layer.a)        # the view on the window background
            assert total == pytest.approx(t.view.a, abs=2e-3) and 0.85 <= total <= 0.94
    calm = palette.build(Settings(reduce_transparency=True), dark=True)
    assert 1 - (1 - calm.window.a) * (1 - view_color(calm).a) >= 0.97 - 1e-3


def test_dash_to_panel_floating_and_docked(fake_env):
    install(fake_env, ts.DASH_TO_PANEL)
    def values(style):
        acts = ts.DashToPanel().plan(context(fake_env, panel_style=style, panel_margin=10, radius=18))
        return {a.key: a.value for a in acts if isinstance(a, GSet)}
    floating, docked = values("floating"), values("docked")
    assert floating["panel-top-bottom-margins"] == floating["panel-side-margins"] == "10"
    assert floating["global-border-radius"] == "5"   # steps of 4 px: the l step, 24 px, caps at 5
    assert docked["panel-top-bottom-margins"] == docked["panel-side-margins"] == "0"
    assert docked["global-border-radius"] == "0"
    layout = ("panel-sizes", "panel-element-positions", "panel-positions", "dot-position", "appicon-margin")
    assert not set(floating) & set(layout)
    assert floating["trans-use-custom-bg"] == "true" and floating["trans-use-dynamic-opacity"] == "false"


def test_dash_to_panel_hover_colour_is_clear_while_the_highlight_glides(fake_env):
    install(fake_env, ts.DASH_TO_PANEL)
    def hover(glide):
        acts = ts.DashToPanel().plan(context(fake_env, hover_glide=glide))
        found = [a.value for a in acts if isinstance(a, GSet) and a.key == "highlight-appicon-hover-background-color"]
        assert len(found) == 1
        return found[0]
    assert hover(True) == "'rgba(0,0,0,0)'"
    assert hover(False) != "'rgba(0,0,0,0)'"


def test_dash_to_panel_keeps_its_own_hover_when_the_glass_part_is_off(fake_env):
    """The gliding highlight and the icons' hover motion are drawn by the glass extension.
    With "Everglass effects" switched off on the Apps page nothing draws them, but Dash to
    Panel's hover colour was still made clear and its own hover animation still switched off:
    a taskbar icon under the pointer showed nothing at all."""
    install(fake_env, ts.DASH_TO_PANEL)
    def plan(**kw):
        acts = ts.DashToPanel().plan(context(fake_env, hover_glide=True, motion_dtp_hover_off=True,
                                             motion={"hover": {"preset": "spring"}}, **kw))
        colour = [a.value for a in acts if isinstance(a, GSet) and a.key == "highlight-appicon-hover-background-color"]
        own = [a for a in acts if getattr(a, "key", "") == "animate-appicon-hover"]
        assert len(colour) == 1 and len(own) == 1
        return colour[0], own[0]
    colour, own = plan(targets={"glass": False})
    assert colour == f"'{context(fake_env).tokens.hover.css}'", "Dash to Panel's own hover tile, in the theme's colour"
    assert isinstance(own, GReset), "Dash to Panel's own hover animation is left as the user has it"
    # with the glass part on (said or not), as before
    for kw in ({}, {"targets": {"glass": True}}, {"targets": {"dash-to-panel": True}}):
        colour, own = plan(**kw)
        assert colour == "'rgba(0,0,0,0)'"
        assert isinstance(own, GSet) and own.value == "false" and own.keep_user_change


def test_arcmenu_values_have_the_schema_types(fake_env):
    install(fake_env, ts.ARCMENU)
    acts = ts.ArcMenu().plan(context(fake_env, frost=0.0, dark=False))
    v = {a.key: a.value for a in acts if isinstance(a, GSet)}
    assert v["override-menu-theme"] == "true"
    assert re.fullmatch(r"'rgba\(\d+,\d+,\d+,[\d.]+\)'", v["menu-background-color"])
    assert v["search-entry-border-radius"] == "(true, 999)"
    assert re.fullmatch(r"\(true, 'rgba?\([^)]*\)'\)", v["menu-button-bg-color"])
    assert v["menu-button-border-radius"] == "(true, 12)"     # a button: the s step
    assert v["menu-border-radius"].isdigit()


def test_spawn_values_are_arcmenus_for_the_same_tokens(fake_env):
    """Spawn's theme keys have ArcMenu's names and types, so it is given the very same values,
    in its own schema, and follows the same part (`arcmenu`)."""
    install(fake_env, ts.ARCMENU, ts.SPAWN)
    for dark in (True, False):
        ctx = context(fake_env, frost=0.3, dark=dark)
        arc = [a for a in ts.ArcMenu().plan(ctx) if isinstance(a, GSet)]
        spawn = [a for a in ts.Spawn().plan(ctx) if isinstance(a, GSet)]
        assert {a.schema for a in arc} == {"org.gnome.shell.extensions.arcmenu"}
        assert {a.schema for a in spawn} == {"org.gnome.shell.extensions.spawn"} == {ts.Spawn.SCHEMA}
        assert {a.key: a.value for a in spawn} == {a.key: a.value for a in arc} == rs.arcmenu_values(ctx.tokens)
        assert len(spawn) == 21


def test_spawn_values_have_the_schema_types(fake_env):
    install(fake_env, ts.SPAWN)
    v = {a.key: a.value for a in ts.Spawn().plan(context(fake_env, frost=0.0, dark=False)) if isinstance(a, GSet)}
    assert v["override-menu-theme"] == "true"
    assert re.fullmatch(r"'rgba\(\d+,\d+,\d+,[\d.]+\)'", v["menu-background-color"])
    assert v["search-entry-border-radius"] == "(true, 999)"
    assert re.fullmatch(r"\(true, 'rgba?\([^)]*\)'\)", v["menu-button-bg-color"])
    assert v["menu-border-radius"].isdigit()


def test_spawn_is_a_panel_target_that_waits_for_the_glass_like_arcmenu():
    spawn, arc = ts.Spawn(), ts.ArcMenu()
    assert (spawn.id, spawn.name, spawn.group, spawn.waits_for_glass) == ("spawn", "Spawn", "Panel", True)
    assert spawn.summary == arc.summary and spawn.waits_for_glass == arc.waits_for_glass
    assert Settings().target_enabled("spawn")          # on by default, like every target
    assert not Settings(targets={"spawn": False}).target_enabled("spawn")


def test_the_glass_css_covers_spawns_menu_and_tooltip():
    css = rs.render_css(tokens(0.5, True))
    plain = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    rules = {s.strip(): body for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", plain)
             for s, body in [(m.group(1), m.group(2))]}
    menu = next(b for s, b in rules.items() if ".spawn-menu-popup .popup-menu-content" in s and "#uiGroup" not in s)
    assert "border-color" in menu and "box-shadow" in menu
    assert any(".spawn-tooltip" in s and "background-color" in b for s, b in rules.items())


def test_spawns_own_stylesheet_does_not_beat_the_glass_rim_and_shadow(fake_env):
    """GNOME ranks an extension's stylesheet above the Shell theme, and Spawn's sets a border and a
    shadow on its context menu (and a border colour on its menu with its colour option on). So these
    are repeated in the glass extension's own stylesheet behind #uiGroup, which outranks Spawn's."""
    cfg = json.loads(next(a.content for a in ts.GlassEffects().plan(context(fake_env)) if isinstance(a, WriteFile)
                          and a.path == ts.GlassEffects().config_path(fake_env)))
    css = cfg["popupCss"]
    for sel in ("#uiGroup .spawn-menu-popup .popup-menu-content", "#uiGroup .spawn-context-menu .popup-menu-content"):
        assert sel in css
    block = css[css.index("#uiGroup .spawn-context-menu .popup-menu-content"):]
    assert "box-shadow: 0 2px 6px" in block.split("}")[0]


# ---- through the engine -------------------------------------------------------------------------
def seeded_env(env):
    """A fake gsettings store that knows every key the shell targets set."""
    install(env, ts.USER_THEME, ts.BLUR, ts.DASH_TO_PANEL, ts.ARCMENU, ts.SPAWN)
    blur_my_shell_keys(env)
    ctx = context(env)
    for t in ts.TARGETS:
        for a in t.plan(ctx):
            if isinstance(a, GSet):
                env.gs.setdefault((a.schema, a.path), {}).setdefault(a.key, "0")
    env.gs[("org.gnome.shell", None)] = {"enabled-extensions": "['x@y']", "disabled-extensions": f"['{ts.USER_THEME}']"}
    switch_on(env, ts.DASH_TO_PANEL, ts.ARCMENU, ts.SPAWN)
    return env


def test_apply_then_revert_restores_everything(fake_env):
    seeded_env(fake_env)
    before = {k: dict(v) for k, v in fake_env.gs.items()}
    engine = Engine(fake_env, ts.TARGETS)
    results = engine.apply(Settings(frost=0.3))
    assert [r.target for r in results if r.status != "applied"] == ["actionbar"], results    # not installed here
    gs = fake_env.gs
    assert gs[(ts.GlassEffects.BLUR_SCHEMA + ".panel", None)]["blur"] == "false"
    assert rg.UUID in gs[("org.gnome.shell", None)]["enabled-extensions"]
    assert (fake_env.data / "gnome-shell/extensions" / rg.UUID / "extension.js").is_file()
    assert ts.USER_THEME in gs[("org.gnome.shell", None)]["enabled-extensions"]
    assert (fake_env.data / "themes/Everglass/gnome-shell/gnome-shell.css").is_file()

    assert engine.revert() == []
    assert not (fake_env.data / "themes/Everglass/gnome-shell/gnome-shell.css").exists()
    assert not (fake_env.data / "gnome-shell/extensions" / rg.UUID / "extension.js").exists()
    assert not (fake_env.config / "liquid-glass/shell-glass.json").exists()
    assert {k: dict(v) for k, v in fake_env.gs.items()} == before


def test_reapplying_changes_nothing(fake_env):
    seeded_env(fake_env)
    engine = Engine(fake_env, ts.TARGETS)
    engine.apply(Settings(frost=0.6, scheme="light"))
    first = {k: dict(v) for k, v in fake_env.gs.items()}
    css = (fake_env.data / "themes/Everglass/gnome-shell/gnome-shell.css").read_text()
    engine.apply(Settings(frost=0.6, scheme="light"))
    assert {k: dict(v) for k, v in fake_env.gs.items()} == first
    assert (fake_env.data / "themes/Everglass/gnome-shell/gnome-shell.css").read_text() == css


def test_template_has_no_hardcoded_colours_outside_neutral_ones():
    """Colours come from tokens; the template may only use white for the switch handle and `transparent`."""
    raw = (Path(rs.__file__).resolve().parent.parent / "data/shell/glass.css.tpl").read_text()
    assert not re.findall(r"rgba?\(", raw)
    assert set(re.findall(r"#[0-9a-fA-F]{3,8}\b", raw)) <= {"#ffffff"}


def test_glass_running_reads_the_shell_state(fake_env, monkeypatch):
    from everglass.env import RunResult
    for out, code, want in (("({'uuid': <'x'>, 'state': <1.0>, 'path': <'/p'>},)", 0, True),
                            ("({'uuid': <'x'>, 'state': <6.0>},)", 0, False),   # initialized, not running yet
                            ("({},)", 0, False), ("", 1, False)):
        monkeypatch.setattr(fake_env, "run", lambda argv, timeout=30, o=out, c=code: RunResult(c, o, ""))
        assert ts.GlassEffects.running(fake_env) is want


def test_glass_surfaces_drop_the_drawn_outline():
    def block(css, sel):
        i = css.index("\n" + sel + " {")
        return css[i:css.index("}", i)]

    on = palette.build(Settings(), dark=True)
    css = rs.render_css(on)
    for sel in (".quick-settings", ".osd-window", ".switcher-list", ".notification-banner"):
        assert "border: 1px solid rgba(0,0,0,0)" in block(css, sel), sel
    # Surfaces the extension doesn't cover keep theirs.
    assert on.edge.css in block(css, ".workspace-switcher, .resize-popup, .screenshot-ui-panel, #LookingGlassDialog")
    assert rs.dtp_values(on)["trans-use-border"] == "false"
    assert "rgba(0,0,0,0)" in rs.arcmenu_values(on)["menu-border-color"]

    # Without the extension's glass the border is all the edge there is: a little of the light in it.
    line = rs._line(on, on.edge, on.highlight)
    assert on.edge.a < line.a < on.highlight.a
    off = palette.build(Settings(glass_menus=False, glass_panel=False), dark=True)
    assert f"border: 1px solid {line.css}" in block(rs.render_css(off), ".quick-settings")
    assert rs.dtp_values(off)["trans-use-border"] == "true"
    no_ext = palette.build(Settings(targets={"glass": False}), dark=True)
    assert f"border: 1px solid {line.css}" in block(rs.render_css(no_ext), ".quick-settings")


def test_dash_to_panel_window_previews_get_the_menu_tint():
    """The previews (hovering a taskbar icon) get the menus' glass: Dash to Panel's
    default 80 % panel colour on top would hide it."""
    t = palette.build(Settings(), dark=True)
    v = rs.dtp_values(t)
    assert v["preview-use-custom-opacity"] == "true"
    assert int(v["preview-custom-opacity"]) == round(rs.surfaces(t)["popover"].a * 100)
    assert 0 <= int(v["preview-custom-opacity"]) <= 100
    assert re.search(r"#preview-menu \{\s*border-radius: \d+px", rs.render_css(t))


def test_stacked_notifications_hide_their_buttons_completely():
    """Under a collapsed notification stack the cards behind must not show their
    round buttons through the see-through top card: those buttons are painted with
    a gradient, which background-color alone does not clear."""
    css = rs.render_css(palette.build(Settings(), dark=True))
    i = css.index(".message:second-in-stack *")
    rule = css[i:css.index("}", i)]
    assert "background-gradient-direction: none" in rule
    i = css.index(".message:second-in-stack {")
    assert "border-color: transparent" in css[i:css.index("}", i)]


# ---- per-part rendering and the light veil on glass-drawn surfaces -----------------------
def test_parts_reach_the_shell_css_and_gsettings():
    t = palette.build(Settings(radius=18, parts={
        "arcmenu": {"radius": 6}, "quicksettings": {"radius": 24}, "calendar": {"radius": 10},
        "panel": {"radius": 0}}), dark=True)
    css = rs.render_css(t)
    assert f"border-radius: {rs.radii(t)['r_m']}px" in css              # quick settings: 16
    assert f"border-radius: {rs.radii(t, 10)['r_m']}px" in css          # calendar: 9
    assert "${" not in css
    arc = rs.arcmenu_values(t)
    assert arc["menu-border-radius"] == str(rs.radii(t, 6)["r_m"])
    assert rs.dtp_values(t)["global-border-radius"] == "0"
    assert rs.arcmenu_values(palette.build(Settings(), dark=True))["menu-border-radius"] == "16"


def test_glass_config_has_parts_and_bleed():
    s = Settings(parts={"panel": {"refraction": 0.0, "tint": "#102030"}})
    cfg = rg.config(s, palette.build(s, dark=True))
    assert cfg["look"]["bleed"] > 0
    assert set(cfg["parts"]) == {"panel", "arcmenu", "quicksettings", "calendar", "overview"}
    assert cfg["parts"]["panel"]["look"]["bend"] == 0 < cfg["parts"]["calendar"]["look"]["bend"]
    assert cfg["parts"]["panel"]["tint"][:3] == pytest.approx([0x10 / 255, 0x20 / 255, 0x30 / 255])
    for k in ("blur", "refraction", "bend", "bleed", "highlight"):
        assert k in cfg["parts"]["arcmenu"]["look"]
    # Dark glass is smoked, not darkened: a grey of its own, under a brightness ceiling.
    m = cfg["menus"]["look"]
    assert m["brightness"] == 1 and m["haze"] > 0 and m["ceiling"] > 0 and "panel" in cfg and "overview" in cfg
    light = rg.config(s, palette.build(s, dark=False))["menus"]["look"]
    assert "haze" not in light


def test_veil_is_light_and_text_stays_readable():
    """The extension darkens the backdrop (brightness in glass.py), then the theme lays a
    thin veil. Assumed backdrop: an average photo (50% grey) scaled by that brightness."""
    for dark in (True, False):
        for f in (0.0, 0.45, 1.0):
            t = palette.build(Settings(frost=f), dark=dark)
            assert t.glass_menu_edges and t.glass_panel_edges
            surf = rs.surfaces(t)
            menus, bar = t.parts["quicksettings"], t.parts["panel"]
            assert surf["popover"].a == pytest.approx(rs.veil(t, "menu", menus["frost"], menus["blur"]), abs=1e-6)
            assert surf["chrome"].a == pytest.approx(rs.veil(t, "panel", bar["frost"], bar["blur"]), abs=1e-6)
            assert surf["popover"].a <= 0.62 and surf["chrome"].a <= 0.45
            b = rg._brightness(t, f)
            assert (b < 1) if dark else (b >= 1)
            grey = Color(*(min(1.0, 0.5 * b),) * 3)
            for name in ("popover", "dialog", "osd", "chrome"):
                over = grey.mix(surf[name].with_alpha(1), surf[name].a)
                assert t.fg.contrast(over) >= 4.5, (name, dark, f)
    solid = palette.build(Settings(frost=1.0, opacity=0.95), dark=True)
    assert rs.surfaces(solid)["popover"].a >= 0.95                      # solid presets are left alone


def test_every_extension_module_is_installed():
    # A module left out of FILES would be missing from the installed extension, and it would not load.
    assert {p.name for p in rg.SOURCE.iterdir() if p.suffix in (".js", ".json", ".css", ".svg")} == set(rg.FILES)


def test_menus_never_wait_long_for_their_glass():
    # A menu is held invisible until its glass paints; that hold must always end on its own.
    js = "".join((rg.SOURCE / f).read_text() for f in ("common.js", "follower.js"))
    limit = int(re.search(r"const HOLD_MAX_MS = (\d+);", js).group(1))
    assert limit <= 100
    hold = js[js.index("    _hold() {"):js.index("    _release() {")]
    assert "GLib.timeout_add(GLib.PRIORITY_HIGH, HOLD_MAX_MS" in hold        # wall-clock safety net
    assert "'after-paint'" in hold and "frames >= 4" in hold                 # and a frame-count one
    release = js[js.index("    _release() {"):js.index("    update(settings) {")]
    assert "source_remove" in release and "disconnect(this._holdPaint)" in release
    destroy = js[js.index("    destroy() {\n        if (this._later)"):]
    assert "this._release();" in destroy[:destroy.index("\n    }\n")]


def test_desktop_options_reach_the_extension(fake_env):
    t = context(fake_env).tokens
    assert rg.config(Settings(start_on_desktop=True), t)["desktop"] == {
        "startOnDesktop": True, "overviewOff": False, "altTabApps": True}
    assert rg.config(Settings(start_on_desktop=False), t)["desktop"] == {
        "startOnDesktop": False, "overviewOff": False, "altTabApps": True}
    # With the overview off there is nothing to start in.
    assert rg.config(Settings(start_on_desktop=False, overview_off=True, alt_tab_no_previews=False), t)["desktop"] == {
        "startOnDesktop": True, "overviewOff": True, "altTabApps": False}


def _desktop_cfg(fake_env, settings):
    ctx = Engine(fake_env, ts.TARGETS).context(settings)
    w = next(a for a in ts.GlassEffects().plan(ctx) if isinstance(a, WriteFile) and a.path.name == "shell-glass.json")
    return json.loads(w.content)["desktop"]


def test_start_on_desktop_follows_the_desktop_until_chosen(fake_env):
    """Not chosen yet: GNOME's own desktop keeps opening Activities at login, as GNOME does;
    with Dash to Panel it starts on the desktop. A choice the user made always wins."""
    assert Settings().start_on_desktop is None
    assert _desktop_cfg(fake_env, Settings())["startOnDesktop"] is False
    assert _desktop_cfg(fake_env, Settings(start_on_desktop=True))["startOnDesktop"] is True
    install(fake_env, ts.DASH_TO_PANEL)
    assert _desktop_cfg(fake_env, Settings())["startOnDesktop"] is True
    assert _desktop_cfg(fake_env, Settings(start_on_desktop=False))["startOnDesktop"] is False
    # A saved file that says null stays "not chosen"; one that says true stays on.
    assert Settings(start_on_desktop=None).normalized().start_on_desktop is None
    assert Settings(start_on_desktop="true").normalized().start_on_desktop is True


def test_start_on_desktop_keeps_dash_to_panel_and_just_perfection_in_step(fake_env):
    dtp, jp = "org.gnome.shell.extensions.dash-to-panel", "org.gnome.shell.extensions.just-perfection"
    # Without them installed, their settings are left alone.
    acts = ts.GlassEffects().plan(context(fake_env))
    assert not [a for a in acts if getattr(a, "schema", "") in (dtp, jp)]

    install(fake_env, ts.DASH_TO_PANEL, ts.JUST_PERFECTION)
    fake_env.gs[(dtp, None)] = {"hide-overview-on-startup": "false"}
    fake_env.gs[(jp, None)] = {"startup-status": "1"}
    engine = Engine(fake_env, [ts.GlassEffects()])
    engine.apply(Settings())
    assert fake_env.gs[(dtp, None)]["hide-overview-on-startup"] == "true"
    assert fake_env.gs[(jp, None)]["startup-status"] == "0"
    # Turning it off puts back what they had.
    engine.apply(Settings(start_on_desktop=False))
    assert fake_env.gs[(dtp, None)]["hide-overview-on-startup"] == "false"
    assert fake_env.gs[(jp, None)]["startup-status"] == "1"
    # A choice the user made there themselves is kept.
    fake_env.gs[(dtp, None)]["hide-overview-on-startup"] = "true"
    engine.apply(Settings(start_on_desktop=False))
    assert fake_env.gs[(dtp, None)]["hide-overview-on-startup"] == "true"


def test_the_extension_keeps_the_roundest_window_corners_python_writes(fake_env):
    """At the top of the Corner roundness slider the windows get 43 px corners. The extension
    cut the radius it read at 40, so their glass and the solid backdrop were less round."""
    from everglass.radius import scale
    cfg = json.loads(rg.render_config(Settings(radius=32), tokens(0.5, True, radius=32)))
    assert cfg["windows"]["radius"] == scale(32)["l"] == 43
    own = Settings(parts={"windows": {"radius": 32}}).normalized()     # the windows' own Corners
    assert json.loads(rg.render_config(own, palette.build(own, dark=True)))["windows"]["radius"] == 43
    js = (rg.SOURCE / "config.js").read_text()
    ceiling = int(re.search(r"out\.radius = num\(raw\.radius, def\.radius, 0, (\d+)\)", js).group(1))
    assert ceiling >= 43


def test_desktop_options_are_checked_in_the_extension():
    js = (rg.SOURCE / "config.js").read_text()
    assert "desktop: {startOnDesktop: false, overviewOff: false, altTabApps: false}" in js
    ext = (rg.SOURCE / "extension.js").read_text()
    assert "DesktopBehaviour" in ext and "this._desktop?.destroy()" in ext


def test_their_own_start_up_choice_comes_back_not_the_default(fake_env):
    """A value the user picked before Everglass came along is what Restore original and
    turning ours off put back, never the schema default."""
    dtp, jp = "org.gnome.shell.extensions.dash-to-panel", "org.gnome.shell.extensions.just-perfection"
    install(fake_env, ts.DASH_TO_PANEL, ts.JUST_PERFECTION)
    for undo in ("switch off", "restore original"):
        fake_env.gs[(dtp, None)] = {"hide-overview-on-startup": "false"}
        fake_env.gs[(jp, None)] = {"startup-status": "1"}
        engine = Engine(fake_env, [ts.GlassEffects()])
        engine.apply(Settings(overview_off=True))
        assert fake_env.gs[(dtp, None)]["hide-overview-on-startup"] == "true"
        assert fake_env.gs[(jp, None)]["startup-status"] == "0"
        engine.apply(Settings(overview_off=True))      # applying again keeps the first backup
        if undo == "switch off":
            engine.apply(Settings(start_on_desktop=False, overview_off=False))
        else:
            assert engine.revert() == []
        assert fake_env.gs[(dtp, None)]["hide-overview-on-startup"] == "false", undo
        assert fake_env.gs[(jp, None)]["startup-status"] == "1", undo


def test_turning_the_overview_off_never_changes_has_overview():
    """Only the start-up step touches sessionMode.hasOverview, and it always restores it."""
    js = (rg.SOURCE / "desktop.js").read_text()
    writes = [line.strip() for line in js.splitlines() if re.search(r"hasOverview\s*=[^=]", line)]
    assert writes == ["Main.sessionMode.hasOverview = false;",
                      "Main.sessionMode.hasOverview = this._realHasOverview;"]
    block = js[js.index("_blockOverview() {"):js.index("_allowOverview() {")]
    assert "hasOverview" not in block and "settings" not in block   # in memory only, gone on a Shell restart
    destroy = js[js.index("    destroy() {"):]
    assert "this._endStartup();" in destroy and "this._allowOverview();" in destroy


def test_a_change_made_in_their_settings_while_ours_is_on_is_kept(fake_env):
    """The user had it on, we set it (on), then they switched it off in Dash to Panel while ours
    was on: switching ours off, or Restore original, must not force it back on."""
    dtp, jp = "org.gnome.shell.extensions.dash-to-panel", "org.gnome.shell.extensions.just-perfection"
    install(fake_env, ts.DASH_TO_PANEL, ts.JUST_PERFECTION)
    for undo in ("switch off", "restore original"):
        fake_env.gs[(dtp, None)] = {"hide-overview-on-startup": "true"}
        fake_env.gs[(jp, None)] = {"startup-status": "0"}
        engine = Engine(fake_env, [ts.GlassEffects()])
        engine.apply(Settings())
        fake_env.gs[(dtp, None)]["hide-overview-on-startup"] = "false"     # changed in Dash to Panel
        fake_env.gs[(jp, None)]["startup-status"] = "1"                    # changed in Just Perfection
        if undo == "switch off":
            engine.apply(Settings(start_on_desktop=False))
        else:
            assert engine.revert() == []
        assert fake_env.gs[(dtp, None)]["hide-overview-on-startup"] == "false", undo
        assert fake_env.gs[(jp, None)]["startup-status"] == "1", undo
        # Nothing of ours is left to undo later.
        assert not [k for k in engine_backup_keys(fake_env) if dtp in k or jp in k], undo


def engine_backup_keys(env):
    from everglass.engine import Backup
    return list(Backup(env).data["gsettings"])


# ---- light mode -------------------------------------------------------------------------
def test_light_glass_thickens_over_dark_backdrops_and_dark_glass_never_does():
    s = Settings()
    light, dark = rg.config(s, palette.build(s, dark=False)), rg.config(s, palette.build(s, dark=True))
    for cfg_part in ("panel", "arcmenu", "quicksettings", "calendar"):
        look = light["parts"][cfg_part]["look"]
        assert 0 < look["lift"] <= 1 and len(look["milk"]) == 3 and min(look["milk"]) > 0.8, cfg_part
        assert "lift" not in dark["parts"][cfg_part]["look"] and "milk" not in dark["parts"][cfg_part]["look"]
    assert light["menus"]["look"]["lift"] > 0 and light["windows"]["look"]["lift"] > 0
    # Terminals paint their own background: their glass stays thin.
    assert light["windows"]["terminalLook"]["lift"] == 0
    # The milk follows the user's tint.
    warm = Settings(tint="#ff8800", tint_strength=1.0)
    milk = rg.config(warm, palette.build(warm, dark=False))["parts"]["quicksettings"]["look"]["milk"]
    assert milk[0] > milk[2]
    # Without real glass (reduce transparency), nothing to thicken.
    calm = Settings(reduce_transparency=True)
    assert "lift" not in rg.config(calm, palette.build(calm, dark=False))["parts"]["panel"]["look"]


def test_light_glass_keeps_a_thin_dark_hairline_and_a_solid_focus_ring():
    def block(css, sel):
        i = css.index("\n" + sel + " {")
        return css[i:css.index("}", i)]

    hair = rs.LIGHT_HAIRLINE.css
    light = palette.build(Settings(), dark=False)
    css = rs.render_css(light)
    for sel in (".popup-menu-content, .candidate-popup-content", ".quick-settings"):
        b = block(css, sel)
        assert f"border: 1px solid {hair}" in b, sel
    # The panel's hairline is drawn in its glass: Dash to Panel's own border (a lit
    # line over dark wallpapers) stays off, and dark output is as before.
    assert rs.dtp_values(light)["trans-use-border"] == "false"
    dark = palette.build(Settings(), dark=True)
    assert rs.dtp_values(dark)["trans-border-custom-color"] == f"'{dark.edge.css}'"
    looks = rg.config(Settings(), light)["parts"]
    assert looks["panel"]["look"]["hairline"] == rg.HAIRLINE["panel"]
    assert all("hairline" not in looks[p]["look"] for p in looks if p != "panel")
    assert all("hairline" not in v["look"] for v in rg.config(Settings(), dark)["parts"].values())
    assert rs.arcmenu_values(light)["menu-border-color"] == f"'{hair}'"
    # A dark contact line, never a lit one.
    assert rs.LIGHT_HAIRLINE.r == rs.LIGHT_HAIRLINE.g == rs.LIGHT_HAIRLINE.b == 0
    # The focus ring is the accent itself, at least 3:1 against white glass.
    ring = re.search(r"inset 0 0 0 2px (rgba?\([^)]*\))", css).group(1)
    nums = [float(v) for v in re.findall(r"[\d.]+", ring)]
    assert len(nums) == 3 or nums[3] == 1.0
    assert Color(nums[0] / 255, nums[1] / 255, nums[2] / 255, 1.0).contrast(Color(1, 1, 1, 1)) >= 3.0


def test_high_contrast_makes_every_surface_solid(fake_env):
    fake_env.gs[("org.gnome.desktop.a11y.interface", None)] = {"high-contrast": "true"}
    ctx = Engine(fake_env).context(Settings())
    assert ctx.settings.reduce_transparency
    cfg = rg.config(ctx.settings, ctx.tokens)
    assert not any(cfg[k]["enabled"] for k in ("panel", "menus", "windows", "overview"))
    assert ctx.tokens.popover.a >= 0.95 and ctx.tokens.chrome.a >= 0.95
    # The user's own setting is left alone: switching High Contrast off brings the glass back.
    fake_env.gs[("org.gnome.desktop.a11y.interface", None)] = {"high-contrast": "false"}
    assert not Engine(fake_env).context(Settings()).settings.reduce_transparency


def test_shader_never_tests_a_uniform_against_exactly_zero():
    """1.3.0 nudged whole numbers by 1e-6 (so they reached GL as floats), so a uniform set to
    0 arrived as 0.000001 and `ceil_y > 0.0` turned every pane with no ceiling into a ceiling
    of 0.000001: black glass. Uniforms are typed floats now (glsl.js), so 0 is 0, but on/off
    tests still use OFF so a value a hair above 0 stays off."""
    src = (rg.SOURCE / "glass.js").read_text(encoding="utf-8")
    shader = re.search(r"const SHADER = `(.*?)`;", src, re.S).group(1)
    uniforms = set(re.findall(r"^uniform float (\w+);", shader, re.M))
    bad = [m.group(0) for m in re.finditer(r"\b(\w+)\s*(?:>|<=)\s*0\.0\b", shader) if m.group(1) in uniforms]
    assert not bad, bad


def test_dark_window_glass_has_a_brightness_ceiling(fake_env):
    """Dark window glass darkens itself under bright backdrops (header text 4.5:1 on a
    white wallpaper); light glass carries dark text and never gets one."""
    dark = rg.config(Settings(), context(fake_env, dark=True).tokens)["windows"]
    assert dark["look"]["ceiling"] == rg.WINDOW_CEILING and dark["terminalLook"]["ceiling"] == rg.WINDOW_CEILING
    light = rg.config(Settings(), context(fake_env, dark=False).tokens)["windows"]
    assert "ceiling" not in light["look"] and "ceiling" not in light["terminalLook"]


@pytest.mark.parametrize("dark", [True, False])
def test_top_bar_wins_over_a_shell_theme_that_forces_its_own(dark):
    """Ubuntu's Yaru forces `#panel { background-color: #131313 !important }` under the user
    theme. Our bar must win, or light style puts dark text on a black bar. The lock and login
    screens and the overview keep a see-through bar."""
    css = rs.render_css(palette.build(Settings(), dark=dark))
    i = css.index("\n#panel {")
    bar = css[i:css.index("}", i)]
    assert re.search(r"background-color: [^;]+ !important;", bar)
    assert re.search(r"box-shadow: [^;]+ !important;", bar)
    assert re.search(r"workspace-dot {\n  background-color: [^;]+ !important;", css)
    i = css.index("\n#panel:overview,")
    clear = css[i:css.index("}", i)]
    for sel in ("#panel.unlock-screen", "#panel.login-screen", "#panel.lock-screen"):
        assert sel in clear
    assert "background-color: transparent !important;" in clear
    assert "box-shadow: none !important;" in clear
