"""Shared fixtures: a throwaway home and an Env with fake gsettings."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from everglass.env import Env, RunResult  # noqa: E402


class FakeEnv(Env):
    """Env with an in-memory gsettings store and a command log."""

    def __init__(self, home: Path):
        super().__init__(home=home)
        self.gs: dict[tuple[str, str | None], dict[str, str]] = {
            ("org.gnome.desktop.interface", None): {
                "color-scheme": "'prefer-dark'", "accent-color": "'blue'", "gtk-theme": "'Adwaita'",
            },
        }
        self.commands: list[list[str]] = []
        self.glass_loaded = True    # whether the fake GNOME Shell runs our glass extension
        self.ext_info: dict[str, tuple[str, str]] = {}   # uuid -> (state, error) the fake Shell reports
        self.ext_version: dict[str, str] = {}           # uuid -> the version-name the fake Shell has loaded
        self.ext_glass_id: dict[str, str] = {}          # uuid -> the glass-id in the metadata it has loaded
        self.naps: list[float] = []

    def sleep(self, seconds):
        self.naps.append(seconds)

    def gsettings_keys(self, schema, path=None):
        return set(self.gs.get((schema, path), {}))

    def gsettings_get(self, schema, key, path=None):
        return self.gs.get((schema, path), {}).get(key)

    def gsettings_set(self, schema, key, value, path=None):
        self.gs.setdefault((schema, path), {})[key] = value
        self.unset.discard((schema, path, key))
        return RunResult(0, "", "")

    # Keys named in `defaults` follow their default value until something sets them.
    @property
    def defaults(self):
        return self.__dict__.setdefault("_defaults", {})

    @property
    def unset(self):
        return self.__dict__.setdefault("_unset", set())

    def follow_default(self, schema, key, value, path=None):
        self.defaults[(schema, path, key)] = value
        self.gs.setdefault((schema, path), {})[key] = value
        self.unset.add((schema, path, key))

    def gsettings_user_set(self, schema, key, path=None):
        if (schema, path, key) in self.defaults:
            return (schema, path, key) not in self.unset
        return None

    def gsettings_is_default(self, schema, key, value, path=None):
        d = self.defaults.get((schema, path, key))
        return None if d is None else d == value

    def gsettings_reset(self, schema, key, path=None):
        if (schema, path, key) in self.defaults:
            self.gs.setdefault((schema, path), {})[key] = self.defaults[(schema, path, key)]
            self.unset.add((schema, path, key))
        else:
            self.gs.get((schema, path), {}).pop(key, None)
        return RunResult(0, "", "")

    def which(self, name):
        return f"/usr/bin/{name}"

    def extension_dirs(self):
        # Only the fake home: extensions installed on the machine running the tests don't count.
        return [self.data / "gnome-shell/extensions"]

    def run(self, argv, timeout=30):
        self.commands.append(list(argv))
        for method, state in (("DisableExtension", "2.0"), ("EnableExtension", "1.0")):
            if f"org.gnome.Shell.Extensions.{method}" in argv and argv[-1] in self.ext_info:
                self.ext_info[argv[-1]] = (state, "")
        if "org.gnome.Shell.Extensions.GetExtensionInfo" in argv:
            v = self.ext_version.get(argv[-1])
            version = f", 'version-name': <'{v}'>" if v is not None else ""
            if (mark := self.ext_glass_id.get(argv[-1])) is not None:
                version += f", 'glass-id': <'{mark}'>"
            if argv[-1] in self.ext_info:
                state, error = self.ext_info[argv[-1]]
                return RunResult(0, f"({{'uuid': <'{argv[-1]}'>, 'state': <{state}>, 'error': <'{error}'>{version}}},)", "")
            state = "1.0" if self.glass_loaded else "6.0"
            return RunResult(0, f"({{'uuid': <'{argv[-1]}'>, 'state': <{state}>{version}}},)", "")
        return RunResult(0, "", "")


@pytest.fixture
def fake_env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_STATE_HOME", ".local/state")):
        monkeypatch.setenv(var, str(home / sub))
    monkeypatch.setenv("HOME", str(home))
    return FakeEnv(home)


def pytest_sessionstart(session):
    """CI names PySide6 in EVERGLASS_REQUIRE when it installed it: a run that then cannot
    load it fails at the start, instead of skipping 40 files of GUI tests (tests/ci_guard.py)."""
    from tests.ci_guard import required
    if required("pyside6"):
        try:
            import PySide6.QtGui, PySide6.QtQml, PySide6.QtQuick  # noqa: F401
        except ImportError as e:
            pytest.exit(f"EVERGLASS_REQUIRE names pyside6, but PySide6 can't be loaded: {e}", returncode=3)


@pytest.fixture(scope="session")
def qml(tmp_path_factory):
    """The one QML engine for the whole test run, with one Backend registered as the
    singleton, as the app does. Registering the singleton a second time in one process
    breaks Qt's type registry: the next engine then rejects QtQuick.Effects types
    ("Cannot assign object of type QQuickRectangularShadow to list property data"). So
    every QML test, in any file, takes this fixture and never registers its own."""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QtGui = pytest.importorskip("PySide6.QtGui")
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlEngine, qmlRegisterSingletonInstance

    from everglass.engine import Engine
    from everglass.gui import app as gui_app
    from everglass.gui.backend import Backend
    qapp = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
    # The app's own font (Adwaita Sans, Cantarell or Inter, as on a GNOME PC), not whatever the
    # machine falls back to: the tests that no text is cut measure with what people see.
    gui_app._pick_font(qapp)
    home = tmp_path_factory.mktemp("qml-home")
    mp = pytest.MonkeyPatch()
    for key, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
        mp.setenv(key, str(home / sub))
    env = FakeEnv(home)
    b = Backend(env=env, engine_factory=lambda: Engine(env, []),
                settings_path=home / "config/liquid-glass/settings.json", ui_dark=True, start=False)
    mp.undo()        # a session fixture: don't leave its home for the tests after it
    qmlRegisterSingletonInstance(Backend, "Everglass.Core", 1, 0, "Backend", b)
    from everglass.gui.cursor_picker import CursorImages, CursorPicker
    picker = CursorPicker(env)
    qmlRegisterSingletonInstance(CursorPicker, "Everglass.Core", 1, 0, "Cursors", picker)
    engine = QQmlEngine()
    engine.addImageProvider("lgcursor", CursorImages(env))
    engine.addImportPath(str(gui_app.QML_DIR))
    engine.rootContext().setContextProperty("appIconUrl", QUrl())
    yield engine


@pytest.fixture(autouse=True)
def _throwaway_home(tmp_path_factory, monkeypatch):
    """No test reaches the home of the person running them: whatever a test writes by
    mistake (a state note, settings, a theme file) lands in a throwaway folder, and the
    real settings.json never feeds a test. `fake_env` then moves each test into a home
    of its own."""
    home = tmp_path_factory.mktemp("home")
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_STATE_HOME", ".local/state"), ("XDG_CACHE_HOME", ".cache")):
        monkeypatch.setenv(var, str(home / sub))
    monkeypatch.setenv("HOME", str(home))


@pytest.fixture(autouse=True)
def _no_session_bus(monkeypatch):
    """No test asks the apps open on this PC anything, and none restarts its Files;
    tests/test_openapps.py and test_gui_open_apps.py give a fake bus."""
    from everglass import openapps
    monkeypatch.setattr(openapps, "session_bus", lambda: None)


@pytest.fixture(autouse=True)
def _not_root(monkeypatch):
    """Tests run the commands as a person, also where the suite runs as root (a container);
    tests/test_root_refused.py covers root."""
    from everglass import __main__ as cli
    monkeypatch.setattr(cli, "_is_root", lambda: False)


@pytest.fixture(autouse=True)
def _fedora_by_default(monkeypatch):
    """Tests see a Fedora PC wherever they run (install hints, remove command);
    tests/test_distro.py covers Ubuntu and Arch."""
    from everglass import distro
    monkeypatch.setattr(distro, "current", lambda: distro.FEDORA)


@pytest.fixture(autouse=True)
def _watcher_logs_afresh(monkeypatch):
    """The watcher logs each problem once per process: each test is a fresh watcher. And it
    watches through faked `gsettings monitor` processes, wherever PyGObject is installed
    (and without the wallpaper's two, whatever GNOME this runs on);
    tests/test_watch.py drives the GSettings signal path with a fake Gio."""
    from everglass import __main__ as cli
    cli._said.clear()
    monkeypatch.setattr(cli, "_gio", lambda: None)
    # Resting replaces the running program (exec): never the test run (tests/test_watch_rest.py).
    monkeypatch.setattr(cli, "_rest", lambda state: None)
    # No wallpaper monitors unless a test asks for them (tests/test_watch_wallpaper.py).
    monkeypatch.setattr(cli, "_wallpaper_keys", lambda: ())


@pytest.fixture(autouse=True, scope="module")
def _free_the_windows_of_a_finished_file():
    """The QML tests share one engine and one Backend for the whole run (see `qml`), and a
    window a test leaves open keeps listening to it: every look the next test saves then
    rebuilds the Home page of each window left behind. After a few files three tests that
    save 24 looks took 3 minutes each instead of 6 seconds. When a test file is done, its
    windows are closed and really freed (a deleteLater outside a running event loop never
    runs, so the deferred delete is sent by hand)."""
    yield
    gui = sys.modules.get("PySide6.QtGui")
    if gui is None or gui.QGuiApplication.instance() is None:
        return
    from PySide6.QtCore import QCoreApplication, QEvent
    # One at a time, asking again each time: freeing a window also frees the ones that belong to
    # it (its pop-ups), and a list made beforehand would then hold dead windows. A test whose
    # window must stay sets its property keepWindow: Qt crashes when it destroys the pop-ups of
    # QtQuick.Dialogs once they were loaded.
    skipped = 0
    for _ in range(500):
        left = gui.QGuiApplication.allWindows()
        if skipped >= len(left):
            break
        win = left[skipped]
        if win.property("keepWindow"):
            skipped += 1
            continue
        win.setProperty("closeAnyway", True)
        win.close()
        win.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QCoreApplication.processEvents()
