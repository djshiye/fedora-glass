"""openapps.py: which open apps still show the old look, and restarting Files without losing its folders or
cutting off a copy. A fake /proc tree and a fake session bus: nothing real is asked or restarted."""

from __future__ import annotations

import os
import time

import pytest

from fedoraglass import openapps

FILES = "org.gnome.Nautilus"
EDITOR = "org.gnome.TextEditor"


class FakeBus:
    """The names on the bus, their windows, GNOME's inhibitors and Files' folders."""

    def __init__(self):
        self.names: dict[str, int] = {}
        self.windows: dict[str, int] = {}                   # app id -> how many windows it exports
        self.inhibitors: dict[str, tuple[str, str]] = {}    # path -> (app id, reason)
        self.gone: set[str] = set()                         # listed once, gone when asked about
        self.portal = True
        self.folders: list[list[str]] = []                  # Files' windows, the one used last first
        self.asked: list[tuple[str, str]] = []
        self.broken: set[str] = set()                       # methods that fail

    def call(self, dest, path, iface, method, signature="", args=(), timeout=1.0):
        self.asked.append((method, path))
        if method in self.broken:
            raise RuntimeError("no answer")
        if method == "ListNames":
            return ([":1.5", "org.freedesktop.DBus", *self.names],)
        if method == "GetConnectionUnixProcessID":
            return (self.names[args[0]],)
        if method == "Introspect":
            app = dest
            assert path == "/" + app.replace(".", "/").replace("-", "_") + "/window"
            nodes = "".join(f'<node name="{i}"/>' for i in range(1, self.windows.get(app, 0) + 1))
            return (f'<node><interface name="x"/>{nodes}</node>',)
        if method == "GetInhibitors":
            paths = list(self.inhibitors)
            for p in self.gone:
                self.inhibitors.pop(p, None)
            return (paths,)
        if method == "GetAppId":
            return (self.inhibitors[path][0],)
        if method == "GetReason":
            return (self.inhibitors[path][1],)
        if method == "NameHasOwner":
            return (self.portal,)
        if method == "Get":
            return ({f"/window/{i}": list(tabs) for i, tabs in enumerate(self.folders)},)
        if method == "StartServiceByName":
            return (1,)
        raise AssertionError(method)


@pytest.fixture
def proc(tmp_path):
    root = tmp_path / "proc"
    root.mkdir()
    return root


@pytest.fixture
def css(fake_env):
    """Both style sheets, written a minute ago."""
    out = []
    for folder in ("gtk-4.0", "gtk-3.0"):
        p = fake_env.config / folder / "gtk.css"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("/* look */")
        then = time.time() - 60
        os.utime(p, (then, then))
        out.append(p)
    return out


@pytest.fixture(autouse=True)
def _names(monkeypatch):
    names = {FILES: "Files", EDITOR: "Text Editor", "org.gnome.Calculator": "Calculator"}
    monkeypatch.setattr(openapps, "_desktop_name", lambda app: names.get(app, app.rpartition(".")[2]))


def process(proc, pid, unit="", age=3600.0, lib="libgtk-4.so.1", sees=None, comm="app", state="S"):
    """A process that started `age` seconds ago; `sees`: the files it can open (None: the real ones)."""
    d = proc / str(pid)
    d.mkdir()
    ticks = int((time.clock_gettime(time.CLOCK_BOOTTIME) - age) * os.sysconf("SC_CLK_TCK"))
    fields = [state] + ["0"] * 18 + [str(ticks), "0", "0"]
    (d / "stat").write_text(f"{pid} ({comm}) {' '.join(fields)}\n")
    (d / "maps").write_text(f"7f00-7f01 r-xp 0 00:00 1 /usr/lib64/{lib}\n" if lib else "7f00 /usr/lib64/libc.so.6\n")
    (d / "cgroup").write_text(f"0::/user.slice/user-1000.slice/app.slice/{unit}\n")
    if sees is None:
        (d / "root").symlink_to("/")
    else:
        (d / "root").mkdir()
    return d


def stale(env, bus, proc):
    return [(a.id, a.name, a.pid) for a in openapps.stale_apps(env, bus, proc)]


