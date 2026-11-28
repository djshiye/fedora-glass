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


# ---- a check that measured nothing has not passed ---------------------------------------------
def test_a_check_with_no_steps_does_not_pass(rc):
    assert not rc.Check("x", "X", "").ok


def test_a_check_with_a_passed_step_passes_and_a_failed_one_fails(rc):
    c = rc.Check("x", "X", "")
    c.add(True, "fine")
    assert c.ok
    c.add(False, "not fine")
    assert not c.ok


@pytest.fixture
def lgqa(rc):
    return sys.modules["lgqa"]


def _grey(w, h, v=100.0):
    import numpy as np
    return np.full((h, w, 3), v)


def test_pictures_of_different_sizes_do_not_compare_equal(lgqa):
    d = lgqa.compare(_grey(2000, 1125), _grey(4000, 1125))
    assert d.mean_l > 200 and d.changed == 1.0 and d.blob >= 2000 * 1125
    assert "2000x1125" in d.note and "4000x1125" in d.note


def test_a_picture_with_nothing_left_to_compare_does_not_compare_equal(lgqa):
    import numpy as np
    d = lgqa.compare(_grey(40, 30), _grey(40, 30), np.ones((30, 40), bool))
    assert d.mean_l == 255.0 and d.changed == 1.0 and d.note


def test_an_empty_picture_does_not_compare_equal(lgqa):
    d = lgqa.compare(_grey(0, 0), _grey(40, 30))
    assert d.mean_l == 255.0 and d.note
    d = lgqa.compare(_grey(0, 0), _grey(0, 0))
    assert d.mean_l == 255.0 and d.note


def test_equal_pictures_still_match_and_a_masked_part_is_left_out(lgqa):
    import numpy as np
    a, b = _grey(40, 30), _grey(40, 30)
    b[:5, :5] = 250
    mask = np.zeros((30, 40), bool)
    mask[:5, :5] = True
    assert lgqa.compare(a, a).note == "" and lgqa.compare(a, a).mean_l == 0
    d = lgqa.compare(a, b, mask)
    assert d.note == "" and d.changed == 0 and d.mean_l == 0
    assert lgqa.compare(a, b).changed > 0


def test_a_picture_of_the_wrong_size_fails_its_reference_step(rc, tmp_path, monkeypatch):
    refs = tmp_path / "refs"
    refs.mkdir()
    lg = sys.modules["lgqa"]
    lg.save(_grey(4000, 1125), refs / "desktop.png")
    monkeypatch.setattr(rc, "REFS", refs)
    monkeypatch.setattr(rc, "REPORT", tmp_path / "report")

    class Shell:
        scale = 1.0
    c = rc.Check("x", "X", "")
    assert not rc.against_reference(rc.Ctx(Shell(), False), c, "desktop", "Desktop", _grey(2000, 1125))
    assert "could not be compared" in c.steps[-1].text and "2000x1125" in c.steps[-1].text
    assert not c.ok
    c2 = rc.Check("y", "Y", "")
    assert rc.against_reference(rc.Ctx(Shell(), False), c2, "desktop", "Desktop", _grey(4000, 1125))
    assert c2.ok


# ---- the theme reload count after three locks -------------------------------------------------
def _reload_step(rc, monkeypatch, tmp_path, lines_per_set, log_exists=True):
    """Runs the step with a pretend gsettings that makes User Themes write `lines_per_set`
    to the Shell's log at each of the two changes; returns the check."""
    lg = sys.modules["lgqa"]
    log = tmp_path / "shell.log"
    if log_exists:
        log.write_text("start\n")
    monkeypatch.setattr(lg, "OUT", tmp_path)
    monkeypatch.setattr(rc, "settle", lambda *a, **k: None)

    class Done:
        def __init__(self, out=""):
            self.stdout, self.returncode = out, 0

    def run(cmd, *a, **k):
        if cmd[:2] == ["gsettings", "get"]:
            return Done("'FedoraGlass'\n")
        if cmd[:2] == ["gsettings", "set"] and log_exists:
            with log.open("a") as f:
                f.write("loading user theme: /x/gnome-shell.css\n" * lines_per_set)
        return Done()
    monkeypatch.setattr(lg.subprocess, "run", run)

    class Sh:
        def json(self, js):
            return ["gnome-shell.css"]

    class Ctx:
        sh = Sh()
    c = rc.Check("lock", "Lock", "")
    rc.theme_reloads_after_locks(Ctx(), c)
    return c


def test_two_theme_reloads_after_the_name_changes_pass(rc, monkeypatch, tmp_path):
    c = _reload_step(rc, monkeypatch, tmp_path, 1)
    assert c.ok and "2 times" in c.steps[-1].text


def test_no_theme_reload_at_all_fails_with_a_note(rc, monkeypatch, tmp_path):
    c = _reload_step(rc, monkeypatch, tmp_path, 0)
    assert not c.ok and "did not reload the Shell theme at all" in c.steps[-1].text


def test_more_than_two_theme_reloads_still_fail(rc, monkeypatch, tmp_path):
    c = _reload_step(rc, monkeypatch, tmp_path, 3)
    assert not c.ok and "instead of 2" in c.steps[-1].text


def test_an_unreadable_log_fails_instead_of_counting_zero(rc, monkeypatch, tmp_path):
    c = _reload_step(rc, monkeypatch, tmp_path, 1, log_exists=False)
    assert not c.ok and "could not be read" in c.steps[-1].text


def test_a_missing_speed_watch_does_not_read_as_full_quality(rc):
    src = (CHECKS / "run_checks.py").read_text()
    assert "_speed?.level ?? -1;" in src and "_speed?.level ?? 0;" not in src


# ---- the desktop report says which GNOME Shell it ran -----------------------------------------
def _answers(monkeypatch, rc, answers):
    class Done:
        def __init__(self, out, code=0):
            self.stdout, self.returncode = out, code

    def run(cmd, *a, **k):
        r = answers.get(cmd[0])
        if isinstance(r, Exception):
            raise r
        return Done(*r) if r else Done("", 1)
    monkeypatch.setattr(sys.modules["lgqa"].subprocess, "run", run)


def test_the_report_names_the_shell_and_mutter_versions(rc, monkeypatch):
    _answers(monkeypatch, rc, {"gnome-shell": ("GNOME Shell 51.0\n",), "dpkg-query": ("51.0-1ubuntu2",)})
    assert rc.shell_versions() == " (GNOME Shell 51.0, mutter 51.0-1ubuntu2)"


def test_the_report_names_the_shell_alone_when_mutter_cannot_be_asked(rc, monkeypatch):
    _answers(monkeypatch, rc, {"gnome-shell": ("GNOME Shell 51.1\n",), "dpkg-query": FileNotFoundError()})
    assert rc.shell_versions() == " (GNOME Shell 51.1)"


def test_the_report_header_stays_whole_when_no_version_can_be_read(rc, monkeypatch):
    _answers(monkeypatch, rc, {"gnome-shell": FileNotFoundError(), "dpkg-query": FileNotFoundError()})
    assert rc.shell_versions() == ""
