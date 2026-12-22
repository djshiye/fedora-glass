"""Bug hunt 3 on the theme writers: what a person loses or sees wrong after Apply or Restore."""

from __future__ import annotations

import json

import pytest

from fedoraglass import unmerge
from fedoraglass.engine import Engine
from fedoraglass.render import apps as ra
from fedoraglass.settings import Settings
from fedoraglass.targets import apps as ta
from tests.gtk3sheet import LIGHT_HALF, written_out


# ---- Restore gives back a theme of the person's that only carries our name ------------------
def test_restore_gives_back_a_vscode_theme_of_yours_that_carries_our_name(fake_env):
    """Someone else's VS Code theme called "Liquid Glass Pro" was the person's theme before
    Apply. They change a setting after Apply, so Restore takes only our keys back out: their
    theme must come back, not VS Code's default."""
    (fake_env.config / "Code/User").mkdir(parents=True)
    sp = fake_env.config / "Code/User/settings.json"
    mine = {"workbench.colorTheme": "Liquid Glass Pro",
            "workbench.preferredDarkColorTheme": "Fedora Glassmorphism Midnight",
            "editor.fontSize": 13}
    sp.write_text(json.dumps(mine))
    eng = Engine(fake_env, [ta.VSCode()])
    eng.apply(Settings(scheme="dark"))
    assert json.loads(sp.read_text())["workbench.colorTheme"] == ra.VSCODE_LABELS[True]
    d = json.loads(sp.read_text())
    d["editor.fontSize"] = 15                   # a change of theirs after Apply
    sp.write_text(json.dumps(d))
    assert eng.revert() == []
    back = json.loads(sp.read_text())
    assert back["workbench.colorTheme"] == "Liquid Glass Pro"
    assert back["workbench.preferredDarkColorTheme"] == "Fedora Glassmorphism Midnight"
    assert back["editor.fontSize"] == 15
    assert "workbench.preferredLightColorTheme" not in back


def test_unmerge_keeps_values_that_only_carry_our_name_and_drops_our_own():
    # The person's own values in each kind of file: kept.
    out = unmerge.unmerge('{"enabledThemes": ["x.css"]}',
                          '{"enabledThemes": ["liquid-glass-by-someone.theme.css", "x.css"]}',
                          ("json", ("enabledThemes",)))
    assert json.loads(out) == {"enabledThemes": ["liquid-glass-by-someone.theme.css", "x.css"]}
    out = unmerge.unmerge("[General]\ntheme=FedoraGlass\n", "[General]\ntheme=LiquidGlassMacOS\n",
                          ("ini", "General", ("theme",)))
    assert "theme=LiquidGlassMacOS" in out
    out = unmerge.unmerge('color_theme = "fedora-glass"\n', 'color_theme = "liquid-glass-nord"\n',
                          ("conf", ("color_theme",)))
    assert out == 'color_theme = "liquid-glass-nord"\n'
    path = "/home/d/themes/Liquid Glass/qbittorrent.qbtheme"
    out = unmerge.unmerge("[Preferences]\nGeneral\\CustomUIThemePath=/x\n",
                          f"[Preferences]\nGeneral\\CustomUIThemePath={path}\n",
                          ("ini", "Preferences", ("General\\CustomUIThemePath",)))
    assert f"CustomUIThemePath={path}" in out
    # Our own values, now and from before the rename (an original stored before 1.5.7 could
    # hold them): never given back.
    for before, spec in (
            ('{"workbench.colorTheme": "Fedora Glass Dark"}', ("json", ("workbench.colorTheme",))),
            ('{"workbench.colorTheme": "Liquid Glass Light"}', ("json", ("workbench.colorTheme",))),
            ('{"colorscheme": "fedora-glass"}', ("json", ("colorscheme",))),
            (f'{{"enabledThemes": ["{ra.DISCORD_THEME_FILE}"]}}', ("json", ("enabledThemes",))),
            ("[General]\ntheme=LiquidGlass\n", ("ini", "General", ("theme",))),
            (f"[General]\nApplicationTheme={ra.PRISM_THEME_ID}\n", ("ini", "General", ("ApplicationTheme",))),
            ("[P/x]\npalette='Liquid Glass'\n", ("inis", (("P/x", ("palette",)),))),
            ('color_theme = "liquid-glass"\n', ("conf", ("color_theme",)))):
        out = unmerge.unmerge("", before, spec)
        assert "lass" not in out.replace("[General]", ""), (before, out)


