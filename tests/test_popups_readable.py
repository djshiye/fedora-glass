"""Pop-ups that GNOME and Dash to Panel only draw for a dark desktop: the names in Alt+Tab and in
the list of an app's windows, the title of a taskbar preview, the screenshot panel. Up to 1.7.20
they kept white or pale grey words, and a white shutter, on light glass. And those that come up so
rarely that nobody looked: "is not responding", the words offered while typing Japanese, the empty
check box of a question. The overview has a file of its own (test_overview_readable.py)."""
from __future__ import annotations

import re

import pytest

from fedoraglass import palette
from fedoraglass.color import Color
from fedoraglass.palette import CHECK_LINE, CHECK_LINE_HOVER
from fedoraglass.render import gtk3, gtk4, kvantum, shell
from fedoraglass.settings import Settings

both = pytest.mark.parametrize("dark", [True, False], ids=["dark", "light"])


def rules(t) -> dict[str, dict[str, str]]:
    """The theme as {selector: {property: value}}; a later rule wins, as in St."""
    out: dict[str, dict[str, str]] = {}
    css = re.sub(r"/\*.*?\*/", "", shell.render_css(t), flags=re.S)
    for names, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        for name in names.split(","):
            props = dict(re.findall(r"([\w-]+):\s*([^;]+?)(?:\s*!important)?\s*;", body))
            out.setdefault(" ".join(name.split()), {}).update(props)
    return out


def paint(css: str) -> Color:
    n = [float(v) for v in re.findall(r"[\d.]+", css)]
    return Color(*(v / 255 for v in n[:3]), n[3] if len(n) > 3 else 1.0)


def on(ground: Color, *layers: str) -> Color:
    for css in layers:
        c = paint(css)
        ground = ground.mix(c.with_alpha(1.0), c.a)
    return ground


@pytest.fixture
def look(dark):
    t = palette.build(Settings(), dark=dark)
    return t, rules(t), t.popover.with_alpha(1.0)


@both
def test_every_name_in_alt_tab_can_be_read(look):
    t, css, glass = look
    # GNOME gives an item its own white, in each of these states: each needs our colour.
    for state in ("", ":hover", ":focus", ":active"):
        rule = css[f".switcher-list .item-box{state}"]
        assert rule["color"] == t.fg.css, state
        assert paint(rule["color"]).contrast(on(glass, rule.get("background-color", "rgba(0,0,0,0)"))) >= 7, state
    assert css[".switcher-list .item-box:insensitive"]["color"] == t.fg_faint.css


@both
def test_the_title_of_a_taskbar_preview_can_be_read(look):
    t, _css, glass = look
    title = shell.dtp_values(t)["window-preview-title-font-color"]
    assert title == f"'{t.fg.hex6}'" and Color.hex(title.strip("'")).contrast(glass) >= 7


@both
def test_the_shutter_is_the_strongest_thing_on_the_screenshot_panel(look):
    t, css, glass = look
    button = ".screenshot-ui-capture-button"
    disc = f"{button}%s .screenshot-ui-capture-button-circle"
    assert css[button]["border-color"] == t.fg.css == css[disc % ""]["background-color"]
    assert paint(t.fg.css).contrast(glass) >= 7
    steps = [paint(css[disc % s]["background-color"]).contrast(glass) for s in ("", ":hover", ":active")]
    assert steps == sorted(steps, reverse=True) and len(set(steps)) == 3 and steps[-1] >= 3
    # Set to video it is red, and stays so under the pointer and pressed.
    for s, least in ((":cast", 2.5), (":cast:hover", 2.5), (":cast:focus", 2.5), (":cast:active", 2)):
        red = paint(css[disc % s]["background-color"])
        assert red.r > 0.6 and red.r > 2 * max(red.g, red.b) and red.contrast(glass) >= least, s


@both
def test_picture_or_video_shows_which_one_is_picked(look):
    t, css, glass = look
    well = on(glass, css[".screenshot-ui-shot-cast-container"]["background-color"])
    half = css[".screenshot-ui-shot-cast-button:checked"]
    raised = on(well, half["background-color"])
    assert paint(half["color"]).contrast(raised) >= 4.5
    # Raised out of the well in both styles: lighter, with a line and the buttons' own light.
    assert raised.luminance() > well.luminance()
    assert paint(half["border-color"]).a > 0 and half["box-shadow"] == css[".screenshot-ui-type-button"]["box-shadow"]
    assert paint(css[".screenshot-ui-shot-cast-button"]["color"]).contrast(well) >= 4.5
    # Reached by the keyboard, either half has the blue ring.
    assert "inset 0 0 0 2px" in css[".screenshot-ui-shot-cast-button:focus"]["box-shadow"]


