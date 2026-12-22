"""GNOME's overview: the names of apps, the search and the windows' names over every wallpaper.

They stand right on the blurred wallpaper. Up to 1.7.20 it was only dimmed, by the same share
everywhere, and the names were white in both styles: on a white wallpaper they had 1.3 to 1 in the
light style and 2.5 in the dark one. Now the wallpaper gives way, pixel by pixel (backdrop.js), and
the names wear the style's own colour."""
from __future__ import annotations

import itertools
import math
import re
from pathlib import Path

import pytest

from fedoraglass import palette
from fedoraglass.color import Color
from fedoraglass.render import glass
from fedoraglass.settings import PRESETS, Settings, apply_preset
from test_popups_readable import on, paint, rules

EXT = Path(glass.__file__).parent.parent / "data/extension/liquid-glass@djshiye.github.io"
SHADER = re.search(r"const TONE_SHADER = `([^`]*)`", (EXT / "backdrop.js").read_text())[1]
both = pytest.mark.parametrize("dark", [True, False], ids=["dark", "light"])
# Every mix of nine steps of red, green and blue: 729 wallpapers of one colour.
STEPS = [i / 8 for i in range(9)]
COLOURS = [Color(*c) for c in itertools.product(STEPS, repeat=3)]


def number(pattern: str) -> float:
    """One number out of the shader, so this model can't drift away from it unseen."""
    return float(re.search(pattern, SHADER)[1])


CEIL_KNEE = number(r"knee = ([\d.]+) \* ceil_y")
FLOOR_KNEE = number(r"knee = min\(([\d.]+) \* floor_y")
KNEE_TOP = number(r"\* floor_y, ([\d.]+)\)")
TINT = number(r"([\d.]+) \* smoothstep\(")
FADE = number(r"smoothstep\(0\.0, ([\d.]+), most\)")


def toned(c: Color, dim: float, floor: float, ceiling: float) -> Color:
    """What the overview shows of a wallpaper pixel (backdrop.js, TONE_SHADER)."""
    weights = (0.2126, 0.7152, 0.0722)
    lin = [(v * dim) ** 2.2 for v in (c.r, c.g, c.b)]

    def light(px):
        return sum(w * v for w, v in zip(weights, px))

    y = light(lin)
    if ceiling:
        knee = CEIL_KNEE * ceiling
        room = ceiling - knee
        if y > knee:
            lin = [v * (knee + room * (1 - math.exp((knee - y) / room))) / y for v in lin]
    if floor:
        knee = min(FLOOR_KNEE * floor, KNEE_TOP)
        room = knee - floor
        if y < knee:
            to = knee - room * (1 - math.exp((y - knee) / room))
            most = max(lin)
            step = min(1.0, most / FADE)
            tint = TINT * step * step * (3 - 2 * step)
            milk = [1 + (v / max(most, 1e-4) - 1) * tint for v in lin]
            part = min(1.0, max(0.0, (to - y) / max(light(milk) - y, 1e-4)))
            lin = [v + (m - v) * part for v, m in zip(lin, milk)]
    return Color(*(v ** (1 / 2.2) for v in lin))


def picture(settings: Settings, dark: bool):
    """(tokens, rules, what the overview makes of a wallpaper colour) for one look."""
    t = palette.build(settings, dark=dark)
    o = glass.config(settings, t)["overview"]
    return t, rules(t), lambda c: toned(c, o["brightness"], o["floor"], o["ceiling"])


@both
def test_names_can_be_read_over_every_wallpaper(dark):
    t, css, show = picture(Settings(), dark)
    states = ("", ":hover", ":focus", ":selected", ":highlighted", ":checked", ":active")
    for name in (".overview-tile", ".grid-search-result"):
        assert css[name]["color"] == t.fg.css
        washes = {css[name + s].get("background-color", "rgba(0,0,0,0)") for s in states}
        for c in COLOURS:
            for wash in washes:
                assert t.fg.contrast(on(show(c), wash)) >= 4.5, (name, c.css, wash)


@both
@pytest.mark.parametrize("look", PRESETS)
def test_small_words_on_the_search_cards_can_be_read(dark, look):
    # From the clearest card to the solid one.
    _t, css, show = picture(apply_preset(Settings(), look), dark)
    card, words = css[".search-section-content"]["background-color"], ".list-search-result-description"
    for state in ("", ":hover", ":focus", ":selected", ":highlighted", ":active"):
        row = f".list-search-result{state}"
        wash = css[row]["background-color"].replace("transparent", "rgba(0,0,0,0)")
        small = paint(css.get(f"{row} {words}", css[f".list-search-result {words}"])["color"])
        for c in COLOURS:
            ground = on(show(c), card, wash)
            assert ground.mix(small.with_alpha(1.0), small.a).contrast(ground) >= 4.5, (state, c.css)


