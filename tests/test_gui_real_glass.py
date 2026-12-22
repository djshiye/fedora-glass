"""The settings app on real glass: its fills turn into veils once the extension has put glass behind
the window, its buttons and cards are the desktop's own (render/buttons.py through Face.qml), what
floats in it hides what it covers, and the Glass page has a card to pick the button style."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtGui")
pytest.importorskip("PySide6.QtQuick")
from PySide6.QtQuick import QQuickWindow  # noqa: F401 - the window comes back as a QQuickWindow

from fedoraglass.settings import BUTTON_STYLES, PRESETS, Settings, apply_preset
from tests.test_gui_redesign import _find, _spin, _window

QML = Path(__file__).resolve().parent.parent / "fedoraglass/gui/qml/FedoraGlass"
STATES = ("rest", "hover", "press", "off")
# A uniform named after one of GLSL's own functions compiles, but its value never arrives: `dot`
# did that, and every button in the app had jagged corners.
GLSL_FUNCTIONS = {"abs", "ceil", "clamp", "cross", "degrees", "distance", "dot", "exp", "floor", "fract", "length",
                  "log", "max", "min", "mix", "mod", "normalize", "pow", "radians", "reflect", "refract", "sign",
                  "smoothstep", "sqrt", "step", "texture"}


def _backend(qml):
    return qml.singletonInstance("FedoraGlass.Core", "Backend")


def _theme(qml):
    return qml.singletonInstance("FedoraGlass", "Theme")


@pytest.fixture
def backend(qml):
    """The app's backend, with the settings and the glass put back afterwards."""
    b = _backend(qml)
    before, saved = b._s, b._saved
    yield b
    b._s, b._saved = before, saved
    _glass(b, False)
    b._changed()
    b._rebuild_ui_look()


def _glass(b, on: bool) -> None:
    b._window_glass = on
    b.windowGlassChanged.emit()


# ---- the face of a button --------------------------------------------------------------
def _uniforms(frag: str) -> list[str]:
    block = re.search(r"uniform buf \{(.*?)\};", frag, re.S).group(1)
    return re.findall(r"^\s*\w+ (\w+);", block, re.M)


def test_every_number_the_face_shader_takes_is_handed_to_it():
    names = _uniforms((QML / "shaders/face.frag").read_text())
    assert len(names) > 8
    assert _uniforms((QML / "shaders/face.vert").read_text()) == names, "one block of numbers for both stages"
    qml_text = (QML / "Face.qml").read_text()
    for name in names:
        assert name not in GLSL_FUNCTIONS, name
        if not name.startswith("qt_"):
            assert re.search(rf"^    property \w+ {name}:", qml_text, re.M), name


@pytest.mark.parametrize("name, args", [("face.frag", []), ("face.vert", ["-b"])])
def test_the_compiled_face_shaders_are_up_to_date(tmp_path, name, args):
    """The .qsb files are what the app loads: they must be built from the sources as they are now."""
    qsb = next((p for p in (Path("/opt/qsbv/lib/python3.12/site-packages/PySide6/qsb"), Path("/opt/qtv/bin/pyside6-qsb"))
                if p.exists()), None) or shutil.which("pyside6-qsb")
    if not qsb:
        pytest.skip("needs Qt's qsb")
    out = tmp_path / f"{name}.qsb"
    subprocess.run([str(qsb), "--qt6", *args, "-o", str(out), str(QML / "shaders" / name)], check=True,
                   capture_output=True, env={"LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin"})
    assert out.read_bytes() == (QML / "shaders" / f"{name}.qsb").read_bytes(), \
        f"rebuild {name}.qsb: qsb --qt6 {' '.join(args)} -o {name}.qsb {name}"


