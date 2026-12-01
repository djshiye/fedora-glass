"""Alt+Tab without window previews: built into the glass extension (alttab.js), replacing
the separate "Alt-Tab: No Window Previews" extension (alttab-no-previews@local)."""

from __future__ import annotations

import json
from dataclasses import replace

from fedoraglass.engine import Engine, parse_strv
from fedoraglass.render import glass as rg
from fedoraglass.settings import Settings
from fedoraglass.targets import shell as ts
from fedoraglass.targets.base import ListEdit

from test_shell import context, install, switch_on


def old_alt_tab_on(env):
    install(env, ts.OLD_ALT_TAB)
    switch_on(env, ts.OLD_ALT_TAB)


def enabled(env):
    return parse_strv(env.gs[("org.gnome.shell", None)]["enabled-extensions"])


def test_on_by_default_and_read_safely(tmp_path):
    assert Settings().alt_tab_no_previews is True
    assert Settings(alt_tab_no_previews="false").normalized().alt_tab_no_previews is False
    assert Settings(alt_tab_no_previews=None).normalized().alt_tab_no_previews is True


def test_config_tells_the_extension(fake_env):
    ctx = context(fake_env)
    assert rg.config(Settings(), ctx.tokens)["desktop"]["altTabApps"] is True
    assert rg.config(Settings(alt_tab_no_previews=False), ctx.tokens)["desktop"]["altTabApps"] is False


def test_extension_ships_the_module():
    assert "alttab.js" in rg.FILES
    assert (rg.SOURCE / "alttab.js").is_file()
    assert "./alttab.js" in (rg.SOURCE / "desktop.js").read_text()


def removals(acts):
    return [a for a in acts if isinstance(a, ListEdit) and ts.OLD_ALT_TAB in a.remove]


def test_apply_switches_the_old_extension_off_only_when_ours_does_the_job(fake_env):
    old_alt_tab_on(fake_env)
    ctx = context(fake_env)
    assert ctx.glass_running
    assert len(removals(ts.GlassEffects().plan(ctx))) == 1
    # Switched off in Fedora Glass: the old extension is left as it is.
    assert not removals(ts.GlassEffects().plan(context(fake_env, alt_tab_no_previews=False)))
    # The glass extension isn't running yet (first Apply, before a restart): the old one
    # keeps doing the job until then.
    assert not removals(ts.GlassEffects().plan(replace(ctx, glass_running=False)))


def test_no_old_extension_nothing_to_switch_off(fake_env):
    assert not removals(ts.GlassEffects().plan(context(fake_env)))
    install(fake_env, ts.OLD_ALT_TAB)       # installed but switched off
    assert not removals(ts.GlassEffects().plan(context(fake_env)))


def test_restore_switches_the_old_extension_on_again(fake_env):
    old_alt_tab_on(fake_env)
    engine = Engine(fake_env, [ts.GlassEffects()])
    engine.apply(Settings())
    assert ts.OLD_ALT_TAB not in enabled(fake_env)
    assert rg.UUID in enabled(fake_env)
    cfg = json.loads((fake_env.config / "liquid-glass/shell-glass.json").read_text())
    assert cfg["desktop"]["altTabApps"] is True
    assert engine.revert() == []
    assert ts.OLD_ALT_TAB in enabled(fake_env)
    assert rg.UUID not in enabled(fake_env)
