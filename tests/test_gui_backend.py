"""The customizer's backend: property round-trips, live tokens and the worker flows.

Runs headless (QT_QPA_PLATFORM=offscreen) against fake targets and a temp home,
so nothing on the machine is touched.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtGui = pytest.importorskip("PySide6.QtGui")

from fedoraglass import settings as settings_mod  # noqa: E402
from fedoraglass.env import Env, RunResult  # noqa: E402
from fedoraglass.settings import PRESETS  # noqa: E402
from fedoraglass.targets.base import Detection, Target, WriteFile  # noqa: E402


@pytest.fixture(scope="module")
def app():
    inst = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
    yield inst


class FakeEnv(Env):
    """No gsettings, no commands: a dark desktop with a blue accent."""

    def run(self, argv, timeout=30):
        if argv[:1] == ["gsettings"] and "get" in argv:
            key = argv[-1]
            return RunResult(0, {"color-scheme": "'prefer-dark'", "accent-color": "'blue'"}.get(key, ""), "")
        return RunResult(1, "", "not available in tests")

    def sleep(self, seconds):
        """No real waiting: with no Shell to ask, Restore would otherwise sit out its
        full 15 s wait for an answer, longer than the tests wait for it."""

    def which(self, name):
        return None


class FakeTarget(Target):
    def __init__(self, tid, group, available=True, path=None):
        super().__init__(id=tid, name=tid.title(), group=group, summary=f"{tid} summary",
                         notes=[f"{tid} note"])
        self._available = available
        self._path = path

    def detect(self, env):
        return Detection(self._available, "" if self._available else f"{self.name} is not installed")

    def plan(self, ctx):
        return [WriteFile(self._path, f"chrome {ctx.tokens.chrome.css}\n")]


class FakeEngine:
    def __init__(self, env, targets):
        from fedoraglass.engine import Engine
        self._real = Engine(env, targets)
        self.env = env
        self.targets = targets

    def __getattr__(self, name):
        return getattr(self._real, name)


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    return tmp_path


@pytest.fixture
def make_backend(app, home):
    from fedoraglass.gui.backend import Backend

    def make(targets=None, start=False):
        env = FakeEnv(home=home)
        targets = targets if targets is not None else [
            FakeTarget("alpha", "Desktop", path=home / "out/alpha.css"),
            FakeTarget("beta", "Apps", path=home / "out/beta.css"),
            FakeTarget("gamma", "Apps", available=False, path=home / "out/gamma.css"),
        ]
        b = Backend(env=env, engine_factory=lambda: FakeEngine(env, targets),
                    settings_path=home / "config/liquid-glass/settings.json", ui_dark=True, start=start)
        made.append(b)
        _KEEP.append(b)
        return b
    made = []
    yield make
    for b in made:
        b.waitIdle()


# Every backend stays alive for the whole run, as the app's one does. Freeing one in the
# middle of the run (its Qt objects with it) crashed a later test at random.
_KEEP: list = []



def test_property_round_trips(make_backend):
    b = make_backend()
    cases = {"frost": 0.8, "scheme": "light", "accent": "purple", "tint": "#112233",
             "tintStrength": 0.4, "radius": 24, "highlight": 0.2, "opacity": 0.6, "blur": 30,
             "reduceTransparency": True, "panelStyle": "docked", "panelMargin": 12,
             "blurAppWindows": False, "terminalOpacity": 0.5, "refraction": 0.2, "dispersion": 0.9,
             "vibrancy": 0.1, "glassPanel": False, "glassMenus": False, "glassOverview": False,
             "glassSeeWindows": False}
    for name, value in cases.items():
        b.setProperty(name, value)
        got = b.property(name)
        assert got == pytest.approx(value) if isinstance(value, float) else got == value, name
    s = b.settings()
    assert (s.frost, s.scheme, s.accent, s.radius, s.panel_style) == (0.8, "light", "purple", 24, "docked")


def test_overrides_use_minus_one_for_auto(make_backend):
    b = make_backend()
    assert b.property("opacity") == -1 and b.property("blur") == -1 and b.property("terminalOpacity") == -1
    b.setProperty("opacity", 0.5)
    assert b.settings().opacity == 0.5
    b.setProperty("opacity", -1)
    assert b.settings().opacity is None
    auto = b.property("autoValues")
    assert 0 < auto["opacity"] < 1 and auto["blur"] > 0


def test_invalid_values_are_normalized(make_backend):
    b = make_backend()
    b.setProperty("frost", 3.0)
    assert b.property("frost") == 1.0
    b.setProperty("radius", 99)
    assert b.property("radius") == 32
    b.setProperty("accent", "not-a-colour")
    assert b.property("accent") == "system"


def test_tokens_follow_frost(make_backend):
    b = make_backend()
    seen = []
    b.tokensChanged.connect(lambda: seen.append(True))
    b.setProperty("frost", 0.0)
    liquid = b.property("tokens")
    b.setProperty("frost", 1.0)
    frosted = b.property("tokens")
    assert seen, "tokensChanged must fire while the slider moves"
    assert isinstance(liquid["chrome"], QtGui.QColor)
    assert frosted["chrome"].alphaF() > liquid["chrome"].alphaF()
    assert frosted["blur_radius"] > liquid["blur_radius"]
    assert frosted["highlight"].alphaF() < liquid["highlight"].alphaF()
    assert frosted["frost"] == 1.0


def test_preview_scheme_switch(make_backend):
    b = make_backend()
    assert b.property("previewDark") is True
    assert b.property("tokens")["dark"] is True
    b.setProperty("previewDark", False)
    assert b.property("tokens")["dark"] is False
    assert b.property("lightTokens")["fg"] == b.property("tokens")["fg"]
    b.setProperty("scheme", "dark")          # choosing a style moves the preview with it
    assert b.property("previewDark") is True


def test_presets_and_dirty(make_backend):
    b = make_backend()
    assert b.property("dirty") is False
    assert b.property("activePreset") == "Balanced"
    for name in PRESETS:
        b.applyPreset(name)
        assert b.property("activePreset") == name
    assert b.property("dirty") is True
    b.discardChanges()
    assert b.property("dirty") is False


def test_targets_grouped_with_honest_state(make_backend):
    b = make_backend(start=True)
    assert b.waitIdle()
    assert b.property("targetsReady") is True
    groups = b.property("targets")
    assert [g["group"] for g in groups] == ["Desktop", "Apps"]
    items = {t["id"]: t for g in groups for t in g["items"]}
    assert items["gamma"]["available"] is False and "not installed" in items["gamma"]["detail"]
    assert items["alpha"]["notes"] == ["alpha note"]
    assert b.property("activeTargetCount") == 2
    b.setTargetEnabled("beta", False)
    assert b.settings().targets["beta"] is False
    assert b.property("activeTargetCount") == 1


def test_plan_apply_revert(make_backend, home):
    b = make_backend(start=True)
    assert b.waitIdle()
    b.setProperty("frost", 0.9)

    plans = []
    b.planReady.connect(plans.append)
    b.requestPlan()
    assert b.waitIdle()
    assert plans and {p["id"] for p in plans[0]} == {"alpha", "beta"}
    assert plans[0][0]["actions"][0]["text"].startswith("write ~/out/")
    assert not (home / "out/alpha.css").exists(), "Show changes must not change anything"

    results = []
    b.applyFinished.connect(results.append)
    b.apply()
    assert b.property("busy") is True
    assert b.waitIdle()
    assert b.property("busy") is False
    status = {r["id"]: r["status"] for r in results[0]}
    assert status == {"alpha": "applied", "beta": "applied", "gamma": "skipped"}
    assert (home / "out/alpha.css").is_file()
    saved = settings_mod.load(home / "config/liquid-glass/settings.json")
    assert saved.frost == pytest.approx(0.9)
    assert b.property("dirty") is False
    assert b.property("hasBackup") is True

    problems = []
    b.revertFinished.connect(problems.append)
    b.revert()
    assert b.waitIdle()
    assert problems == [[]]
    assert not (home / "out/alpha.css").exists()
    assert b.property("hasBackup") is False


def test_qml_loads(qml):
    """The whole window compiles and every component resolves."""
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent

    from fedoraglass.gui import app as gui_app
    comp = QQmlComponent(qml, QUrl.fromLocalFile(str(Path(gui_app.QML_DIR) / "Main.qml")))
    assert comp.status() == QQmlComponent.Status.Ready, comp.errorString()


def test_popups_compile_on_glass(qml):
    """A tooltip, a dropdown and the colour picker (all on PopupGlass) compile."""
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent

    from fedoraglass.gui import app as gui_app
    comp = QQmlComponent(qml)
    comp.setData(b"""