# ---- a Flatpak override file kept as a link stays a link --------------------------------------
def test_a_flatpak_override_file_kept_as_a_link_stays_a_link(fake_env):
    """Dotfiles kept in a repo: ~/.local/share/flatpak/overrides/global links to the person's
    own file there. Apply and Restore never swap the link for a plain file. Since bug hunt 3
    the file it leads to (theirs, in their home) gets the look and gives it back, so Flatpak
    apps match too; up to then the part was left out."""
    from fedoraglass.targets.gtk import Flatpak, Gtk3
    repo = fake_env.home / "dotfiles/flatpak/global"
    repo.parent.mkdir(parents=True)
    mine = "[Context]\nfilesystems=xdg-download:ro;\n"
    repo.write_text(mine)
    f = fake_env.data / "flatpak/overrides/global"
    f.parent.mkdir(parents=True)
    f.symlink_to(repo)
    eng = Engine(fake_env, [Gtk3(), Flatpak()])
    results = eng.apply(Settings())
    assert f.is_symlink() and f.readlink() == repo, "Apply swapped the link for a plain file"
    assert repo.read_text() != mine and "xdg-download:ro;" in repo.read_text()
    res = next(r for r in results if r.target == "flatpak")
    assert "link" not in res.message
    assert eng.revert() == []
    assert f.is_symlink() and f.readlink() == repo, "Restore swapped the link for a plain file"
    assert repo.read_text() == mine


# ---- gedit follows a GTK 3 theme of the other darkness in one Apply ----------------------------
GEDIT = ("org.gnome.gedit.preferences.editor", None)
_DARK_KEY, _LIGHT_KEY = "style-scheme-for-dark-theme-variant", "style-scheme-for-light-theme-variant"


@pytest.mark.parametrize("desktop_dark, before, after, want", [
    (True, "Orchis-Dark", "Paper", "'tango'"),              # dark desktop, dark theme -> light theme
    (False, "Adwaita", "Orchis-Dark", "'solarized-dark'"),  # light desktop, light theme -> dark theme
])
def test_gedit_gets_the_new_themes_scheme_at_the_first_apply(fake_env, desktop_dark, before, after, want):
    """gedit picks its scheme by the desktop's light or dark, and draws with the GTK 3 theme
    the person kept. After they switch that theme to one of the other darkness, the next
    Apply must give gedit the scheme for it: up to now it took a second Apply, the first one
    left the other style's scheme (dark syntax colours on a light theme, or the reverse)."""
    from fedoraglass.targets.gtk import Gtk3, find_adw_gtk3
    if find_adw_gtk3(fake_env) is not None:
        pytest.skip("adw-gtk3 is installed here: the theme is not kept")
    (paper := fake_env.home / ".themes/Paper/gtk-3.0").mkdir(parents=True)
    (paper / "gtk.css").write_text("@define-color theme_bg_color #fafafa;")
    iface = fake_env.gs[("org.gnome.desktop.interface", None)]
    iface["color-scheme"] = "'prefer-dark'" if desktop_dark else "'default'"
    fake_env.gs[GEDIT] = {_DARK_KEY: "'solarized-dark'", _LIGHT_KEY: "'tango'"}
    scheme = "dark" if desktop_dark else "light"
    used = _DARK_KEY if desktop_dark else _LIGHT_KEY        # the key gedit reads on this desktop
    iface["gtk-theme"] = f"'{before}'"
    eng = Engine(fake_env, [Gtk3()])
    eng.apply(Settings(scheme=scheme))
    assert fake_env.gs[GEDIT][used] != want
    iface["gtk-theme"] = f"'{after}'"
    eng.apply(Settings(scheme=scheme))
    assert fake_env.gs[GEDIT][used] == want
    assert eng.revert() == []
    assert fake_env.gs[GEDIT] == {_DARK_KEY: "'solarized-dark'", _LIGHT_KEY: "'tango'"}


# ---- `fedora-glass plan` lists only the Blur my Shell switches this version has ----------------
@pytest.mark.parametrize("parts", [
    # Blur my Shell 77: Dash to Panel's own part has no "blur" switch (only blur-original-panel).
    {"panel", "popup", "overview", "appfolder", "applications", "dash-to-dock"},
    # Versions before the pop-up part.
    {"panel", "overview", "appfolder", "applications", "dash-to-dock"},
])
def test_plan_lists_only_the_blur_my_shell_switches_this_version_has(fake_env, parts):
    """Apply leaves out a Blur my Shell switch its version doesn't have, so the plan (and
    "Show changes") must not list it as a change either."""
    from fedoraglass import __main__ as cli
    from fedoraglass.targets import shell as ts
    from fedoraglass.targets.base import GSet
    from test_shell import install
    install(fake_env, ts.BLUR)
    schema = ts.GlassEffects.BLUR_SCHEMA
    fake_env.gs[(f"{schema}.dash-to-panel", None)] = {"blur-original-panel": "true"}
    for part in parts:
        fake_env.gs[(f"{schema}.{part}", None)] = {"blur": "true"}
    plan = Engine(fake_env, ts.TARGETS).plan(Settings())["glass"]
    listed = {a.schema.rsplit(".", 1)[1] for a in plan if isinstance(a, GSet) and a.schema.startswith(schema)}
    assert listed == parts
    lines = [cli._plan_line(fake_env, a, set()) for a in plan]
    assert not any("dash-to-panel blur" in ln for ln in lines)


