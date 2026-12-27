"""The watcher rests in little memory between changes (everglass/watchrest.py): the same
process turns into a small script and back. Nothing may get lost on the way."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from everglass import __main__ as cli, watchrest
from tests.test_watch import GNOME, SCHEMAS, AccentEngine, FakeGio, FakeGLib

_REST = cli._rest       # before the tests' stand-in (see conftest.py)
IFACE = "org.gnome.desktop.interface"


@pytest.fixture
def rests(monkeypatch):
    """What the watcher handed over each time it went to rest (the exec itself is faked)."""
    out = []
    monkeypatch.setattr(cli, "_rest", out.append)
    monkeypatch.setattr(cli, "_engine", lambda: AccentEngine())
    monkeypatch.setattr(cli.settings_mod, "load_checked",
                        lambda: (type("S", (), {"scheme": "auto", "accent": "system"})(), None, True))
    monkeypatch.delenv(watchrest.STATE, raising=False)
    return out


def _run(monkeypatch, script=(), until=100.0, values=None):
    glib, gio = FakeGLib(), FakeGio({k: set(v) for k, v in GNOME.items()})
    gio.values.update(values or {})
    for t, schema, key, value in script:
        def step(schema=schema, key=key, value=value):
            gio.values[schema, key] = value
            gio.change(schema, key)
        glib.at(t, step)
    monkeypatch.setattr(cli, "disk_version", lambda: "99.0" if glib.now >= until else cli.__version__)
    monkeypatch.setattr(cli, "_gio", lambda: (gio, glib))
    return cli.cmd_watch(None)


def test_it_rests_once_things_are_quiet(monkeypatch, rests):
    _run(monkeypatch, [(10.0, IFACE, "color-scheme", "'prefer-dark'")])
    assert len(rests) == 1
    keys = {(schema, key): value for _i, schema, key, value in rests[0]["keys"]}
    assert keys[IFACE, "color-scheme"] == "'prefer-dark'"
    json.dumps(rests[0])


def test_a_change_whose_signal_is_still_coming_is_not_noted_as_seen(monkeypatch, rests):
    """GSettings reads the new value before it tells of it: the note must hold the old one."""
    glib_values = {(IFACE, "color-scheme"): "'default'"}
    orig = cli.Watcher.rest_state

    def changed_just_now(self):
        gio.values[IFACE, "color-scheme"] = "'prefer-dark'"
        return orig(self)
    gio = FakeGio({k: set(v) for k, v in GNOME.items()})
    gio.values.update(glib_values)
    glib = FakeGLib()
    monkeypatch.setattr(cli, "disk_version", lambda: "99.0" if glib.now >= 50 else cli.__version__)
    monkeypatch.setattr(cli, "_gio", lambda: (gio, glib))
    monkeypatch.setattr(cli.Watcher, "rest_state", changed_just_now)
    cli.cmd_watch(None)
    assert [v for _i, s, k, v in rests[0]["keys"] if (s, k) == (IFACE, "color-scheme")] == ["'default'"]


def test_it_stays_awake_while_shell_parts_wait_for_the_glass(monkeypatch, rests):
    monkeypatch.setattr(cli, "finish_pending", lambda *a, **k: False)
    _run(monkeypatch, until=600)
    assert rests == []
    _run(monkeypatch, until=cli.PENDING_RETRY_S + 100)      # FakeGLib's clock is not the watcher's
    monkeypatch.setattr(cli.time, "monotonic", lambda: 0.0)
    w = cli.Watcher(AccentEngine(), clock=lambda: 0.0)
    assert w.rest_state() is None
    w.clock = lambda: cli.PENDING_RETRY_S + 1
    assert w.rest_state() is not None


def _state(**more):
    keys = [[0, IFACE, "color-scheme", "'default'"], [2, IFACE, "accent-color", "'default'"],
            [1, "org.gnome.desktop.a11y.interface", "high-contrast", "'default'"]]
    return json.dumps({"keys": keys, "said": ["told"], "settings": "", "stamp": None, "slide_at": None,
                       "slide_mono": None, "lens_off": False, "got": [], **more})


@pytest.mark.parametrize("more, values, onlys", [
    ({"got": [cli.SCHEME]}, {}, [{"shell"}]),                                       # what woke it
    ({"got": [cli.SCHEME]}, {("org.gnome.desktop.a11y.interface", "high-contrast"): "true"}, [None]),   # and one more on the way
    ({"got": []}, {(IFACE, "accent-color"): "'red'"}, [None]),                      # only seen by its value
])
def test_waking_up_applies_what_changed_and_does_not_start_over(monkeypatch, rests, more, values, onlys):
    eng = AccentEngine()
    monkeypatch.setattr(cli, "_engine", lambda: eng)
    monkeypatch.setattr(cli.Watcher, "start", lambda self: pytest.fail("a fresh start"))
    monkeypatch.setenv(watchrest.STATE, _state(**more))
    _run(monkeypatch, values=values)
    assert eng.onlys == onlys
    assert watchrest.STATE not in os.environ, "not for the programs an Apply starts"
    assert "told" in cli._said, "a problem logged before the rest is not logged again"
    assert len(rests) == 1, "and it rests again"


def test_waking_up_for_the_clock_looks_at_once(monkeypatch, rests):
    polls = []
    monkeypatch.setattr(cli.Watcher, "poll", lambda self: polls.append(self.slide_at) or 75)
    monkeypatch.setenv(watchrest.STATE, _state(slide_at=5.0, slide_mono=7.0))
    assert _run(monkeypatch) == 75
    assert polls == [5.0]


@pytest.mark.parametrize("junk", ["", "{", "[]", "{}", '{"keys": [1], "said": []}'])
def test_a_note_it_cannot_read_is_a_fresh_start(monkeypatch, rests, junk):
    started = []
    monkeypatch.setattr(cli.Watcher, "start", lambda self: started.append(1))
    monkeypatch.setenv(watchrest.STATE, junk)
    _run(monkeypatch)
    assert started == [1]


def test_when_it_cannot_rest_it_goes_on_watching(monkeypatch, capsys):
    asked = []
    monkeypatch.setattr(watchrest, "become", lambda argv, state: asked.append((argv, state)) or OSError("no exec"))
    monkeypatch.setattr(sys, "orig_argv", ["python3", "-I", "-B", "-c", "code", "watch"])
    _REST({"keys": []})
    (argv, state), = asked
    assert argv[-2:] == ["everglass", "watch"] and Path(argv[3]).is_file()
    assert state["argv"] == [sys.executable, "-I", "-B", "-c", "code", "watch"], "back the way it was started"
    assert "staying awake" in capsys.readouterr().err


def test_when_the_resting_half_looks_for_itself(tmp_path):
    f = tmp_path / "settings.json"
    f.write_text("{}")
    s = {"settings": str(f), "stamp": watchrest.stamp(f), "slide_at": None, "slide_mono": None}
    assert not watchrest.due(s)
    f.write_text('{"tint": 1}')
    assert watchrest.due(s), "the app saved a look"
    s = {**s, "slide_at": 100.0, "slide_mono": 50.0}
    assert not watchrest.due(s, wall=lambda: 99.0, mono=lambda: 49.0)
    assert watchrest.due(s, wall=lambda: 100.0, mono=lambda: 49.0)
    assert watchrest.due(s, wall=lambda: 1.0, mono=lambda: 50.0), "a clock set back does not hold it"


def test_the_stamps_of_both_halves_agree(monkeypatch, tmp_path):
    f = tmp_path / "settings.json"
    f.write_text("{}")
    monkeypatch.setattr(cli.settings_mod, "settings_path", lambda: f)
    assert list(cli.Watcher._stamp()) == watchrest.stamp(f)


def test_the_resting_half_loads_nothing_of_everglass():
    text = Path(watchrest.__file__).read_text()
    assert "import everglass" not in text and "from ." not in text and "from everglass" not in text


# ---- the real thing: real processes, real GSettings ------------------------------------------
AWAKE = """
import sys
sys.path.insert(0, {root!r})
from everglass import __main__ as cli
class Eng:
    targets = (type("T", (), {{"id": "shell", "scheme_dependent": True}})(),)
    def look_on(self): return True
    def apply(self, s, only=None, if_applied=False, applied_only=False): print("apply", only, flush=True)
