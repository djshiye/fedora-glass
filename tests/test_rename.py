"""Liquid Glass became Fedora Glass in 1.5.0, and that became Everglass in 2.0.0. Files an older version wrote under the old
name must not linger beside the new ones after the next Apply (two "Liquid Glass" themes
in a picker, say), and Restore original must still put everything back."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from everglass.engine import Backup, Engine, is_legacy
from everglass.settings import Settings
from everglass.targets import shell as ts
from everglass.targets.base import Target, WriteFile

from test_shell import seeded_env

PKG = Path(__file__).resolve().parents[1] / "packaging"


class Writes(Target):
    def __init__(self, *paths: Path, content: str = "/* Everglass */"):
        super().__init__(id="probe", name="Probe")
        self.paths, self.content = paths, content

    def plan(self, ctx):
        return [WriteFile(p, self.content) for p in self.paths]


def old_and_new(env, name="LiquidGlass"):
    old = env.data / f"themes/{name}/gnome-shell/gnome-shell.css"
    new = env.data / "themes/Everglass/gnome-shell/gnome-shell.css"
    return old, new


@pytest.mark.parametrize("folder, said", [("LiquidGlass", "Liquid Glass"), ("FedoraGlass", "Fedora Glass")])
def test_old_name_files_go_once_the_new_ones_are_written(fake_env, folder, said):
    old, new = old_and_new(fake_env, folder)
    Engine(fake_env, [Writes(old, content=f"/* {said} */")]).apply(Settings())
    assert old.is_file()
    Engine(fake_env, [Writes(new)]).apply(Settings())
    assert new.is_file()
    assert not old.exists() and not (fake_env.data / "themes" / folder).exists()
    assert str(old) not in Backup(fake_env).data["files"]
    # Restore original still takes everything away.
    assert Engine(fake_env, [Writes(new)]).revert() == []
    assert not new.exists() and not (fake_env.data / "themes").exists()


def test_a_file_the_user_had_before_comes_back(fake_env):
    conf = fake_env.config / "btop/themes/liquid-glass.theme"
    conf.parent.mkdir(parents=True)
    conf.write_text("their own theme\n")
    Engine(fake_env, [Writes(conf, content="# Liquid Glass for btop\n")]).apply(Settings())
    Engine(fake_env, [Writes(fake_env.config / "btop/themes/everglass.theme")]).apply(Settings())
    assert conf.read_text() == "their own theme\n"


def test_an_old_file_the_user_changed_since_stays(fake_env):
    old, new = old_and_new(fake_env)
    Engine(fake_env, [Writes(old, content="/* Liquid Glass */")]).apply(Settings())
    old.write_text("/* edited by hand */")
    Engine(fake_env, [Writes(new)]).apply(Settings())
    assert old.read_text() == "/* edited by hand */"
    assert str(old) not in Backup(fake_env).data["files"]
    Engine(fake_env, [Writes(new)]).revert()
    assert old.read_text() == "/* edited by hand */"


def test_a_target_that_fails_keeps_its_old_files(fake_env):
    old, new = old_and_new(fake_env)
    Engine(fake_env, [Writes(old, content="/* Liquid Glass */")]).apply(Settings())
    new.parent.mkdir(parents=True)
    new.mkdir()                       # a folder where the file should go: the write fails
    [r] = Engine(fake_env, [Writes(new)]).apply(Settings())
    assert r.status == "failed" and old.is_file()


def test_files_from_before_the_rename_are_still_ours(fake_env, tmp_path):
    f = tmp_path / "gtk.css"
    f.write_text("/* Liquid Glass for GTK 4 and libadwaita. Generated, edits are overwritten. */\n")
    assert Backup.is_ours(f, {})
    f.write_text("/* Fedora Glass for GTK 4 and libadwaita. Generated, edits are overwritten. */\n")
    assert Backup.is_ours(f, {})
    f.write_text("/* Everglass for GTK 4 and libadwaita. Generated, edits are overwritten. */\n")
    assert Backup.is_ours(f, {})
    f.write_text("/* someone else */\n")
    assert not Backup.is_ours(f, {})


def test_only_old_theme_names_count_as_old(fake_env):
    d, c = fake_env.data, fake_env.config
    assert is_legacy(d / "themes/LiquidGlass/gnome-shell/gnome-shell.css")
    assert is_legacy(c / "Kvantum/LiquidGlass/LiquidGlass.svg")
    assert is_legacy(d / "org.gnome.Ptyxis/palettes/Liquid Glass.palette")
    assert is_legacy(fake_env.home / "Notes/.obsidian/themes/Liquid Glass/theme.css")
    assert is_legacy(c / "micro/colorschemes/liquid-glass.micro")
    assert is_legacy(d / "themes/FedoraGlass/gnome-shell/gnome-shell.css")
    assert is_legacy(c / "Kvantum/FedoraGlass/FedoraGlass.svg")
    assert is_legacy(d / "org.gnome.Ptyxis/palettes/Fedora Glass.palette")
    assert is_legacy(fake_env.home / "Notes/.obsidian/themes/Fedora Glass/theme.css")
    assert is_legacy(c / "micro/colorschemes/fedora-glass.micro") and is_legacy(c / "btop/themes/fedora-glass.theme")
    # Names that did not change: config, state, the extension, Discord's theme file.
    for kept in (c / "liquid-glass/settings.json", d / "liquid-glass/vscode/liquid-glass.vsix",
                 d / "gnome-shell/extensions/liquid-glass@djshiye.github.io/extension.js",
                 c / "vesktop/themes/liquid-glass.theme.css", c / "btop/btop.conf",
                 d / "icons/fedora-glass-light/cursors/left_ptr", c / "alacritty/fedora-glass.toml",
                 d / "themes/Everglass/gnome-shell/gnome-shell.css"):
        assert not is_legacy(kept)


@pytest.mark.parametrize("name", ["LiquidGlass", "FedoraGlass"])      # what 1.4.4 and 1.9.2 did
def test_shell_theme_moves_to_the_new_name(fake_env, monkeypatch, name):
    seeded_env(fake_env)
    before = {k: dict(v) for k, v in fake_env.gs.items()}
    with monkeypatch.context() as m:
        m.setattr(ts, "THEME_NAME", name)
        Engine(fake_env, ts.TARGETS).apply(Settings())
    old = fake_env.data / f"themes/{name}/gnome-shell/gnome-shell.css"
    assert old.is_file()
    seeded_schema = ("org.gnome.shell.extensions.user-theme", None)
    Engine(fake_env, ts.TARGETS).apply(Settings())
    assert fake_env.gs[seeded_schema]["name"] == "'Everglass'"
    assert (fake_env.data / "themes/Everglass/gnome-shell/gnome-shell.css").is_file()
    assert not old.exists()
    assert Engine(fake_env, ts.TARGETS).revert() == []
    assert {k: dict(v) for k, v in fake_env.gs.items()} == before
    assert not (fake_env.data / "themes").exists() or not any((fake_env.data / "themes").rglob("*.css"))


def test_package_moves_old_installs_over():
    spec = (Path(__file__).resolve().parents[1] / "packaging/everglass.spec").read_text()
    assert spec.startswith("Name:           everglass\n")
    assert "%global eg_evr  %{version}-%{release}" in spec
    main = spec.split("%package -n fedora-glass")[0]
    for old in ("fedora-glass", "liquid-glass"):
        assert f"Obsoletes:      {old} < %{{eg_evr}}\n" in main and f"Provides:       {old} = %{{eg_evr}}\n" in main
        # The bridge packages sort after every older one of their name and before everglass.
        assert f"%package -n {old}\nVersion:        %{{version}}\nRelease:        0%{{?dist}}\n" in spec
    assert "%triggerpostun -- liquid-glass < %{eg_evr}, fedora-glass < %{eg_evr}\n" in spec
    for name in ("everglass", "fedora-glass", "liquid-glass"):       # each lets only its own name through
        repo = (PKG / f"{name}.repo").read_text()
        assert f"includepkgs={name}\n" in repo and "gpgcheck=1\n" in repo and "repo_gpgcheck=1\n" in repo


@pytest.mark.parametrize("helper", ["undo-for-users.sh", "login_glass.py", "login_screen.py"])
@pytest.mark.parametrize("note, there, nothing", [("new", True, True), ("old", True, False), ("new", False, False), (None, True, False)])
def test_nothing_is_undone_only_while_everglass_takes_over(tmp_path, helper, note, there, nothing):
    """`dnf install everglass` over fedora-glass 1.9.2 runs that version's removal step: no look
    may come off then. Without the new package, or with a note an update left behind, it must."""
    run, lib = tmp_path / "replacing", tmp_path / "main-package"
    if note:
        run.touch()
        if note == "old":
            os.utime(run, (run.stat().st_mtime - 7200,) * 2)
    if there:
        lib.touch()
    path = PKG / helper if helper.endswith(".sh") else PKG.parent / "everglass" / helper
    text = path.read_text().replace("/run/everglass/replacing", str(run)).replace("/usr/lib/everglass/main-package", str(lib))
    if helper.endswith(".sh"):
        head = text[:text.index("exit 0; fi\n") + len("exit 0; fi\n")]
        out = subprocess.run(["sh", "-c", head + "echo went on\n"], capture_output=True, text=True, timeout=30).stdout
        assert ("went on" not in out) is nothing
    else:
        ns = {"__name__": "helper", "__file__": str(path)}
        exec(compile(text, str(path), "exec"), ns)
        assert ns["_being_replaced"]() is nothing
        body = text[text.index("\ndef main("):]
        assert body.index("_being_replaced()") < body.index('"off"' if "glass" in helper else "undo(", body.index("_being_replaced()"))


def test_dnf_rechecks_the_repository_every_hour():
    # dnf treats the update list as stale after an hour (its default is 48 hours), so
    # `sudo dnf upgrade` and Fedora's background refresh see a new release quickly.
    root = Path(__file__).resolve().parents[1]
    for name in ("everglass.repo", "fedora-glass.repo", "liquid-glass.repo"):
        repo = (root / "packaging" / name).read_text().splitlines()
        assert [l for l in repo if l.startswith("metadata_expire=")] == ["metadata_expire=1h"], name


def test_repository_is_signed_with_a_key_from_the_package():
    root = Path(__file__).resolve().parents[1]
    repo = (root / "packaging/everglass.repo").read_text()
    # The key comes only from the installed package, never from the web.
    keys = [l for l in repo.splitlines() if l.startswith("gpgkey=")]
    assert keys == ["gpgkey=file:///etc/pki/rpm-gpg/RPM-GPG-KEY-fedora-glass"]
    spec = (root / "packaging/everglass.spec").read_text()
    assert spec.count("%{_sysconfdir}/pki/rpm-gpg/RPM-GPG-KEY-fedora-glass") == 4  # install + all three packages
    key = (root / "packaging/RPM-GPG-KEY-fedora-glass").read_text()
    assert key.startswith("-----BEGIN PGP PUBLIC KEY BLOCK-----")
    assert "PRIVATE KEY" not in key


def test_extension_shows_the_new_name():
    root = Path(__file__).resolve().parents[1]
    meta = json.loads((root / "everglass/data/extension/liquid-glass@djshiye.github.io/metadata.json").read_text())
    assert meta["name"] == "Everglass" and "Fedora Glass" not in meta["description"]


OLD_CODE = Path(__file__).resolve().parents[1] / "packaging/old-name/fedoraglass/__init__.py"


def test_the_old_code_folder_names_this_version():
    """A watcher of 1.9.2 that runs across the update reads it there, and starts anew."""
    from everglass import __version__
    assert re.search(r"__version__\s*=\s*['\"]([^'\"]+)", OLD_CODE.read_text()).group(1) == __version__


def test_programs_that_import_the_old_name_get_the_new_code(tmp_path):
    """Elite 0.9 imports fedoraglass.gui.backend out of the installed code folder."""
    root = OLD_CODE.parents[3]
    (tmp_path / "everglass").symlink_to(root / "everglass")
    shutil.copytree(OLD_CODE.parent, tmp_path / "fedoraglass")
    code = ("import sys; sys.path.insert(0, sys.argv[1])\n"
            "from fedoraglass.settings import Settings\n"
            "from fedoraglass import engine\n"
            "print(engine.__version__, Settings.__module__, engine.__file__)")
    p = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(tmp_path)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    from everglass import __version__
    assert p.stdout.split()[:2] == [__version__, "fedoraglass.settings"]
    assert p.stdout.split()[2].endswith("everglass/engine.py")


def test_the_empty_old_package_never_holds_back_an_older_everglass():
    """Tied to its own version, it made apt and pacman refuse to go back from 2.0.1 to 2.0.0."""
    root = Path(__file__).resolve().parent.parent
    assert "Depends: everglass (>= 2.0.0-1)\n" in (root / "packaging/deb/build-deb.sh").read_text()
    assert "depends=('everglass>=2.0.0')" in (root / "packaging/arch/PKGBUILD").read_text()
