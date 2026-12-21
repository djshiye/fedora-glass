"""An update that didn't change the glass asks for no log out: the extension's metadata.json
carries a fingerprint of the glass's own files, and GNOME Shell hands back the one it loaded."""

from __future__ import annotations

import json

import pytest

from fedoraglass import __version__
from fedoraglass.render import glass as rg
from fedoraglass.settings import Settings
from fedoraglass.targets import shell as ts
from test_wait_for_glass import desktop

OLD = "1.0.0"


def _loaded(env, mark):
    """GNOME runs a glass loaded from an older release, with this fingerprint (None: from
    before there was one)."""
    env.ext_version[rg.UUID] = OLD
    if mark is not None:
        env.ext_glass_id[rg.UUID] = mark


def test_the_same_glass_from_an_older_version_is_running(fake_env):
    _loaded(fake_env, rg.own_glass_id())
    assert ts.glass_state(fake_env).kind == "running"
    assert ts.glass_problem(fake_env) == ("", "", "")


@pytest.mark.parametrize("mark", ["0123456789abcdef", "", None])
def test_another_glass_or_none_at_all_is_old(fake_env, mark):
    _loaded(fake_env, mark)
    assert ts.glass_state(fake_env).kind == "old"
    assert ts.glass_problem(fake_env)[0] == "old"


def test_a_newer_version_is_left_as_it_was(fake_env):
    fake_env.ext_version[rg.UUID] = "999.0"
    fake_env.ext_glass_id[rg.UUID] = "0123456789abcdef"
    assert ts.glass_state(fake_env).kind == "running"


@pytest.mark.parametrize("same, restart", [(True, False), (False, True)])
def test_the_app_asks_to_log_out_only_for_another_glass(fake_env, same, restart):
    Backend = pytest.importorskip("fedoraglass.gui.backend").Backend
    engine = desktop(fake_env)
    engine.apply(Settings())
    _loaded(fake_env, rg.own_glass_id() if same else "0123456789abcdef")
    assert Backend._restart_state(engine, True) == (same, restart)


def test_the_id_follows_every_file_and_not_the_version():
    files = rg.extension_files()
    mark = rg.glass_id(files)
    assert mark == rg.own_glass_id() == json.loads(files["metadata.json"])["glass-id"]
    assert len(mark) == 16
    for name, text in files.items():
        if name == "metadata.json":
            changed = text.replace("Real glass", "Real glasz")
        else:
            changed = text + " "
        assert rg.glass_id({**files, name: changed}) != mark, name
    bumped = files["metadata.json"].replace(f'"version-name": "{__version__}"', '"version-name": "999.0"')
    assert bumped != files["metadata.json"]
    assert rg.glass_id({**files, "metadata.json": bumped}) == mark


def test_the_written_metadata_is_the_shipped_one_with_the_id_added():
    shipped = (rg.SOURCE / "metadata.json").read_text(encoding="utf-8")
    written = rg.extension_files()["metadata.json"]
    data = json.loads(written)
    assert list(data)[-1] == "glass-id"
    assert {k: v for k, v in data.items() if k != "glass-id"} == json.loads(shipped)
    # Every shipped line is still there as it was, and the file ends as before.
    assert written.startswith(shipped.rpartition("\n}")[0] + ",\n") and written.endswith("\n}\n")
    assert "glass-id" not in shipped


def test_an_update_with_the_same_glass_applies_the_shell_parts_at_once(fake_env):
    engine = desktop(fake_env)
    _loaded(fake_env, rg.own_glass_id())
    got = {r.target: r.status for r in engine.apply(Settings())}
    assert {got[t] for t in ("shell", "glass", "dash-to-panel", "arcmenu", "spawn")} == {"applied"}


def test_a_second_apply_writes_nothing_and_the_login_step_sees_current_files(fake_env):
    from fedoraglass import __main__ as cli
    engine = desktop(fake_env)
    engine.apply(Settings())
    d = ts.GlassEffects().ext_dir(fake_env)
    before = {p.name: (p.stat().st_mtime_ns, p.stat().st_ino) for p in d.iterdir()}
    engine.apply(Settings())
    assert {p.name: (p.stat().st_mtime_ns, p.stat().st_ino) for p in d.iterdir()} == before
    assert cli.glass_files_current(engine)
    assert cli.update_glass_before_login(engine) is False
