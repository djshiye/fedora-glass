from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from dataclasses import dataclass

import fedoraglass
from fedoraglass import palette, settings
from fedoraglass.color import Color
from fedoraglass.engine import Engine
from fedoraglass.settings import Settings
from fedoraglass.targets.base import Command, Context, GSet, Target, WriteFile


@dataclass
class FileTarget(Target):
    def plan(self, ctx: Context):
        p = ctx.env.config / "gtk-4.0/gtk.css"
        return [WriteFile(p, f"/* {ctx.tokens.chrome.css} */"),
                GSet("org.gnome.desktop.interface", "gtk-theme", "'adw-gtk3-dark'"),
                GSet("org.gnome.desktop.interface", "no-such-key", "1"),
                Command(("flatpak", "override", "--user"), "test", undo=("flatpak", "undo"))]


def make_engine(env):
    return Engine(env, [FileTarget(id="t", name="Test")])


# ---- colour and palette ----------------------------------------------------------
def test_color_roundtrip_and_formats():
    c = Color.hex("#3584e4").with_alpha(0.5)
    assert c.hex6 == "#3584e4"
    assert c.hex8 == "#3584e480"
    assert c.argb == "#803584e4"
    assert c.css == "rgba(53,132,228,0.500)"


def test_frost_moves_every_surface_monotonically():
    for dark in (True, False):
        t0 = palette.build(Settings(frost=0), dark=dark)
        t1 = palette.build(Settings(frost=1), dark=dark)
        for name in ("window", "chrome", "view", "popover"):
            assert getattr(t0, name).a < getattr(t1, name).a, name
        assert t0.blur_radius < t1.blur_radius
        assert t0.highlight.a > t1.highlight.a


def _over(surface: Color, backdrop: Color) -> Color:
    return backdrop.mix(surface.with_alpha(1), surface.a)


def test_text_contrast_on_glass():
    """Body text must stay readable (WCAG 4.5:1) whatever is behind the glass:
    content views over the most hostile backdrop (white behind dark glass,
    black behind light glass), chrome and window over an average photo."""
    grey = Color(0.5, 0.5, 0.5)
    for dark in (True, False):
        hostile = Color(1, 1, 1) if dark else Color(0, 0, 0)
        for f in (0.0, 0.25, 0.5, 0.75, 1.0):
            t = palette.build(Settings(frost=f), dark=dark)
            assert t.fg.contrast(_over(t.view, hostile)) >= 4.5, ("view", dark, f)
            assert t.fg.contrast(_over(t.window, grey)) >= 4.5, ("window", dark, f)
            assert t.fg.contrast(_over(t.chrome, grey)) >= 4.5, ("chrome", dark, f)
            assert t.fg.contrast(_over(t.popover, hostile)) >= 4.5, ("popover", dark, f)


def test_accent_text_reads_on_every_window_glass():
    """Links and focus rings in the accent colour read at 4.5:1 on the window, also on
    the mid greys a dark tint makes in light style (white text can't reach it there)."""
    for dark in (True, False):
        for tint in ("#2e3440", "#1a237e", "#4a148c", "#000000", "#ffffff", "#f6d32d"):
            for strength in (0.3, 0.7, 0.9, 1.0):
                for frost in (0.0, 0.5, 1.0):
                    for accent in ("blue", "yellow", "red", "slate"):
                        t = palette.build(Settings(tint=tint, tint_strength=strength, frost=frost,
                                                   accent=accent), dark=dark)
                        win = t.window.with_alpha(1.0)
                        assert t.accent_text.contrast(win) >= 4.5, (dark, tint, strength, frost, accent)


def test_ensure_contrast_goes_dark_on_a_mid_grey():
    """White and black read the same at a luminance of about 0.18: above it the colour
    has to get darker, even though the background is not light."""
    from fedoraglass.color import ensure_contrast
    bg = Color.hex("#9b9fa6")
    assert ensure_contrast(Color.hex("#2b6cbb"), bg, 4.5).contrast(bg) >= 4.5
    assert ensure_contrast(Color.hex("#ffd0d0"), bg, 4.5).contrast(bg) >= 4.5


