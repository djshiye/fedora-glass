"""ActionBar, the taskbar that takes Dash to Panel's place in Elite: Everglass gives it the same
look, starts on the desktop with it, and the app counts it as the panel."""
from __future__ import annotations

import json
import re

import pytest

from everglass.engine import Engine
from everglass.render import shell as rs
from everglass.settings import Settings
from everglass.targets import shell as ts
from everglass.targets.base import GReset, GSet, WriteFile
from test_shell import install, tokens

AB = "org.gnome.shell.extensions.actionbar"


def _plan(env, target, settings=None):
    return target.plan(Engine(env, ts.TARGETS).context(settings or Settings()))


def test_it_gets_dash_to_panels_look(fake_env):
    """The keys have the same names and types, so both panels get the same values."""
    def values(target):
        return [(type(a), a.key, getattr(a, "value", None)) for a in _plan(fake_env, target)]
    assert values(ts.ActionBar()) == values(ts.DashToPanel())
    assert {a.schema for a in _plan(fake_env, ts.ActionBar()) if isinstance(a, (GSet, GReset))} == {AB}


def test_apply_and_restore(fake_env):
    install(fake_env, ts.USER_THEME, ts.ACTIONBAR)
    before = {"hide-overview-on-startup": "false", "trans-use-custom-bg": "false", "dot-size": "5"}
    fake_env.gs[(AB, None)] = dict(before)
    engine = Engine(fake_env, ts.TARGETS)
    got = {r.target: r for r in engine.apply(Settings())}
    assert got["actionbar"].status == "applied" and got["dash-to-panel"].status == "skipped"
    now = fake_env.gs[(AB, None)]
    assert now["trans-use-custom-bg"] == "true" and now["dot-size"] == "3"
    assert now["hide-overview-on-startup"] == "true", "GNOME starts on the desktop, as with Dash to Panel"
    engine.revert()
    assert {k: fake_env.gs[(AB, None)][k] for k in before} == before


def test_switched_off_it_is_left_alone(fake_env):
    install(fake_env, ts.ACTIONBAR, on=False)
    fake_env.gs[(AB, None)] = {"hide-overview-on-startup": "false", "trans-use-custom-bg": "false"}
    got = {r.target: r for r in Engine(fake_env, ts.TARGETS).apply(Settings())}
    assert got["actionbar"].message == "ActionBar is installed but switched off"
    assert fake_env.gs[(AB, None)] == {"hide-overview-on-startup": "false", "trans-use-custom-bg": "false"}


@pytest.mark.parametrize("uuid, on", [(None, False), (ts.ACTIONBAR, True)])
def test_gnome_starts_on_the_desktop_with_it(fake_env, uuid, on):
    if uuid:
        install(fake_env, uuid)
    ctx = Engine(fake_env, ts.TARGETS).context(Settings())
    w = next(a for a in ts.GlassEffects().plan(ctx) if isinstance(a, WriteFile) and a.path.name == "shell-glass.json")
    assert json.loads(w.content)["desktop"]["startOnDesktop"] is on


def test_previews_are_solid_while_the_glass_is_paused():
    """Their box is painted see-through by ActionBar itself (preview-custom-opacity)."""
    t = tokens(0.5, True)
    css = rs.render_paused_css(t)
    rule = re.search(r"#uiGroup #actionbarPreviews \{[^}]*background-color: rgba\([^)]*, ?([\d.]+)\)", css)
    assert rule and float(rule.group(1)) >= rs.PAUSED_ALPHA
    assert "#actionbarPreviews" not in rs.render_paused_css(t, actionbar=False)
