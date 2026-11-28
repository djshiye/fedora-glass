"""A new user's first hour: removing Fedora Glass cleanly, the command line without a desktop,
and what the commands say when typed cold."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from fedoraglass import __main__ as cli
from fedoraglass.engine import Engine
from fedoraglass.settings import Settings
from fedoraglass.targets.gtk import Gtk3, Gtk4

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


# ---- what the commands say when typed cold ---------------------------------------------

def _gtk(monkeypatch, fake_env):
    eng = Engine(fake_env, [Gtk3(), Gtk4()])
    monkeypatch.setattr(cli, "_engine", lambda: eng)
    return eng


def test_revert_before_any_apply_says_there_was_nothing_to_restore(fake_env, monkeypatch, capsys):
    _gtk(monkeypatch, fake_env)
    assert cli.main(["revert"]) == 0
    said = capsys.readouterr().out
    assert "Nothing to restore" in said and "Original look restored" not in said


def test_revert_after_an_apply_says_the_look_is_back_and_then_that_nothing_is_left(fake_env, monkeypatch, capsys):
    eng = _gtk(monkeypatch, fake_env)
    eng.apply(Settings())
    assert cli.main(["revert"]) == 0
    assert "Original look restored." in capsys.readouterr().out
    assert cli.main(["revert"]) == 0
    assert "Nothing to restore" in capsys.readouterr().out


def test_reverting_one_part_stays_truthful(fake_env, monkeypatch, capsys):
    eng = _gtk(monkeypatch, fake_env)
    eng.apply(Settings())
    assert cli.main(["revert", "gtk4"]) == 0
    assert capsys.readouterr().out.strip() == "Restored gtk4."
    assert cli.main(["revert", "gtk4"]) == 0
    said = capsys.readouterr().out
    assert "Nothing to restore for gtk4" in said and "Restored" not in said
    # the other part is still on record and still says so
    assert cli.main(["revert", "gtk3"]) == 0
    assert capsys.readouterr().out.strip() == "Restored gtk3."


def test_status_explains_its_first_column(fake_env, monkeypatch, capsys):
    _gtk(monkeypatch, fake_env)
    assert cli.main(["status"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "switch" in lines[0] and "on or off" in lines[0]
    assert any(l.split()[:2] == ["on", "gtk4"] for l in lines[1:])


def test_apply_help_says_where_the_part_ids_are(capsys):
    with pytest.raises(SystemExit):
        cli.main(["apply", "--help"])
    assert "fedora-glass status" in " ".join(capsys.readouterr().out.split())


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_install_sh_help_prints_its_header_and_exits_cleanly(tmp_path, flag):
    r = subprocess.run([shutil.which("bash"), str(ROOT / "install.sh"), flag], capture_output=True, text=True,
                       timeout=30, stdin=subprocess.DEVNULL, env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "./install.sh --no-gui" in r.stdout and "--alongside-package" in r.stdout
    assert "Unknown option" not in r.stderr and not (tmp_path / ".local").exists()


def test_install_sh_still_refuses_an_unknown_option(tmp_path):
    r = subprocess.run([shutil.which("bash"), str(ROOT / "install.sh"), "--nope"], capture_output=True, text=True,
                       timeout=30, stdin=subprocess.DEVNULL, env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"})
    assert r.returncode == 2 and "Unknown option: --nope" in r.stderr



def test_readme_says_only_the_package_commands_follow_the_keep_my_look_switch():
    """The Remove button in the app always puts the original look back first; only the
    package manager's removal looks at "Put my original look back"."""
    text = " ".join((ROOT / "README.md").read_text().split())
    start = text.index("- **Remove Fedora Glass…**")
    bullet = text[start:text.index(" - ", start + 3)]
    sentences = [x for x in bullet.replace(". ", ".|").split("|")]
    button = next(x for x in sentences if "Remove Fedora Glass…" in x)
    switch = next(x for x in sentences if "Put my original look back" in x)
    assert "Put my original look back" not in button and "dnf remove" not in button
    assert "dnf remove" in switch


def test_no_desktop_sentence_reads_cleanly():
    assert "Without one, use: fedora-glass" in cli.NO_DESKTOP


def test_status_help_calls_them_parts_like_apply_only(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    said = " ".join(capsys.readouterr().out.split())
    assert "list targets" not in said and "list the parts" in said


def test_the_switch_tip_does_not_promise_the_remove_button_follows_it():
    """Only the package commands look at the switch; the app's own Remove always restores
    first (its sheet says so). The switch's tip must say the same."""
    qml = (ROOT / "fedoraglass/gui/qml/FedoraGlass/RemoveCard.qml").read_text(encoding="utf-8")
    tip = qml[qml.index('objectName: "undoOnRemove"'):].split("tip: qsTr(", 1)[1].split("\n", 1)[0]
    assert "here, or with" not in tip
    assert "always restores first" in tip
