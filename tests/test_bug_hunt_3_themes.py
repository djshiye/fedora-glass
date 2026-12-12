"""Bug hunt 3 on the theme writers: what a person loses or sees wrong after Apply or Restore."""

from __future__ import annotations

import json

import pytest

from fedoraglass import unmerge
from fedoraglass.engine import Engine
from fedoraglass.render import apps as ra
from fedoraglass.settings import Settings
from fedoraglass.targets import apps as ta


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
    own file there. Like every app settings file of theirs that is a link (kvantum.kvconfig,
    Ptyxis's keyfile, btop.conf), it is left alone: Apply and Restore never swap the link for
    a plain file, nor write through it, and the part says why."""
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
    assert repo.read_text() == mine
    res = next(r for r in results if r.target == "flatpak")
    assert res.status == "info" and "link" in res.message
    assert eng.revert() == []
    assert f.is_symlink() and f.readlink() == repo, "Restore swapped the link for a plain file"
    assert repo.read_text() == mine


# ---- gedit follows a GTK 3 theme of the other darkness in one Apply ----------------------------
GEDIT = ("org.gnome.gedit.preferences.editor", None)
_DARK_KEY, _LIGHT_KEY = "style-scheme-for-dark-theme-variant", "style-scheme-for-light-theme-variant"


@pytest.mark.parametrize("desktop_dark, before, after, want", [
    (True, "Orchis-Dark", "Adwaita", "'tango'"),            # dark desktop, dark theme -> light theme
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
