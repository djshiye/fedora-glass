"""Bug hunt 2 in the settings app: each test failed before its fix, for the reason its
docstring gives."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtGui")
pytest.importorskip("PySide6.QtQuick")

from fedoraglass import looks  # noqa: E402
from fedoraglass import settings as settings_mod  # noqa: E402
from fedoraglass.engine import Engine  # noqa: E402
from fedoraglass.targets.base import Detection, Target, WriteFile  # noqa: E402
from tests.test_gui_day_night import _bump  # noqa: E402
from tests.test_gui_features_looks import _apply, _cfg  # noqa: E402

_keep: list = []


class _Part(Target):
    def __init__(self, tid, home, fail=False):
        super().__init__(id=tid, name=tid.title(), group="Apps", summary=f"{tid} summary")
        self._home, self.fail = home, fail

    def detect(self, env):
        return Detection(True, "")

    def plan(self, ctx):
        if self.fail:
            raise RuntimeError("broken on purpose")
        return [WriteFile(self._home / f"out/{self.id}.css", f"tint {ctx.tokens.chrome.css}\n")]


def _backend(fake_env, tmp_path, *parts):
    from fedoraglass.gui.backend import Backend
    eng = Engine(fake_env, list(parts) or [_Part("alpha", fake_env.home)])
    b = Backend(env=fake_env, engine_factory=lambda: eng, settings_path=_cfg(tmp_path), ui_dark=True, start=False)
    _keep.append(b)
    return b


# ---------------------------------------------------------------- G-1 (leftover c)

def test_the_watchers_day_or_night_look_clears_the_old_applys_part_note(qml, fake_env, tmp_path):
    """An Apply where one part failed says "1 part didn't change" in the footer, with the
    results of that Apply behind "See which". Once the watcher has put the night look on
    the desktop (GNOME went dark), that note and its results were about a look that is no
    longer there, and Undo went back to an even older look instead of staying put."""
    broken = _Part("beta", fake_env.home, fail=True)
    b = _backend(fake_env, tmp_path, _Part("alpha", fake_env.home), broken)
    b.setProperty("frost", 0.9)
    night = b.saveLook("Night")
    b.setProperty("frost", 0.1)
    _apply(b)
    assert b.property("partlyApplied") == 1
    b.setProperty("lookForDark", night)
    path = _cfg(tmp_path)
    # The watcher: GNOME went dark, the night look is saved and applied.
    settings_mod.save(looks.day_night(settings_mod.load(path), True, looks.Library(path.parent / "looks")), path)
    _bump(path)
    b._poll_saved_colours()
    assert b.settings().frost == pytest.approx(0.9), "the app follows the watcher's look"
    assert b.property("partlyApplied") == 0, "the old Apply's note is gone with its look"
    assert b.property("partialResults") == []
    b.discardChanges()
    assert b.settings().frost == pytest.approx(0.9), "Undo has nothing to undo"
