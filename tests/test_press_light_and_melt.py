"""Opt-in experiments: light where you press, and menus that melt out of the panel."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fedoraglass import looks, palette
from fedoraglass.render import glass as rg
from fedoraglass.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "fedoraglass/gui/qml/FedoraGlass"


def _cfg(**kw):
    s = Settings(**kw).normalized()
    return json.loads(rg.render_config(s, palette.build(s, dark=True)))


def test_both_are_off_by_default():
    s = Settings().normalized()
    assert s.press_light is False and s.menu_melt is False
    cfg = _cfg()
    assert cfg["look"]["pressLight"] == 0 and cfg["grow"]["melt"] is False


@pytest.mark.parametrize("raw,want", [("off", False), ("0", False), ("true", True), (1, True)])
def test_normalisation(raw, want):
    s = Settings(press_light=raw, menu_melt=raw).normalized()
    assert s.press_light is want and s.menu_melt is want


def test_press_light_needs_liquid_motion_and_no_reduce_transparency():
    assert _cfg(press_light=True)["look"]["pressLight"] == 1
    assert _cfg(press_light=True, liquid_motion=False)["look"]["pressLight"] == 0
    assert _cfg(press_light=True, reduce_transparency=True)["look"]["pressLight"] == 0
    assert _cfg(press_light=False)["look"]["pressLight"] == 0


def test_melt_needs_grow_and_liquid_motion_and_no_reduce_transparency():
    assert _cfg(menu_melt=True)["grow"] == {"enabled": True, "melt": True}
    assert _cfg(menu_melt=True, menu_grow=False)["grow"]["melt"] is False
    assert _cfg(menu_melt=True, liquid_motion=False)["grow"]["melt"] is False
    assert _cfg(menu_melt=True, reduce_transparency=True)["grow"]["melt"] is False
    assert _cfg(menu_melt=False)["grow"]["melt"] is False


def test_both_are_part_of_a_saved_look():
    assert "press_light" in looks.LOOK_KEYS and "menu_melt" in looks.LOOK_KEYS


def test_the_app_has_switches_for_both():
    qml = (QML / "MotionPage.qml").read_text()
    assert 'objectName: "pressLight"' in qml and "Backend.pressLight = on" in qml
    assert 'objectName: "menuMelt"' in qml and "Backend.menuMelt = on" in qml
    assert '"press_light", "menu_melt"' in qml
    idx = (QML / "searchindex.js").read_text()
    assert 'name: "pressLight"' in idx and 'name: "menuMelt"' in idx
