"""Bug hunt 3 on the theme writers: what a person loses or sees wrong after Apply or Restore."""

from __future__ import annotations

import json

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