import QtQuick
import FedoraGlass
Item {
    width: 400; height: 300
    LgDropdown { model: [{ value: "a", label: "A", tip: "first" }]; value: "a"; tip: "pick" }
    LgToolTip { shown: true; text: "hello" }
    ColorPicker { }
}
""", QUrl.fromLocalFile(str(Path(gui_app.QML_DIR) / "popups.qml")))
    assert comp.status() == QQmlComponent.Status.Ready, comp.errorString()


def test_missing_icon_is_transparent_not_black(app):
    from PySide6.QtCore import QSize
    from fedoraglass.gui.icons import IconProvider
    pm = IconProvider().requestPixmap("no-such-icon-xyz", QSize(), QSize(16, 16))
    assert pm.toImage().pixelColor(0, 0).alpha() == 0


def test_apply_waits_for_the_startup_check_instead_of_being_dropped(make_backend, home):
    b = make_backend(start=True)          # the target check is running in the background
    b.setProperty("frost", 0.7)
    results = []
    b.applyFinished.connect(results.append)
    b.apply()
    assert b.waitIdle()
    assert results, "Apply was silently dropped while the target check ran"
    assert settings_mod.load(home / "config/liquid-glass/settings.json").frost == pytest.approx(0.7)


def test_desktop_only_changes_on_apply(make_backend, home):
    """Moving sliders, Undo and closing the app never touch the desktop; only Apply does."""
    b = make_backend()
    path = home / "config/liquid-glass/shell-glass.json"
    b._glass_live = True                   # the glass extension is running
    for v in (0.0, 0.4, 0.9):
        b.setProperty("refraction", v)
    b.setProperty("lockBlur", 30)
    assert not path.exists(), "a slider must not change the desktop before Apply"
    b.discardChanges()
    b.setProperty("refraction", 0.2)
    b.shutdown()
    assert not path.exists(), "closing with changes unapplied must not touch the desktop"



_CLOSED_WHILE_IT_READS = """
import sys, time
from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from fedoraglass.gui import app, backend

