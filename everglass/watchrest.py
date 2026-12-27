"""The resting half of `everglass watch`: wait for GNOME to change something, in little memory.

The watcher (__main__._watch_gio) needs the whole engine for the second it takes to apply a
look, and nothing of it for the hours in between: up to 2.0.2 it held 43 MB all session. Once
things have been quiet for a while it turns itself into this script (exec: the same process,
so its user service sees no change), which holds only GNOME's settings library. When something happens, this
script turns itself back into the watcher, which finds what it knew (STATE) and carries on.

It is started by its path with `python3 -I` and imports nothing else of Everglass, on
purpose: that would bring the memory back.
"""

import json
import os
import re
import sys
import time

# What the watcher knows, handed over through the environment as JSON:
#   argv      the command that starts the watcher again
#   version, init     its version, and the file that says which one is on disk
#   keys      [[number, schema, key, value as text], ...]: what to listen to
#   settings, stamp   settings.json, and its [change time, size, inode] when last looked at
#   slide_at, slide_mono      when a slideshow shows its next picture, or null
#   got       (set here) the numbers of the keys that changed
# and what only the watcher itself reads (see __main__._rest_state).
STATE = "EVERGLASS_WATCH_STATE"
POLL_S = 60


def on_disk(init):
    """The version on disk now, or None when it can't be read (mid-update)."""
    try:
        with open(init, encoding="utf-8") as f:
            m = re.search(r"__version__\s*=\s*['\"]([^'\"]+)", f.read())
    except (OSError, ValueError):
        return None
    return m.group(1) if m else None


def stamp(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return [st.st_mtime_ns, st.st_size, st.st_ino]


def due(state, wall=time.time, mono=time.monotonic):
    """Whether the watcher has something to look at by itself (see Watcher.poll)."""
    at = state["slide_at"]
    if at is not None:
        return wall() >= at or mono() >= state["slide_mono"]
    return stamp(state["settings"]) != state["stamp"]


def become(argv, state):
    """Turn this process into argv, with the state for it. Returns only when that failed."""
    env = dict(os.environ)
    env[STATE] = json.dumps(state)
    sys.stdout.flush()
    sys.stderr.flush()
    try:
        os.execve(argv[0], argv, env)
    except OSError as e:
        return e


class GSettings:
    """The few calls of GNOME's libraries this needs, straight through ctypes: PyGObject brings
    asyncio, ssl and more along, and more than doubles what this process holds."""

    def __init__(self):
        from ctypes import CDLL, CFUNCTYPE, c_char_p, c_int, c_uint, c_void_p
        gio, glib, gobject = (CDLL(f"lib{n}-2.0.so.0") for n in ("gio", "glib", "gobject"))
        self.Changed = CFUNCTYPE(None, c_void_p, c_char_p, c_void_p)
        self.Tick = CFUNCTYPE(c_int, c_void_p)
        for name, lib, result, args in (
                ("g_settings_schema_source_get_default", gio, c_void_p, ()),
                ("g_settings_schema_source_lookup", gio, c_void_p, (c_void_p, c_char_p, c_int)),
                ("g_settings_schema_has_key", gio, c_int, (c_void_p, c_char_p)),
                ("g_settings_schema_unref", gio, None, (c_void_p,)),
                ("g_settings_new", gio, c_void_p, (c_char_p,)),
                ("g_settings_get_value", gio, c_void_p, (c_void_p, c_char_p)),
                ("g_variant_print", glib, c_void_p, (c_void_p, c_int)),
                ("g_variant_unref", glib, None, (c_void_p,)),
                ("g_free", glib, None, (c_void_p,)),
                ("g_signal_connect_data", gobject, None, (c_void_p, c_char_p, self.Changed, c_void_p, c_void_p, c_int)),
                ("g_timeout_add_seconds", glib, c_uint, (c_uint, self.Tick, c_void_p)),
                ("g_idle_add", glib, c_uint, (self.Tick, c_void_p)),
                ("g_main_loop_new", glib, c_void_p, (c_void_p, c_int)),
                ("g_main_loop_run", glib, None, (c_void_p,)),
                ("g_main_loop_quit", glib, None, (c_void_p,))):
            f = getattr(lib, name)
            f.restype, f.argtypes = result, args
            setattr(self, name, f)
        self._kept = []         # what C calls back must stay alive in Python
        self._loop = self.g_main_loop_new(None, 0)

    def has(self, schema, key):
        """GSettings ends the process on a schema or key that isn't there."""
        source = self.g_settings_schema_source_get_default()
        found = source and self.g_settings_schema_source_lookup(source, schema.encode(), 1)
        if not found:
            return False
        there = bool(self.g_settings_schema_has_key(found, key.encode()))
        self.g_settings_schema_unref(found)
        return there

    def follow(self, schema, key, changed):
        """Call changed() at each change of the key; its value now, as text."""
        import ctypes
        gs = self.g_settings_new(schema.encode())
        cb = self.Changed(lambda _settings, _key, _data: changed())
        self._kept.append(cb)
        self.g_signal_connect_data(gs, f"changed::{key}".encode(), cb, None, None, 0)
        value = self.g_settings_get_value(gs, key.encode())     # only a key once read reports changes
        text = self.g_variant_print(value, 1)
        try:
            return ctypes.string_at(text).decode("utf-8", "replace")
        finally:
            self.g_free(text)
            self.g_variant_unref(value)

    def every(self, seconds, fn):
        cb = self.Tick(lambda _data: (fn(), 1)[1])
        self._kept.append(cb)
        self.g_timeout_add_seconds(seconds, cb, None)

    def soon(self, fn):
        cb = self.Tick(lambda _data: (fn(), 0)[1])
        self._kept.append(cb)
        self.g_idle_add(cb, None)

    def run(self):
        self.g_main_loop_run(self._loop)

    def quit(self):
        self.g_main_loop_quit(self._loop)


def main():
    state = json.loads(os.environ.pop(STATE))
    glib = GSettings()
    code = [1]          # 1: the user service starts a fresh watcher

    def updated():
        v = on_disk(state["init"])
        if v is None or v == state["version"]:
            return False
        # As Watcher.poll: the user service starts the new version's watcher.
        print(f"everglass watch: Everglass {v} was installed; starting it", file=sys.stderr)
        code[0] = 75
        return True

    def wake(got):
        # Never back into a watcher whose files are being replaced or have been removed: an
        # update's new watcher finds what changed by itself (Watcher.start).
        if on_disk(state["init"]) is None:
            return
        try:
            if not updated():
                e = become(state["argv"], {**state, "got": got})
                print(f"everglass watch: could not wake up: {e}", file=sys.stderr)
        finally:
            glib.quit()

    def tick():
        if updated():
            glib.quit()
        elif due(state):
            wake([])

    late = []
    for i, schema, key, value in state["keys"]:
        if not glib.has(schema, key):
            print(f"everglass watch: GNOME no longer has the setting {schema} {key}", file=sys.stderr)
            return 1
        if glib.follow(schema, key, lambda i=i: wake([i])) != value:    # changed while nobody listened
            late.append(i)
    if late:
        glib.soon(lambda: wake(late))
    glib.every(POLL_S, tick)
    glib.run()
    return code[0]


if __name__ == "__main__":
    sys.exit(main())
