"""Bug hunt 3: the bugs left known after 1.7.17."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from fedoraglass import login_glass as lg
from tests.test_login_glass import BOOT_A, make_system, needs_dconf, note, on


# ---- the login screen's notes stay after off (L-5) -------------------------------------------

def _run_note(paths: lg.Paths, gdm: str = "var/lib/gdm") -> Path:
    f = Path(paths.root) / gdm / "seat0/state/fedora-glass-login/run.json"
    f.write_text(json.dumps({"v": 1, "boot": BOOT_A, "token": "0" * 32, "clean": True,
                             "verified": True, "unclean": 0}))
    return f


@pytest.fixture
def fedora(tmp_path):
    return make_system(tmp_path / "root", "fedora")


@needs_dconf
@pytest.mark.parametrize("gdm", ["var/lib/gdm", "var/lib/gdm3"])
def test_off_takes_the_login_screens_notes_away(fedora, gdm):
    """The notes (health.json, run.json) stayed in GDM's state folder after the glass login
    screen was turned off and after the package was removed: nothing ever took them away."""
    assert on(fedora)[0] == 0
    token = json.loads(Path(fedora.state).read_text())["token"]
    health = note(fedora, token, gdm=gdm)
    run = _run_note(fedora, gdm)
    tmp = health.parent / "health.json.AbC123"
    tmp.write_text("{}")
    assert lg.turn_off(fedora) == []
    assert not health.exists() and not run.exists() and not tmp.exists()
    assert not health.parent.exists()
    assert health.parent.parent.is_dir()          # GDM's own state folder stays


@needs_dconf
def test_off_leaves_other_files_and_the_folder_holding_them(fedora):
    assert on(fedora)[0] == 0
    health = note(fedora, "0" * 32)
    other = health.parent / "something-else"
    other.write_text("x")
    assert lg.turn_off(fedora) == []
    assert not health.exists() and other.read_text() == "x"


@needs_dconf
def test_off_never_follows_a_link_planted_for_the_notes(fedora, tmp_path):
    """GDM's throwaway user owns the folder: a link there must never make root delete a
    file elsewhere."""
    assert on(fedora)[0] == 0
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "health.json").write_text("keep")
    (outside / "run.json").write_text("keep")
    state = Path(fedora.root) / "var/lib/gdm/seat0/state"
    state.mkdir(parents=True)
    (state / "fedora-glass-login").symlink_to(outside)
    assert lg.turn_off(fedora) == []
    assert (outside / "health.json").read_text() == "keep" and (outside / "run.json").read_text() == "keep"
    assert (state / "fedora-glass-login").is_symlink()


@needs_dconf
def test_off_unlinks_a_planted_file_link_but_not_its_target(fedora, tmp_path):
    assert on(fedora)[0] == 0
    target = tmp_path / "precious"
    target.write_text("keep")
    d = Path(fedora.root) / "var/lib/gdm/seat0/state/fedora-glass-login"
    d.mkdir(parents=True)
    (d / "health.json").symlink_to(target)
    assert lg.turn_off(fedora) == []
    assert target.read_text() == "keep" and not os.path.lexists(d / "health.json")


@needs_dconf
def test_off_still_finishes_when_the_notes_folder_cannot_be_opened(fedora, monkeypatch):
    assert on(fedora)[0] == 0
    note(fedora, "0" * 32)
    real = lg._open_dir

    def refuse(name, dir_fd):
        if name == "fedora-glass-login":
            raise PermissionError(13, "Permission denied", name)
        return real(name, dir_fd)
    monkeypatch.setattr(lg, "_open_dir", refuse)
    assert lg.turn_off(fedora) == []
    assert lg.switch_gone(fedora) == []