class Reading(backend.Backend):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._copy_task = backend._Task(lambda _report: time.sleep(100), self)
        self._copy_task.start()

backend.Backend = Reading
run = QGuiApplication.exec
QGuiApplication.exec = lambda *a: (QTimer.singleShot(0, QGuiApplication.quit), run())[1]
sys.exit(app.main([]))
"""


def test_the_app_can_be_closed_while_a_wallpaper_is_still_read(tmp_path):
    """GNOME's loaders take seconds for a large one, and nothing can stop them. Qt ended the app with a crash then."""
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "HOME": str(tmp_path), "PYTHONPATH": str(Path(__file__).parent.parent)}
    env.update({f"XDG_{k}_HOME": str(tmp_path / k.lower()) for k in ("CONFIG", "CACHE", "DATA", "STATE")})
    r = subprocess.run([sys.executable, "-c", _CLOSED_WHILE_IT_READS], capture_output=True, text=True, timeout=60, env=env)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "QThread" not in r.stderr


def test_part_overrides(make_backend):
    b = make_backend()
    seen = []
    b.settingsChanged.connect(lambda: seen.append(1))
    assert b.hasPart("panel", "radius") is False
    assert b.partValue("panel", "radius") == b.property("radius")              # follows the global value
    assert b.partValue("panel", "reflections") == pytest.approx(b.property("highlight"))
    b.setPart("panel", "radius", 4)
    b.setPart("panel", "tint", "#ff0000")
    b.setPart("nonsense", "radius", 4)                                          # ignored
    b.setPart("panel", "bogus", 4)                                              # ignored
    assert b.hasPart("panel", "radius") and b.partValue("panel", "radius") == 4
    assert b.property("parts") == {"panel": {"radius": 4, "tint": "#ff0000"}}
    assert len(seen) == 2
    assert b.property("tokens")["panel_radius"] == 4 and b.property("tokens")["menu_radius"] == 18
    assert b.property("tokens")["parts"]["panel"]["radius"] == 4
    assert b.property("dirty") is True
    b.clearPart("panel", "radius")
    assert b.hasPart("panel", "radius") is False and b.hasPart("panel", "tint")
    b.resetPart("panel")
    assert b.property("parts") == {}
    assert b.property("dirty") is False