@both
def test_the_blur_does_not_undo_the_limits(dark):
    # The limits come before the blur, which mixes the screen's own values. Two colours side by
    # side must not mix to something the names can't be read on.
    t, _css, show = picture(Settings(), dark)
    corners = [Color(*c) for c in itertools.product((0.0, 1.0), repeat=3)]
    for a, b in itertools.combinations(corners, 2):
        for share in (0.25, 0.5, 0.75):
            assert t.fg.contrast(show(a).mix(show(b), share)) >= 4.5, (a.css, b.css, share)


@both
def test_the_wallpaper_keeps_its_own_colours(dark):
    # A limit may take light away or add it, but red stays the reddest, and so on; and what is in
    # nobody's way is not touched by it at all.
    t, _css, show = picture(Settings(), dark)
    for c in COLOURS:
        shown = show(c)
        order = sorted("rgb", key=lambda ch: getattr(c, ch))
        assert [getattr(shown, ch) for ch in order] == sorted(getattr(shown, ch) for ch in order), c.css
    safe = Color(0.12, 0.1, 0.2) if dark else Color(0.95, 0.97, 1.0)
    o = glass.config(Settings(), t)["overview"]
    plain = Color(*(v * o["brightness"] for v in (safe.r, safe.g, safe.b)))
    assert all(abs(getattr(show(safe), ch) - getattr(plain, ch)) < 0.02 for ch in "rgb")


@both
def test_no_step_shows_where_a_limit_begins(dark):
    _t, _css, show = picture(Settings(), dark)
    greys = [show(Color(v / 255, v / 255, v / 255)).r for v in range(256)]
    steps = [b - a for a, b in zip(greys, greys[1:])]
    assert min(steps) >= 0, "brighter stays brighter"
    assert max(steps) <= 1.6 / 255
    assert max(abs(b - a) for a, b in zip(steps, steps[1:])) < 0.35 / 255, "and nowhere does it turn at once"


@both
def test_without_our_shell_theme_gnomes_white_names_are_kept_readable(dark):
    # "GNOME Shell" off on the Apps page: the glass still draws the background, but the names are
    # GNOME's own, white in the light style too.
    s = Settings(targets={"shell": False})
    assert not s.target_enabled("shell")
    _t, _css, show = picture(s, dark)
    white = Color(1.0, 1.0, 1.0)
    assert min(white.contrast(show(c)) for c in COLOURS) >= 4.5


@both
@pytest.mark.parametrize("high_contrast", [False, True])
def test_names_can_be_read_with_no_wallpaper_at_all(dark, high_contrast):
    # The glass off, paused or stopped, or High Contrast on: the overview has our plain colour,
    # not GNOME's dark one.
    t = palette.build(Settings(), dark=dark, high_contrast=high_contrast)
    ground = rules(t)["#overviewGroup"]["background-color"]
    assert ground.startswith("rgb(") and t.fg.contrast(paint(ground)) >= 7


def test_the_docks_places_stay_empty_under_the_pointer():
    # The dock of the overview is made of the same tiles. Their wash filled the whole place of an
    # app, a dark column down to the edge of the screen: there only the icon lights up.
    css = rules(palette.build(Settings(), dark=False))
    tile, place = ".overview-tile", "#dash .dash-item-container .overview-tile"
    washed = [n.removeprefix(tile) for n, p in css.items() if re.fullmatch(r"\.overview-tile(:\w+)?", n) and "background-color" in p]
    assert {":hover", ":focus", ":active", ":checked", ":selected"} <= set(washed)
    for state in ("", ":hover", ":focus", ":active", ":checked", ":selected"):
        assert css[place + state] == {"background-color": "transparent", "box-shadow": "none"}, state
    assert css[f"{place}:hover .overview-icon"]["background-color"] != "transparent"


@both
def test_everything_else_there_wears_the_styles_colour(dark):
    t, css, _show = picture(Settings(), dark)
    for name in (".search-statustext", ".page-navigation-arrow", ".page-navigation-arrow > StIcon", ".system-action-icon",
                 ".window-caption", ".window-close", ".app-folder", ".app-folder-dialog", ".search-section-content"):
        assert css[name]["color"] == t.fg.css, name
    assert css[".page-indicator-icon"]["background-color"] == t.fg.css
    # A window's name and its round X lie across the window: nothing may shine through them.
    for name in (".window-caption", ".dash-label", ".window-close", ".window-close:hover", ".window-close:active"):
        assert css[name]["background-color"].startswith("rgb("), name
