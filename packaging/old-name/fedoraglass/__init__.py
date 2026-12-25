"""The name of the code folder up to 1.9.2 (Fedora Glass). The code is in everglass now.

This folder is installed next to it for two kinds of programs that know only the old name:
- a watcher or an app of 1.9.2 or older, still running across the update, reads the version
  below to see that it was updated (engine.disk_version);
- Elite up to 0.9 turns on the glass login screen with `from fedoraglass.gui.backend import Backend`.
"""
from pathlib import Path

from everglass import APP_ID, THEME_NAME  # noqa: F401

__version__ = "2.0.0"
__path__ = [str(Path(__file__).resolve().parent.parent / "everglass")]