def test_a_face_works_its_sides_out_where_the_whole_matrix_is_known():
    """Each dot on its own, from its interpolated place, drew dashed lines at 125 %. The matrix has the
    face's own place in it only for a shader that brings its own vertex stage."""
    qml_text, vert, frag = [(QML / f).read_text() for f in ("Face.qml", "shaders/face.vert", "shaders/face.frag")]
    assert 'vertexShader: Qt.resolvedUrl("shaders/face.vert.qsb")' in qml_text
    assert "qt_Matrix * vec4(size * 0.5, 0.0, 1.0)" in vert
    assert "floor(sides.xy + 0.5)" in frag and "qt_Matrix[" not in frag


# ---- thin lines -------------------------------------------------------------------------
@pytest.mark.parametrize("scale, dots", [(1, 1), (1.25, 1), (4 / 3, 1), (1.5, 2), (1.75, 2), (2, 2), (3, 3)])
def test_a_thin_line_is_whole_dots_of_the_screen(qml, scale, dots):
    theme = _theme(qml)
    before = theme.property("dpr")
    try:
        theme.setProperty("dpr", scale)
        assert theme.property("hair") * scale == pytest.approx(dots)
    finally:
        theme.setProperty("dpr", before)


def test_every_thin_line_of_the_app_is_a_hairline():
    """At 125 % a Rectangle of 1 px is one dot thick in some places and two in others."""
    assert re.search(r"^HairLine 1\.0 HairLine\.qml$", (QML / "qmldir").read_text(), re.M)
    line = re.compile(r"\bRectangle \{[^{}]*(?<![.\w])(?:width|height): 1(?=[;\s])[^{}]*\}")
    for f in sorted(QML.glob("*.qml")):
        if f.name != "PreviewDesktop.qml":      # the picture of the desktop, drawn at a size of its own
            assert not line.search(f.read_text()), f.name


def test_the_window_knows_its_real_scale(qml):
    """Told by app.py: QML's own Screen.devicePixelRatio says 2 on a screen at 125 %."""
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtGui import QExposeEvent, QRegion, QWindow

    from fedoraglass.gui.app import follow_scale

    class Window(QWindow):
        scale = 1.25

        def devicePixelRatio(self):
            return self.scale

    win = Window()
    unfollow = follow_scale(win)
    assert win.property("dpr") == 1.25
    win.scale = 2.0                             # dragged to another screen
    QCoreApplication.sendEvent(win, QExposeEvent(QRegion()))
    assert win.property("dpr") == 2.0
    unfollow()
    win.scale = 1.0
    QCoreApplication.sendEvent(win, QExposeEvent(QRegion()))
    assert win.property("dpr") == 2.0
    main = (QML.parent / "Main.qml").read_text()
    assert "property real dpr: 1" in main and re.search(r'target: Theme; property: "dpr"; value: win\.dpr', main)


