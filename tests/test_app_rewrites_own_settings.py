"""Apps rewrite their own settings files (Vencord from what it holds in memory, with its own
4-space indent, on every setting it stores; qBittorrent on every exit). Before, any byte
change there made the app say "Another app replaced the Fedora Glass look for Discord" for
good, even right after Apply. Only our keys count now."""
from __future__ import annotations

import json

from fedoraglass.engine import Backup, Engine
from fedoraglass.settings import Settings
from fedoraglass.targets import apps as ta
from fedoraglass.unmerge import ours_written, still_ours


def _discord(fake_env):
    v = fake_env.config / "Vencord"
    (v / "settings").mkdir(parents=True)
    (fake_env.config / "discord").mkdir(parents=True, exist_ok=True)     # Discord "installed"
    sp = v / "settings/settings.json"
    sp.write_text(json.dumps({"enabledThemes": ["other.css"], "plugins": {"a": {"enabled": True}}}, indent=4))
    eng = Engine(fake_env, targets=[ta.Discord()])
    eng.apply(Settings())
    return eng, sp


def _vencord_saves(sp, **change):
    """What Vencord does: its own copy, with a change, written back with indent 4."""
    data = json.loads(sp.read_text())
    data.update(change)
    sp.write_text(json.dumps(data, indent=4))


def test_vencord_rewriting_its_settings_is_not_a_replaced_look(fake_env):
    _eng, sp = _discord(fake_env)
    assert "liquid-glass.theme.css" in json.loads(sp.read_text())["enabledThemes"]
    assert Backup(fake_env).overwritten() == []
    _vencord_saves(sp, notifications={"timeout": 5000})
    assert Backup(fake_env).overwritten() == []
    # The user turns another Vencord theme on: ours is still there.
    _vencord_saves(sp, enabledThemes=["other.css", "liquid-glass.theme.css", "third.css"])
    assert Backup(fake_env).overwritten() == []


def test_discord_open_during_apply_drops_our_theme_and_says_how_to_fix_it(fake_env):
    """Vencord writes its in-memory settings back while Discord is open: our theme really is
    off then, and Apply again alone would be undone the same way."""
    _eng, sp = _discord(fake_env)
    _vencord_saves(sp, enabledThemes=["other.css"])
    b = Backup(fake_env)
    assert b.overwritten() == ["discord"]
    assert b.overwritten_by_apps() == ["discord"]


def test_reapply_after_discord_is_closed_clears_it(fake_env):
    eng, sp = _discord(fake_env)
    _vencord_saves(sp, enabledThemes=["other.css"])
    eng.apply(Settings())
    assert Backup(fake_env).overwritten() == []
    assert json.loads(sp.read_text())["enabledThemes"] == ["other.css", "liquid-glass.theme.css"]


def test_old_records_without_our_values_judge_by_name(fake_env):
    """A backup from before this fix knows only the keys: our theme name still there is enough."""
    _eng, sp = _discord(fake_env)
    b = Backup(fake_env)
    for e in b.data["files"].values():
        e.pop("set", None)
    b.save()
    _vencord_saves(sp, notifications={"timeout": 1})
    assert Backup(fake_env).overwritten() == []
    _vencord_saves(sp, enabledThemes=[])
    assert Backup(fake_env).overwritten() == ["discord"]


def test_a_whole_file_of_ours_replaced_is_still_noticed(fake_env):
    _eng, _sp = _discord(fake_env)
    theme = fake_env.config / "Vencord/themes/liquid-glass.theme.css"
    theme.write_text("/* someone else's */\n")
    b = Backup(fake_env)
    assert b.overwritten() == ["discord"] and b.overwritten_by_apps() == []


def test_still_ours_formats():
    spec = ("ini", "Preferences", ("General\\UseCustomUITheme",))
    wrote = ours_written("[Preferences]\nGeneral\\UseCustomUITheme=true\n", spec)
    assert still_ours("[Other]\nx=1\n[Preferences]\nfoo=2\nGeneral\\UseCustomUITheme=true\n", spec, wrote)
    assert not still_ours("[Preferences]\nGeneral\\UseCustomUITheme=false\n", spec, wrote)
    conf = ("conf", ("color_theme",))
    w = ours_written('color_theme = "fedora-glass"\n', conf)
    assert still_ours('a = 1\ncolor_theme = "fedora-glass"\n', conf, w)
    assert not still_ours('color_theme = "Default"\n', conf, w)
    # VS Code settings with comments can't be read: nothing says our keys are gone.
    js = ("json", ("workbench.colorTheme",))
    assert still_ours('// mine\n{"workbench.colorTheme": "Dracula"}', js, {"workbench.colorTheme": "Fedora Glass Dark"})
