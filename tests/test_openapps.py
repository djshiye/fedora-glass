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
        self.portal = True                                  # the portal can be told that an app is busy
        self.dialogs = 0                                    # open and save dialogs of other apps, which Files shows
        self.folders: list[list[str]] = []                  # Files' windows, the one used last first
        self.asked: list[tuple[str, str]] = []
        self.broken: set[str] = set()                       # methods that fail

    def on_quit_action(self):
        self.folders = []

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
            if path == "/org/freedesktop/portal/desktop/request":
                assert app == FILES
                return ('<node><interface name="x"/>' + '<node name="1_300/x"/>' * self.dialogs + "</node>",)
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
        if method == "Get" and dest == "org.freedesktop.portal.Desktop":
            assert path == "/org/freedesktop/portal/desktop" and args == ("org.freedesktop.portal.Inhibit", "version")
            if not self.portal:
                raise RuntimeError("no such interface")
            return (3,)
        if method == "Activate":
            assert (dest, path, args) == ("org.gnome.Nautilus", "/org/gnome/Nautilus", ("quit", [], {}))
            self.on_quit_action()
            return ()
        if method == "Get":
            # Asked of Files itself: another file manager can own the name FileManager1.
            assert (dest, path) == (FILES, "/org/freedesktop/FileManager1")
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
    bus.names = {EDITOR: 10, FILES: 11, "org.gnome.Calculator": 12}
    bus.windows = {FILES: 1, EDITOR: 2, "org.gnome.Calculator": 1}
    process(proc, 10, "app-gnome-org.gnome.TextEditor-10.scope", comm="gnome (text) editor) x")
    process(proc, 11, "dbus-:1.2-org.gnome.Nautilus@0.service", lib="libgtk-4.so.1")
    process(proc, 12, "app-gnome-org.gnome.Calculator-12.scope", age=5)       # started after the write
    assert stale(fake_env, bus, proc) == [(FILES, "Files", 11), (EDITOR, "Text Editor", 10)]


def test_each_gtk_version_has_its_own_style_sheet(fake_env, proc, css):
    bus = FakeBus()
    bus.names = {EDITOR: 10}
    bus.windows = {EDITOR: 1}
    now = time.time()
    os.utime(css[1], (now - 7200, now - 7200))     # gtk-3.0: written before the app started
    process(proc, 10, f"app-{EDITOR}-10.scope", lib="libgtk-3.so.0")
    assert stale(fake_env, bus, proc) == []


def test_apps_without_windows_gtk_or_sight_of_the_file_are_left_out(fake_env, proc, css):
    bus = FakeBus()
    bus.names = {FILES: 10, "org.example.NoGtk": 11, "org.gnome.Calculator": 12}
    bus.windows = {EDITOR: 1, "org.example.NoGtk": 1, "org.gnome.Calculator": 1}
    process(proc, 10, f"app-{FILES}-10.scope")                                  # a background service
    process(proc, 11, "app-org.example.NoGtk-11.scope", lib="")
    process(proc, 12, "app-flatpak-org.gnome.Calculator-12.scope", sees="nothing")   # a Flatpak without access
    process(proc, 13, "vte-spawn-1234.scope")                                   # no app id at all
    assert stale(fake_env, bus, proc) == []


def test_other_users_processes_and_our_own_app_are_left_out(fake_env, proc, css, monkeypatch):
    from fedoraglass import APP_ID
    bus = FakeBus()
    bus.names = {APP_ID: 10, EDITOR: 11}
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


def test_no_answer_is_cant_tell(fake_env, proc, css):
    assert openapps.stale_apps(fake_env, None, proc) is None        # no session bus (conftest)
    assert openapps.stale_apps(fake_env, FakeBus(), proc / "missing") is None
    for p in css:
        p.unlink()
    assert openapps.stale_apps(fake_env, FakeBus(), proc) is None   # Restore took the style sheets away


