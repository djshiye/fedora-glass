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


# ---- a Flatpak override kept as a link (dotfiles) gets the look ------------------------------

from fedoraglass.engine import Engine  # noqa: E402
from fedoraglass.settings import Settings  # noqa: E402


def _flatpak_engine(env):
    from fedoraglass.targets.gtk import Flatpak, Gtk3
    return Engine(env, [Gtk3(), Flatpak()])


def _flatpak_result(results):
    return next(r for r in results if r.target == "flatpak")


MINE = "# my overrides\n[Context]\nfilesystems=xdg-download:ro;\n"


def test_a_linked_flatpak_override_of_yours_gets_the_look_and_gives_it_back(fake_env):
    """1.7.17 left a linked global override alone, so Flatpak apps kept their own look."""
    repo = fake_env.home / "dotfiles/flatpak/global"
    repo.parent.mkdir(parents=True)
    repo.write_text(MINE)
    repo.chmod(0o600)
    f = fake_env.data / "flatpak/overrides/global"
    f.parent.mkdir(parents=True)
    f.symlink_to(Path("../../../../dotfiles/flatpak/global"))   # a relative link, as stow makes
    eng = _flatpak_engine(fake_env)
    eng.apply(Settings())
    assert f.is_symlink() and f.readlink() == Path("../../../../dotfiles/flatpak/global")
    text = repo.read_text()
    assert text.startswith("# my overrides\n") and "xdg-download:ro;" in text and text != MINE
    assert (repo.stat().st_mode & 0o777) == 0o600            # the file's own mode stays
    assert not [p for p in repo.parent.iterdir() if p.name != "global"]   # no temporary left
    eng.apply(Settings())                                     # a second Apply: the same
    assert repo.read_text() == text
    assert eng.revert() == []
    assert f.is_symlink() and repo.read_text() == MINE


@pytest.mark.parametrize("where", ["outside", "dangling", "folder"])
def test_a_flatpak_override_link_that_is_not_safe_to_follow_is_left_alone(fake_env, tmp_path, where):
    f = fake_env.data / "flatpak/overrides/global"
    f.parent.mkdir(parents=True)
    out = tmp_path / "elsewhere/global"
    out.parent.mkdir()
    if where == "outside":
        out.write_text(MINE)
        f.symlink_to(out)
    elif where == "dangling":
        f.symlink_to(fake_env.home / "gone/global")
    else:
        (fake_env.home / "afolder").mkdir()
        f.symlink_to(fake_env.home / "afolder")
    eng = _flatpak_engine(fake_env)
    res = _flatpak_result(eng.apply(Settings()))
    assert res.status == "info" and "link" in res.message
    assert f.is_symlink()
    if where == "outside":
        assert out.read_text() == MINE
    assert eng.revert() == []
    assert f.is_symlink()
    if where == "outside":
        assert out.read_text() == MINE


def test_a_linked_overrides_folder_of_someone_else_is_not_written_through(fake_env, tmp_path):
    """The folder above the file is a link (Flatpak's data moved elsewhere). Followed only
    into a folder of the person's own."""
    if os.getuid() != 0:
        pytest.skip("needs root to make a folder of someone else's")
    other = tmp_path / "other/overrides"
    other.mkdir(parents=True)
    os.chown(other, 4242, 4242)
    d = fake_env.data / "flatpak"
    d.mkdir(parents=True)
    (d / "overrides").symlink_to(other)
    res = _flatpak_result(_flatpak_engine(fake_env).apply(Settings()))
    assert res.status == "info" and "link" in res.message
    assert list(other.iterdir()) == []


def test_a_linked_overrides_folder_of_your_own_still_gets_the_look(fake_env, tmp_path):
    other = tmp_path / "disk2/flatpak-overrides"
    other.mkdir(parents=True)
    d = fake_env.data / "flatpak"
    d.mkdir(parents=True)
    (d / "overrides").symlink_to(other)
    eng = _flatpak_engine(fake_env)
    eng.apply(Settings())
    assert (other / "global").is_file() and "[Context]" in (other / "global").read_text()
    assert eng.revert() == []