def test_bleed_property(make_backend):
    b = make_backend()
    assert b.property("bleed") == pytest.approx(0.6)
    b.setProperty("bleed", 0.2)
    assert b.settings().bleed == pytest.approx(0.2)
    assert b.property("tokens")["bleed"] < 0.2 + 1e-9


def test_header_bar_properties(make_backend):
    b = make_backend()
    assert b.property("headerHeight") == 47 and b.property("headerOpacity") == -1
    b.setProperty("headerHeight", 40.6)
    b.setProperty("headerOpacity", 0.3)
    s = b.settings()
    assert (s.header_height, s.header_opacity) == (41, pytest.approx(0.3))
    b.setProperty("headerHeight", 500)
    b.setProperty("headerOpacity", -1)
    s = b.settings()
    assert (s.header_height, s.header_opacity) == (64, None)


def test_restart_files_only_after_header_change_and_only_on_click(make_backend, monkeypatch):
    from fedoraglass import openapps

    asked = []
    monkeypatch.setattr(openapps, "restart_files", lambda *a: asked.append("restart") or "done")
    monkeypatch.setattr(openapps, "files_busy", lambda bus: "")
    monkeypatch.setattr(openapps, "session_bus", lambda: object())
    monkeypatch.setattr(openapps, "stale_apps", lambda *a: [])
    b = make_backend(start=True)
    assert b.waitIdle()
    b.setProperty("frost", 0.8)
    b.apply()
    assert b.waitIdle()
    assert b.property("headerNote") == ""          # nothing about header bars changed

    b.setProperty("headerHeight", 40)
    b.apply()
    assert b.waitIdle()
    assert b.property("headerNote") == "pending"
    assert asked == [], "Apply must never quit Files by itself"

    monkeypatch.setattr(b._env, "which", lambda name: None)
    assert b.restartFiles() is False                # Files isn't installed in the fake env
    monkeypatch.setattr(b._env, "which", lambda name: "/usr/bin/nautilus" if name == "nautilus" else None)
    assert b.restartFiles() is True
    assert b.property("headerNote") == "pending"    # "restarted" only once it really ended
    assert b.waitIdle()
    assert asked == ["restart"]
    assert b.property("headerNote") == "restarted" and b.property("filesState") == "done"


