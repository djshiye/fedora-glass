"""GNOME's Large Text in the settings app: the whole app is drawn larger, as far as its smallest window
fits the screen, and its shadow and corners stay where the extension puts its glass."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from fedoraglass.gui import textsize


class Mutter:
    """The answer of GNOME's display settings: two screens, the second one is the main one."""

    def __init__(self, w=2560, h=1440, scale=1.25, turned=0):
        mode = ("a", w, h, 120.0, 1.0, [1.0, 1.25], {"is-current": True})
        first, main = ("DP-1", "x", "y", "1"), ("DP-2", "x", "y", "2")
        self.answer = (7, [(first, [("b", 800, 600, 60.0, 1.0, [1.0], {"is-current": True})], {}),
                           (main, [("c", 640, 480, 60.0, 1.0, [1.0], {}), mode], {})],
                       [(0, 0, 1.0, 0, False, [first], {}), (800, 0, scale, turned, True, [main], {})], {})

    def call(self, dest, path, iface, method, *args, **kw):
        assert method == "GetCurrentState"
        return self.answer


class NoGnome:
    def call(self, *args, **kw):
        raise RuntimeError("nobody there")


class Text:
    def __init__(self, factor):
        self.factor = factor

    def gsettings_get(self, schema, key):
        assert (schema, key) == ("org.gnome.desktop.interface", "text-scaling-factor")
        return self.factor


@pytest.mark.parametrize("factor, bus, scale", [
    ("1.25", Mutter(), 1.25),
    ("1.0", Mutter(), 1),
    ("0.9", Mutter(), 1),                                       # smaller text is not followed
    (None, Mutter(), 1), ("nan", Mutter(), 1), ("x", Mutter(), 1),
    ("3.0", Mutter(), 1.78),                                    # 1440 / 1.25 = 1152 px high: no larger than fits
    ("1.25", Mutter(1920, 1080, 1.5), 1.06),                    # 720 px high
    ("1.25", Mutter(1280, 720, 1.0), 1.06),
    ("1.25", Mutter(1080, 1920, 1.0, turned=1), 1.25),          # stands upright: 1920 wide
    ("1.25", Mutter(1024, 600, 1.0), 1),                        # the smallest window doesn't fit as it is
    ("1.5", NoGnome(), 1.25),                                   # not told how large the screen is
])
def test_the_app_is_as_much_larger_as_the_text_and_never_larger_than_the_screen(factor, bus, scale):
    assert textsize.app_scale(Text(factor), bus) == pytest.approx(scale, abs=0.005)


def test_the_scale_is_for_the_app_and_not_for_the_programs_it_starts(tmp_path):
    """Qt takes it from the environment, which every program the app starts would inherit."""
    pytest.importorskip("PySide6.QtQuick")
    probe = """
import os, sys
from fedoraglass.gui import app, backend, textsize
textsize.app_scale = lambda env: 1.25
from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
def look():
    w = QGuiApplication.allWindows()[0]
    print("dpr", w.devicePixelRatio(), "margin", w.property("margin"), "corner", w.property("cornerRadius"), flush=True)
    os._exit(0)
class Watched(backend.Backend):
    def __init__(self, **kw):
        super().__init__(**kw)
        print("scale", self.textScale, "left behind", os.environ.get("QT_SCALE_FACTOR"))
        QTimer.singleShot(300, look)
backend.Backend = Watched
app.main(["--page", "home"])
"""
    env = {k: v for k, v in os.environ.items() if k != "QT_SCALE_FACTOR"}
    env |= {"QT_QPA_PLATFORM": "offscreen", "HOME": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1",
            "XDG_CACHE_HOME": str(tmp_path / "cache"), "XDG_CONFIG_HOME": str(tmp_path / "config")}
    r = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=60, env=env)
    assert "scale 1.25 left behind None" in r.stdout, r.stdout + r.stderr[-800:]
    assert "dpr 1.25 margin 14.4 corner 19.2" in r.stdout, r.stdout + r.stderr[-800:]