@pytest.mark.parametrize("start, end, under", [
    ((1, 1, 1, 0.92), (0, 0, 0, 0.09), 0.985),          # light: a tile pointed at, then pressed
    ((0, 0, 0, 0.06), (1, 1, 1, 0.92), 0.985),          # light: a Reset pill as the pointer comes
    ((1, 1, 1, 0.12), (0.106, 0.415, 0.796, 1), 0.12),  # dark: a switch turned on
    ((0, 0, 0, 0), (1, 1, 1, 0.5), 0.96),               # light: a window button pointed at
])
def test_a_fill_glides_straight_to_its_next_colour(qml, start, end, under):
    """As plain colours the way from a faint black to a faint white leads through a dark grey: in the light
    style tiles, pills and switches went dark for a moment under the pointer."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QColor
    from PySide6.QtQml import QQmlComponent
    comp = QQmlComponent(qml, QUrl.fromLocalFile(str(QML / "SoftFill.qml")))
    fill = comp.createWithInitialProperties({"fill": QColor.fromRgbF(*start), "glide": 160})
    assert fill is not None, comp.errorString()

    def seen() -> list[float]:
        c = fill.property("color")
        return [v * c.alphaF() + under * (1 - c.alphaF()) for v in (c.redF(), c.greenF(), c.blueF())]

    first = seen()
    assert first == pytest.approx([v * start[3] + under * (1 - start[3]) for v in start[:3]], abs=0.01)
    fill.setProperty("fill", QColor.fromRgbF(*end))
    steps = [first]
    while len(steps) < 100 and fill.property("color") != QColor.fromRgbF(*end):
        _spin(8)
        steps.append(seen())
    last = seen()
    assert last == pytest.approx([v * end[3] + under * (1 - end[3]) for v in end[:3]], abs=0.01)
    for one in range(3):
        way = [s[one] for s in steps]
        up = last[one] >= first[one]
        assert all((b >= a - 0.004) if up else (b <= a + 0.004) for a, b in zip(way, way[1:], strict=False)), way
    assert any(0.1 < (s[0] - first[0]) / (last[0] - first[0]) < 0.9 for s in steps), "it glides, not jumps"


def test_no_fill_of_the_app_glides_as_a_plain_colour():
    for f in sorted(QML.rglob("*.qml")) + [QML.parent / "Main.qml"]:
        text = f.read_text()
        for m in re.finditer(r"Behavior on color\b", text):
            depth, i = 0, m.start()
            while depth < 1:        # the element it belongs to: the first brace still open before it
                i -= 1
                depth += {"{": 1, "}": -1}.get(text[i], 0)
            element = re.search(r"([\w.]+)\s*$", text[:i]).group(1)
            assert element == "Text", f"{f.name}: a {element} glides from colour to colour, use SoftFill"


def test_the_app_draws_every_state_of_a_button_from_the_desktops_table(backend):
    look = backend.uiButtons
    for name in (on + s for on in ("", "on_", "red_") for s in STATES):
        assert set(look[name]) == {"top", "bottom", "light"}, name
    for name in ("edge", "on_edge", "red_edge", "on_off_fg", "ring", "on_ring", "card_edge", "card_light"):
        assert re.fullmatch(r"#[0-9a-f]{8}", look[name]), name
    assert len(look["light_at"]) == 3
    assert list(backend.menuFaces) == list(BUTTON_STYLES)


def test_the_apps_own_buttons_follow_the_style_picked(backend):
    seen = {}
    for style in BUTTON_STYLES:
        backend.buttonStyle = style
        seen[style] = (backend.uiButtons["rest"]["light"], backend.uiButtons["on_rest"]["light"])
    assert len(set(seen.values())) == 3
    assert seen["flat"] == ("#00000000", "#00000000") or all(v.startswith("#00") for v in seen["flat"])


# ---- real glass behind the window --------------------------------------------------------
def test_the_window_is_as_solid_as_other_apps_windows_and_never_too_thin_to_read(backend):
    from fedoraglass.gui.backend import LEAST_PAGE, LEAST_SIDE
    for name in PRESETS:
        backend._saved = apply_preset(Settings(), name)
        backend._rebuild_ui_look()
        veil = backend.windowVeil
        assert veil["side"] >= LEAST_SIDE[backend.uiDark] and veil["page"] >= LEAST_PAGE[backend.uiDark], name
        assert veil["side"] <= veil["page"] <= 1, name


def test_the_painted_backdrop_gives_way_to_real_glass_and_comes_back(qml, backend):
    win = _window(qml)
    try:
        win.show()
        _spin(200)
        veils, backdrop = _find(win, "veils"), _find(win, "backdrop")
        assert backdrop.isVisible() and not veils.isVisible(), "without the extension's glass the window is solid"
        _glass(backend, True)
        _spin(450)
        assert veils.isVisible() and veils.opacity() == 1 and not backdrop.isVisible()
        assert 0 < _theme(qml).property("veilSide").alphaF() < _theme(qml).property("veilPage").alphaF() < 1
        _glass(backend, False)
        _spin(450)
        assert backdrop.isVisible() and backdrop.opacity() == 1 and not veils.isVisible()
    finally:
        win.close()


def test_what_floats_in_the_window_is_solid(qml, backend):
    """The window may be see-through itself: a list, a sheet or a message in it must not be."""
    theme = _theme(qml)
    assert theme.property("sheet").alpha() == 255
    assert theme.property("base").alpha() == 255
    text = (QML / "PopupGlass.qml").read_text()
    assert re.search(r"visible: root\.glassy && Theme\.glass\n\s+radius: root\.radius\n\s+color: Theme\.base", text)


def test_an_open_sheet_dims_the_window_and_not_its_shadow(qml, backend):
    win = _window(qml)
    try:
        win.show()
        _spin(150)
        theme = _theme(qml)
        assert theme.property("windowMargin") == win.property("margin") == 18
        assert theme.property("windowRadius") == win.property("cornerRadius") == 24
        win.setProperty("startSheet", "welcome")
        _spin(400)
        todo, dims = [win.contentItem()], []
        while todo:
            it = todo.pop()
            todo.extend(it.childItems())
            if it.property("radius") == 24 and it.metaObject().className().startswith("QQuickRectangle") and it.width() == win.width() - 36:
                c = it.property("color")
                if 0 < c.alphaF() < 0.6 and it.isVisible() and c.lightnessF() < 0.3:
                    dims.append(it)
        assert dims and all(d.mapToScene(d.boundingRect().topLeft()).x() == 18 for d in dims)
    finally:
        win.close()


# ---- picking the style ---------------------------------------------------------------------
def test_the_glass_page_has_a_card_for_the_button_style(qml, backend):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    backend.buttonStyle = "soft"
    win = _window(qml)
    try:
        win.setProperty("page", "glass")
        win.show()
        win.requestActivate()
        _spin(300)
        tiles = {s: _find(win, "buttonStyle_" + s) for s in BUTTON_STYLES}
        assert all(tiles.values())
        assert [s for s in BUTTON_STYLES if tiles[s].property("selected")] == ["soft"]
        for style in ("shiny", "flat", "soft"):
            tiles[style].clicked.emit()
            _spin(40)
            assert backend.buttonStyle == style
            assert [s for s in BUTTON_STYLES if tiles[s].property("selected")] == [style]
        # One Tab stop for the three: the arrows walk them, Space picks.
        tiles["soft"].forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(win, Qt.Key_Right)
        _spin(40)
        assert win.activeFocusItem() == tiles["shiny"]
        QTest.keyClick(win, Qt.Key_Space)
        _spin(40)
        assert backend.buttonStyle == "shiny"
        assert backend.dirty
    finally:
        win.close()


def test_the_preview_shows_the_menu_whose_buttons_change(qml, backend):
    win = _window(qml)
    try:
        win.setProperty("page", "glass")
        win.show()
        _spin(250)
        preview = _find(win, "preview")
        preview.setProperty("scene", "desktop")
        _find(win, "buttonStyle_flat").clicked.emit()
        _spin(40)
        assert preview.property("scene") == "quicksettings"
    finally:
        win.close()


# ---- small things that must stay readable ----------------------------------------------------
def test_the_check_on_a_colour_stands_out(qml):
    """White on GNOME's yellow could hardly be seen: from there on the check is dark."""
    from PySide6.QtCore import QByteArray, QUrl
    from PySide6.QtQml import QQmlComponent

    from fedoraglass.color import Color
    from fedoraglass.settings import GNOME_ACCENTS
    src = QByteArray(b"import FedoraGlass\nSwatch { selected: true }")
    comp = QQmlComponent(qml)
    comp.setData(src, QUrl())
    sw = comp.create()
    assert sw is not None, comp.errorString()
    for name, hexa in GNOME_ACCENTS.items():
        sw.setProperty("swatch", hexa)
        ink = Color.hex("#1a1b20") if sw.property("_bright") > 0.29 else Color.hex("#ffffff")
        assert ink.contrast(Color.hex(hexa)) >= 3.2, name