def test_terminal_palette_is_reported_not_changed(make_backend, home, monkeypatch):
    from fedoraglass.targets.base import Detection
    from fedoraglass.targets.terminal import Ptyxis

    gs = {("org.gnome.Ptyxis", None): {"profile-uuids": "['aaaabbbbcccc']", "default-profile-uuid": "'aaaabbbbcccc'"},
          ("org.gnome.Ptyxis.Profile", "/org/gnome/Ptyxis/Profiles/aaaabbbbcccc/"): {"palette": "'gooey'"}}
    monkeypatch.setattr(Ptyxis, "detect", lambda self, env: Detection(True))
    monkeypatch.setattr(FakeEnv, "gsettings_get", lambda self, schema, key, path=None: gs.get((schema, path), {}).get(key))
    b = make_backend(targets=[Ptyxis()], start=True)
    assert b.waitIdle()
    assert b.property("terminalPalette") == "gooey"
    assert b.property("fedoraGlassPalette") == "Fedora Glass"
    assert b.property("terminalColors") is False
    b.setProperty("terminalColors", True)
    assert b.settings().terminal_colors is True


def test_motion_picker(make_backend):
    b = make_backend()
    assert b.motionIsDefault and b.motion["open"]["preset"] == "spring"
    assert "genie" in b.motionPresets["minimize"] and "bounce" not in b.motionPresets["close"]
    b.setMotion("open", "preset", "jelly")
    b.setMotion("open", "intensity", 0.8)
    b.setMotion("open", "speed", 5.0)          # clamped
    b.setMotion("close", "preset", "bounce")   # not offered for close: ignored
    b.setMotion("bogus", "preset", "spring")
    assert b.motion["open"] == {"preset": "jelly", "intensity": 0.8, "speed": 2.0}
    assert b.motion["close"]["preset"] == "scalefade"
    assert b.dirty and not b.motionIsDefault
    b.resetMotion()
    assert b.motionIsDefault


def test_an_app_saving_over_our_keys_says_to_quit_it_first(make_backend):
    """Discord (Vencord) writes its settings back from memory while open: Apply again alone
    would be undone, so the note says to quit it first."""
    b = make_backend(start=True)
    assert b.waitIdle()
    b._lost, b._lost_apps = ["Discord"], ["Discord"]
    assert b.property("lostNote") == ("Discord turned the Fedora Glass look off when it saved its own "
                                      "settings. Quit Discord completely, then Apply again.")
    b._lost = ["Alpha", "Discord"]
    assert b.property("lostNote").startswith("Another app replaced the Fedora Glass look for Alpha. ")


def test_replaced_files_show_a_reapply_note(make_backend, home):
    """A theme update relinking a file Apply wrote is reported once, in plain words; the
    app never fights it in the background."""
    b = make_backend(start=True)
    assert b.waitIdle()
    b.apply()
    assert b.waitIdle()
    assert b.property("lostNote") == ""
    out = home / "out/alpha.css"
    out.unlink()
    out.symlink_to(home / "elsewhere.css")
    b.refreshTargets()
    assert b.waitIdle()
    assert b.property("lostNote") == "Another app replaced the Fedora Glass look for Alpha. Apply again to bring it back."
    assert out.is_symlink()                     # only reported, nothing rewritten
    b.apply()
    assert b.waitIdle()
    assert b.property("lostNote") == ""



# ---- glass on the login screen -----------------------------------------------------
def test_login_glass_hidden_without_a_root_owned_helper(make_backend, tmp_path, monkeypatch):
    import os

    from fedoraglass.gui.backend import Backend
    helper = tmp_path / "liquid-glass-login-screen"
    helper.write_text("#!/bin/sh\n")
    monkeypatch.setattr(Backend, "LOGIN_HELPER", helper)
    b = make_backend()
    if os.geteuid() != 0:
        assert b.loginGlass == "unavailable"     # a helper the user could edit is never run
    monkeypatch.setattr(Backend, "LOGIN_HELPER", tmp_path / "missing")
    assert make_backend().loginGlass == "unavailable"