@pytest.mark.parametrize("dark", [True, False])
def test_reduce_transparency_is_solid(dark):
    # At 97 % (up to 1.7.20), with no blur, the words of the window behind showed as sharp ghosts.
    t = palette.build(Settings(reduce_transparency=True), dark=dark)
    surfaces = [t.window, t.chrome, t.view, t.popover, t.dialog, t.osd, t.window_chrome]
    surfaces += [part[k] for part in t.parts.values() for k in ("window", "chrome", "view", "popover", "dialog", "osd")]
    assert {c.a for c in surfaces} == {1} and t.blur_radius == 0


def test_settings_normalize_and_roundtrip(tmp_path):
    s = Settings(frost=3, radius=99, accent="nope", scheme="weird", tint="red").normalized()
    assert (s.frost, s.radius, s.accent, s.scheme, s.tint) == (1.0, 32, "system", "auto", Settings.tint)
    p = settings.save(Settings(frost=0.2, targets={"qt": False}), tmp_path / "s.json")
    back = settings.load(p)
    assert back.frost == 0.2 and back.target_enabled("qt") is False and back.target_enabled("gtk4")
    p.write_text("{broken")
    assert settings.load(p) == Settings()


def test_presets_reset_overrides():
    s = settings.apply_preset(Settings(opacity=0.3, blur=5), "Balanced")
    assert s.frost == 0.45 and s.opacity is None and s.blur is None
    # Apple's two glasses set their own blur: next to none, and heavy but not foggy.
    assert settings.apply_preset(Settings(blur=40), "Clear").blur == 2
    assert settings.apply_preset(Settings(blur=5), "Frosted").blur == 26


# ---- engine ---------------------------------------------------------------------------
def test_apply_then_revert_restores_symlink_and_settings(fake_env):
    css = fake_env.config / "gtk-4.0/gtk.css"
    theme = fake_env.home / ".themes/Orchis/gtk.css"
    theme.parent.mkdir(parents=True)
    theme.write_text("orchis")
    css.parent.mkdir(parents=True)
    css.symlink_to(theme)

    eng = make_engine(fake_env)
    res = eng.apply(Settings())
    assert [r.status for r in res] == ["applied"]
    assert not css.is_symlink() and css.read_text().startswith("/* rgba(")
    assert theme.read_text() == "orchis"  # never wrote through the link
    assert fake_env.gs[("org.gnome.desktop.interface", None)]["gtk-theme"] == "'adw-gtk3-dark'"
    assert "no-such-key" not in fake_env.gs[("org.gnome.desktop.interface", None)]
    assert ["flatpak", "override", "--user"] in fake_env.commands
    tokens = json.loads((fake_env.config / "liquid-glass/tokens.json").read_text())
    assert tokens["dark"] is True and tokens["version"] == 1

    # A second apply must not overwrite the original backup with our own output.
    eng.apply(Settings(frost=1))
    assert eng.revert() == []
    assert css.is_symlink() and css.resolve() == theme.resolve()
    assert fake_env.gs[("org.gnome.desktop.interface", None)]["gtk-theme"] == "'Adwaita'"
    assert ["flatpak", "undo"] in fake_env.commands


def test_revert_resets_a_key_that_followed_its_default(fake_env):
    """Restore original leaves a key that was never set unset again, instead of pinning
    today's default as the user's own value (an app update can then change it)."""
    schema = ("org.gnome.desktop.interface", None)
    fake_env.follow_default("org.gnome.desktop.interface", "gtk-theme", "'Adwaita'")
    eng = make_engine(fake_env)
    eng.apply(Settings())
    assert fake_env.gsettings_user_set("org.gnome.desktop.interface", "gtk-theme") is True
    assert eng.revert() == []
    assert fake_env.gs[schema]["gtk-theme"] == "'Adwaita'"
    assert fake_env.gsettings_user_set("org.gnome.desktop.interface", "gtk-theme") is False


def test_revert_keeps_a_key_the_user_had_set(fake_env):
    fake_env.follow_default("org.gnome.desktop.interface", "gtk-theme", "'Adwaita'")
    fake_env.gsettings_set("org.gnome.desktop.interface", "gtk-theme", "'Orchis-Dark'")
    eng = make_engine(fake_env)
    eng.apply(Settings())
    assert eng.revert() == []
    assert fake_env.gs[("org.gnome.desktop.interface", None)]["gtk-theme"] == "'Orchis-Dark'"
    assert fake_env.gsettings_user_set("org.gnome.desktop.interface", "gtk-theme") is True