def test_file_names_are_in_a_fixed_width_font_everywhere(qml, backend):
    from PySide6.QtGui import QFont, QFontDatabase, QFontInfo
    fam = backend.monoFont
    assert _theme(qml).property("mono") == fam
    if QFontInfo(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)).fixedPitch():
        assert fam == "Adwaita Mono" or QFontInfo(QFont(fam)).fixedPitch()


def test_nothing_in_a_card_moves_when_its_reset_pill_comes_up(qml, backend):
    """The pill is taller than the title: it once pushed the rows of the card down by some pixels, under
    the pointer that had just clicked one of them."""
    from PySide6.QtCore import QPointF
    backend.buttonStyle = "soft"
    win = _window(qml)
    try:
        win.setProperty("page", "glass")
        win.show()
        _spin(300)
        tile = _find(win, "buttonStyle_flat")
        before = None
        while before != tile.mapToScene(QPointF(0, 0)).y():     # the page glides in
            before = tile.mapToScene(QPointF(0, 0)).y()
            _spin(80)
        backend.buttonStyle = "flat"
        _spin(80)
        assert "button_style" in backend.changedFromDefault
        assert tile.mapToScene(QPointF(0, 0)).y() == before
    finally:
        win.close()


def _texts(item) -> list:
    """Every text drawn inside an item."""
    out, todo = [], [item]
    while todo:
        it = todo.pop()
        if it.inherits("QQuickText") and it.property("text") and it.isVisible():
            out.append(it)
        todo.extend(it.childItems())
    return out


