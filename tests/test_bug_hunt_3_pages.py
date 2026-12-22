"""Bug hunt 3 on the settings app's pages: each test failed before its fix, for the reason
its docstring gives."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtGui")
pytest.importorskip("PySide6.QtQuick")
from PySide6.QtQuick import QQuickWindow  # noqa: F401 - the window comes back as a QQuickWindow

from tests.test_bug_hunt_2_app import _close, _find, _probe, _spin, _window  # noqa: E402
from tests.words import said  # noqa: E402

LANGS = ["", "de", "es", "fr", "it", "pt_BR"]


def _walk(item):
    yield item
    for k in item.childItems():
        yield from _walk(k)


def _shown(item):
    while item is not None:
        if not item.isVisible() or item.opacity() == 0:
            return False
        item = item.parentItem()
    return True


_warm: list = []


@pytest.fixture
def speaking(qml):
    """Switches the app's language for one test, and back to English after it. The app's
    QML is built once in English first: built for the first time with the translator in
    place, the window never comes up in a test process (the translator is Python, and the
    QML loader thread waits on it while the test waits on the loader)."""
    from PySide6.QtGui import QGuiApplication

    from fedoraglass import i18n
    app = QGuiApplication.instance()
    if not _warm:
        _close(_window(qml))
        _warm.append(True)

    def to(lang):
        for tr in list(getattr(app, "_fg_translators", [])):
            app.removeTranslator(tr)
        app._fg_translators = []
        i18n.reset(lang)
        i18n.install_qt(app)
    yield to
    to("")


def _page_window(qml, page, width, height=856):
    win = _window(qml)
    win.setWidth(width)
    win.setHeight(height)
    win.show()
    _spin(150)
    win.setProperty("page", page)
    _spin(500)
    return win


def _cut_segments(seg):
    """The segments of a Segmented whose label (and icon) doesn't fit inside the segment
    with 4 px to spare on each side: it runs into the next one, or out of the control."""
    cut = []
    for d in _walk(seg):
        if d.metaObject().indexOfProperty("selected") < 0 or d.metaObject().indexOfProperty("modelData") < 0:
            continue
        for row in d.childItems():
            if row.metaObject().className().startswith("QQuickRow") and row.width() + 8 > d.width():
                cut.append((row.childItems()[-1].property("text"), round(row.width(), 1), round(d.width(), 1)))
    return cut


# ---------------------------------------------------------------- A-1 window buttons

@pytest.mark.parametrize("width", [1316, 1240])
@pytest.mark.parametrize("lang", LANGS)
def test_window_button_styles_never_run_into_each_other(qml, speaking, lang, width):
    """Panel and windows, Window buttons: the four styles sat in a quarter each of the room
    beside the label. In German "Abgerundet" and "Quadratisch" ran into each other
    ("AbgerundeQuadratisch"), as did the Spanish, Italian and Portuguese names, and in a
    window a little narrower (1240 px) "Rounded" filled its quarter edge to edge in English."""
    speaking(lang)
    win = _page_window(qml, "windows", width)
    try:
        page = _find(win, "windowsPage")
        seg = next(it for it in _walk(page) if it.objectName() == "windowButtons")
        assert _shown(seg)
        assert not _cut_segments(seg), f"{lang or 'en'} at {width} px: {_cut_segments(seg)}"
        card = seg.parentItem()
        while card is not None and card.metaObject().indexOfProperty("padding") < 0:
            card = card.parentItem()
        left = seg.mapToItem(card, 0, 0).x()
        assert left + seg.width() <= card.width() - card.property("padding") + 0.5, "the choice sticks out of its card"
    finally:
        _close(win)


# ---------------------------------------------------------------- A-2 choices in a row

PAGES = ["home", "colour", "glass", "windows", "motion", "pointer", "lock", "apps", "advanced", "about"]


@pytest.mark.parametrize("width", [1316, 1240])
@pytest.mark.parametrize("lang", LANGS)
def test_no_choice_in_a_row_of_choices_is_wider_than_its_segment(qml, speaking, lang, width):
    """Every row of choices split its room into equal parts, however long a name was. On
    Pointer and desktop, Size: German's "Eigenen behalten" and Spanish's "Conservar el mío"
    ran out of their part and out of the control's left edge, wider than the light thumb
    behind them; in French "Maintenant" (Glass, Try in the preview) and "Garder le mien"
    filled theirs edge to edge in a window a little narrower than the default."""
    speaking(lang)
    win = _page_window(qml, "home", width)
    try:
        cut = []
        for page in PAGES:
            win.setProperty("page", page)
            _spin(450)
            for seg in _walk(_find(win, page + "Page") or win.contentItem()):
                if seg.metaObject().indexOfProperty("segWidths") >= 0 and _shown(seg):
                    cut += [(page, seg.objectName(), *c) for c in _cut_segments(seg)]
        assert not cut, f"{lang or 'en'} at {width} px: {cut}"
    finally:
        _close(win)


# ---------------------------------------------------------------- A-3 Motion's play hint

@pytest.mark.parametrize("width", [1316, 1240])
@pytest.mark.parametrize("lang", LANGS)
def test_the_motion_pages_play_hint_stays_under_the_preview(qml, speaking, lang, width):
    """Motion, beside Play again under the preview: "Pick a style to watch it play here." is
    one line however long it is. In German, Spanish and Italian it ran past the preview's
    right edge, and in a window a little narrower than the default the window cut it off
    ("Wählen Sie einen Stil, um ihn hier abzuspieler")."""
    speaking(lang)
    win = _page_window(qml, "motion", width)
    try:
        page = _find(win, "motionPage")
        side = next(it for it in _walk(page) if it.objectName() == "motionSideScroller")
        play = next(it for it in _walk(page) if it.objectName() == "playMotion")
        hints = [t for t in play.parentItem().childItems() if t != play and t.property("text")]
        assert len(hints) == 1
        hint = hints[0]
        right = hint.mapToItem(side, 0, 0).x() + max(hint.width(), hint.property("contentWidth"))
        assert right <= side.width() + 0.5, f"{lang or 'en'} at {width} px: ends at {right:.0f} of {side.width():.0f}"
        assert not hint.property("truncated")
    finally:
        _close(win)


# ---------------------------------------------------------------- A-4 Lock page's buttons

@pytest.mark.parametrize("dirty", [False, True])
@pytest.mark.parametrize("lang", LANGS)
def test_the_lock_pages_buttons_stay_under_the_preview(qml, speaking, lang, dirty):
    """Lock and login, under the preview: Play unlock and Lock now sat in one row however
    long their names. In a window narrow enough to keep the preview beside the cards
    (1200 px), French "Verrouiller maintenant" and, with a change not applied yet, German
    "Anwenden und sperren" ran past the preview and were cut off by the window's edge."""
    speaking(lang)
    b = _probe(qml)
    win = None
    try:
        if dirty:
            b.setProperty("frost", 0.77)
        win = _page_window(qml, "lock", 1200)
        page = _find(win, "lockPage")
        side = next(it for it in _walk(page) if it.objectName() == "lockSideScroller")
        assert not _find(win, "lockPage").property("stacked"), "the preview is beside the cards"
        for name in ("playUnlock", "lockNow"):
            btn = next(it for it in _walk(page) if it.objectName() == name)
            assert _shown(btn)
            right = btn.mapToItem(side, 0, 0).x() + btn.width()
            assert right <= side.width() + 0.5, f"{lang or 'en'}: {btn.property('text')} ends at {right:.0f} of {side.width():.0f}"
    finally:
        b.discardChanges()
        if win is not None:
            _close(win)