def test_login_glass_gets_only_the_current_colours(make_backend):
    b = make_backend()
    accent, tint, frost = b.login_values()
    from fedoraglass import login_screen as ls
    ls.check_values(accent, tint, float(frost))
    assert tint == b.settings().normalized().tint.lower()


def test_login_values_follow_every_change_of_the_looks_and_the_accent(make_backend):
    # They are kept per look object (asked many times per slider step): a new editor look,
    # a new applied look and a new system accent each give the answer worked out afresh.
    from dataclasses import replace

    from fedoraglass import palette
    b = make_backend()
    b.setProperty("accent", "system")
    first = b.login_values()
    assert first == b.login_values() == b.login_values(b._s)
    b.setProperty("frost", 0.81)
    assert b.login_values()[2] == "0.810" and b.login_values(b._saved) == first
    b.setProperty("tint", "#336699")
    assert b.login_values()[1] == "#336699"
    b._saved = replace(b._saved, frost=0.25, accent="#e62d42")
    assert b.login_values(b._saved)[2] == "0.250" and b.login_values(b._saved)[0] == "#e62d42"
    b._saved = replace(b._saved, accent="system")
    before = b.login_values(b._saved)
    b._system_accent = "red"
    after = b.login_values(b._saved)
    assert after != before and after[0] == palette.build(b._saved, dark=True, system_accent="red").accent_picked.hex6
    # The editor's look takes the colours the preview shows (worked out at its last change).
    assert b.login_values()[0] == b._dark_t.accent_picked.hex6
    b.setProperty("frost", 0.5)
    assert b.login_values() == [palette.build(b._s, dark=True, system_accent="red").accent_picked.hex6, "#336699", "0.500"]


@pytest.mark.parametrize("fresh", [False, True])
def test_apply_brings_the_login_screen_glass_up_to_date(make_backend, app, monkeypatch, fresh):
    """Glass on the login screen kept its old look after Apply and after app updates (1.5.9)."""
    from fedoraglass import login_screen as ls
    from fedoraglass.gui.backend import Backend
    monkeypatch.setattr(Backend, "_read_login_state", lambda self: "on")
    seen = []
    monkeypatch.setattr(ls, "up_to_date", lambda a, t, f: seen.append((a, t, f)) or fresh)
    runs = []
    monkeypatch.setattr(Backend, "_run_login", lambda self, args, done: runs.append(args))
    b = make_backend()
    assert b.property("loginGlassStale") is (not fresh)
    b.setProperty("frost", 0.8)
    b.apply()
    assert b.waitIdle()
    assert b.waitIdle()                      # the target check Apply starts afterwards ends too
    if fresh:
        assert runs == []                    # nothing to change: no password asked
    else:
        assert runs == [["apply", *b.login_values()]] and runs[0][3] == "0.800"
    assert seen[-1][2] == "0.800", "checked against the look just applied"


def test_undo_on_remove_saves_straight_away(make_backend, home):
    b = make_backend()
    assert b.property("undoOnRemove") is True
    b.setProperty("undoOnRemove", False)
    assert settings_mod.load(home / "config/liquid-glass/settings.json").undo_on_remove is False
    assert not b.property("dirty")        # nothing left to Apply
    assert b.property("canRemoveApp") is False   # not installed by dnf in tests


def _wait_for(sig_list, app, ms=10000):
    from PySide6.QtCore import QElapsedTimer, QThread
    t = QElapsedTimer()
    t.start()
    while not sig_list and t.elapsed() < ms:
        app.processEvents()
        QThread.msleep(5)
    return sig_list