def _drawn_size(text) -> float:
    """The size a Text is drawn at, after it shrank to fit."""
    from PySide6.QtQml import QQmlExpression, qmlContext
    value = QQmlExpression(qmlContext(text), text, "fontInfo.pixelSize").evaluate()
    return value[0] if isinstance(value, tuple) else value


@pytest.mark.parametrize("width", [900, 1100, 1500])
def test_the_names_in_a_row_of_tiles_are_all_one_size(qml, backend, width):
    """In the smallest window "Balanced" and "Window glass" alone had shrunk to fit their tiles, next to
    names in the full size."""
    win = _window(qml)
    try:
        win.setProperty("width", max(width, int(win.property("minimumWidth"))))
        win.show()
        _spin(300)
        looks = [t for t in _find(win, "presetRow").childItems() if t.property("shownName")]
        assert len(looks) == len(backend.presets)
        names = [t for tile in looks for t in _texts(tile) if t.property("text") == tile.property("shownName")]
        assert len(names) == len(looks)
        assert len({_drawn_size(t) for t in names}) == 1
        assert not any(t.property("truncated") for t in names)
        tiles = [_find(win, n) for n in ("tileWindows", "tileMotion", "tileLock", "tilePointer")]
        titles = [t for tile in tiles for t in _texts(tile) if t.property("text") == tile.property("shownTitle")]
        assert len(titles) == len(tiles)
        assert len({_drawn_size(t) for t in titles}) == 1
        assert not any(t.property("truncated") for t in titles)
    finally:
        win.close()


def test_with_reduce_animation_on_the_window_changes_at_once(qml, backend, monkeypatch):
    """GNOME's Reduce animation stilled the desktop and other apps, but not this window."""
    theme = _theme(qml)
    assert (theme.property("fast"), theme.property("normal"), theme.property("slow")) == (150, 200, 250)
    monkeypatch.setitem(backend._motion_state, "animations", False)
    backend.targetsChanged.emit()
    try:
        assert not (theme.property("fast") or theme.property("normal") or theme.property("slow"))
    finally:
        monkeypatch.undo()
        backend.targetsChanged.emit()
    # And no movement has a length of its own, but for what is played on purpose and the busy spinner.
    allowed = {"Spinner.qml", "PreviewDesktop.qml", "LockPage.qml"}
    own = {p.name for p in QML.parent.rglob("*.qml") if re.search(r"(?<!Pause)Animation[^{}]*\{[^{}]*duration: \d", p.read_text())}
    assert own <= allowed


