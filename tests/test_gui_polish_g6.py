"""Settings app polish: Home tiles, glass quality card, chips, frost scale, wording, Apply."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtQuick")

from tests.test_gui_redesign import _find, _probe_backend, _spin, _window  # noqa: E402
from tests.words import said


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


def test_the_follows_the_main_setting_chip_has_one_name_and_the_slider_does_not_look_off():
    from pathlib import Path
    qml = Path(__file__).resolve().parents[1] / "fedoraglass/gui/qml/FedoraGlass"
    for name in ("AdvancedPage.qml", "HeaderBarCard.qml"):
        text = (qml / name).read_text()
        assert "autoText" not in text, name              # every chip says "Auto"
    assert 'autoText: qsTr("Auto")' in (qml / "OverrideSlider.qml").read_text()
    slider = (qml / "LgSlider.qml").read_text()
    assert "control.dimmed ? Theme.textFaint" not in slider      # automatic is the accent, paler, not grey
    assert "Theme.alpha(Theme.accent" in slider
    assert 'qsTr("Keep mine", ' in (qml / "HomePage.qml").read_text()     # shorter in the languages that need it


def test_weather_try_buttons_run_in_the_same_order_as_the_scale(qml):
    b = _probe_backend(qml)
    win = _window(qml)
    try:
        _page(win, "glass")
        seg = _find(win, "weatherTry")
        labels = [m["label"] for m in seg.property("model").toVariant()]
        assert labels == ["Freezing", "Cold", "Cool", "Now"]
    finally:
        b.discardChanges()
        win.close()


def test_see_changes_does_not_say_last_apply_when_nothing_was_ever_applied(qml):
    b = _probe_backend(qml)
    win = _window(qml)
    try:
        _page(win, "home")
        b.requestPlan()
        assert b.waitIdle()
        _spin(400)
        sheet = _find(win, "changesSheet")
        text = sheet.property("subtitle")
        if sheet.property("changes").toVariant() if hasattr(sheet.property("changes"), "toVariant") else sheet.property("changes"):
            pytest.skip("this backend has changes")
        first_run = bool(b.property("targetsReady")) and not b.property("hasBackup")
        assert ("Nothing is applied yet" in text) == first_run
        assert ("since your last Apply" in text) == (not first_run)
    finally:
        b.discardChanges()
        win.close()


def test_glass_chip_says_custom_after_a_tweak_that_unselects_the_look(qml):
    b = _probe_backend(qml)
    win = _window(qml)
    try:
        _page(win, "home")
        b.applyPreset("Balanced")
        _spin(200)
        assert b.property("activePreset") == "Balanced"
        chip = _find(win, "frostValue")
        assert "Custom" not in _chip_text(chip)
        assert "Balanced" in _chip_text(chip)
        b.setProperty("tintStrength", 0.9)         # any tweak that un-selects the look
        _spin(200)
        assert b.property("activePreset") == ""
        assert "Custom" in _chip_text(chip)
        assert _find(win, "lookCustom").property("visible")
        b.applyPreset("Balanced")
        _spin(200)
        assert "Balanced" in _chip_text(chip)
    finally:
        b.discardChanges()
        win.close()


def _chip_text(item):
    out = []
    todo = [item]
    while todo:
        it = todo.pop()
        if it.metaObject().indexOfProperty("text") >= 0:
            out.append(str(it.property("text")))
        todo.extend(it.childItems())
    return " ".join(out)


def test_glass_quality_card_is_named_and_keeps_its_explanation(qml):
    b = _probe_backend(qml)
    win = _window(qml)
    try:
        _page(win, "glass")
        assert _find(win, "speedTitle").property("text") == "Glass quality"
        assert _find(win, "speedCaption").property("visible")          # never dropped when narrow
        assert "Auto picks" in _find(win, "speedCaption").property("text")
        check = _find(win, "speedCheck")
        why = _find(win, "speedCheckWhy")
        assert why.property("visible") == (not check.property("enabled"))
        if not check.property("enabled"):
            assert said(why) == check.property("tip") != ""
        _page(win, "motion")
        assert _find(win, "motionSpeed") is not None
    finally:
        b.discardChanges()
        win.close()


def test_windows_page_points_stock_gnome_to_the_top_bar_switch(qml):
    b = _probe_backend(qml)
    win = _window(qml)
    try:
        _page(win, "windows")
        note = _find(win, "stockPanelNote")
        assert note.property("visible") == (not b.property("hasDashToPanel"))
        if note.property("visible"):
            _find(win, "openGlassPanel").clicked.emit()
            _spin(300)
            assert win.property("page") == "glass"
    finally:
        b.discardChanges()
        win.close()


def test_apps_page_has_one_heading_and_the_count_moves_to_the_title_line(qml):
    b = _probe_backend(qml)
    win = _window(qml)
    try:
        _page(win, "apps")
        _spin(500)
        sub = _find(win, "pageSub")
        if b.property("targetsReady"):
            assert "will be themed when you Apply" in sub.property("text")
        text = " ".join(_all_text(_find(win, "appsPage")))
        assert "Apps and surfaces" not in text
    finally:
        b.discardChanges()
        win.close()


def _all_text(item):
    out = []
    todo = [item]
    while todo:
        it = todo.pop()
        if it.metaObject().indexOfProperty("text") >= 0:
            out.append(str(it.property("text")))
        todo.extend(it.childItems())
    return out


def test_day_night_card_has_a_way_forward_when_no_looks_are_saved(qml):
    b = _probe_backend(qml)
    win = _window(qml)
    try:
        _page(win, "home")
        card = _find(win, "dayNight")
        btn = _find(win, "dayNightSave")
        assert btn.property("visible") == (not card.property("hasLooks"))
        if btn.property("visible"):
            btn.clicked.emit()
            _spin(400)
            from PySide6.QtCore import QObject
            assert _find(win, "savedLooks").findChild(QObject, "lookNameSheet").property("opened")
    finally:
        b.discardChanges()
        win.close()


def test_apply_is_calm_only_when_everything_is_applied_and_stays_usable(qml):
    b = _probe_backend(qml)
    win = _window(qml)
    try:
        _page(win, "home")
        apply = _find(win, "applyButton")
        done = _find(win, "statusText").property("text") == "Up to date"
        assert (apply.property("kind") == "secondary") == done or _find(win, "lostBanner") is not None
        assert apply.property("upToDate") == done
        if not done:
            assert apply.property("kind") == "primary"
            assert "Everything is applied" not in apply.property("tip")
        b.setProperty("frost", 0.2)               # an unapplied change: loud again
        _spin(200)
        assert apply.property("kind") == "primary" and apply.property("upToDate") is False
        assert apply.property("enabled") is True
    finally:
        b.discardChanges()
        win.close()


def test_apply_is_calm_when_only_a_log_out_is_missing(qml, monkeypatch):
    """Everything is on disk: the one thing left is the log out, so Apply doesn't ask for a click."""
    b = _probe_backend(qml)
    monkeypatch.setattr(b, "_has_backup", True)
    monkeypatch.setattr(b, "_new_apps", [])
    b.targetsChanged.emit()
    b._set_restart_needed(True)
    win = _window(qml)
    try:
        _page(win, "home")
        assert _find(win, "statusText").property("text") == "Log out to finish"
        assert _find(win, "logOutButton").property("visible")
        assert _find(win, "applyButton").property("kind") == "secondary"
    finally:
        b._set_restart_needed(False)
        win.close()


def test_apply_up_to_date_branch_keeps_the_button_enabled_and_explains_itself():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "fedoraglass/gui/qml/Main.qml").read_text()
    block = src.split('id: applyButton')[1].split("onClicked: Backend.apply()")[0]
    assert 'footerStatus.phase === "done"' in block
    assert "enabled: !Backend.busy" in block              # still usable
    assert "Everything is applied. Apply again" in block