def test_an_app_opened_from_files_is_not_taken_for_files(fake_env, proc, css):
    """It can stay in Files' systemd unit, also after Files itself was restarted."""
    bus = FakeBus()
    bus.names = {FILES: 21, EDITOR: 12}
    bus.windows = {FILES: 1, EDITOR: 1}
    process(proc, 21, "dbus-:1.2-org.gnome.Nautilus@1.service", age=5)          # Files: restarted
    process(proc, 12, "dbus-:1.2-org.gnome.Nautilus@0.service")                 # opened from the old Files
    process(proc, 13, "dbus-:1.2-org.gnome.Nautilus@0.service")                 # one without a name of its own
    assert stale(fake_env, bus, proc) == [(EDITOR, "Text Editor", 12)]


def test_a_flatpak_app_owns_its_name_through_a_proxy(fake_env, proc, css):
    bus = FakeBus()
    bus.names = {EDITOR: 30}
    bus.windows = {EDITOR: 1}
    process(proc, 30, "app-flatpak-x-30.scope", lib="")                         # xdg-dbus-proxy
    process(proc, 31, f"app-flatpak-{EDITOR}-31.scope")
    assert stale(fake_env, bus, proc) == [(EDITOR, "Text Editor", 31)]


def test_an_app_that_read_the_same_words_as_today_is_not_old(fake_env, proc, css):
    bus = FakeBus()
    bus.names = {EDITOR: 10}
    bus.windows = {EDITOR: 1}

    def write(text, ago):
        css[0].write_text(text)
        os.utime(css[0], (time.time() - ago,) * 2)
        openapps.remember_styles(fake_env)

    write("one", 300)
    process(proc, 10, f"app-{EDITOR}-10.scope", age=200)        # read "one"
    write("two", 100)
    assert stale(fake_env, bus, proc)
    write("one", 0)                                             # gone back: newer, the same words
    assert stale(fake_env, bus, proc) == []
    memory = openapps._memory_path(fake_env)
    assert memory.stat().st_mode & 0o777 == 0o600
    for n in range(30):
        write(f"look {n}", 0)
    assert len(openapps._read_memory(memory)["gtk-4.0"]) == 20


def test_an_app_started_while_there_was_no_style_sheet_is_old(fake_env, proc, css):
    bus = FakeBus()
    bus.names = {EDITOR: 10}
    bus.windows = {EDITOR: 1}
    openapps.remember_styles(fake_env)
    for p in css:
        p.unlink()
    openapps.remember_styles(fake_env)                          # Restore: none now
    time.sleep(0.05)
    process(proc, 10, f"app-{EDITOR}-10.scope", age=0)
    time.sleep(0.05)
    css[0].write_text("/* look */")                             # the same words as before the Restore
    assert stale(fake_env, bus, proc)


def test_the_note_is_never_read_or_written_through_a_link(fake_env, proc, css, tmp_path):
    other = tmp_path / "other.json"
    other.write_text('{"gtk-4.0": [[1, "x"]]}')
    memory = openapps._memory_path(fake_env)
    memory.parent.mkdir(parents=True)
    memory.symlink_to(other)
    assert openapps._read_memory(memory) == {}
    openapps.remember_styles(fake_env)
    assert other.read_text() == '{"gtk-4.0": [[1, "x"]]}' and not memory.is_symlink()


def test_the_engine_notes_what_it_writes(fake_env):
    """So the dark and light watcher's writes are known too, not only those this app looked at."""
    from fedoraglass.engine import Engine
    from fedoraglass.settings import Settings
    from fedoraglass.targets.gtk import Gtk4
    engine = Engine(fake_env, [Gtk4()])
    engine.apply(Settings(frost=0.2))
    engine.apply(Settings(frost=0.9))
    seen = openapps._read_memory(openapps._memory_path(fake_env))["gtk-4.0"]
    assert len({digest for _t, digest in seen}) == 2


# ---- is Files busy -------------------------------------------------------------------------------
def test_idle_only_with_the_portal_there():
    bus = FakeBus()
    bus.inhibitors = {"/i/1": ("org.gnome.Rhythmbox3", "Playing")}
    assert openapps.files_busy(bus) == ""
    bus.portal = False                  # no Inhibit interface: a copy would not show anywhere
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
    for method in ("GetInhibitors", "GetAppId", "Get"):
        bus = FakeBus()
        bus.inhibitors = {"/i/1": ("org.other.App", "x")}
        bus.broken = {method}
        assert openapps.files_busy(bus) is None, method


