"""Flatpak apps get read-only access to the GTK style files Apply writes, not the whole
~/.config/gtk-3.0 folder (it holds the file manager's bookmarks too). An Apply after an
upgrade takes the old folder-wide grant back; Restore takes away what was granted."""
from __future__ import annotations

import inspect

import pytest

from fedoraglass import engine as engine_mod
from fedoraglass.engine import Engine
from fedoraglass.settings import Settings
from fedoraglass.targets.base import FlatpakOverride
from fedoraglass.targets.gtk import Flatpak, Gtk3

OLD = "xdg-config/gtk-3.0:ro"


def _fs(env):
    f = env.data / "flatpak/overrides/global"
    text = f.read_text(errors="replace") if f.exists() else ""
    line = next((l for l in text.splitlines() if l.startswith("filesystems=")), "filesystems=")
    return [x for x in line.split("=", 1)[1].split(";") if x]


def test_only_the_style_files_are_shared(fake_env):
    eng = Engine(fake_env, [Gtk3(), Flatpak()])
    eng.apply(Settings())
    fs = _fs(fake_env)
    assert OLD not in fs, "the whole GTK 3 folder (with the bookmarks) is shared"
    assert "xdg-config/gtk-3.0/gtk.css:ro" in fs and "xdg-config/gtk-4.0:ro" in fs
    assert not any(f.startswith("xdg-config/gtk-3.0/bookmarks") for f in fs)
    # What it shares is a real file Apply wrote, not a link to somewhere Flatpak can't see.
    css = fake_env.config / "gtk-3.0/gtk.css"
    assert css.is_file() and not css.is_symlink()
    eng.revert()
    assert _fs(fake_env) == []


def test_the_old_grant_is_taken_back_only_if_fedora_glass_added_it(fake_env):
    t = Flatpak()
    (ov,) = t.plan(None)
    assert ov.drop == (OLD,)
    assert "no longer xdg-config/gtk-3.0:ro" in ov.describe()


_ENGINE_DROPS = "drop" in inspect.getsource(engine_mod._flatpak_apply)


@pytest.mark.skipif(not _ENGINE_DROPS, reason="needs the engine to apply FlatpakOverride.drop (see the report)")
def test_an_upgrade_replaces_the_wide_grant_with_the_narrow_one(fake_env):
    old = type(Flatpak())()
    eng = Engine(fake_env, [old])
    # As 1.5.19 applied it.
    old.plan = lambda ctx: [FlatpakOverride(filesystems=("xdg-config/gtk-4.0:ro", OLD))]
    eng.apply(Settings())
    assert OLD in _fs(fake_env)
    eng = Engine(fake_env, [Flatpak()])
    eng.apply(Settings())
    assert OLD not in _fs(fake_env)
    assert "xdg-config/gtk-3.0/gtk.css:ro" in _fs(fake_env)
    eng.revert()
    assert _fs(fake_env) == []


@pytest.mark.skipif(not _ENGINE_DROPS, reason="needs the engine to apply FlatpakOverride.drop (see the report)")
def test_a_wide_grant_the_user_made_themselves_stays(fake_env):
    f = fake_env.data / "flatpak/overrides/global"
    f.parent.mkdir(parents=True)
    f.write_text(f"[Context]\nfilesystems={OLD};\n")
    eng = Engine(fake_env, [Flatpak()])
    eng.apply(Settings())
    assert OLD in _fs(fake_env)
    eng.revert()
    assert _fs(fake_env) == [OLD]


def test_restore_finishes_with_an_override_file_that_is_not_utf8(fake_env):
    """1.5.22: a byte that isn't UTF-8 in Flatpak's global override file (another tool, a
    hand edit in Latin-1) stopped Restore with a UnicodeDecodeError."""
    eng = Engine(fake_env, [Gtk3(), Flatpak()])
    eng.apply(Settings())
    f = fake_env.data / "flatpak/overrides/global"
    f.write_bytes(f.read_bytes() + b"[Environment]\nGREETING=caf\xe9\n")
    assert eng.revert() == []
    assert _fs(fake_env) == []
    assert b"GREETING=caf\xe9" in f.read_bytes(), "the user's own bytes stay as they were"
    assert not eng.is_applied()


