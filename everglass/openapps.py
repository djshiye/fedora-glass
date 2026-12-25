"""The apps that are open while the look changes: which of them still show the look from before, and
restarting Files without losing its folders or cutting off a copy. No Qt here.

GTK apps read gtk.css once, when they start, so an app older than the style sheet still shows the old look.
Files (Nautilus) matters most: it stays running in the background, and it may be copying right now.

Nothing here raises and nothing starts an app by asking it something: an answer that can't be had is
"unknown" (None).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import APP_ID
from .i18n import _

if TYPE_CHECKING:
    from .env import Env

FILES_ID = "org.gnome.Nautilus"
_FILES_APPS = (FILES_ID, "nautilus")        # what Files calls itself when it tells GNOME it is busy
_DBUS = ("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus")
_SM = "org.gnome.SessionManager"
_FM = "org.freedesktop.FileManager1"
_PORTAL = "org.freedesktop.portal.Desktop"
_DIALOGS = "/org/freedesktop/portal/desktop/request"    # where Files keeps the open and save dialogs of other apps
_GTK = ((b"/libgtk-4.so", "gtk-4.0"), (b"/libgtk-3.so", "gtk-3.0"))
_APP_ID_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*(\.[A-Za-z_-][A-Za-z0-9_-]*)+")
_REMEMBERED = 20                            # how many writes of each style sheet are kept
_REOPEN_WAIT = 1.5                          # seconds for Files to show a folder it was asked to open


@dataclass(frozen=True)
class OpenApp:
    id: str
    name: str
    pid: int


class SessionBus:
    """The session bus, in this process through Gio. Tiny on purpose: tests give a fake with the same `call`."""

    def __init__(self, conn: Any, Gio: Any, GLib: Any):
        self._conn, self._Gio, self._GLib = conn, Gio, GLib

    def call(self, dest: str, path: str, iface: str, method: str, signature: str = "", args: tuple = (),
             timeout: float = 1.0) -> tuple:
        """The reply as plain Python values. Raises when there is none. Never starts `dest` to ask it."""
        params = self._GLib.Variant(signature, args) if signature else None
        out = self._conn.call_sync(dest, path, iface, method, params, None, self._Gio.DBusCallFlags.NO_AUTO_START,
                                   int(timeout * 1000), None)
        return out.unpack()


def session_bus() -> SessionBus | None:
    try:
        import gi
        gi.require_version("Gio", "2.0")
        gi.require_version("GLib", "2.0")
        from gi.repository import Gio, GLib
        return SessionBus(Gio.bus_get_sync(Gio.BusType.SESSION, None), Gio, GLib)
    except Exception:  # noqa: BLE001 (no PyGObject or no session: nothing can be told)
        return None


def _pid_of(bus: Any, name: str) -> int | None:
    try:
        return int(bus.call(*_DBUS, "GetConnectionUnixProcessID", "(s)", (name,))[0])
    except Exception:  # noqa: BLE001 (nobody has the name)
        return None


# ---- which open apps still show the old look ----------------------------------------------------------
def _uid(folder: Path) -> int:
    return folder.stat().st_uid


def _stat_fields(folder: Path) -> list[str]:
    """/proc/PID/stat after the command name, which may hold spaces and brackets itself."""
    return (folder / "stat").read_text(errors="replace").rpartition(")")[2].split()


def _started(folder: Path) -> float:
    """When the process started, as wall clock time: field 22 (the 20th after the name) counts from boot."""
    boot = time.time() - time.clock_gettime(time.CLOCK_BOOTTIME)
    return boot + int(_stat_fields(folder)[19]) / os.sysconf("SC_CLK_TCK")


def _unescape(text: str) -> str:
    return re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m[1], 16)), text)


def unit_app_id(cgroup: str) -> str | None:
    """The app id in the systemd unit GNOME, Flatpak or D-Bus started the app in, from /proc/PID/cgroup."""
    for line in cgroup.splitlines():
        unit = line.rpartition("/")[2]
        stem, _dot, kind = unit.rpartition(".")
        parts = stem.split("-")     # a dash inside an app id is written \x2d, so these are systemd's own
        app = None
        if kind == "scope" and parts[0] == "app" and len(parts) >= 3:
            app = parts[-2]         # app[-launcher]-ID-RANDOM.scope
        elif kind == "service" and parts[0] in ("app", "dbus") and len(parts) >= 2:
            app = parts[-1].partition("@")[0]       # app[-launcher]-ID@RANDOM.service, dbus-:1.2-ID@0.service
        if app and _APP_ID_RE.fullmatch(app := _unescape(app)):
            return app
    return None


def _bus_names(bus: Any) -> dict[int, list[str]]:
    """PID -> the app-like names it owns on the bus."""
    out: dict[int, list[str]] = {}
    try:
        names = bus.call(*_DBUS, "ListNames")[0]
    except Exception:  # noqa: BLE001
        return out
    for name in names:
        if _APP_ID_RE.fullmatch(name) and not name.startswith(("org.freedesktop.", "org.gtk.")):
            if (pid := _pid_of(bus, name)) is not None:
                out.setdefault(pid, []).append(name)
    return out


def _has_windows(bus: Any, app: str) -> bool:
    """A GTK application exports each of its windows on the bus, under /its/id/window/N."""
    path = "/" + app.replace(".", "/").replace("-", "_") + "/window"
    try:
        xml = bus.call(app, path, "org.freedesktop.DBus.Introspectable", "Introspect")[0]
    except Exception:  # noqa: BLE001
        return False
    return re.search(r"<node\s+name=", xml) is not None


def _desktop_name(app: str) -> str:
    """The app's name as GNOME shows it (translated), else the last part of its id."""
    try:
        import gi
        try:
            gi.require_version("GioUnix", "2.0")
            from gi.repository import GioUnix
            make = GioUnix.DesktopAppInfo.new
        except (ImportError, ValueError):
            from gi.repository import Gio
            make = Gio.DesktopAppInfo.new
        if name := make(f"{app}.desktop").get_name():
            return name
    except Exception:  # noqa: BLE001 (no desktop file: the constructor raises)
        pass
    return app.rpartition(".")[2]


