"""An Apply asks GNOME Shell about the glass extension once, not once per Shell part.
While the Shell restyles (a dark/light switch, the Shell theme just written) each answer
waits for it, about 0.3 s each on the test desktop: four of them were 85 % of a switch.
And the watcher reads a new wallpaper in a helper process, so the memory GNOME's picture
loaders take for a full-size picture goes when the helper ends, not stays in the watcher."""
from __future__ import annotations

import subprocess
import sys

import pytest

from fedoraglass import __main__ as cli
from fedoraglass import wallcolour
from fedoraglass.render import glass as rg
from fedoraglass.settings import Settings
from fedoraglass.targets import shell as ts
from tests.ci_guard import required
from test_shell import switch_on
from test_wait_for_glass import desktop, statuses

ASK = "org.gnome.Shell.Extensions.GetExtensionInfo"


def _asked(env, uuid=rg.UUID):
    return sum(1 for c in env.commands if ASK in c and c[-1] == uuid)


def test_a_full_apply_asks_the_shell_about_the_glass_once(fake_env):
    engine = desktop(fake_env)
    switch_on(fake_env, rg.UUID)
    got = statuses(engine.apply(Settings()))
    for tid in ("shell", "dash-to-panel", "arcmenu", "spawn"):
        assert got[tid][0] == "applied", got[tid]
    # The first Apply switches User Themes on, which changes GNOME's list: asked again then.
    assert _asked(fake_env) <= 2
    fake_env.commands.clear()
    engine.apply(Settings(frost=0.7))       # the lists stay as they are: one question
    assert _asked(fake_env) == 1


def test_outside_an_apply_every_question_is_asked(fake_env):
    """The app's notes and the watcher's wait at login must see the Shell as it is now."""
    switch_on(fake_env, rg.UUID)
    ts.glass_state(fake_env)
    ts.glass_state(fake_env)
    assert _asked(fake_env) == 2
    assert fake_env._glass_memo is None


def test_the_answer_is_asked_again_once_an_extension_list_changes(fake_env):
    """Switching the glass on or off mid-Apply changes what GNOME says about it."""
    fake_env._glass_memo = {}
    fake_env.glass_loaded = False
    assert ts.glass_state(fake_env).kind == "not-started"     # not on GNOME's list yet
    assert ts.glass_state(fake_env).kind == "not-started"
    assert _asked(fake_env) == 1
    switch_on(fake_env, rg.UUID)
    fake_env.ext_info[rg.UUID] = ("3.0", "TypeError: boom")
    assert ts.glass_state(fake_env).kind == "error"
    assert _asked(fake_env) == 2


def test_switching_an_extension_through_the_shell_forgets_the_answer(tmp_path):
    from fedoraglass.env import Env, RunResult

    class Shell(Env):
        def _shell_call_here(self, argv, timeout):
            return RunResult(0, "", "")

        def gsettings_get(self, schema, key, path=None):
            return None

    env = Shell(home=tmp_path)
    env._glass_memo = {"kept": "answer"}
    env.run(["gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell",
             "--method", "org.gnome.Shell.Extensions.GetExtensionInfo", rg.UUID])
    assert env._glass_memo == {"kept": "answer"}
    env.run(["gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell",
             "--method", "org.gnome.Shell.Extensions.DisableExtension", ts.ARCMENU])
    assert env._glass_memo == {}


def test_the_memo_ends_with_the_apply_even_when_a_part_fails(fake_env, monkeypatch):
    engine = desktop(fake_env)
    monkeypatch.setattr(type(engine), "_apply_parts", lambda *a, **k: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        engine._apply(Settings(), None)
    assert fake_env._glass_memo is None


# ---- the wallpaper, read in a helper ---------------------------------------------------

def _cant_read(why):
    """Where CI says GdkPixbuf is installed (FEDORAGLASS_REQUIRE=gdkpixbuf), this is a failure, not a skip."""
    assert not required("gdkpixbuf"), why
    pytest.skip(why)


def _png(path, rgb, w=96, h=54):
    """A plain one-colour PNG (a fourth number: how see-through), written without any picture library."""
    import struct
    import zlib

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6 if len(rgb) == 4 else 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return str(path)


def test_the_helper_gives_the_same_pixels_as_reading_in_this_process(tmp_path):
    if not wallcolour.can_read_pictures():
        _cant_read("GdkPixbuf isn't installed")
    pic = _png(tmp_path / "orange.png", (230, 120, 30))
    here = wallcolour.pixbuf_pixels(pic)
    if here is None:
        _cant_read("GdkPixbuf can't read PNG here")
    apart = wallcolour.pixbuf_pixels_apart(pic)
    assert apart == here
    assert wallcolour.colours_of(pic, wallcolour.pixbuf_pixels_apart) == wallcolour.colours_of(pic)


def test_a_picture_the_helper_cant_read_is_unreadable(tmp_path):
    (tmp_path / "broken.png").write_bytes(b"not a picture")
    assert wallcolour.pixbuf_pixels_apart(str(tmp_path / "broken.png")) is None
    assert wallcolour.pixbuf_pixels_apart(str(tmp_path / "missing.png")) is None


@pytest.mark.parametrize("out, code", [(b"\x01\x02", 0), (b"\x00" * (64 * 64 * 3 + 3), 0), (b"\x01\x02\x03", 3), (b"", 0)])
def test_odd_helper_output_is_never_taken_as_a_picture(monkeypatch, out, code):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, code, out, b""))
    assert wallcolour.pixbuf_pixels_apart("/x.png") is None


