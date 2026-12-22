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


@pytest.mark.parametrize("size", [None, (1100, 720), (1600, 900)], ids=["as it opens", "small", "large"])
def test_a_page_scrolls_only_when_its_cards_do_not_fit(qml, size):
    # Up to 1.7.20 room was always left below the last card. In the window as it opens, that alone made
    # Home 4 px longer than the page and Motion 19: a grey bar beside a page that was all there.
    from fedoraglass.gui.app import PAGE_IDS
    win = _window(qml)
    try:
        if size:
            win.setProperty("width", size[0])
            win.setProperty("height", size[1])
        win.show()
        seen = 0
        for page in PAGE_IDS:
            win.setProperty("page", page)
            _spin(250)
            for bar in _items(win.contentItem()):
                view = bar.parentItem()
                if not bar.metaObject().className().startswith("LgScrollBar") or view is None or not view.isVisible() \
                        or view.property("contentHeight") is None or view.height() < 200:
                    continue
                seen += 1
                cards = view.property("contentItem").childrenRect().bottom()
                # The page ends 17 px above the lower edge of its list, at the line of the footer.
                if bar.isVisible():
                    assert cards > view.height() - 17.5, (page, cards, view.height())
                else:
                    assert cards <= view.height() + 0.5, (page, cards, view.height())
        assert seen >= 8, "the pages have lists to look at"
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
