"""The app knows whether glass really is behind its window: the extension says so in
~/.cache/liquid-glass/own-window.json (ownwindow.js)."""

from __future__ import annotations

import json
import os

import pytest

from fedoraglass.render import glass as rg
from tests.test_glass_paused import backend  # noqa: F401 (the fixture)


def _say(home, text: str):
    p = home / "cache/liquid-glass/own-window.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(text)
    tmp.replace(p)      # as the extension writes it
    return p


def _glass(pid: int, glass: object = True) -> str:
    return json.dumps({"version": 1, "pid": pid, "glass": glass})


def test_the_module_is_installed():
    assert "ownwindow.js" in rg.FILES


def test_only_our_own_pid_saying_true_counts(backend):  # noqa: F811
    make, home = backend
    assert make().property("windowGlass") is False
    _say(home, _glass(os.getpid()))
    assert make().property("windowGlass") is True
    for text in (_glass(os.getpid() + 1), _glass(os.getpid(), False), _glass(os.getpid(), "true"), "{junk",
                 "[1]", _glass(os.getpid()) + " " * 2000):
        _say(home, text)
        assert make().property("windowGlass") is False, text[:40]


def test_a_link_is_not_followed(backend):  # noqa: F811
    make, home = backend
    real = home / "elsewhere.json"
    real.write_text(_glass(os.getpid()))
    p = home / "cache/liquid-glass/own-window.json"
    p.parent.mkdir(parents=True)
    p.symlink_to(real)
    assert make().property("windowGlass") is False


def test_a_change_while_running_is_told_once_and_an_unchanged_file_is_not_read(backend, monkeypatch):  # noqa: F811
    make, home = backend
    b = make()
    told = []
    b.windowGlassChanged.connect(lambda: told.append(b.property("windowGlass")))
    p = _say(home, _glass(os.getpid()))
    b._poll_safe_mode()
    assert told == [True]
    with monkeypatch.context() as m:
        m.setattr(type(p), "read_text", lambda *_a, **_k: pytest.fail("read again"))
        b._poll_window_glass()
    _say(home, _glass(os.getpid(), False))
    b._on_speed_file()
    assert told == [True, False]