def test_a_long_results_list_ends_in_the_middle_of_a_row(qml, backend):
    """It ended wherever its height ran out: at worst with a sliver of the next row under a divider."""
    win = _window(qml)
    try:
        win.show()
        _spin(100)
        sheet = _find(win, "resultsSheet")
        few = [{"id": f"t{i}", "name": f"Part {i}", "status": "applied", "messages": []} for i in range(3)]
        many = [{"id": f"t{i}", "name": f"Part {i}", "status": "applied", "messages": []} for i in range(30)]
        for rows in (few, many):
            sheet.setProperty("results", rows)
            sheet.metaObject().invokeMethod(sheet, "open")
            _spin(500)
            flick = _find(win, "resultsList")
            inside = [r for r in flick.property("contentItem").childItems()[0].childItems() if r.isVisible() and r.height() > 0]
            assert len(inside) == len(rows)
            end = flick.height()
            if rows is few:
                assert end == flick.property("contentHeight")
                assert all(r.opacity() == 1 for r in inside)
            else:
                assert any(abs(end - (r.y() + r.height() / 2)) < 0.01 for r in inside)
                whole = [r for r in inside if r.y() + r.height() <= end]
                assert len(whole) >= 4 and all(r.opacity() == 1 for r in whole)
                cut = next(r for r in inside if r.y() < end < r.y() + r.height())
                assert 0.3 < cut.opacity() < 0.4
            sheet.metaObject().invokeMethod(sheet, "close")
            _spin(300)
    finally:
        win.close()


@pytest.mark.parametrize("size", [(1316, 856), (1200, 780), (1000, 700), (1640, 1040)])
def test_the_close_up_never_cuts_through_a_name(qml, backend, monkeypatch, size):
    """The view starts wherever its height put it, and cut "Videos  Public  Templates" in half."""
    from PySide6.QtCore import QPointF
    monkeypatch.setattr(backend, "_has_dtp", True)
    backend.targetsChanged.emit()
    win = _window(qml)
    try:
        win.setWidth(size[0])
        win.setHeight(size[1])
        win.show()
        for page in ("home", "glass"):
            win.setProperty("page", page)
            _spin(900)
            view = _find(win, "previewViewport")
            assert not _find(win, "preview").property("topBar")
            checked = 0
            for t in _texts(view):
                if len(t.property("text")) < 3:
                    continue        # the letter in an app's icon
                top = t.mapToItem(view, QPointF(0, 0)).y()
                high = t.mapToItem(view, QPointF(0, t.height())).y() - top
                assert not top + 0.15 * high < 0 < top + 0.85 * high, f"{page}: {t.property('text')!r} at {top:.1f}"
                checked += top < 0
            if size == (1316, 856):
                assert checked >= 5, page       # some lie above the view: it is a close-up
    finally:
        win.close()


def test_both_columns_of_home_end_on_one_line(qml, backend):
    """They ended a few px apart, which read as a mistake; where they differ by much, each keeps its own."""
    from PySide6.QtCore import QPointF
    apart = {}
    for height in (820, 840, 856, 868, 880, 1100):
        win = _window(qml)
        try:
            win.setWidth(1316)
            win.setHeight(height)
            win.show()
            _spin(300)
            page = _find(win, "homePage")
            left = _find(win, "homeScroller").property("contentItem").childItems()[0]
            apart[height] = left.mapToItem(page, QPointF(0, left.height())).y() - page.property("sideHeight")
        finally:
            win.close()
    assert all(abs(d) <= 0.5 or d >= 32 or d <= -6 for d in apart.values()), apart
    assert sum(abs(d) <= 0.5 for d in apart.values()) >= 2, apart