def test_new_file_is_removed_on_revert(fake_env):
    eng = make_engine(fake_env)
    eng.apply(Settings())
    css = fake_env.config / "gtk-4.0/gtk.css"
    assert css.exists()
    eng.revert("t")
    assert not css.exists()


def test_disabling_a_target_reverts_it(fake_env):
    eng = make_engine(fake_env)
    eng.apply(Settings())
    res = eng.apply(Settings(targets={"t": False}))
    assert [r.status for r in res] == ["reverted"]
    assert not (fake_env.config / "gtk-4.0/gtk.css").exists()


def test_broken_target_does_not_stop_others(fake_env):
    @dataclass
    class Boom(Target):
        def plan(self, ctx):
            raise RuntimeError("bad")

    eng = Engine(fake_env, [Boom(id="b", name="Boom"), FileTarget(id="t", name="Test")])
    res = {r.target: r.status for r in eng.apply(Settings())}
    assert res == {"b": "failed", "t": "applied"}


def test_dry_run_changes_nothing(fake_env):
    fake_env.dry_run = True
    eng = make_engine(fake_env)
    eng.apply(Settings())
    assert not (fake_env.config / "gtk-4.0/gtk.css").exists()
    assert fake_env.commands == []


# ---- review regressions ---------------------------------------------------------------
@dataclass
class TwoCss(Target):
    folder: str = ""

    def plan(self, ctx):
        return [WriteFile(ctx.env.config / self.folder / "gtk.css", f"/* {self.id} */")]


def test_backups_of_same_named_files_never_collide(fake_env):
    """gtk-3.0/gtk.css and gtk-4.0/gtk.css must keep separate originals, whatever the order."""
    g3, g4 = fake_env.config / "gtk-3.0/gtk.css", fake_env.config / "gtk-4.0/gtk.css"
    for p, text in ((g3, "mine3"), (g4, "mine4")):
        p.parent.mkdir(parents=True)
        p.write_text(text)
    eng = Engine(fake_env, [TwoCss(id="a", folder="gtk-3.0"), TwoCss(id="b", folder="gtk-4.0")])
    eng.apply(Settings())
    eng.revert("a")
    eng.apply(Settings())          # re-records a, while b's copy still exists
    assert eng.revert() == []
    assert (g3.read_text(), g4.read_text()) == ("mine3", "mine4")
    assert not list((fake_env.state / "liquid-glass/backup/files").iterdir())   # copies cleaned up


def test_flatpak_override_is_undone_item_by_item(fake_env):
    from fedoraglass.targets.base import FlatpakOverride

    @dataclass
    class Fp(Target):
        ov: FlatpakOverride = FlatpakOverride()

        def plan(self, ctx):
            return [self.ov]

    f = fake_env.data / "flatpak/overrides/global"
    f.parent.mkdir(parents=True)
    f.write_text("[Context]\nfilesystems=~/Games:ro;\n")
    gtk = Fp(id="gtk", ov=FlatpakOverride(filesystems=("xdg-config/gtk-4.0:ro",)))
    qt = Fp(id="qt", ov=FlatpakOverride(filesystems=("xdg-config/Kvantum:ro",), env=(("QT_STYLE_OVERRIDE", "kvantum"),)))
    eng = Engine(fake_env, [gtk, qt])
    eng.apply(Settings())
    eng.apply(Settings())                                     # idempotent
    text = f.read_text()
    assert "filesystems=~/Games:ro;xdg-config/gtk-4.0:ro;xdg-config/Kvantum:ro;" in text
    assert "QT_STYLE_OVERRIDE=kvantum" in text
    # The user adds their own override afterwards; reverting qt only removes qt's items.
    f.write_text(text.replace("Kvantum:ro;", "Kvantum:ro;xdg-music;"))
    eng.revert("qt")
    text = f.read_text()
    assert "xdg-config/Kvantum" not in text and "QT_STYLE_OVERRIDE" not in text
    assert "xdg-config/gtk-4.0:ro" in text and "xdg-music" in text
    eng.revert()
    assert f.read_text().strip() == "[Context]\nfilesystems=~/Games:ro;xdg-music;"