def _memory_path(env: "Env") -> Path:
    return env.cache / "liquid-glass" / "styles.json"


def _read_memory(path: Path) -> dict[str, list[list]]:
    """{"gtk-4.0": [[write time in ns, hash of the content], ...]}, never read through a link."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as f:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return {}
            data = json.loads(f.read(65536))
        return {folder: [[int(t), str(h)] for t, h in data.get(folder, [])] for _lib, folder in _GTK}
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        return {}


def _style(env: "Env", folder: str) -> tuple[int, str] | None:
    """When the style sheet was written and a hash of what it says; None when there is none."""
    css = env.config / folder / "gtk.css"
    try:
        if not css.is_file():
            return None
        return css.stat().st_mtime_ns, hashlib.sha256(css.read_bytes()).hexdigest()
    except OSError:
        return None


def remember_styles(env: "Env") -> dict[str, list[list]]:
    """Note what each gtk.css says now, and since when. Going back to a look, or a night and a day,
    writes a newer file with the same words: an app that started under those words is not old.
    The engine calls this around every write, so the dark and light watcher's are noted too."""
    path = _memory_path(env)
    memory = _read_memory(path)
    before = json.dumps(memory, sort_keys=True)
    for _lib, folder in _GTK:
        seen = memory.get(folder, [])
        now = _style(env, folder)
        if now is None:
            # Taken away (by Restore): an app started from now on saw none of the earlier words.
            if seen and max(seen)[1]:
                seen.append([time.time_ns(), ""])
        elif list(now) not in seen:
            seen.append(list(now))
        memory[folder] = sorted(seen)[-_REMEMBERED:]
    if json.dumps(memory, sort_keys=True) != before and any(memory.values()) and not path.parent.is_symlink():
        from .engine import atomic_write     # the engine imports this module
        try:
            atomic_write(path, json.dumps(memory).encode(), 0o600)
        except OSError:
            pass        # without the note, the write times decide
    return memory


def _looked_different(seen: list[list], started: float, now: str) -> bool:
    """Whether the style sheet an app read when it started says something else than today's. Unknown
    counts as different: the app is older than the file."""
    then = [entry for entry in seen if entry[0] <= started * 1e9]
    return not then or max(then)[1] != now


def _loads_gtk(proc: Path, pid: int) -> bool:
    try:
        maps = (proc / str(pid) / "maps").read_bytes()
    except OSError:
        return True     # can't be looked at: not taken for a proxy
    return any(lib in maps for lib, _folder in _GTK)


def _speaks_for(bus: Any, app: str, pid: int, proc: Path) -> bool:
    """Whether the windows under this id are this process's. An app opened from Files can stay in
    Files' systemd unit, so the unit's id alone says nothing. Flatpak's apps own their name through a
    proxy, which has no GTK of its own."""
    owner = _pid_of(bus, app)
    return owner == pid or (owner is not None and not _loads_gtk(proc, owner))