def test_only_apps_older_than_their_style_sheet_are_named_sorted_by_name(fake_env, proc, css):
    bus = FakeBus()
    bus.windows = {FILES: 1, EDITOR: 2, "org.gnome.Calculator": 1}
    process(proc, 10, "app-gnome-org.gnome.TextEditor-10.scope", comm="gnome (text) editor) x")
    process(proc, 11, "dbus-:1.2-org.gnome.Nautilus@0.service", lib="libgtk-4.so.1")
    process(proc, 12, "app-gnome-org.gnome.Calculator-12.scope", age=5)       # started after the write
    assert stale(fake_env, bus, proc) == [(FILES, "Files", 11), (EDITOR, "Text Editor", 10)]


def test_each_gtk_version_has_its_own_style_sheet(fake_env, proc, css):
    bus = FakeBus()
    bus.windows = {EDITOR: 1}
    now = time.time()
    os.utime(css[1], (now - 7200, now - 7200))     # gtk-3.0: written before the app started
    process(proc, 10, f"app-{EDITOR}-10.scope", lib="libgtk-3.so.0")
    assert stale(fake_env, bus, proc) == []


def test_apps_without_windows_gtk_or_sight_of_the_file_are_left_out(fake_env, proc, css):
    bus = FakeBus()
    bus.windows = {EDITOR: 1, "org.example.NoGtk": 1, "org.gnome.Calculator": 1}
    process(proc, 10, f"app-{FILES}-10.scope")                                  # a background service
    process(proc, 11, "app-org.example.NoGtk-11.scope", lib="")
    process(proc, 12, "app-flatpak-org.gnome.Calculator-12.scope", sees="nothing")   # a Flatpak without access
    process(proc, 13, "vte-spawn-1234.scope")                                   # no app id at all
    assert stale(fake_env, bus, proc) == []


def test_other_users_processes_and_our_own_app_are_left_out(fake_env, proc, css, monkeypatch):
    from fedoraglass import APP_ID
    bus = FakeBus()
    bus.windows = {EDITOR: 1, APP_ID: 1}
    process(proc, 10, f"app-{APP_ID}-10.scope")
    theirs = process(proc, 11, f"app-{EDITOR}-11.scope")
    monkeypatch.setattr(openapps, "_uid", lambda d: os.getuid() + 1 if d == theirs else os.getuid())
    assert stale(fake_env, bus, proc) == []


def test_the_bus_name_is_the_second_way_to_an_apps_id_and_each_app_is_named_once(fake_env, proc, css):
    bus = FakeBus()
    bus.names = {EDITOR: 10, "org.freedesktop.Something": 10}
    bus.windows = {EDITOR: 1}
    process(proc, 10, "session-2.scope")
    process(proc, 11, f"app-{EDITOR}-10.scope")
    assert [a.id for a in openapps.stale_apps(fake_env, bus, proc)] == [EDITOR]


@pytest.mark.parametrize("unit, app", [
    ("app-gnome-org.gnome.TextEditor-1234.scope", EDITOR),
    ("app-flatpak-org.gnome.Calculator-1234.scope", "org.gnome.Calculator"),
    ("dbus-:1.2-org.gnome.Nautilus@0.service", FILES),
    (r"app-gnome-org.example.My\x2dApp@autostart.service", "org.example.My-App"),
    (r"app-org.gnome.Ptyxis.service", "org.gnome.Ptyxis"),
    ("vte-spawn-9b1.scope", None),
    ("snap.firefox.firefox-1.scope", None),
])
def test_the_app_id_in_a_systemd_unit(unit, app):
    assert openapps.unit_app_id(f"0::/user.slice/app.slice/{unit}\n") == app


def test_no_answer_is_an_empty_list(fake_env, proc, css):
    assert openapps.stale_apps(fake_env, None, proc) == []          # no session bus (conftest)
    assert openapps.stale_apps(fake_env, FakeBus(), proc / "missing") == []


# ---- is Files busy -------------------------------------------------------------------------------
def test_idle_only_with_the_portal_there():
    bus = FakeBus()
    bus.inhibitors = {"/i/1": ("org.gnome.Rhythmbox3", "Playing")}
    assert openapps.files_busy(bus) == ""
    bus.portal = False
    assert openapps.files_busy(bus) is None


@pytest.mark.parametrize("app", [FILES, "nautilus"])
def test_busy_in_files_own_words(app):
    bus = FakeBus()
    bus.inhibitors = {"/i/1": ("", "?"), "/i/2": (app, "Copying Files")}
    bus.portal = False
    assert openapps.files_busy(bus) == "Copying Files"


