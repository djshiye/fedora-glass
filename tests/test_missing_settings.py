"""A part whose settings this PC doesn't have (Dash to Panel's schema not found, keys an
update renamed) says "skipped" with the reason, not "applied" after changing nothing."""
from __future__ import annotations

from fedoraglass.engine import Engine
from fedoraglass.settings import Settings
from fedoraglass.targets.base import GSet, Target, WriteFile
from fedoraglass.targets.shell import DASH_TO_PANEL, DashToPanel

DTP = ("org.gnome.shell.extensions.dash-to-panel", None)


def _dtp_installed(env):
    d = env.data / "gnome-shell/extensions" / DASH_TO_PANEL
    d.mkdir(parents=True)
    (d / "metadata.json").write_text("{}")
    env.gs[("org.gnome.shell", None)] = {"enabled-extensions": f"['{DASH_TO_PANEL}']",
                                         "disabled-extensions": "@as []"}


def test_dash_to_panel_without_its_schema_is_skipped_with_the_reason(fake_env):
    _dtp_installed(fake_env)
    (r,) = Engine(fake_env, [DashToPanel()]).apply(Settings())
    assert r.status == "skipped", r
    assert r.message == ("The settings of Dash to Panel couldn't be found (this version of Dash to Panel may "
                         "be too new or too old for Fedora Glass). Nothing was changed.")
    assert DTP not in fake_env.gs


class _Part(Target):
    def __init__(self, acts):
        super().__init__(id="p", name="Part", group="Apps", summary="s")
        self._acts = acts

    def detect(self, env):
        from fedoraglass.targets.base import Detection
        return Detection(True)

    def plan(self, ctx):
        return self._acts


def test_a_part_with_some_of_its_settings_still_applies(fake_env):
    fake_env.gs[("org.example", None)] = {"a": "1"}
    (r,) = Engine(fake_env, [_Part([GSet("org.example", "a", "2"), GSet("org.example", "gone", "3")])]).apply(Settings())
    assert r.status == "applied" and fake_env.gs[("org.example", None)]["a"] == "2"


def test_a_part_that_wrote_its_files_applies_even_without_its_optional_settings(fake_env):
    f = fake_env.config / "part/style.css"
    (r,) = Engine(fake_env, [_Part([WriteFile(f, "x"), GSet("org.example", "gone", "3")])]).apply(Settings())
    assert r.status == "applied" and f.read_text() == "x"