def test_revert_removes_token_files_and_watcher_sees_nothing_applied(fake_env):
    eng = make_engine(fake_env)
    eng.apply(Settings())
    assert eng.is_applied()
    eng.revert()
    assert not eng.is_applied()
    assert not (fake_env.config / "liquid-glass/tokens.json").exists()


def test_write_never_follows_planted_temp_links(fake_env):
    victim = fake_env.home / "victim"
    victim.write_text("safe")
    css = fake_env.config / "gtk-4.0/gtk.css"
    css.parent.mkdir(parents=True)
    (css.parent / ".gtk.css.lg-tmp").symlink_to(victim)     # the old fixed temp name
    make_engine(fake_env).apply(Settings())
    assert victim.read_text() == "safe"


def test_revert_never_deletes_a_folder_at_a_target_path(fake_env):
    """A folder where we'd write makes the target fail, and revert leaves the folder alone."""
    css = fake_env.config / "gtk-4.0/gtk.css"
    css.mkdir(parents=True)
    (css / "keep.txt").write_text("mine")
    eng = make_engine(fake_env)
    assert [r.status for r in eng.apply(Settings())] == ["failed"]
    eng.revert()
    assert (css / "keep.txt").read_text() == "mine"


def test_revert_keeps_current_file_when_backup_copy_is_lost(fake_env):
    css = fake_env.config / "gtk-4.0/gtk.css"
    css.parent.mkdir(parents=True)
    css.write_text("original")
    eng = make_engine(fake_env)
    eng.apply(Settings())
    for f in (fake_env.state / "liquid-glass/backup/files").iterdir():
        f.unlink()
    assert eng.revert() != []
    assert css.exists()           # still themed, not gone


def test_untouched_list_is_not_recorded_as_a_change(fake_env):
    from fedoraglass.targets.base import ListEdit

    @dataclass
    class Ext(Target):
        def plan(self, ctx):
            return [ListEdit("org.gnome.shell", "enabled-extensions", add=("a@b",))]

    fake_env.gs[("org.gnome.shell", None)] = {"enabled-extensions": "['a@b']"}
    eng = Engine(fake_env, [Ext(id="e", name="Ext")])
    eng.apply(Settings())
    assert not eng.is_applied()


def test_gui_subcommand_passes_its_options_through(monkeypatch):
    from fedoraglass import __main__ as cli
    seen = {}
    monkeypatch.setattr(cli, "cmd_gui", lambda a: seen.setdefault("args", a.qt_args) and 0)
    cli.main(["gui", "--screenshot", "out.png", "--page", "1"])
    assert seen["args"] == ["--screenshot", "out.png", "--page", "1"]


def test_revert_removes_folders_it_created_but_keeps_ones_in_use(fake_env):
    @dataclass
    class Deep(Target):
        def plan(self, ctx):
            base = ctx.env.data / "gnome-shell/extensions/x@y"
            return [WriteFile(base / "a.js", "a"), WriteFile(base / "sub/b.js", "b")]

    existing = fake_env.data / "gnome-shell"
    existing.mkdir(parents=True)
    eng = Engine(fake_env, [Deep(id="d", name="Deep")])
    eng.apply(Settings())
    assert (fake_env.data / "gnome-shell/extensions/x@y/sub/b.js").is_file()
    (fake_env.data / "gnome-shell/extensions/mine.txt").write_text("user file")
    assert eng.revert() == []
    assert not (fake_env.data / "gnome-shell/extensions/x@y").exists()
    assert (fake_env.data / "gnome-shell/extensions/mine.txt").is_file()   # not empty: kept
    assert existing.is_dir()