def test_an_inhibitor_gone_between_the_calls_is_simply_gone():
    bus = FakeBus()
    bus.inhibitors = {"/i/1": (FILES, "Copying Files")}
    bus.gone = {"/i/1"}
    assert openapps.files_busy(bus) == ""


def test_an_open_save_dialog_of_another_app_counts_as_busy():
    """GNOME's open and save dialogs are windows of Files: quitting it closes them, with what was typed."""
    bus = FakeBus()
    bus.dialogs = 1
    asking = "an app is asking where to save or open a file"
    assert openapps.files_busy(bus) == asking
    bus.portal = False
    assert openapps.files_busy(bus) == asking
    bus.inhibitors = {"/i/1": (FILES, "Copying Files")}
    assert openapps.files_busy(bus) == "Copying Files"


# ---- restarting Files ------------------------------------------------------------------------------
class Files:
    """A pretend Nautilus, opening locations as GNOME 50 or 51 does: its "quit" action closes the windows,
    `nautilus -q` ends the process, -w opens a window, and without -w a folder some window shows is only
    brought up; a new one opens as a tab (51) or as a window (50)."""

    def __init__(self, bus, proc, monkeypatch, quits=True, version=51):
        self.bus, self.quits, self.version, self.ran = bus, quits, version, []
        self.dir = process(proc, 50, f"app-{FILES}-50.scope")
        bus.names[FILES] = 50
        bus.on_quit_action = self.close_windows
        monkeypatch.setattr(openapps, "_spawn", self.run)

    def close_windows(self):
        self.ran.append(["quit action"])
        self.bus.folders = []

    def run(self, argv):
        self.ran.append(argv[1:])
        windows = self.bus.folders
        if argv[1:] == ["-q"]:
            if self.quits:
                (self.dir / "stat").unlink()
                del self.bus.names[FILES]
                self.bus.folders = []
        elif argv[1] == "-w":
            assert argv[2] == "--"
            windows.insert(0, argv[3:])
        else:
            assert argv[1] == "--"
            for uri in argv[2:]:
                if any(uri in w for w in windows):
                    continue
                if self.version == 50:
                    windows.insert(0, [uri])
                else:
                    windows[0].append(uri)


def restart(env, bus, proc):
    return openapps.restart_files(env, bus, env.sleep, proc)


def test_windows_and_tabs_come_back_with_the_one_used_last_on_top(fake_env, proc, monkeypatch):
    bus = FakeBus()
    before = [["file:///a", "file:///b b", "trash:///"], ["-q", "file:///gone; rm -rf ~"]]
    bus.folders = [list(w) for w in before]
    files = Files(bus, proc, monkeypatch)
    assert restart(fake_env, bus, proc) == "done"
    assert files.ran == [["quit action"], ["-q"],
                         ["-w", "--", "-q"], ["--", "file:///gone; rm -rf ~"],
                         ["-w", "--", "file:///a"], ["--", "file:///b b", "trash:///"]]
    assert openapps.files_windows(bus) == before


@pytest.mark.parametrize("version", [50, 51])
@pytest.mark.parametrize("before", [
    [["file:///a", "file:///b", "file:///c"]],
    [["file:///a", "file:///a"]],
    [["file:///dl", "file:///home"], ["file:///home", "file:///docs"]],
    [["x-nautilus-search://0/"]],
])
def test_every_folder_comes_back_quickly_and_counts_as_done(fake_env, proc, monkeypatch, version, before):
    bus = FakeBus()
    bus.folders = [list(w) for w in before]
    Files(bus, proc, monkeypatch, version=version)
    assert restart(fake_env, bus, proc) == "done"
    wanted = {fake_env.home.as_uri() if u.startswith("x-nautilus-search") else u for w in before for u in w}
    assert {u for w in bus.folders for u in w} == wanted
    assert sum(fake_env.naps) < 1                       # nothing is waited for that already shows


def test_folders_that_never_show_are_waited_for_briefly_and_it_is_still_done(fake_env, proc, monkeypatch):
    bus = FakeBus()
    bus.folders = [["file:///a"], ["file:///b"]]
    files = Files(bus, proc, monkeypatch)
    run = files.run
    monkeypatch.setattr(openapps, "_spawn", lambda argv: run(argv) if argv[1] == "-q" else None)
    assert restart(fake_env, bus, proc) == "done"
    assert sum(fake_env.naps) == pytest.approx(3)