def stale_apps(env: "Env", bus: Any = None, proc: Path = Path("/proc")) -> list[OpenApp] | None:
    """This user's open GTK apps that still show what an earlier style sheet said, sorted by name.
    None when that can't be told: no session bus, or no style sheet to compare with."""
    try:
        bus = bus or session_bus()
        if bus is None:
            return None
        memory = remember_styles(env)
        styles = {folder: now for _lib, folder in _GTK if (now := _style(env, folder))}
        if not styles:
            return None
        written = {folder: mtime / 1e9 for folder, (mtime, _hash) in styles.items()}
        newest = max(written.values())
        names = _bus_names(bus)
        found: dict[str, OpenApp] = {}
        for entry in proc.iterdir():
            if not entry.name.isdigit() or (pid := int(entry.name)) == os.getpid():
                continue
            try:
                # The cheap questions first: reading every process's maps would take too long.
                if _uid(entry) != os.getuid():
                    continue
                unit = unit_app_id((entry / "cgroup").read_text(errors="replace"))
                ids = list(dict.fromkeys(([unit] if unit else []) + names.get(pid, [])))
                ids = [i for i in ids if i != APP_ID and i not in found]
                if not ids or (started := _started(entry)) >= newest:
                    continue
                maps = (entry / "maps").read_bytes()
                for lib, folder in _GTK:
                    if (lib in maps and started < written.get(folder, 0)
                            and _looked_different(memory.get(folder, []), started, styles[folder][1])):
                        # Only an app that can see the file ever showed our look (a Flatpak may not).
                        css = env.config / folder / "gtk.css"
                        (entry / "root" / css.relative_to("/")).stat()
                        if app := next((i for i in ids if _speaks_for(bus, i, pid, proc)
                                        and _has_windows(bus, i)), None):
                            found[app] = OpenApp(app, _desktop_name(app), pid)
                        break
            except (OSError, ValueError, IndexError):
                continue        # gone meanwhile, or not ours to look at
        return sorted(found.values(), key=lambda a: (a.name.casefold(), a.id))
    except Exception:  # noqa: BLE001 (a list that can't be made is "can't tell")
        return None


# ---- Files: is it busy, where is it, and a restart --------------------------------------------------
def _dialog_open(bus: Any) -> bool:
    """Whether an app shows its open or save dialog. In GNOME those are windows of Files, one node for
    each: quitting Files would close them, with the name typed in them."""
    try:
        xml = bus.call(FILES_ID, _DIALOGS, "org.freedesktop.DBus.Introspectable", "Introspect")[0]
        return "<node name=" in xml
    except Exception:  # noqa: BLE001 (a Files without these dialogs)
        return False


def files_busy(bus: Any) -> str | None:
    """What Files is doing, in its own words ("Copying Files") or ours; "" when idle, None when it can't be told."""
    doing = _files_works(bus)
    return doing or (_("an app is asking where to save or open a file") if _dialog_open(bus) else doing)


def _files_works(bus: Any) -> str | None:
    """Files tells GNOME for exactly as long as it copies, moves, deletes, extracts or compresses."""
    try:
        def inhibitors() -> list[str]:
            return bus.call(_SM, "/org/gnome/SessionManager", _SM, "GetInhibitors")[0]

        nameless = False
        for path in inhibitors():
            try:
                app = bus.call(_SM, path, f"{_SM}.Inhibitor", "GetAppId")[0]
                if app in _FILES_APPS:
                    return bus.call(_SM, path, f"{_SM}.Inhibitor", "GetReason")[0].strip() or _("working")
                nameless = nameless or not app
            except Exception:  # noqa: BLE001
                if path in inhibitors():
                    return None     # it is still there and won't say whose it is
        if nameless:
            return None
        # New Files says it only through GNOME's portal, and the portal only takes it with a backend for
        # it installed: without that, "idle" would be a guess. No such interface raises.
        bus.call(_PORTAL, "/org/freedesktop/portal/desktop", "org.freedesktop.DBus.Properties", "Get", "(ss)",
                 ("org.freedesktop.portal.Inhibit", "version"))
        return ""
    except Exception:  # noqa: BLE001
        return None


def _windows(bus: Any, timeout: float = 1.0) -> list[list[str]] | None:
    """Asked of Files itself: the name FileManager1 can belong to another file manager (Dolphin, Nemo)."""
    try:
        reply = bus.call(FILES_ID, "/org/freedesktop/FileManager1", "org.freedesktop.DBus.Properties", "Get", "(ss)",
                         (_FM, "OpenWindowsWithLocations"), timeout=timeout)[0]
        return [[str(u) for u in tabs] for tabs in reply.values()]
    except Exception:  # noqa: BLE001
        return None


