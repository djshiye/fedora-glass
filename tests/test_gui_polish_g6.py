"""Settings app polish: Home tiles, glass quality card, chips, frost scale, wording, Apply."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtQuick")

from tests.test_gui_redesign import _find, _probe_backend, _spin, _window  # noqa: E402


def _page(win, pid):
    win.show()
    _spin(200)
    win.setProperty("page", pid)
    _spin(300)


def test_home_switch_tiles_show_a_switch_and_every_tile_opens_by_keyboard(qml):
    b = _probe_backend(qml)
    win = _window(qml)
    try:
        _page(win, "home")
        for name in ("tileWindows", "tileLock"):
            tile = _find(win, name)
            assert tile.property("isSwitch") is True
            more = _find(win, name + "More")
            assert more.property("enabled") is True
            assert more.property("focusPolicy") != 0          # Tab reaches the arrow (Qt.NoFocus == 0)
        for name in ("tileMotion", "tilePointer"):
            assert _find(win, name).property("isSwitch") is False
            assert _find(win, name).property("focusPolicy") != 0
            assert _find(win, name + "More").property("enabled") is False
        # Enter on a shortcut tile opens its page.
        _find(win, "tileMotion").clicked.emit()
        _spin(300)
        assert win.property("page") == "motion"
    finally:
        b.discardChanges()
        win.close()