def test_unknown_with_a_nameless_inhibitor_or_a_failed_call():
    bus = FakeBus()
    bus.inhibitors = {"/i/1": ("", "Something")}
    assert openapps.files_busy(bus) is None
    for method in ("GetInhibitors", "GetAppId", "NameHasOwner"):
        bus = FakeBus()
        bus.inhibitors = {"/i/1": ("org.other.App", "x")}
        bus.broken = {method}
        assert openapps.files_busy(bus) is None, method


def test_an_inhibitor_gone_between_the_calls_is_simply_gone():
    bus = FakeBus()
    bus.inhibitors = {"/i/1": (FILES, "Copying Files")}
    bus.gone = {"/i/1"}
    assert openapps.files_busy(bus) == ""


# ---- restarting Files ------------------------------------------------------------------------------
class Files:
    """A pretend Nautilus: `nautilus -q` ends the process, the other calls open windows and tabs."""

    def __init__(self, bus, proc, monkeypatch, quits=True):
        self.bus, self.quits, self.ran = bus, quits, []
        self.dir = process(proc, 50, f"app-{FILES}-50.scope")
        bus.names[FILES] = 50
        monkeypatch.setattr(openapps, "_spawn", self.run)

    def run(self, argv):
        self.ran.append(argv[1:])
        if argv[1:] == ["-q"]:
            if self.quits:
                (self.dir / "stat").unlink()
                del self.bus.names[FILES]
                self.bus.folders = []
        elif argv[1] == "-w":
            assert argv[2] == "--"
            self.bus.folders.insert(0, argv[3:])
        else:
            assert argv[1] == "--"
            self.bus.folders[0] += argv[2:]


def test_windows_and_tabs_come_back_with_the_one_used_last_on_top(fake_env, proc, monkeypatch):
    bus = FakeBus()
    before = [["file:///a", "file:///b b", "trash:///"], ["-q", "file:///gone; rm -rf ~"]]
    bus.folders = [list(w) for w in before]
    files = Files(bus, proc, monkeypatch)
    assert openapps.restart_files(fake_env, bus, fake_env.sleep, proc) == "done"
    assert files.ran == [["-q"],
                         ["-w", "--", "-q"], ["--", "file:///gone; rm -rf ~"],
                         ["-w", "--", "file:///a"], ["--", "file:///b b", "trash:///"]]
    assert openapps.files_windows(bus) == before


def test_no_windows_means_nothing_to_open_again(fake_env, proc, monkeypatch):
    bus = FakeBus()
    files = Files(bus, proc, monkeypatch)
    assert openapps.restart_files(fake_env, bus, fake_env.sleep, proc) == "done"
    assert files.ran == [["-q"]]


def test_a_copy_that_started_meanwhile_stops_the_restart_before_anything(fake_env, proc, monkeypatch):
    bus = FakeBus()
    bus.folders = [["file:///a"]]
    files = Files(bus, proc, monkeypatch)
    assert openapps.files_busy(bus) == ""
    bus.inhibitors = {"/i/1": (FILES, "Copying Files")}
    assert openapps.restart_files(fake_env, bus, fake_env.sleep, proc) == "busy"
    bus.inhibitors, bus.portal = {}, False
    assert openapps.restart_files(fake_env, bus, fake_env.sleep, proc) == "unknown"
    assert files.ran == []


def test_files_that_will_not_quit_is_stuck_after_15_seconds(fake_env, proc, monkeypatch):
    bus = FakeBus()
    bus.folders = [["file:///a"]]
    files = Files(bus, proc, monkeypatch, quits=False)
    assert openapps.restart_files(fake_env, bus, fake_env.sleep, proc) == "stuck"
    assert files.ran == [["-q"]] and sum(fake_env.naps) == pytest.approx(15)


def test_unreadable_folders_leave_files_alone_and_no_files_running_starts_none(fake_env, proc, monkeypatch):
    bus = FakeBus()
    files = Files(bus, proc, monkeypatch)
    bus.broken = {"Get"}
    assert openapps.restart_files(fake_env, bus, fake_env.sleep, proc) == "stuck"
    bus.broken = set()
    del bus.names[FILES]
    assert openapps.restart_files(fake_env, bus, fake_env.sleep, proc) == "done"
    assert files.ran == []


def test_the_new_files_outlives_the_app(monkeypatch):
    seen = {}
    monkeypatch.setattr(openapps.subprocess, "Popen", lambda argv, **kw: seen.update(kw, argv=argv))
    openapps._spawn(["/usr/bin/nautilus", "-q"])
    assert seen["start_new_session"] and seen["stdout"] == seen["stdin"] == openapps.subprocess.DEVNULL
