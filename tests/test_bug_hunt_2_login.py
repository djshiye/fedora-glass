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


# ---- the glass login screen's helper (login_glass.py) -----------------------------------------

from fedoraglass import login_glass as lg  # noqa: E402
from tests.test_login_glass import make_system, needs_dconf  # noqa: E402


@needs_dconf
def test_status_as_the_person_is_not_stopped_by_an_admin_keyfile_only_root_can_read(tmp_path, monkeypatch):
    """`status` runs as the person (no root). An administrator's own GDM setting written
    under a strict umask (sudo keeps 077: a 0600 file in /etc/dconf/db/gdm.d) could not be
    read, and the app said the glass login screen was not available, "the permission it
    needs is missing (installing Fedora Glass again brings it back)": it is not, and
    reinstalling never helped. Root's own check (on, the guard) still reads every file."""
    paths = make_system(tmp_path / "root", "fedora")
    admin = Path(paths.root) / "etc/dconf/db/gdm.d/00-admin"
    admin.write_text("[org/gnome/login-screen]\nbanner-message-enable=true\n")
    admin.chmod(0o600)
    real_read = lg._read

    def read(path, limit=lg.MAX_SMALL):
        if Path(path) == admin:
            raise PermissionError(13, "Permission denied", str(path))   # as the person sees it
        return real_read(path, limit)
    monkeypatch.setattr(lg, "_read", read)
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    s = lg.status(paths)
    assert (s["available"], s["why"]) == (True, "")
    # Root that cannot read an admin's file still fails closed.
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    with lg.Scratch(paths, look_only=True) as work:
        assert lg.assess(paths, None, work).why == "policy"


@needs_dconf
def test_a_dconf_profile_with_a_comment_after_a_line_is_read_as_dconf_reads_it(tmp_path):
    """dconf ends a profile line at a '#' (a comment after the db's name). The helper took
    the comment for part of the name, so the glass login screen was "not available" (policy)
    on a system whose GDM profile says `system-db:gdm  # the admin's settings`."""
    paths = make_system(tmp_path / "root", "fedora")
    profile = Path(paths.root) / "usr/share/dconf/profile/gdm"
    profile.write_text("user-db:user\nsystem-db:gdm  # the admin's settings\n"
                       "file-db:/usr/share/gdm/greeter-dconf-defaults\n")
    assert lg.parse_profile(profile.read_text())[1] == ("system-db", "gdm")
    assert lg.available(paths) == (True, "")


@needs_dconf
@pytest.mark.parametrize("picture", ["glow", "system"])
def test_an_off_on_a_full_disk_is_finished_at_the_next_boot_never_undone(tmp_path, monkeypatch, picture):
    """A full disk has no room for the leaving flag, nor for the db compiled again: the off
    stops half way and keeps state.json. Without the flag, the guard at the next boot (space
    freed) read state.json as "on" and put the glass login screen back, with a new trial.
    The flag is now a second name for state.json, which needs no room."""
    import errno
    from tests.test_login_glass import UUID, effective, guard, on
    paths = make_system(tmp_path / "root", "fedora")
    assert on(paths, picture=picture)[0] == 0
    broken = Path(paths.root) / "etc/dconf/db/gdm.d/50-broken"
    broken.write_text("not a keyfile\n")                   # the db cannot be compiled again

    def full(*a, **kw):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(lg, "write_atomic", full)
    problems = lg.turn_off(paths)
    assert any(p.startswith("still there") for p in problems)
    assert os.path.lexists(paths.leaving) and os.path.exists(paths.state)
    assert lg.status(paths)["leaving"]
    monkeypatch.undo()                                     # space freed
    broken.unlink()
    assert guard(paths) == "off: leaving"
    assert UUID not in effective(paths)
    assert lg.switch_gone(paths) == []
    assert not os.path.lexists(paths.leaving) and not os.path.exists(paths.state)
    assert not os.path.exists(paths.trial)
    assert lg.status(paths)["state"] == "off"