# ---- per-part overrides -------------------------------------------------------------
def test_parts_are_cleaned():
    s = Settings(parts={
        "panel": {"tint": "#ff0000", "radius": 99, "frost": float("nan"), "bogus": 1, "bleed": "x"},
        "nonsense": {"radius": 4}, "windows": "not a dict", "terminal": {"tint": "red"},
        "calendar": {"refraction": 3, "reflections": -2},
    }).normalized()
    assert s.parts == {"panel": {"tint": "#ff0000", "radius": 32},
                       "calendar": {"refraction": 1.0, "reflections": 0.0}}


def test_old_files_without_parts_still_load(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text('{"frost": 0.3, "radius": 12}')
    s = settings.load(p)
    assert s.parts == {} and s.frost == 0.3
    p.write_text('{"parts": [1, 2]}')
    assert settings.load(p).parts == {}


def test_parts_follow_global_until_overridden():
    base = palette.build(Settings(), dark=True)
    for name in settings.PARTS:
        assert base.parts[name]["radius"] == base.radius
        assert base.parts[name]["blur"] == base.blur_radius
    assert (base.panel_radius, base.menu_radius, base.window_radius) == (18, 18, 18)

    t = palette.build(Settings(parts={
        "panel": {"radius": 4, "frost": 1.0, "tint": "#ff0000", "tint_strength": 1.0},
        "quicksettings": {"radius": 30}, "windows": {"radius": 10, "frost": 0.0},
    }), dark=True)
    assert (t.panel_radius, t.menu_radius, t.window_radius) == (4, 30, 10)
    assert t.panel_blur > t.blur_radius > t.window_blur
    assert t.chrome.r > base.chrome.r and t.chrome.a > base.chrome.a        # red, frostier panel
    assert t.popover == base.popover and t.parts["arcmenu"]["popover"] == base.popover
    assert t.window.a < base.window.a                                        # clearer windows
    assert t.radius == 18                                                    # the global value is untouched


def test_part_lens_and_bleed():
    t = palette.build(Settings(parts={"calendar": {"refraction": 0.0, "bleed": 1.0, "reflections": 0.0}}), dark=True)
    cal, qs = t.parts["calendar"], t.parts["quicksettings"]
    assert cal["lens_bend"] == 0 and qs["lens_bend"] > 0
    assert cal["bleed"] > qs["bleed"] and cal["glare"] == 0 < qs["glare"]


def test_bleed_token():
    assert palette.build(Settings(), dark=True).bleed == pytest.approx(0.6 * (1 - 0.4 * 0.45), abs=1e-3)
    assert palette.build(Settings(bleed=0), dark=True).bleed == 0
    assert palette.build(Settings(reduce_transparency=True), dark=True).bleed == 0
    assert palette.build(Settings(bleed=0.1), dark=True).bleed < palette.build(Settings(bleed=0.9), dark=True).bleed
    assert Settings(bleed=9).normalized().bleed == 1.0


def test_default_look_is_clear_and_vivid():
    t = palette.build(Settings(), dark=True)
    assert t.vibrancy == pytest.approx(1.7, abs=0.03)
    assert Settings().tint_strength == 0.06


def test_tokens_json_exports_parts():
    out = json.loads(palette.build(Settings(), dark=True).to_json())
    assert out["parts"]["panel"]["chrome"].startswith("#") and out["bleed"] > 0
    assert out["panel_radius"] == 18


def test_version_is_the_same_everywhere():
    # The app, the RPM and the Shell extension must ship one version.
    root = Path(__file__).resolve().parent.parent
    spec = re.search(r"^Version:\s*(\S+)", (root / "packaging/fedora-glass.spec").read_text(), re.M).group(1)
    meta = json.loads((root / "fedoraglass/data/extension/liquid-glass@djshiye.github.io/metadata.json").read_text())
    assert fedoraglass.__version__ == spec == meta["version-name"]


def test_one_damaged_value_costs_only_that_setting(tmp_path):
    """A bad value used to reset every setting to the defaults (and the next Apply saved them)."""
    import json
    from fedoraglass import settings as settings_mod
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({"frost": "lots", "radius": 9, "overview_off": True, "lock_dim": None,
                             "targets": {"terminal": False}}))
    s = settings_mod.load(p)
    assert s.radius == 9 and s.overview_off is True and s.targets == {"terminal": False}
    assert s.frost == settings_mod.Settings.frost and s.lock_dim == settings_mod.Settings.lock_dim
