"""Bug hunt 2, the login screen: the root helpers (login_glass.py, login_screen.py)."""
from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from fedoraglass import login_screen as ls
from tests.test_login_screen import make_theme, needs_tools


# ---- the painted glass helper (login_screen.py) ----------------------------------------------

@needs_tools
def test_painted_glass_state_stays_readable_whatever_the_umask(tmp_path, monkeypatch):
    """pkexec and sudo pass the caller's umask on to the helper. Under a strict one (077) its
    state folder came out 0700, so the app, which reads that folder as the person, said the
    painted glass was off while it was on."""
    shell, state = tmp_path / "gnome-shell", tmp_path / "state"
    shell.mkdir()
    make_theme(shell / "gnome-shell-theme.gresource")
    real_apply = ls.apply
    monkeypatch.setattr(ls, "apply", lambda a, t, f: real_apply(a, t, f, str(shell), str(state)))
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    old = os.umask(0o077)
    try:
        assert ls.main(["x", "apply", "#3584e4", "#6a3fb5", "0.4"]) == 0
    finally:
        os.umask(old)
    assert stat.S_IMODE(os.stat(state).st_mode) == 0o755
    for name in (ls.STATE, ls.BACKUP):
        assert stat.S_IMODE(os.stat(state / name).st_mode) == 0o644, name
    assert ls.status(str(shell), str(state)) == "on"
