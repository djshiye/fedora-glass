"""Bug hunt 3: `dnf remove` runs each person's `fedora-glass on-remove` (undo-for-users.sh)
and its output goes to root's terminal. Text from that person's own files (a backup
manifest they wrote) must reach it as plain text, never as terminal control sequences."""
from __future__ import annotations

import argparse
import json

from fedoraglass import __main__ as cli
from fedoraglass.engine import Engine

ESC = "\x1b]0;owned\x07\x1b[2J\x9b31m"


def test_on_remove_never_prints_control_characters(fake_env, monkeypatch, capsys):
    root = fake_env.state / "liquid-glass/backup"
    root.mkdir(parents=True)
    # A damaged entry: Restore says which one, by its name, which the person chose.
    (root / "manifest.json").write_text(json.dumps({"files": {f"/home/x/{ESC}gtk.css": {"bad": 1}}}))
    monkeypatch.setattr(cli, "_engine", lambda: Engine(fake_env))
    assert cli.cmd_on_remove(argparse.Namespace()) == 1
    out = capsys.readouterr()
    text = out.out + out.err
    assert "could not restore" in text and "gtk.css" in text
    assert not any(ord(c) < 32 and c != "\n" or 0x7f <= ord(c) <= 0x9f for c in text), repr(text)


def test_on_remove_says_on_stderr_without_control_characters(fake_env, monkeypatch, capsys):
    """The technical line of a failed step (plain_error) names the file as it is."""
    from pathlib import Path

    from fedoraglass.engine import plain_error

    class Eng:
        def is_applied(self):
            return True

        def revert(self):
            return [plain_error(PermissionError(13, "Permission denied"), fake_env.home, Path(f"/x/{ESC}"))]

    monkeypatch.setattr(cli, "_engine", Eng)
    assert cli.cmd_on_remove(argparse.Namespace()) == 1
    out = capsys.readouterr()
    assert "/x/" in out.err and "\x1b" not in out.err + out.out and "\x9b" not in out.err + out.out
    assert cli.sys.stdout is not None and not isinstance(cli.sys.stderr, cli._NoControl), "put back after"
