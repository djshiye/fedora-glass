"""A part that fails says what is wrong in plain words, with what to do, instead of a raw
Python error ('FileExistsError: [Errno 17] File exists: ...'). The technical text still
goes to stderr (the journal), so a bug report keeps it."""
from __future__ import annotations

import errno

from fedoraglass.engine import Engine, plain_error
from fedoraglass.settings import Settings
from fedoraglass.targets.gtk import Gtk3, Gtk4


def test_a_file_where_a_folder_should_be_and_the_other_way_round(fake_env, capsys):
    cfg = fake_env.config
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "gtk-4.0").write_text("oops")
    (cfg / "gtk-3.0/gtk.css").mkdir(parents=True)
    res = {r.target: r for r in Engine(fake_env, [Gtk4(), Gtk3()]).apply(Settings())}
    assert res["gtk4"].status == "failed"
    assert res["gtk4"].message == "~/.config/gtk-4.0 is a file where a folder should be. Move it away and try again."
    assert res["gtk3"].message == ("~/.config/gtk-3.0/gtk.css is a folder where a file should be. "
                                   "Move it away and try again.")
    for r in res.values():
        assert "Error" not in r.message and "Errno" not in r.message
    err = capsys.readouterr().err
    assert "FileExistsError" in err and "IsADirectoryError" in err, "the details stay in the log"


def test_each_kind_of_error_in_plain_words(fake_env, tmp_path):
    home = fake_env.home
    outside = tmp_path / "theirs"
    outside.write_text("x")
    f = home / ".config/gtk-4.0/gtk.css"
    f.parent.mkdir(parents=True)
    f.write_text("x")
    assert plain_error(OSError(errno.ENOSPC, "No space left on device"), home) == \
        "Your disk is full. Free some space and try again."
    assert plain_error(PermissionError(errno.EACCES, "Permission denied", str(f)), home) == \
        ("~/.config/gtk-4.0/gtk.css isn't yours to change (it may have been made with sudo). "
         "To fix it, run: sudo chown -R $USER ~/.config/gtk-4.0/gtk.css")
    # A new file (atomic_write's temp file) refused: the folder is the one to give back.
    tmp = f.parent / ".gtk.css.abcdefgh.lg-tmp"
    assert plain_error(PermissionError(errno.EACCES, "Permission denied", str(tmp)), home).endswith(
        "sudo chown -R $USER ~/.config/gtk-4.0")
    assert plain_error(PermissionError(errno.EACCES, "Permission denied", str(outside)), home) == \
        f"{outside} can't be changed by you."
    assert plain_error(OSError(errno.EROFS, "Read-only file system", str(f)), home) == \
        "~/.config/gtk-4.0/gtk.css is on a disk that can only be read."
    # A file on the way: the file is named, not the path below it.
    assert plain_error(NotADirectoryError(errno.ENOTDIR, "Not a directory", str(f / "deeper")), home) == \
        "~/.config/gtk-4.0/gtk.css is a file where a folder should be. Move it away and try again."
    assert plain_error(OSError(errno.EIO, "Input/output error", str(f)), home) == \
        "~/.config/gtk-4.0/gtk.css: Input/output error"
    assert plain_error(OSError("is now a folder, left as it is"), home, f) == \
        "~/.config/gtk-4.0/gtk.css: is now a folder, left as it is"


def test_a_bug_in_a_part_says_so_with_the_details_to_report(fake_env):
    msg = plain_error(KeyError("token"), fake_env.home)
    assert msg.startswith("Fedora Glass ran into a problem it didn't expect. Try again;")
    assert msg.endswith("details: KeyError: 'token'")


def test_a_broken_part_fails_in_plain_words(fake_env):
    class Broken(Gtk4):
        def plan(self, ctx):
            raise TypeError("boom")
    (r,) = Engine(fake_env, [Broken()]).apply(Settings())
    assert r.status == "failed" and r.message.startswith("Fedora Glass ran into a problem")
    assert "TypeError: boom" in r.message


def test_restore_names_the_file_once_in_plain_words(fake_env):
    css = fake_env.config / "gtk-3.0/gtk.css"
    css.parent.mkdir(parents=True)
    css.write_text("/* mine */\n")
    eng = Engine(fake_env, [Gtk3()])
    eng.apply(Settings())
    css.unlink()
    css.mkdir()
    (problem,) = eng.revert()
    assert problem == "~/.config/gtk-3.0/gtk.css: is now a folder, left as it is"