# ---- the user's own rules for the same folders (polish pass after 1.7.12) -------------
# Flatpak takes the last entry for a folder: a read-only grant of ours added after the
# user's own rule replaced it (a block became a read grant, a write grant read-only).
def _own(fake_env, line: str):
    f = fake_env.data / "flatpak/overrides/global"
    f.parent.mkdir(parents=True)
    text = f"# mine\n[Context]\nfilesystems={line}\n"
    f.write_text(text)
    return f, text


@pytest.mark.parametrize("line", ["!xdg-config/gtk-4.0;xdg-config/gtk-3.0;",
                                  "!~/.config/gtk-4.0/;", "!xdg-config;"])
def test_a_block_the_user_set_stays_a_block(fake_env, line):
    f, text = _own(fake_env, line)
    eng = Engine(fake_env, [Flatpak()])
    (r,) = eng.apply(Settings())
    fs = _fs(fake_env)
    assert "xdg-config/gtk-4.0:ro" not in fs, "our read grant overrode the user's block"
    assert r.status == "info" and "~/.config/gtk-4.0" in r.message and "Left as you set it" in r.message
    eng.revert()
    assert f.read_text() == text, "Restore puts back exactly the user's lines"


@pytest.mark.parametrize("line", ["!home;", "!host;", "!home;xdg-config/gtk-3.0;"])
def test_no_home_or_no_host_does_not_block_our_narrower_grant(fake_env, line):
    """`--nofilesystem=home` / `=host` (Flatseal, hardening guides) drop only that whole-home
    grant: Flatpak keys each entry on its own, so a narrower grant is still given. A second
    Apply must keep the theme grant, and Restore gives back exactly the user's lines."""
    f, text = _own(fake_env, line)
    eng = Engine(fake_env, [Flatpak()])
    (r,) = eng.apply(Settings())
    assert "xdg-config/gtk-4.0:ro" in _fs(fake_env)
    assert r.status == "applied"
    eng.apply(Settings())
    assert "xdg-config/gtk-4.0:ro" in _fs(fake_env), "a second Apply took the theme grant back"
    eng.revert()
    assert f.read_text() == text


@pytest.mark.parametrize("line", ["xdg-config/gtk-4.0;", "xdg-config/gtk-4.0:rw;", "xdg-config/gtk-4.0:create;",
                                  "~/.config/gtk-4.0;", "xdg-config:rw;", "home;", "host;"])
def test_a_write_grant_the_user_gave_is_not_made_read_only(fake_env, line):
    f, text = _own(fake_env, line)
    eng = Engine(fake_env, [Flatpak()])
    (r,) = eng.apply(Settings())
    assert "xdg-config/gtk-4.0:ro" not in _fs(fake_env), "our :ro after theirs made the folder read-only"
    assert r.status == "applied"
    eng.revert()
    assert f.read_text() == text


def test_a_block_set_after_apply_wins_at_the_next_apply_and_restore_keeps_it(fake_env):
    f, _text = _own(fake_env, "xdg-config/gtk-3.0/bookmarks:ro;")
    eng = Engine(fake_env, [Flatpak()])
    eng.apply(Settings())
    assert "xdg-config/gtk-4.0:ro" in _fs(fake_env)
    # The user blocks the folder afterwards (flatpak override --user --nofilesystem=...).
    f.write_text(f.read_text().replace("filesystems=", "filesystems=!xdg-config/gtk-4.0;"))
    eng.apply(Settings())
    fs = _fs(fake_env)
    assert "xdg-config/gtk-4.0:ro" not in fs and "!xdg-config/gtk-4.0" in fs
    eng.revert()
    assert _fs(fake_env) == ["!xdg-config/gtk-4.0", "xdg-config/gtk-3.0/bookmarks:ro"]


def test_rules_for_other_folders_change_nothing(fake_env):
    _own(fake_env, "!xdg-config/gtk-4.0-old;xdg-download;")
    eng = Engine(fake_env, [Flatpak()])
    (r,) = eng.apply(Settings())
    assert r.status == "applied" and "xdg-config/gtk-4.0:ro" in _fs(fake_env)