@both
def test_what_lies_over_other_words_is_solid(look):
    t, css, _glass = look
    # The round X hangs over the panel's corner, the hint over the names of the buttons.
    for name in ("close-button", "close-button:hover", "close-button:active", "tooltip"):
        assert css[f".screenshot-ui-{name}"]["background-color"].startswith("rgb("), name
    assert t.fg.contrast(t.floating) >= 7


@both
def test_app_is_not_responding_is_solid(look):
    # GNOME puts this question inside the window that hangs. No glass can go under it there, so
    # with a menu's veil the window's own words stood between the question's.
    t, css, _glass = look
    assert css[".close-dialog"]["background-color"] == t.floating.css and t.floating.a == 1
    names = list(css)
    # It is a .modal-dialog too: the solid ground must be the later rule.
    assert names.index(".close-dialog") > names.index(".modal-dialog")
    assert css[".modal-dialog"]["background-color"].startswith("rgba("), "every other question is glass"
    assert t.fg.contrast(t.floating) >= 7


@both
def test_the_words_offered_while_typing_can_be_read(look):
    t, css, glass = look
    assert css[".candidate-popup-content"]["color"] == t.fg.css
    small = paint(css[".candidate-index"]["color"])
    for state in ("", ":hover"):
        row = on(glass, css[f".candidate-box{state}"].get("background-color", "rgba(0,0,0,0)"))
        assert t.fg.contrast(row) >= 7 and row.mix(small.with_alpha(1.0), small.a).contrast(row) >= 4.5, state
    # The picked word and its number are on the accent, under the pointer too.
    for state in (":selected", ":selected:hover"):
        row = css[f".candidate-box{state}"]
        assert row["background-color"] == t.accent.css and paint(row["color"]).contrast(t.accent) >= 4.5, state
    assert css[".candidate-box:selected .candidate-index"]["color"] == css[".candidate-box:selected"]["color"]


def test_the_two_page_buttons_of_that_list_are_one_pill():
    css = rules(palette.build(Settings(), dark=True))
    back, on_ = css[".candidate-page-button-previous"], css[".candidate-page-button-next"]
    assert back["border-radius"].split() == ["999px", "0", "0", "999px"]
    assert on_["border-radius"].split() == ["0", "999px", "999px", "0"]
    assert back["border-right-width"] == "0", "one line between them, not two"


@both
def test_an_empty_check_box_can_be_seen(look):
    # It is nothing but its line: 3 to 1 against the glass of a question (WCAG 1.4.11).
    t, css, glass = look
    box = ".check-box%s StIcon"
    lines = [paint(css[box % s]["border-color"]) for s in ("", ":hover", ":active")]
    assert [round(c.a, 2) for c in lines] == [CHECK_LINE, CHECK_LINE_HOVER, 1.0]
    for line in lines:
        assert (line.r, line.g, line.b) == pytest.approx((t.fg.r, t.fg.g, t.fg.b), abs=0.003)
        assert glass.mix(line.with_alpha(1.0), line.a).contrast(glass) >= 3
    ticked = css[box % ":checked"]
    assert ticked["background-color"] == t.accent.css and paint(ticked["color"]).contrast(t.accent) >= 4.5
    assert "inset 0 0 0 2px" in css[".check-box:focus StBin"]["box-shadow"], "and the keyboard shows where it is"


@both
def test_app_windows_draw_the_same_check_box(dark):
    t = palette.build(Settings(), dark=dark)
    assert f"inset 0 0 0 1px alpha(currentColor, {CHECK_LINE})" in gtk4.render(t)
    old = gtk3.render(t)
    for part in (CHECK_LINE, CHECK_LINE_HOVER):
        assert f"inset 0 0 0 1px alpha(@window_fg_color, {part})" in old
    qt = kvantum.build_svg(t)
    for box in ("checkbox-normal", "radio-normal"):
        drawn = re.search(rf'id="{box}".*?stroke="([^"]+)" stroke-opacity="([^"]+)"', qt, re.S)
        assert drawn.groups() == (t.fg.hex6, f"{CHECK_LINE:.3f}"), box
    # On the glass of a window as well as on that of a question.
    for ground in (t.window.with_alpha(1.0), t.popover.with_alpha(1.0)):
        assert ground.mix(t.fg, CHECK_LINE).contrast(ground) >= 3