@pytest.mark.parametrize("high", [150, 175, 200, 235, 270, 310, 350])
def test_a_low_preview_cuts_no_name_and_does_not_shrink(qml, backend, monkeypatch, high):
    """The strip a small window leaves for the preview: in German and three more languages it showed the
    whole start menu at half the size, or no close-up at all."""
    from PySide6.QtCore import QPointF
    from PySide6.QtQml import QQmlComponent
    monkeypatch.setattr(backend, "_has_dtp", True)
    backend.targetsChanged.emit()
    comp = QQmlComponent(qml)
    comp.setData(b"import QtQuick\nimport FedoraGlass\nWindow { width: 520; height: 460; visible: true\n"
                 b"PreviewPane { objectName: 'pane'; width: 374 } }", "")
    win = comp.create()
    assert win is not None, comp.errorString()
    try:
        pane = _find(win, "pane")
        pane.setProperty("height", high + 44)
        _spin(900)
        assert pane.property("zoomed") and pane.property("closeScale") >= 0.85 * pane.property("nearScale")
        view = _find(win, "previewViewport")
        assert view.height() == pytest.approx(high)
        for t in _texts(view):
            if len(t.property("text")) > 2:
                top = t.mapToItem(view, QPointF(0, 0)).y()
                tall = t.mapToItem(view, QPointF(0, t.height())).y() - top
                assert not top + 0.15 * tall < 0 < top + 0.85 * tall, f"{t.property('text')!r} at {top:.1f}"
    finally:
        win.close()


def test_the_glass_at_the_previews_edge_has_something_behind_it():
    """A pane reads its pad beyond itself. Past the screen's edge there was nothing, so a light menu
    beside it had a dark, see-through strip."""
    pad = int(re.search(r"property real pad: (\d+)", (QML / "GlassSurface.qml").read_text()).group(1))
    src = (QML / "PreviewDesktop.qml").read_text()
    wall = src[src.index("id: wall\n"):]
    assert int(re.search(r"anchors\.margins: -(\d+)", wall).group(1)) >= pad
    assert not re.search(r"ShellGlass \{[^}]*?\n\s+pad: ", src), "a pane that reads further needs a wider wallpaper"


def test_the_big_tables_are_read_once_and_not_by_every_button():
    """The buttons' table and the look's colours come over from Python as a whole at each read. Read by
    each of the preview's buttons, one step of the glass slider took 46 ms instead of 6."""
    for p in QML.glob("*.qml"):
        for line in re.sub(r"//.*", "", p.read_text()).splitlines():
            if re.search(r"Backend\.(menuFaces|tokens)\b", line):
                assert re.match(r"    readonly property \w+ \w+: | +t: Backend\.tokens$", line), \
                    f"{p.name}: read it in a property of the file's own item: {line.strip()}"


def _sheet(win, name, **props):
    sheet = win.findChild(object, name)
    for key, value in props.items():
        sheet.setProperty(key, value)
    sheet.metaObject().invokeMethod(sheet, "open")
    _spin(400)
    return sheet


def test_see_changes_names_what_the_footer_speaks_of(qml, backend, monkeypatch):
    """The footer said "Unapplied changes" or "Discord can have your look too", and the list behind it
    said that nothing had changed."""
    monkeypatch.setattr(backend, "_other_stale", True)
    monkeypatch.setattr(backend, "_new_apps", ["Discord", "Obsidian"])
    win = _window(qml)
    try:
        win.show()
        sheet = _sheet(win, "changesSheet")
        rows = sheet.property("changes").toVariant()
        assert [(r["page"], r["label"]) for r in rows if r["key"].startswith(("other_", "new_app"))] == [
            ("home", "Day and night looks: bring them up to date"),
            ("apps", "Discord: give it your look"), ("apps", "Obsidian: give it your look")]
        assert sheet.property("subtitle") == f"{len(rows)} changes not applied yet. Click one to go to it."
        assert not sheet.property("detailsOpen")
        assert _find(win, "dayNight") is not None, "the place the first one leads to"
        sheet.close()
    finally:
        win.close()


