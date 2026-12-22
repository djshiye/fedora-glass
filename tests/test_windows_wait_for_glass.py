"""App windows wait for the glass, too. GNOME only starts the glass at the next login, but up to
1.7.20 a first Apply made every app see-through at once: until the log out the words of the window
below stood sharp between a window's own words. Now the apps get the same colours, solid, and the
watcher lets the glass through as soon as it runs."""
from __future__ import annotations

import dataclasses
import re

import pytest

from fedoraglass import __main__ as cli
from fedoraglass import palette
from fedoraglass.engine import Engine, read_pending
from fedoraglass.render import glass as rg
from fedoraglass.settings import Settings
from fedoraglass.targets import all_targets
from fedoraglass.targets import shell as ts
from test_shell import install

WINDOWS = {"gtk4", "gtk3", "qt", "ptyxis", "gnome-terminal", "kitty", "ghostty", "alacritty", "foot"}
SOLID = palette.build(Settings(reduce_transparency=True), dark=True).window.css
GLASS = palette.build(Settings(), dark=True).window.css


def desktop(env) -> Engine:
    """A new user's desktop: GNOME as it comes, dark, nothing of ours on it."""
    install(env, ts.USER_THEME)
    env.gs[("org.gnome.desktop.interface", None)] = {"color-scheme": "'prefer-dark'"}
    env.gs[("org.gnome.shell", None)] = {"enabled-extensions": "@as []", "disabled-extensions": "@as []"}
    env.gs[("org.gnome.shell.extensions.user-theme", None)] = {"name": "''"}
    return Engine(env)


def window(env) -> str:
    """The colour of GTK 4 windows in the dark style, as GNOME's apps read it now."""
    css = (env.config / "gtk-4.0/gtk.css").read_text()
    dark = css[css.index("@media (prefers-color-scheme: dark)"):]
    return re.search(r"@define-color window_bg_color ([^;]+);", dark)[1]


def busy(env):
    """GNOME gives no answer about its extensions."""
    run = env.run

    def slow(argv, timeout=30):
        r = run(argv, timeout)
        return dataclasses.replace(r, code=1, out="") if "org.gnome.Shell.Extensions.GetExtensionInfo" in argv else r
    env.run = slow


def test_solid_means_solid():
    assert SOLID.startswith("rgb(") and GLASS.startswith("rgba(")


def test_a_first_apply_leaves_windows_solid_until_the_glass_runs(fake_env):
    engine = desktop(fake_env)
    fake_env.glass_loaded = False
    got = {r.target: r.status for r in engine.apply(Settings())}
    assert got["gtk4"] == got["gtk3"] == "applied" and got["shell"] == "info"
    assert window(fake_env) == SOLID
    assert {"gtk4", "gtk3", "shell"} <= read_pending()
    # Apply again before the log out: still solid, still waiting.
    engine.apply(dataclasses.replace(Settings(), frost=0.2))
    assert window(fake_env).startswith("rgb(") and "gtk4" in read_pending()
    # The next login: the glass starts, and the windows turn to glass by themselves.
    fake_env.glass_loaded = True
    assert cli.finish_pending(engine, sleep=lambda s: None)
    assert window(fake_env) == GLASS        # the saved look: here the one it comes with
    assert not read_pending()


def test_with_the_glass_running_windows_are_see_through_at_once(fake_env):
    desktop(fake_env).apply(Settings())
    assert window(fake_env) == GLASS and not read_pending()


def test_the_glass_of_an_older_version_is_still_glass(fake_env):
    # Right after an update GNOME runs the old version's code until the next login.
    engine = desktop(fake_env)
    fake_env.gs[("org.gnome.shell", None)]["enabled-extensions"] = f"['{rg.UUID}']"
    fake_env.ext_info[rg.UUID], fake_env.ext_version[rg.UUID] = ("1.0", ""), "1.7.2"
    got = {r.target: r.status for r in engine.apply(Settings())}
    assert got["shell"] == "info"           # the Shell parts need the new one
    assert window(fake_env) == GLASS and "gtk4" not in read_pending()


def test_a_busy_shell_turns_no_window_solid(fake_env):
    engine = desktop(fake_env)
    engine.apply(Settings())
    busy(fake_env)
    engine.apply(dataclasses.replace(Settings(), frost=0.2))
    assert window(fake_env).startswith("rgba(")


@pytest.mark.parametrize("state, error, want", [
    ("6.0", "", "rgba("),               # still to be started: GNOME loads its extensions one by one
    ("3.0", "", "rgba("),               # being loaded right now
    ("3.0", "it broke", "rgb("),        # GNOME won't start it
    ("4.0", "", "rgb("),                # made for another GNOME
])
def test_an_apply_by_itself_at_login_only_makes_solid_what_gets_no_glass(fake_env, state, error, want):
    engine = desktop(fake_env)
    engine.apply(Settings())
    fake_env.gs[("org.gnome.shell", None)]["enabled-extensions"] = f"['{rg.UUID}']"
    fake_env.ext_info[rg.UUID] = (state, error)
    engine.apply(dataclasses.replace(Settings(), frost=0.2), if_applied=True)
    assert window(fake_env).startswith(want)


def test_windows_that_wait_stay_solid_through_a_change_of_style(fake_env):
    engine = desktop(fake_env)
    fake_env.glass_loaded = False
    engine.apply(Settings())
    fake_env.gs[("org.gnome.desktop.interface", None)]["color-scheme"] = "'default'"
    engine.apply(Settings(), only={t.id for t in engine.targets if t.scheme_dependent}, if_applied=True)
    assert window(fake_env) == SOLID and "gtk4" in read_pending()


def test_with_our_glass_switched_off_nothing_waits(fake_env):
    engine = desktop(fake_env)
    fake_env.glass_loaded = False
    s = Settings()
    s.targets["glass"] = False
    engine.apply(s)
    assert window(fake_env) == GLASS and not read_pending()


def test_go_back_and_restore_forget_the_wait(fake_env):
    engine = desktop(fake_env)
    fake_env.glass_loaded = False
    engine.apply(Settings())
    engine.revert()
    assert not read_pending() and not (fake_env.config / "gtk-4.0/gtk.css").exists()


def test_the_solid_look_keeps_the_colours_and_the_buttons(fake_env):
    engine = desktop(fake_env)
    s = Settings(tint="#2040a0", tint_strength=0.5, button_style="shiny")
    clear, solid = engine.context(s), engine.context(s, solid=True)
    for a, b in ((clear.dark, solid.dark), (clear.light, solid.light)):
        assert b.window.with_alpha(1) == a.window.with_alpha(1) and b.window.a == b.view.a == 1
        assert (b.accent, b.button_style) == (a.accent, a.button_style)


def test_every_part_that_makes_windows_see_through_is_marked(fake_env):
    marked = {t.id for t in all_targets() if t.see_through}
    assert marked == WINDOWS
    # A part that is not marked, and does not wait whole, writes the same with and without glass.
    engine = desktop(fake_env)
    clear, solid = engine.context(Settings()), engine.context(Settings(), solid=True)
    for t in engine.targets:
        if t.id in marked or t.waits_for_glass or t.id == "glass":
            continue
        try:
            assert [repr(a) for a in t.plan(clear)] == [repr(a) for a in t.plan(solid)], t.id
        except OSError:
            pass            # that app's own files are not here to plan with
