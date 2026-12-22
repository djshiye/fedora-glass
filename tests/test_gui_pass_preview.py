"""The settings app's live preview shows what Apply gives (PreviewDesktop.qml, GlassSurface.qml,
LockPreview.qml): colour bleed as on the desktop, dates and times in the app's language, and
the same blur for each part as the extension draws."""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6.QtGui")
from PySide6.QtQuick import QQuickWindow  # noqa: E402,F401 - the window comes back as a QQuickWindow

from fedoraglass import palette  # noqa: E402
from fedoraglass.render import glass as render_glass  # noqa: E402
from fedoraglass.settings import Settings  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _component(qml, source: bytes, name: str):
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent

    from fedoraglass.gui import app as gui_app
    comp = QQmlComponent(qml)
    comp.setData(source, QUrl.fromLocalFile(str(Path(gui_app.QML_DIR) / name)))
    assert comp.status() == QQmlComponent.Status.Ready, comp.errorString()
    obj = comp.create()
    assert obj is not None, comp.errorString()
    _keep.append(comp)      # what it made lives only as long as its component
    return obj


_keep: list = []


def _settle(ms: int = 300) -> None:
    from PySide6.QtCore import QCoreApplication, QElapsedTimer
    t = QElapsedTimer()
    t.start()
    while t.elapsed() < ms:
        QCoreApplication.processEvents()


# ---- colour bleed ---------------------------------------------------------------------------

# The glass is a shader, which Qt's offscreen platform never draws (it renders in software):
# this draws it on a virtual X display, with Mesa's software OpenGL, as the screenshots do.
DRAW = r"""
import sys
from PySide6.QtCore import Property, QObject, QTimer, QUrl
from PySide6.QtGui import QColor, QGuiApplication
# A process of its own, so its one registration does not touch the test run's (test_qml_fixture.py).
from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterSingletonInstance as register_singleton
from PySide6.QtQuick import QSGRendererInterface


class Ui(QObject):     # what Theme reads from the app
    uiDark = Property(bool, lambda self: True, constant=True)
    uiAccent = Property(QColor, lambda self: QColor("#3584e4"), constant=True)
    uiAccentFg = Property(QColor, lambda self: QColor("white"), constant=True)


app = QGuiApplication([])
ui = Ui()
register_singleton(Ui, "FedoraGlass.Core", 1, 0, "Backend", ui)
engine = QQmlApplicationEngine()
engine.addImportPath(sys.argv[1])
engine.loadData(sys.argv[2].encode(), QUrl.fromLocalFile(sys.argv[1] + "/draw-test.qml"))
win = engine.rootObjects()[0]
def grab():
    if win.rendererInterface().graphicsApi() == QSGRendererInterface.GraphicsApi.Software:
        print("software")
    else:
        img = win.grabWindow()
        print(" ".join(img.pixelColor(int(x), int(y)).name() for x, y in
                       (p.split(",") for p in sys.argv[3:])))
    app.quit()
QTimer.singleShot(1500, grab)
app.exec()
"""


def _draw(source: str, *points: tuple[int, int]) -> list[str]:
    """The colours at `points` of a window drawn from `source`, with real shaders."""
    if not shutil.which("xvfb-run"):
        pytest.skip("needs xvfb-run to draw the glass shader")
    from fedoraglass.gui import app as gui_app
    env = {k: v for k, v in os.environ.items() if not k.startswith(("QT_", "DISPLAY", "WAYLAND"))}
    env.update(QT_QPA_PLATFORM="xcb", LIBGL_ALWAYS_SOFTWARE="1")
    out = subprocess.run(["xvfb-run", "-a", sys.executable, "-c", DRAW, str(gui_app.QML_DIR), source,
                          *(f"{x},{y}" for x, y in points)],
                         capture_output=True, text=True, timeout=90, env=env, cwd=ROOT)
    last = out.stdout.strip().splitlines()[-1:] or [""]
    if last[0] == "software" or out.returncode:
        pytest.skip(f"no OpenGL to draw the glass shader: {out.stderr.strip()[-300:]}")
    return last[0].split()


