"""A new user's first hour: removing Fedora Glass cleanly, the command line without a desktop,
and what the commands say when typed cold."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from fedoraglass import __main__ as cli

ROOT = Path(__file__).resolve().parent.parent


def _uninstall(home: Path, tmp_path: Path, **extra_env):
    bash = shutil.which("bash")
    if bash is None or not Path("/usr/bin/python3").exists():
        pytest.skip("the copy's own command runs /usr/bin/python3")
    fake_bin = tmp_path / "fakebin"
    fake_bin.mkdir(exist_ok=True)
    (fake_bin / "systemctl").write_text("#!/bin/sh\nexit 0\n")
    (fake_bin / "systemctl").chmod(0o755)
    environ = {"HOME": str(home), "PATH": f"{fake_bin}:/usr/bin:/bin", **extra_env}
    return subprocess.run([bash, str(ROOT / "uninstall.sh")], env=environ, capture_output=True, text=True,
                          timeout=120, stdin=subprocess.DEVNULL)


def test_uninstall_leaves_no_safe_mode_behind(tmp_path):
    """A reinstall after a removal must not start with the glass already tripped into safe mode."""
    home = tmp_path / "home"
    cache = home / ".cache/liquid-glass"
    cache.mkdir(parents=True)
    (cache / "safe-mode.json").write_text('{"tripped": true}')
    (cache / "speed.json").write_text("{}")
    other = home / ".cache/other-app"
    other.mkdir()
    (other / "keep").write_text("x")
    r = _uninstall(home, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not cache.exists()
    assert (other / "keep").read_text() == "x"


def test_uninstall_follows_the_cache_folder_setting_and_no_link_out(tmp_path):
    home = tmp_path / "home"
    cache_home = tmp_path / "elsewhere"
    outside = tmp_path / "precious"
    outside.mkdir()
    (outside / "file").write_text("mine")
    (cache_home / "liquid-glass").mkdir(parents=True)
    (cache_home / "liquid-glass/inner").symlink_to(outside)
    (cache_home / "liquid-glass/safe-mode.json").write_text('{"tripped": true}')
    home.mkdir()
    r = _uninstall(home, tmp_path, XDG_CACHE_HOME=str(cache_home))
    assert r.returncode == 0, r.stdout + r.stderr
    assert not (cache_home / "liquid-glass").exists()
    assert (outside / "file").read_text() == "mine"
    # The cache folder itself being a link: only the link goes, never what it points at.
    cache_home2 = tmp_path / "cache2"
    cache_home2.mkdir()
    (cache_home2 / "liquid-glass").symlink_to(outside)
    r = _uninstall(home, tmp_path, XDG_CACHE_HOME=str(cache_home2))
    assert r.returncode == 0, r.stdout + r.stderr
    assert not (cache_home2 / "liquid-glass").is_symlink()
    assert (outside / "file").read_text() == "mine"


def test_uninstall_keeps_the_cache_when_the_backup_cannot_be_restored(tmp_path):
    """Nothing is removed when it stops early: the cache stays with everything else."""
    home = tmp_path / "home"
    state = home / ".local/state/liquid-glass/backup"
    state.mkdir(parents=True)
    (state / "manifest.json").write_text("{}")
    cache = home / ".cache/liquid-glass"
    cache.mkdir(parents=True)
    (cache / "safe-mode.json").write_text("{}")
    # No launcher and no copy of the app beside the script: copy the script alone.
    lone = tmp_path / "lone"
    lone.mkdir()
    shutil.copy(ROOT / "uninstall.sh", lone / "uninstall.sh")
    r = subprocess.run([shutil.which("bash"), str(lone / "uninstall.sh")],
                       env={"HOME": str(home), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True,
                       timeout=60, stdin=subprocess.DEVNULL)
    assert r.returncode == 1, r.stdout + r.stderr
    assert (cache / "safe-mode.json").exists()


# ---- the command line without a desktop ------------------------------------------------

@pytest.fixture
def no_desktop(monkeypatch):
    for name in ("WAYLAND_DISPLAY", "DISPLAY", "QT_QPA_PLATFORM"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize("argv", [[], ["gui"], ["gui", "--page", "glass"]])
def test_no_desktop_says_so_in_one_sentence(no_desktop, monkeypatch, capsys, argv):
    from fedoraglass.gui import app
    monkeypatch.setattr(app, "main", lambda *_: pytest.fail("Qt must not start without a desktop"))
    assert cli.main(argv) == 1
    out = capsys.readouterr()
    said = " ".join(out.err.split())
    assert "needs a desktop session" in said
    assert "fedora-glass apply | plan | status | revert" in said
    assert out.out == "" and len(out.err.strip().splitlines()) == 1


@pytest.mark.parametrize("var", ["WAYLAND_DISPLAY", "DISPLAY", "QT_QPA_PLATFORM"])
def test_any_display_variable_lets_the_app_start(no_desktop, monkeypatch, var):
    """Screenshot runs only set QT_QPA_PLATFORM: they must reach the app."""
    from fedoraglass.gui import app
    seen = []
    monkeypatch.setattr(app, "main", lambda args: seen.append(args) or 0)
    monkeypatch.setenv(var, "offscreen")
    assert cli.main(["gui", "--screenshot", "x.png"]) == 0
    assert seen == [["--screenshot", "x.png"]]


def test_gui_help_works_without_a_desktop(no_desktop, monkeypatch, capsys):
    from fedoraglass.gui import app
    monkeypatch.setattr(app, "main", lambda args: seen.append(args) or 0)
    seen = []
    assert cli.main(["gui", "--help"]) == 0
    assert seen == [["--help"]]


def test_help_names_the_commands_that_work_without_a_desktop(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--help"])
    assert e.value.code == 0
    said = " ".join(capsys.readouterr().out.split())
    assert "Without a desktop session" in said and "apply, plan, status and revert" in said