def test_the_helper_runs_isolated_with_the_path_as_an_argument(monkeypatch):
    seen = {}

    def run(argv, **kw):
        seen.update(argv=argv, kw=kw)
        return subprocess.CompletedProcess(argv, 0, b"\x01\x02\x03", b"")
    monkeypatch.setattr(subprocess, "run", run)
    assert wallcolour.pixbuf_pixels_apart("/home/d/it's; rm -rf ~.png") == [(1, 2, 3)]
    argv = seen["argv"]
    assert argv[:3] == [sys.executable, "-I", "-c"] and argv[-1] == "/home/d/it's; rm -rf ~.png"
    assert "shell" not in seen["kw"] and seen["kw"]["timeout"] == wallcolour.HELPER_TIMEOUT_S


def test_a_helper_that_hangs_gives_up(monkeypatch):
    def run(argv, **kw):
        raise subprocess.TimeoutExpired(argv, kw["timeout"])
    monkeypatch.setattr(subprocess, "run", run)
    assert wallcolour.pixbuf_pixels_apart("/x.png") is None


# A whole picture through GNOME's loaders, for one Qt can't read (Fedora's .jxl wallpapers).

def test_a_whole_picture_comes_as_it_is_or_smaller_never_larger(tmp_path):
    if not wallcolour.can_read_pictures():
        _cant_read("GdkPixbuf isn't installed")
    pic = _png(tmp_path / "orange.png", (230, 120, 30), 97, 54)     # 97: rows that need padding
    whole = wallcolour.pixbuf_picture_apart(pic, 5000, 5000 * 5000)
    if whole is None:
        _cant_read("GdkPixbuf can't read PNG here")
    assert whole == (97, 54, bytes((230, 120, 30)) * (97 * 54))
    assert wallcolour.pixbuf_picture_apart(pic, 50, 5000 * 5000)[:2] == (50, 27), "the long side"
    w, h, data = wallcolour.pixbuf_picture_apart(pic, 5000, 1310)
    assert (w, h) == (48, 27) and len(data) == w * h * 3, "the number of pixels"
    clear = wallcolour.pixbuf_picture_apart(_png(tmp_path / "clear.png", (200, 100, 50, 0), 31, 17), 5000, 5000 * 5000)
    assert clear == (31, 17, bytes(31 * 17 * 3)), "see-through parts sit on black"


def test_what_is_not_a_picture_is_none(tmp_path):
    (tmp_path / "broken.jxl").write_bytes(b"not a picture")
    assert wallcolour.pixbuf_picture_apart(str(tmp_path / "broken.jxl"), 100, 10000) is None
    assert wallcolour.pixbuf_picture_apart(str(tmp_path / "missing.jxl"), 100, 10000) is None


@pytest.mark.parametrize("out, code", [
    (b"2 1\n" + b"\x01" * 5, 0), (b"2 1\n" + b"\x01" * 7, 0), (b"2 1\n" + b"\x01" * 6, 3), (b"0 1\n", 0), (b"-2 1\n", 0),
    (b"200 1\n" + b"\x01" * 600, 0), (b"90 90\n" + b"\x01" * 24300, 0), (b"2 1", 0), (b"warning\n2 1\n" + b"\x01" * 6, 0), (b"", 0)])
def test_an_odd_answer_is_never_taken_as_a_whole_picture(monkeypatch, out, code):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, code, out, b""))
    assert wallcolour.pixbuf_picture_apart("/x.jxl", 100, 5000) is None


def test_the_whole_picture_is_read_isolated_too(monkeypatch):
    seen = {}

    def run(argv, **kw):
        seen.update(argv=argv, kw=kw)
        return subprocess.CompletedProcess(argv, 0, b"2 1\n" + b"\x01\x02\n" * 2, b"")
    monkeypatch.setattr(subprocess, "run", run)
    assert wallcolour.pixbuf_picture_apart("/home/d/it's; rm -rf ~.jxl", 100, 5000) == (2, 1, b"\x01\x02\n" * 2)
    argv = seen["argv"]
    assert argv[:3] == [sys.executable, "-I", "-c"] and argv[-3:] == ["100", "5000", "/home/d/it's; rm -rf ~.jxl"]
    assert "shell" not in seen["kw"] and seen["kw"]["timeout"] == wallcolour.HELPER_TIMEOUT_S


def test_the_watcher_reads_wallpapers_in_the_helper(fake_env, monkeypatch):
    used = []
    monkeypatch.setattr(wallcolour, "can_read_pictures", lambda: True)
    monkeypatch.setattr(wallcolour, "rematch", lambda s, path, dark, read: used.append(read))
    w = cli.Watcher(desktop(fake_env))
    w.rematch(Settings(tint_from_wallpaper=True))
    assert used == [wallcolour.pixbuf_pixels_apart]
