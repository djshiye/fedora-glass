"""The release checks (qa/desktop/checks) must not say green when they saw nothing or when they
could not see an error. They only run on GitHub, so their pure helpers are tried here with log
text and pictures."""
from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "qa/desktop/checks"

OURS = "file:///home/dino/.local/share/gnome-shell/extensions/liquid-glass@djshiye.github.io/glass.js"
OTHER = "file:///home/dino/.local/share/gnome-shell/extensions/dash-to-panel@jderose9.github.com/panel.js"


@pytest.fixture(scope="module")
def rc(tmp_path_factory):
    """run_checks, imported the way the test desktop does. It needs numpy, Pillow and gi, and
    its helper module sets HOME and friends for the desktop, which must not leak into other tests."""
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    pytest.importorskip("gi")
    saved_env, saved_path = dict(os.environ), list(sys.path)
    os.environ["LGQA_OUT"] = str(tmp_path_factory.mktemp("lgqa-out"))
    try:
        sys.modules.pop("run_checks", None)
        sys.modules.pop("lgqa", None)
        sys.path.insert(0, str(CHECKS))
        return importlib.import_module("run_checks")
    finally:
        os.environ.clear()
        os.environ.update(saved_env)
        sys.path[:] = saved_path


def _boom(path: str) -> list[str]:
    """What GNOME Shell logs for an uncaught error in a signal handler: the message on one
    line, the stack on the lines after it."""
    return [
        "(gnome-shell:77): Gjs-CRITICAL **: 18:40:35.563: JS ERROR: TypeError: x is undefined",
        f"arm/<@{path}:4:71",
        f"arm@{path}:6:10",
        "@resource:///org/gnome/shell/ui/init.js:2:1",
    ]


# ---- errors whose stack names the project ----------------------------------------------------
def test_an_uncaught_error_with_our_stack_is_found(rc):
    lines = ["start", *_boom(OURS), "later line"]
    assert rc.our_errors_in(lines) == [lines[1]]


def test_the_same_error_from_another_extension_is_not_ours(rc):
    assert rc.our_errors_in(["start", *_boom(OTHER), "later line"]) == []


def test_our_own_one_line_messages_are_still_found(rc):
    lines = ["Fedora Glass: could not draw the panel: error 5", "Liquid Glass: hover glide failed"]
    assert rc.our_errors_in(lines) == lines


def test_a_stack_line_far_below_another_message_is_not_pulled_in(rc):
    lines = [*_boom(OTHER)[:1], "an ordinary line", f"arm@{OURS}:6:10"]
    assert rc.our_errors_in(lines) == []


def test_two_errors_in_a_row_are_judged_one_by_one(rc):
    lines = [*_boom(OTHER), *_boom(OURS)]
    assert rc.our_errors_in(lines) == [lines[len(_boom(OTHER))]]


def test_xwayland_lines_stay_out(rc):
    lines = ["JS ERROR: Xwayland: liquid-glass", *_boom(OURS)[1:]]
    assert rc.our_errors_in(lines) == []


def test_the_extra_filter_sees_the_stack_too(rc):
    lines = ["JS ERROR: TypeError: icon is undefined", "firstIcon@resource:///org/gnome/shell/ui/dash.js:9:9"]
    assert rc.our_errors_in(lines) == []
    assert rc.our_errors_in(lines, lambda t: "dash.js" in t) == [lines[0]]


def test_the_log_of_the_desktop_is_read_after_the_mark(rc, tmp_path):
    class Shell:
        scale = 1.0
    ctx = rc.Ctx(Shell(), False)
    ctx.log = tmp_path / "shell.log"
    ctx.log.write_text("\n".join(["old", *_boom(OURS), "mark"] + _boom(OTHER)) + "\n")
    assert ctx.our_errors(0) == [_boom(OURS)[0]]
    assert ctx.our_errors(len(_boom(OURS)) + 2) == []