def test_going_back_is_not_offered_once_something_was_changed(qml, backend, monkeypatch):
    from dataclasses import replace

    from fedoraglass.settings import Previous
    monkeypatch.setattr(backend, "_previous", Previous(Settings(), 1.0, False))
    monkeypatch.setattr(backend, "_apply_changed_look", True)
    backend.previousChanged.emit()
    win = _window(qml)
    try:
        win.show()
        sheet = _sheet(win, "resultsSheet", results=[{"id": "gtk4", "name": "GTK 4", "status": "applied", "message": ""}])
        back = _find(win, "resultsGoBack")
        assert back.property("visible")
        backend._s = replace(backend._s, frost=0.91)
        backend._changed()
        _spin(50)
        assert not back.property("visible"), "it would drop the change made while Apply ran"
        sheet.close()
    finally:
        win.close()


def test_the_counts_on_the_results_sheet_wrap_instead_of_leaving_it(qml, backend):
    results = [{"id": f"{st}{i}", "name": "Part", "status": st, "message": ""}
               for st in ("applied", "info", "skipped", "reverted", "failed") for i in range(1 if st == "info" else 12)]
    win = _window(qml)
    try:
        win.show()
        sheet = _sheet(win, "resultsSheet", results=results)
        chips = _find(win, "resultChips")
        pills = [c for c in chips.childItems() if c.width() > 0]
        words = sorted(t.property("text") for c in pills for t in _texts(c))
        assert words == ["1 note", "12 applied", "12 failed", "12 restored", "12 skipped"]
        chips.setWidth(200)             # as in a language with longer words
        for _ in range(40):             # laid out with the next frame, which a busy machine draws late
            _spin(50)
            if len({c.y() for c in pills}) > 1:
                break
        assert all(c.x() + c.width() <= 200.5 for c in pills) and len({c.y() for c in pills}) > 1
        sheet.close()
    finally:
        win.close()


@pytest.mark.parametrize("size", [(1036, 636), (1316, 856), (1500, 1150)])
def test_the_shade_for_more_below_only_shows_with_more_below(qml, backend, size):
    win = _window(qml)
    try:
        win.setWidth(size[0])
        win.setHeight(size[1])
        win.show()
        for page in ("home", "glass", "windows", "lock"):
            win.setProperty("page", page)
            _spin(300)
            flick, shade = _find(win, page + "Scroller"), _find(win, page + "MoreBelow")
            column = flick.property("contentItem").childItems()[0]
            assert shade.property("visible") is (column.height() - flick.height() > 2), page
            if shade.property("visible"):
                flick.setProperty("contentY", column.height() - flick.height())
                _spin(50)
                assert not shade.property("visible"), page
    finally:
        win.close()


def test_a_paragraph_does_not_end_in_one_short_word(qml):
    tidy = _theme(qml).tidy
    assert tidy("Glass is paused from Quick Settings until you log in again.").endswith("log in\u00a0again.")
    assert tidy("Up to date") == "Up to date"                               # one line, whatever happens
    assert tidy("Fehler in den Benachrichtigungseinstellungen beheben").endswith("n beheben"), "too long to keep together"
    assert tidy("") == ""


def test_the_first_card_on_lock_and_login_starts_as_low_as_on_every_page(qml, backend):
    from dataclasses import replace

    from PySide6.QtCore import QPointF
    backend._s = replace(backend._s, lock_blur=backend._s.lock_blur + 7)
    backend._changed()
    win = _window(qml)
    try:
        win.show()
        win.setProperty("page", "lock")
        _spin(400)
        title = _find(win, "lockGlassReset")
        page = _find(win, "lockScroller").property("contentItem")
        words = next(t for t in _texts(title) if t.property("text") == "Lock screen")
        other = next(t for t in _texts(page) if t.property("text") == "Under the clock")
        card = lambda t: min((p for p in _parents(t) if p.metaObject().className().startswith("Card")),   # noqa: E731
                             key=lambda p: p.height())
        assert title.property("visible")
        first, second = (t.mapToItem(card(t), QPointF(0, 0)).y() for t in (words, other))
        assert first == pytest.approx(second, abs=0.5)
    finally:
        win.close()


def _parents(item):
    while (item := item.parentItem()) is not None:
        yield item
