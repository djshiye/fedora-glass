"""What the pointer brings up in the app without a click: scroll bars and hints. Neither may show
where it has nothing to say, or cover the words beside it."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtQuick")

from tests.test_gui_pass_preview import _component, _items  # noqa: E402
from tests.test_gui_redesign import _spin, _window  # noqa: E402


def test_a_page_with_nothing_to_scroll_has_no_scroll_bar(qml):
    # Up to 1.7.20 the bar only faded out: a pointer passing between the two columns of Home or
    # Colour lit up a thick grey bar over the full height.
    box = _component(qml, b"""
import QtQuick
import QtQuick.Controls.Basic as C
import FedoraGlass
Flickable {
    id: view
    width: 200; height: 300; contentHeight: 300
    readonly property bool barShown: bar.visible
    C.ScrollBar.vertical: LgScrollBar { id: bar }
}
""", "scroll-test.qml")
    _spin(50)
    assert box.property("barShown") is False
    box.setProperty("contentHeight", 900)
    _spin(50)
    assert box.property("barShown") is True
    box.setProperty("contentHeight", 120)
    _spin(50)
    assert box.property("barShown") is False
    box.deleteLater()


def test_home_and_colour_show_no_scroll_bar_in_the_window_as_it_opens(qml):
    win = _window(qml)
    try:
        win.show()
        for page in ("home", "colour"):
            win.setProperty("page", page)
            _spin(400)
            bars = [it for it in _items(win.contentItem())
                    if it.metaObject().className().startswith("LgScrollBar") and it.property("visible")]
            assert not [b for b in bars if b.property("size") >= 1], page
    finally:
        win.close()


HINTS = b"""
import QtQuick
import QtQuick.Window
import FedoraGlass
Window {
    width: 500; height: 400; visible: true
    Repeater {
        model: [100, 330]
        Item {
            required property int modelData
            x: 200; y: modelData; width: 90; height: 34
            readonly property var hint: [tip.opened, tip.y, tip.height]
            TipPopup { id: tip; delay: 0; below: true; shown: true; text: "GNOME asks before it logs you out." }
        }
    }
}
"""


def test_a_hint_asked_for_below_covers_neither_its_button_nor_the_words_above(qml):
    win = _component(qml, HINTS, "hint-test.qml")
    try:
        _spin(400)
        middle, low = (it for it in win.contentItem().childItems() if it.property("hint") is not None)
        for it, under in ((middle, True), (low, False)):
            hint = it.property("hint")
            opened, y, h = hint.toVariant() if hasattr(hint, "toVariant") else hint
            assert opened is True
            # In the middle of the window under the button; at its lower edge there is no room, so
            # above. In both places clear of the button itself.
            assert (y >= 34 + 6) if under else (y + h <= -6), (y, h)
    finally:
        win.close()


@pytest.mark.parametrize("sheet", ["ResultsSheet.qml", "RemoveCard.qml"])
def test_log_out_now_keeps_its_hint_below(sheet):
    # After Apply the pointer still rests where "Log out now..." comes up, so its hint opens by
    # itself: above the button it covered the sentence that says what to do.
    from pathlib import Path

    from fedoraglass.gui import app as gui_app
    text = (Path(gui_app.QML_DIR) / "FedoraGlass" / sheet).read_text()
    asks = 'qsTr("GNOME asks before it logs you out, so you can save your work first.")'
    assert text.count(asks) == 1
    for part in text.split(asks)[1:]:
        assert "tipBelow: true" in part[:200]


def test_only_the_parts_with_app_icons_offer_their_glow(qml):
    # Advanced: "Colour glow" of one part. In all other parts nothing would change.
    win = _window(qml)
    try:
        win.show()
        win.setProperty("page", "advanced")
        _spin(500)
        card = next(it for it in _items(win.contentItem()) if it.property("hasBleed") is not None)
        offers = {}
        for part in ("panel", "arcmenu", "quicksettings", "calendar", "overview", "windows", "terminal"):
            card.setProperty("part", part)
            _spin(30)
            offers[part] = card.property("hasBleed")
        assert offers == {p: p in ("panel", "arcmenu") for p in offers}
    finally:
        win.close()