def files_windows(bus: Any) -> list[list[str]]:
    """The open folders of each Files window, its tabs in order; the window used last comes first."""
    return _windows(bus) or []


def _spawn(argv: list[str]) -> None:
    """Start Files so that it outlives this app: a session of its own, and none of our pipes."""
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True, close_fds=True)


def _alive(proc: Path, pid: int) -> bool:
    try:
        return _stat_fields(proc / str(pid))[0] != "Z"
    except (OSError, IndexError):
        return False


def _wait(done: Callable[[], bool], seconds: float, sleep: Callable[[float], None]) -> bool:
    for _i in range(int(seconds * 10)):
        if done():
            return True
        sleep(0.1)
    return done()


def _close_windows(bus: Any) -> None:
    """Files' own "quit": closes its windows, while a copy or delete under way goes on. It answers once they
    are closed, which can take a while with many of them."""
    bus.call(FILES_ID, "/org/gnome/Nautilus", "org.gtk.Actions", "Activate", "(sava{sv})", ("quit", [], {}), timeout=15)


def _reopen(env: "Env", bus: Any, nautilus: str, windows: list[list[str]], sleep: Callable[[float], None]) -> None:
    """Open the folders again, the window used last at the end so it ends on top. Never raises: the
    folders are a courtesy, and each is only waited for briefly (GNOME 50 may make a tab a window).
    Locations always go after "--", as separate arguments, never through a shell, whatever they are."""
    try:
        windows = [tabs for tabs in windows if tabs]
        if not windows:
            return
        try:
            # Started by D-Bus, Files gets a systemd unit of its own instead of living in ours, and GNOME
            # knows it by name when it says it is busy. If that fails, the first call below starts it.
            bus.call(*_DBUS, "StartServiceByName", "(su)", (FILES_ID, 0), timeout=10)
        except Exception:  # noqa: BLE001
            pass
        for tabs in reversed(windows):
            # A search can't be opened again from outside: its window comes back at home.
            tabs = [env.home.as_uri() if u.startswith("x-nautilus-search") else u for u in tabs]
            before = len(files_windows(bus))
            _spawn([nautilus, "-w", "--", tabs[0]])
            _wait(lambda before=before: len(files_windows(bus)) > before, _REOPEN_WAIT, sleep)
            if len(tabs) > 1:
                _spawn([nautilus, "--", *tabs[1:]])     # they open as tabs of the window used last
                _wait(lambda tabs=tabs: set(tabs) <= {u for w in files_windows(bus) for u in w},
                      _REOPEN_WAIT, sleep)
    except Exception:  # noqa: BLE001
        pass


def restart_files(env: "Env", bus: Any, sleep: Callable[[float], None], proc: Path = Path("/proc")) -> str:
    """Quit Files and open it again at the same folders. "done", "busy" (it is copying: its windows are
    as they were), "unknown" (can't tell whether it is: its windows are closed, and Files was not made to
    quit) or "stuck" (it did not work)."""
    try:
        nautilus = env.which("nautilus")
        if not nautilus or bus is None:
            return "stuck"
        pid = _pid_of(bus, FILES_ID)
        if pid is None:
            return "done"           # not running: it starts with the new look anyway
        windows = _windows(bus, timeout=5)
        busy = files_busy(bus)
        if busy:
            return "busy"
        if busy is not None and windows is None:
            return "stuck"          # quitting now would lose the folders that are open
        try:
            _close_windows(bus)
        except Exception:  # noqa: BLE001 (too slow to answer: it may have closed some all the same)
            still = _windows(bus, timeout=5)
            if still is not None:
                _reopen(env, bus, nautilus, [tabs for tabs in windows or [] if tabs not in still], sleep)
            return "stuck"
        if busy is not None:
            busy = files_busy(bus)  # a copy may have begun since: `nautilus -q` would cut it off
        if busy is None:
            return "unknown"
        if busy:
            _reopen(env, bus, nautilus, windows, sleep)
            return "busy"
        _spawn([nautilus, "-q"])
        if not _wait(lambda: not _alive(proc, pid) and _pid_of(bus, FILES_ID) != pid, 15, sleep):
            _reopen(env, bus, nautilus, windows, sleep)
            return "stuck"
    except Exception:  # noqa: BLE001
        return "stuck"
    _reopen(env, bus, nautilus, windows, sleep)     # the old process is gone: that was the restart
    return "done"