@pytest.mark.parametrize("code, removed", [(0, True), (126, False)])
def test_remove_app_restores_then_removes_the_package(make_backend, home, app, tmp_path, monkeypatch, code, removed):
    from fedoraglass.gui.backend import Backend
    log = tmp_path / "pkexec.log"
    pkexec = tmp_path / "pkexec"
    pkexec.write_text(f"#!/bin/sh\necho \"$@\" > {log}\nexit {code}\n")
    pkexec.chmod(0o755)
    monkeypatch.setattr(Backend, "PKEXEC", pkexec)
    b = make_backend(start=True)
    assert b.waitIdle()
    b.apply()
    assert b.waitIdle() and (home / "out/alpha.css").exists()
    b._remove_package = "fedora-glass"          # as when installed by dnf
    done, errors = [], []
    b.removeFinished.connect(done.append)
    b.failed.connect(errors.append)
    b.removeApp()
    assert _wait_for(done, app) == [removed]
    assert not (home / "out/alpha.css").exists()          # the original look came back first
    assert log.read_text().split() == ["/usr/bin/dnf", "remove", "-y", "--no-autoremove", "fedora-glass"]
    assert b.property("removing") is False
    assert bool(errors) == (not removed) and (removed or "password wasn't given" in errors[0])


def test_lock_screen_tab_properties(make_backend, tmp_path):
    from fedoraglass.gui import backend as backend_mod
    b = make_backend()
    for name, value in {"lockWidgetBattery": False, "lockWidgetWeather": True, "lockWeatherPlace": True,
                        "lockGreeting": True, "lockWidgetStyle": "plain", "lockHideNotifications": True}.items():
        b.setProperty(name, value)
        assert b.property(name) == value, name
    b.setProperty("lockMessage", "Call  me\n" + "x" * 200)
    assert b.property("lockMessage") == ("Call me " + "x" * 200)[:120]
    assert b.property("lockMessageMax") == 120
    # Only a system battery counts, not a mouse's.
    ps = tmp_path / "ps"
    (ps / "hidpp_battery_0").mkdir(parents=True)
    (ps / "hidpp_battery_0/type").write_text("Battery\n")
    (ps / "hidpp_battery_0/scope").write_text("Device\n")
    (ps / "AC").mkdir()
    (ps / "AC/type").write_text("Mains\n")
    assert backend_mod._has_battery(ps) is False
    (ps / "BAT0").mkdir()
    (ps / "BAT0/type").write_text("Battery\n")
    assert backend_mod._has_battery(ps) is True
    assert backend_mod._has_battery(tmp_path / "missing") is False


def test_weather_switch_says_when_gnome_weather_has_nothing_to_show(tmp_path, monkeypatch):
    """The lock screen's weather comes from GNOME Weather: without the app, or without a
    place, the switch says so instead of showing nothing without a word."""
    from fedoraglass.gui import backend as backend_mod
    env = FakeEnv(home=tmp_path)
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path / "sys"))
    gs = {}
    monkeypatch.setattr(FakeEnv, "gsettings_get", lambda self, schema, key, path=None: gs.get((schema, key)))
    assert backend_mod._weather_state(env) == "no-app"
    apps = tmp_path / "sys/applications"
    apps.mkdir(parents=True)
    (apps / "org.gnome.Weather.desktop").write_text("[Desktop Entry]\nName=Weather\n")
    gs[("org.gnome.shell.weather", "locations")] = "@av []"
    gs[("org.gnome.shell.weather", "automatic-location")] = "true"
    gs[("org.gnome.system.location", "enabled")] = "false"
    assert backend_mod._weather_state(env) == "no-location"   # automatic, but Location Services off: its own advice
    gs[("org.gnome.system.location", "enabled")] = "true"
    assert backend_mod._weather_state(env) == "ready"
    gs[("org.gnome.shell.weather", "automatic-location")] = "false"
    assert backend_mod._weather_state(env) == "no-place"
    gs[("org.gnome.shell.weather", "locations")] = "[<(uint32 2, <('Zagreb', 'LDZA', true, @a(dd) [], @a(dd) [])>)>]"
    assert backend_mod._weather_state(env) == "ready"