cli._engine = Eng
cli.update_after_upgrade = cli.finish_pending = lambda *a, **k: True
cli.settings_mod.load_checked = lambda: (type("S", (), {{"scheme": "auto", "accent": "system"}})(), None, True)
cli.REST_AFTER_S = 1
cli.Watcher.start = lambda self: (setattr(self, "pending_left", False), print("start", flush=True))
from gi.repository import Gio, GLib
sys.exit(cli._watch_gio(Gio, GLib))
"""


def _python_with_gi():
    for p in (sys.executable, "/usr/bin/python3", "/usr/bin/python3.12"):
        if shutil.which(p) and subprocess.run([p, "-c", "from gi.repository import Gio"], capture_output=True).returncode == 0:
            return p
    return None


def test_the_real_process_rests_and_wakes(tmp_path):
    py = _python_with_gi()
    if py is None or not shutil.which("glib-compile-schemas") or not shutil.which("gsettings"):
        pytest.skip("needs python gi, gsettings and glib-compile-schemas")
    (tmp_path / "s.gschema.xml").write_text(SCHEMAS)
    subprocess.run(["glib-compile-schemas", str(tmp_path)], check=True)
    # A copy, so the version on disk can change under it.
    root = tmp_path / "app"
    shutil.copytree(Path(cli.__file__).parent, root / "everglass", ignore=shutil.ignore_patterns("gui", "data", "__pycache__"))
    script = tmp_path / "awake.py"
    script.write_text(AWAKE.format(root=str(root)))
    env = {**os.environ, "GSETTINGS_SCHEMA_DIR": str(tmp_path), "GSETTINGS_BACKEND": "keyfile", "XDG_CONFIG_HOME": str(tmp_path / "config")}
    log = tmp_path / "log"

    def gset(schema, key, value):
        subprocess.run(["gsettings", "set", schema, key, value], check=True, env=env)

    def until(what, ok, seconds=15):
        end = time.monotonic() + seconds
        while not ok():
            assert p.poll() is None and time.monotonic() < end, f"{what}: {log.read_text()} {err.read_text()}"
            time.sleep(0.02)

    err = tmp_path / "err"
    gset(IFACE, "color-scheme", "default")
    with open(log, "w") as out, open(err, "w") as errs:
        p = subprocess.Popen([py, str(script)], stdout=out, stderr=errs, env=env)
    try:
        def resting():
            return b"watchrest.py" in Path(f"/proc/{p.pid}/cmdline").read_bytes()

        def awake():
            return not resting()
        until("rests", resting)
        time.sleep(0.5)         # listening by now
        gset(IFACE, "color-scheme", "prefer-dark")
        until("applies", lambda: "apply {'shell'}" in log.read_text())
        until("rests again", resting)
        # At once, as it is still starting: found by its value.
        gset("org.gnome.desktop.a11y.interface", "high-contrast", "true")
        until("applies the second", lambda: "apply None" in log.read_text())
        assert log.read_text().split("\n") == ["start", "apply {'shell'}", "apply None", ""], "one start, one Apply each"
        until("rests a third time", resting)
        time.sleep(0.5)
        # The app was removed (or an update is halfway): a change does not wake it into nothing.
        init = root / "everglass/__init__.py"
        text = init.read_text()
        init.unlink()
        gset(IFACE, "accent-color", "red")
        time.sleep(0.7)
        assert p.poll() is None and resting()
        init.write_text(text)
        # An update came: the next change ends it for the service to start the new version,
        # instead of waking into files that are being replaced.
        init.write_text('__version__ = "99.0"\n')
        gset(IFACE, "color-scheme", "default")
        assert p.wait(15) == 75
        assert "Everglass 99.0 was installed" in err.read_text()
        assert log.read_text().count("apply") == 2
    finally:
        p.kill()
        p.wait()