def test_an_accent_button_on_bleeding_glass_keeps_its_own_colour():
    """On the desktop the light a menu's content casts lies under the content (glass.js draws
    it below the theme's veil and the items): a Quick Settings toggle stays the accent blue,
    not a glowing cyan. Beside it, the glass still catches its light."""
    source = """
import QtQuick
import QtQuick.Window
import FedoraGlass
Window {
    width: 240; height: 160; visible: true; color: "black"
    Item {
        anchors.fill: parent
        Rectangle { id: back; anchors.fill: parent; color: "#202028" }
        GlassSurface {
            x: 20; y: 20; width: 200; height: 120
            radius: 16
            backdrop: back
            bleed: BLEED
            Rectangle { x: 50; y: 30; width: 100; height: 60; radius: 12; color: "#3584e4" }
        }
    }
}
"""
    centre, beside = _draw(source.replace("BLEED", "1"), (120, 80), (64, 80))
    assert centre == "#3584e4"
    _, plain = _draw(source.replace("BLEED", "0"), (120, 80), (64, 80))
    assert beside != plain      # the bleed still lights the glass around the button


@pytest.fixture
def preview(qml):
    pv = _component(qml, b"""
import QtQuick
import FedoraGlass
import FedoraGlass.Core
PreviewDesktop {
    width: 960; height: 540
    t: Backend.tokens
    dock: [{ id: "org.gnome.Nautilus.desktop", name: "Files", icon: "", running: true }]
    readonly property var be: Backend
}
""", "preview-test.qml")
    yield pv
    pv.deleteLater()


def _items(root):
    todo, out = [root], []
    while todo:
        it = todo.pop()
        out.append(it)
        todo.extend(it.childItems())
    return out


def test_only_glass_with_app_icons_is_lit_in_the_preview(preview):
    """As on the desktop (render/glass.py ICON_PARTS): app icons light up the taskbar, GNOME's
    dash and the start menu. Quick Settings, the calendar and app windows keep to themselves."""
    looks = preview.property("be").property("tokens")["looks"]
    assert looks["arcmenu"]["bleed"] > 0.4 and looks["panel"]["bleed"] > 0.3
    lit: dict[str, set] = {}
    s = preview.property("s")
    for it in _items(preview):
        # The close-up of an edge (drawn at full size) has no icons on it, so no light.
        closeUp = it.property("deskScale") == 1 and s != 1
        if it.property("rimOnTop") is not None and not closeUp:
            lit.setdefault(it.property("part"), set()).add(it.property("bleed"))
        elif closeUp:
            assert it.property("bleed") == 0
    panel, menu = looks["panel"]["bleed"], looks["arcmenu"]["bleed"]
    # "overview" is the dash in it (panels.js).
    assert {part: light for part, light in lit.items() if light != {0}} == {"panel": {panel}, "arcmenu": {menu}, "overview": {panel}}
    assert {"quicksettings", "calendar", "windows", "terminal"} <= set(lit), "there, and dark"


# ---- the Shell's look (glass.js) ---------------------------------------------------------------

def _shell_dark_glass_over_white(haze: float, ceiling: float, rim: float, veil: tuple) -> list[float]:
    """glass.js on dark glass over a plain white backdrop, at the middle of a pane: the smoke,
    the sheen, the ceiling (the area around is white too), then the theme's veil over it."""
    col = [1.0 * (1 - haze) + g * haze for g in (0.157, 0.157, 0.165)]
    t = (0 + 0.4) / 1.5                                   # smoothstep(-0.4, 1.1, 0)
    col = [min(1.0, c + 0.07 * rim * t * t * (3 - 2 * t)) for c in col]
    cy = ceiling * (0.7 + 0.3 * 0.5)                      # the far side's fall-off, at the middle
    knee = 0.6 * cy
    yp = sum(w * c ** 2.2 for w, c in zip((0.2126, 0.7152, 0.0722), col))
    if yp > knee:
        room = cy - knee
        yc = knee + room * (1 - math.exp(-(yp - knee) / room))
        col = [c * (yc / yp) ** (1 / 2.2) for c in col]
    r, g, b, a = veil
    return [v * a + c * (1 - a) for v, c in zip((r, g, b), col)]


