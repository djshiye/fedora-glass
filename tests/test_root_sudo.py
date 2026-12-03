"""`sudo fedora-glass apply` (and `sudo fedora-glass`, pkexec) is refused with a plain
message: Fedora's sudo sets HOME to /root, so it changed root's look, not the person's,
and printed ticks as if it had worked. Root logged in as root, in its own home (the
cloud test containers), still runs."""
from __future__ import annotations

import os

import pytest

from fedoraglass import __main__ as cli

REAL_IS_ROOT = cli._is_root        # conftest's _not_root swaps it out for every test


@pytest.fixture
def as_root(monkeypatch, tmp_path):
    root_home = tmp_path / "root"
    root_home.mkdir()
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setenv("HOME", str(root_home))
    for v in ("SUDO_UID", "SUDO_USER", "PKEXEC_UID"):
        monkeypatch.delenv(v, raising=False)
    # Root's own home, whoever runs the suite.
    monkeypatch.setattr(cli, "_is_root", REAL_IS_ROOT)
    real_stat = type(root_home).stat

    def stat(self, *a, **k):
        st = real_stat(self, *a, **k)
        if self == root_home:
            return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink, 0, 0, *st[6:]))
        return st
    monkeypatch.setattr(type(root_home), "stat", stat)
    return monkeypatch


@pytest.mark.parametrize("var", ["SUDO_UID", "PKEXEC_UID"])
def test_root_through_sudo_or_pkexec_is_refused_in_roots_own_home(as_root, var):
    as_root.setenv(var, "1000")
    as_root.setenv("SUDO_USER", "dino")
    assert REAL_IS_ROOT()


def test_root_logged_in_as_root_still_runs(as_root):
    assert not REAL_IS_ROOT()
    as_root.setenv("SUDO_UID", "0")        # root's own sudo: still root's own look
    assert not REAL_IS_ROOT()


@pytest.mark.parametrize("argv", [["apply"], [], ["revert"], ["gui"]])
def test_sudo_gets_a_plain_one_line_message(as_root, capsys, argv):
    as_root.setenv("SUDO_UID", "1000")
    called = []
    for name in ("cmd_apply", "cmd_revert", "cmd_gui"):
        as_root.setattr(cli, name, lambda *a, **k: called.append(1) or 0)
    assert cli.main(argv) == 1 and not called
    err = capsys.readouterr().err
    assert err == ("fedora-glass: run this without sudo, as yourself (with sudo it would change root's look, "
                   "not yours).\n")


def test_status_and_plan_still_run_with_sudo(as_root):
    as_root.setenv("SUDO_UID", "1000")
    ran = []
    as_root.setattr(cli, "cmd_status", lambda *a, **k: ran.append(1) or 0)
    assert cli.main(["status"]) == 0 and ran