# ---------------------------------------------------------------- A-5 fold summaries

@pytest.mark.parametrize("width", [1316, 1200])
@pytest.mark.parametrize("lang", LANGS)
def test_what_a_fold_holds_is_said_whole(qml, speaking, lang, width):
    """A fold's header says what is inside it, beside its title or, when longer, on one line
    under it, cut with "…" when that line was too short. At the default size that cut
    Advanced's "Transparency, blur, terminal opacity, reduce transparency" in German,
    Spanish and Portuguese ("…reducir transparenci…"), the Motion fold in French and Italian
    and the Lock page's in French; at 1200 px in every one of these languages."""
    speaking(lang)
    win = _page_window(qml, "home", width)
    try:
        cut = []
        for page in ("motion", "lock", "advanced", "windows", "pointer"):
            win.setProperty("page", page)
            _spin(450)
            for fold in _walk(_find(win, page + "Page")):
                if fold.metaObject().indexOfProperty("summary") < 0 or fold.metaObject().indexOfProperty("expanded") < 0:
                    continue
                if not _shown(fold) or not fold.property("summary"):
                    continue
                header = next(k for k in fold.childItems() if k.metaObject().indexOfProperty("stacked") >= 0)
                summary = fold.property("summary").replace("\u00a0", " ")      # as said() gives it
                text = next(t for t in _walk(header) if said(t) == summary)
                bottom = text.mapToItem(header, 0, 0).y() + text.height()
                if text.property("truncated") or bottom > header.height():
                    cut.append((page, fold.property("summary"), text.property("truncated"), round(bottom), header.height()))
        assert not cut, f"{lang or 'en'} at {width} px: {cut}"
    finally:
        _close(win)


# ---------------------------------------------------------------- A-6 Apps with their own glass

@pytest.mark.parametrize("width", [1316, 1200])
@pytest.mark.parametrize("lang", LANGS)
def test_the_own_glass_cards_title_is_never_cut_by_its_button(qml, speaking, lang, width):
    """Panel and windows, Apps with their own glass: the title had only the room beside the
    Add app button, so French "Ajouter une application" cut it to "Applications avec leur
    pr…" at the default size, and Spanish at 1200 px. The button goes under the words when
    both don't fit side by side, and stays inside the card either way."""
    speaking(lang)
    win = _page_window(qml, "windows", width)
    try:
        card = _find(win, "noGlassCard")
        btn = _find(win, "noGlassAdd")
        # The SectionTitle beside the button: the item next to it with a caption.
        title = next(it for it in btn.parentItem().childItems()
                     if it.metaObject().indexOfProperty("caption") >= 0)
        texts = [t for t in _walk(title) if t.metaObject().indexOfProperty("truncated") >= 0
                 and t.property("text") == title.property("text")]
        assert texts, "the card's title text"
        assert not texts[0].property("truncated"), f"{lang or 'en'}: {title.property('text')!r} is cut"
        right = btn.mapToItem(card, 0, 0).x() + btn.width()
        assert right <= card.width() + 0.5, f"{lang or 'en'}: the button ends at {right:.0f} of {card.width():.0f}"
        top = title.mapToItem(card, 0, 0)
        b = btn.mapToItem(card, 0, 0)
        beside = b.y() < top.y() + title.height() - 1
        if beside:
            assert b.x() >= top.x() + title.width() - 0.5, f"{lang or 'en'}: the button covers the title"
    finally:
        _close(win)