def test_dark_glass_over_a_white_wallpaper_is_the_desktops_calm_smoke():
    """Over a bright wallpaper the preview's dark glass is the smoke the desktop draws after
    Apply (haze, then the brightness ceiling, under the theme's thin veil), not a light grey
    about twice as bright: the preview ran without either up to 1.7.12."""
    t = palette.build(Settings(), dark=True)
    look = render_glass.preview_looks(t)["panel"]
    veil = tuple(look["veil"])
    source = f"""
import QtQuick
import QtQuick.Window
import FedoraGlass
Window {{
    width: 240; height: 160; visible: true; color: "black"
    Item {{
        anchors.fill: parent
        Rectangle {{ id: back; anchors.fill: parent; color: "white" }}
        GlassSurface {{
            x: 20; y: 20; width: 200; height: 120
            radius: 16
            backdrop: back
            iceScale: 0.5
            refraction: 13; bezel: 8
            tint: Qt.rgba({veil[0]}, {veil[1]}, {veil[2]}, {veil[3]})
            glare: {look["highlight"]}; rimStrength: {look["rim"]}; lensShare: 1
            haze: {look["haze"]}; ceiling: {look["ceiling"]}
        }}
    }}
}}
"""
    (got,) = _draw(source, (120, 80))
    want = _shell_dark_glass_over_white(look["haze"], look["ceiling"], look["rim"], veil)
    rgb = [int(got[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    assert rgb == pytest.approx(want, abs=3 / 255), (got, [round(w * 255) for w in want])


def test_the_preview_takes_each_parts_look_from_the_desktops_numbers(preview):
    """The panel's glass gets the extension's own numbers (render/glass.py preview_looks): its
    reflections as strong as its glare, the panel's lens, the smoke and ceiling of dark glass,
    and the theme's thin veil over it. Behind app windows the lens is a window's."""
    be = preview.property("be")
    be.setProperty("previewDark", True)
    _settle()
    t = be.property("tokens")
    look = t["looks"]["panel"]
    panel = next(it for it in _items(preview) if it.objectName() == "liquidPanel")
    if not panel.property("glass"):
        pytest.skip("no panel glass in this test's setup")
    assert panel.property("glare") == pytest.approx(t["parts"]["panel"]["glare"])
    assert panel.property("rimStrength") == pytest.approx(look["rim"])
    assert panel.property("lensShare") == 1
    assert panel.property("haze") == pytest.approx(look["haze"]) and panel.property("ceiling") == pytest.approx(look["ceiling"])
    assert panel.property("tint").alphaF() == pytest.approx(look["veil"][3], abs=0.01)
    windows = [it for it in _items(preview) if it.property("rimOnTop")]
    assert windows and all(w.property("lensShare") == 0 for w in windows)


# ---- dates and times ------------------------------------------------------------------------

@pytest.fixture
def speaking(qml):
    """Run a test with a session locale and the app's language, as app.py sets them."""
    from PySide6.QtCore import QLocale
    before = QLocale()

    def set_(session: str, app_language: str):
        QLocale.setDefault(QLocale(session))
        qml.setUiLanguage(app_language)
    yield set_
    QLocale.setDefault(before)
    qml.setUiLanguage("")


def _texts(qml, kind: str, **props) -> list[str]:
    """The visible texts of a preview at Saturday 28 November 2026, 14:06."""
    extra = "".join(f"; {k}: {v!r}".replace("'", '"') for k, v in props.items())
    obj = _component(qml, f"""
import QtQuick
import FedoraGlass
import FedoraGlass.Core
{kind} {{ width: 960; height: 540; now: new Date(2026, 10, 28, 14, 6){extra} }}
""".encode(), f"{kind}-test.qml")
    try:
        texts = [it.property("text") for it in _items(obj) if it.isVisible() and _is_text(it)]
        if kind == "PreviewDesktop":
            texts.append(obj.property("clock"))
        return [t for t in texts if t]
    finally:
        obj.deleteLater()


def _is_text(item) -> bool:
    mo = item.metaObject()
    while mo is not None:
        if mo.className() == "QQuickText":
            return True
        mo = mo.superClass()
    return False


@pytest.mark.parametrize("kind", ["PreviewDesktop", "LockPreview"])
def test_the_previews_speak_german_with_a_24_hour_clock(qml, speaking, kind):
    speaking("de_DE", "de")
    texts = _texts(qml, kind, **({"scene": "calendar"} if kind == "PreviewDesktop" else {}))
    joined = " | ".join(texts)
    assert "Samstag" in joined and "November" in joined, joined
    assert "14:06" in joined, joined
    assert "Saturday" not in joined and "Nov 28" not in joined and "PM" not in joined, joined


def test_the_preview_follows_the_apps_language_also_when_the_session_is_english(qml, speaking):
    """--lang de (or a German LANGUAGE over an English LANG) shows German dates, with the
    session's own 12- or 24-hour clock."""
    speaking("en_US", "de")
    texts = _texts(qml, "PreviewDesktop", scene="calendar")
    joined = " | ".join(texts)
    assert "Samstag" in joined and "28. November 2026" in joined, joined
    assert texts[-1] == "28. Nov.  2:06 PM"


def test_an_american_session_gets_the_12_hour_clock_in_both_previews(qml, speaking):
    speaking("en_US", "en")
    assert _texts(qml, "PreviewDesktop")[-1] == "Nov 28  2:06 PM"
    lock = _texts(qml, "LockPreview")
    assert "2:06" in lock and "14:06" not in lock, lock      # GNOME's lock clock: no AM/PM
    assert "Saturday, November 28" in lock, lock


def test_both_previews_show_the_same_time(qml, speaking):
    import re
    for session, lang in (("de_DE", "de"), ("en_US", "en"), ("fr_FR", "fr"), ("C", "en")):
        speaking(session, lang)
        desk = re.search(r"\d{1,2}:\d\d", _texts(qml, "PreviewDesktop")[-1]).group()
        lock = [t for t in _texts(qml, "LockPreview") if re.fullmatch(r"\d{1,2}:\d\d", t)]
        assert lock == [desk], (session, desk, lock)


# ---- the user's name on the lock screen -------------------------------------------------------

@pytest.mark.parametrize("full, shown", [("Dino", "Dino"), ("", "max"), ("Maximilian Alexander von Hohenstein-Wittelsbach", "max")])
def test_the_lock_preview_shows_the_name_that_gnome_shows(qml, monkeypatch, full, shown):
    """Under the picture GNOME puts the login name where the full one has no room (and where there
    is none). The preview cut the full one off with dots."""
    import pwd
    monkeypatch.setenv("LOGNAME", "max")
    monkeypatch.setattr(pwd, "getpwuid", lambda uid: type("P", (), {"pw_gecos": full, "pw_name": "max"})())
    texts = _texts(qml, "LockPreview", mode="prompt")
    assert shown in texts and (shown == full or not full or full not in texts), texts


# ---- blur per part --------------------------------------------------------------------------

def test_the_preview_blurs_as_wide_as_the_desktop(preview):
    """On the desktop a blur of radius r is a Gaussian of sigma r / 2 (Clutter); Qt's MultiEffect
    given r blurs with a sigma of r / 4 to r / 3, so the preview's glass looked clearer than
    Apply gave. The desktop's glass in the preview and the look tiles (LookGlass) ask Qt for
    the amount measured to reach r / 2 (GlassSurface._qtSigma); the app's own pop-ups don't."""
    panes = [it for it in _items(preview) if it.property("desktopBlur") is True]
    assert {it.property("part") for it in panes} >= {"panel", "quicksettings", "windows"}
    for it in panes:
        r = it.property("blurRadius")
        if r >= 4:
            assert 1.8 * r < it.property("_qtBlur") < 3.2 * r, (it.property("part"), r, it.property("_qtBlur"))
    qml = ROOT / "fedoraglass/gui/qml/FedoraGlass"
    on = [f.name for f in qml.glob("*.qml") if "desktopBlur: true" in f.read_text()]
    assert on == ["LookGlass.qml"]
    import itertools
    import re
    measured = (qml / "GlassSurface.qml").read_text().split("_qtSigma:")[1].split("function")[0]
    table = [(float(a), float(b)) for a, b in re.findall(r"\[(\d+), ([\d.]+)\]", measured)]
    # More blur asked of Qt always gives a wider blur, or the amount for a sigma isn't one.
    assert len(table) > 10 and all(a[0] < b[0] and a[1] < b[1] for a, b in itertools.pairwise(table))



def test_the_preview_blurs_each_part_as_much_as_the_desktop_does(preview):
    """The extension blurs behind the panel with 0.35 of the part's frost and behind the menus
    with 1.2 of it (render/glass.py FROST_SCALE): at Frosted the preview showed a milky panel
    that Apply then made much clearer."""
    from fedoraglass.render import glass
    b = preview.property("be")
    frost = b.property("frost")
    try:
        b.setProperty("frost", 1.0)
        _settle(50)
        parts = b.property("tokens")["parts"]
        s = preview.property("s")
        shown = {}
        seen = []
        for it in _items(preview):
            name = it.property("part")
            if isinstance(name, str) and name in glass.FROST_SCALE and it.property("blurRadius") is not None:
                # In desktop px: a pane is drawn at the preview's size, the close-up of an edge at full size.
                size = it.property("deskScale")
                assert size in (pytest.approx(s), 1), (name, size)
                seen.append((name, it.property("blurRadius") / size))
                shown.setdefault(name, seen[-1][1])
        assert set(shown) == set(glass.FROST_SCALE), shown
        for name, got in seen:
            want = round(parts[name]["blur"] * glass.FROST_SCALE[name])
            assert got == pytest.approx(want), (name, got, want)
        assert shown["panel"] < shown["quicksettings"] / 2
    finally:
        b.setProperty("frost", frost)


def test_the_previews_blur_factors_are_the_desktops(preview):
    from fedoraglass.render import glass
    scale = preview.property("frostScale")
    scale = scale.toVariant() if hasattr(scale, "toVariant") else scale
    assert scale == glass.FROST_SCALE