def test_no_windows_means_nothing_to_open_again(fake_env, proc, monkeypatch):
    bus = FakeBus()
    files = Files(bus, proc, monkeypatch)
    assert restart(fake_env, bus, proc) == "done"
    assert files.ran == [["quit action"], ["-q"]]


def test_a_busy_files_is_not_touched(fake_env, proc, monkeypatch):
    bus = FakeBus()
    bus.folders = [["file:///a"]]
    files = Files(bus, proc, monkeypatch)
    bus.inhibitors = {"/i/1": (FILES, "Copying Files")}
    assert restart(fake_env, bus, proc) == "busy"
    assert files.ran == []


def test_a_save_dialog_that_is_open_stays_open(fake_env, proc, monkeypatch):
    bus = FakeBus()
    bus.folders = [["file:///a"]]
    bus.dialogs = 1
    files = Files(bus, proc, monkeypatch)
    for bus.portal in (True, False):
        assert restart(fake_env, bus, proc) == "busy"
    assert files.ran == []


def test_a_files_too_slow_to_close_its_windows_gets_the_closed_ones_back(fake_env, proc, monkeypatch):
    bus = FakeBus()
    bus.folders = [["file:///a"], ["file:///b", "file:///c"]]
    files = Files(bus, proc, monkeypatch)

    def closes_one_and_hangs():
        bus.folders = [["file:///a"]]
        raise TimeoutError
    bus.on_quit_action = closes_one_and_hangs
    assert restart(fake_env, bus, proc) == "stuck"
    assert files.ran == [["-w", "--", "file:///b"], ["--", "file:///c"]]
    assert sorted(bus.folders) == [["file:///a"], ["file:///b", "file:///c"]]


def test_when_it_cannot_tell_files_only_closes_its_windows(fake_env, proc, monkeypatch):
    bus = FakeBus()
    bus.folders = [["file:///a"]]
    bus.portal = False
    files = Files(bus, proc, monkeypatch)
    assert restart(fake_env, bus, proc) == "unknown"
    assert files.ran == [["quit action"]]


def test_a_copy_that_began_just_then_is_not_cut_off(fake_env, proc, monkeypatch):
    """Asked again after the windows closed: with a copy under way Files is not made to quit."""
    bus = FakeBus()
    bus.folders = [["file:///a"]]
    files = Files(bus, proc, monkeypatch)
    close = files.close_windows

    def close_and_copy():
        close()
        bus.inhibitors = {"/i/1": (FILES, "Copying Files")}
    bus.on_quit_action = close_and_copy
    assert restart(fake_env, bus, proc) == "busy"
    assert files.ran == [["quit action"], ["-w", "--", "file:///a"]]    # the window is back, the old Files stays


def test_files_that_will_not_quit_is_stuck_after_15_seconds(fake_env, proc, monkeypatch):
    bus = FakeBus()
    bus.folders = [["file:///a"]]
    files = Files(bus, proc, monkeypatch, quits=False)
    assert restart(fake_env, bus, proc) == "stuck"
    assert files.ran == [["quit action"], ["-q"], ["-w", "--", "file:///a"]]
    assert sum(fake_env.naps) == pytest.approx(15)


def test_unreadable_folders_or_no_bus_leave_files_alone_and_no_files_starts_none(fake_env, proc, monkeypatch):
    bus = FakeBus()
    files = Files(bus, proc, monkeypatch)
    windows = openapps._windows
    monkeypatch.setattr(openapps, "_windows", lambda bus, timeout=1.0: None)
    assert restart(fake_env, bus, proc) == "stuck"
    assert restart(fake_env, None, proc) == "stuck"
    monkeypatch.setattr(openapps, "_windows", windows)
    del bus.names[FILES]
    assert restart(fake_env, bus, proc) == "done"
    assert files.ran == []


def test_the_new_files_outlives_the_app(monkeypatch):
    seen = {}
    monkeypatch.setattr(openapps.subprocess, "Popen", lambda argv, **kw: seen.update(kw, argv=argv))
    openapps._spawn(["/usr/bin/nautilus", "-q"])
    assert seen["start_new_session"] and seen["stdout"] == seen["stdin"] == openapps.subprocess.DEVNULL