# ---- "dots" window buttons stay visible on a window that isn't focused (GTK 4) ----------------
def _decls(css: str, selector: str) -> dict[str, str]:
    import re
    m = re.search(r"(?:^|\n)" + re.escape(selector) + r" \{([^}]*)\}", css)
    assert m, f"no rule for {selector}"
    return {k.strip(): v.strip() for k, v in (d.split(":", 1) for d in m.group(1).split(";") if ":" in d)}


def test_dots_stay_grey_on_a_window_that_is_not_focused_in_gtk4():
    """With the "dots" style the glyph is hidden by making the image's colour transparent, so
    a grey made from the image's own colour (currentColor) is transparent too: every window
    that isn't focused showed no window buttons at all. They must be grey dots, as in GTK 3
    (the header bar's text colour at 25 %)."""
    from fedoraglass.render import headerbar
    css = headerbar.window_buttons_css(Settings(window_buttons="dots"))
    for cls in headerbar.DOT_COLOURS:
        assert _decls(css, f"windowcontrols > button.{cls} > image")["color"] == "transparent"
    grey = _decls(css, "windowcontrols > button:backdrop:not(:hover) > image")["background-color"]
    assert "currentcolor" not in grey.lower(), grey
    assert "--headerbar-fg-color" in grey and "25%" in grey


# ---- a GTK 3 theme picked after Apply gets a sheet of its own darkness at a switch ----------
@pytest.mark.parametrize("theirs,to,want_dark", [
    ("'Orchis-Dark'", "'default'", True),           # dark theme kept on a light desktop
    ("'Mine'", "'prefer-dark'", False),             # a light theme (by its colours) on a dark desktop
])
def test_a_gtk3_theme_picked_after_apply_gets_a_sheet_of_its_darkness_at_a_switch(fake_env, theirs, to, want_dark):
    """adw-gtk3 is installed and Apply set it; then the person picks their own GTK 3 theme in
    Tweaks. At the next light/dark switch the watcher keeps their theme (only their own Apply
    sets adw-gtk3 again), so the GTK 3 sheet must match that theme's darkness, as it does
    for a theme kept without adw-gtk3. It was written for the desktop's style instead: a
    light glass sheet with dark text over Orchis-Dark's dark tabs and entries."""
    from fedoraglass.render import gtk3
    from fedoraglass.targets import gtk as tg
    iface = ("org.gnome.desktop.interface", None)
    (fake_env.data / "themes/adw-gtk3/gtk-3.0").mkdir(parents=True)
    mine = fake_env.home / ".themes/Mine/gtk-3.0"
    mine.mkdir(parents=True)
    (mine / "gtk.css").write_text("@define-color window_bg_color #fafafa;\n@define-color theme_text_color #222;\n")
    start = "'prefer-dark'" if to == "'default'" else "'default'"
    fake_env.gs[iface]["color-scheme"] = start
    eng = Engine(fake_env, [tg.Gtk3()])
    eng.apply(Settings())
    assert fake_env.gs[iface]["gtk-theme"] in ("'adw-gtk3-dark'", "'adw-gtk3'")
    fake_env.gs[iface]["gtk-theme"] = theirs                       # picked in Tweaks
    fake_env.gs[iface]["color-scheme"] = to                        # GNOME switches style
    eng.apply(Settings(), if_applied=True, applied_only=True)     # the watcher's Apply
    assert fake_env.gs[iface]["gtk-theme"] == theirs
    ctx = eng.context(Settings())
    assert ctx.tokens.dark != want_dark
    sheet = (fake_env.config / "gtk-3.0/gtk.css").read_text()
    t = ctx.dark if want_dark else ctx.light
    want = gtk3.render(t, not ctx.tokens.dark) if want_dark else gtk3.render(t, half_with=t)
    assert written_out(sheet, LIGHT_HALF).startswith(want)
    # Their own Apply still sets adw-gtk3 again, with the desktop's sheet.
    eng.apply(Settings())
    assert fake_env.gs[iface]["gtk-theme"] == ("'adw-gtk3'" if to == "'default'" else "'adw-gtk3-dark'")
    sheet = (fake_env.config / "gtk-3.0/gtk.css").read_text()
    want = gtk3.render(ctx.tokens, half_with=None if ctx.tokens.dark else ctx.tokens)
    assert written_out(sheet, LIGHT_HALF).startswith(want)
