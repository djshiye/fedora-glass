"""The windows and dialogs of GTK 3 apps (Lutris, GIMP, gedit, a save dialog).

GTK 3 names its windows differently from GTK 4: a dialog is `dialog`, `messagedialog` or
`assistant`, never `window`, so up to 1.7.20 none of the rules for windows reached a dialog.
It also draws a window's background below the title bar only, and never cuts what lies in a
window to its round corners: that part is GNOME's (corners.js), which knows such a window by the
room of its shadow. These tests read the sheet as GTK 3 would.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import pytest

from fedoraglass import palette
from fedoraglass.render import glass, gtk3, gtk4
from fedoraglass.settings import PRESETS, Settings, apply_preset

EXT = Path(glass.__file__).parent.parent / "data/extension/liquid-glass@djshiye.github.io"
WINDOWS = ("window", "dialog", "messagedialog", "assistant")
SQUARE = ("maximized", "fullscreen", "tiled", "tiled-top", "tiled-right", "tiled-bottom", "tiled-left")


def toks(dark=True, **kw):
    return palette.build(Settings(**kw), dark=dark)


# ---- a small part of GTK's own reading of a style sheet -------------------------------------
def _parts(selector: str) -> list[tuple[str, str]]:
    """'a > b c' as [('', 'a'), ('>', 'b'), (' ', 'c')]."""
    out, joint = [], ""
    for word in re.sub(r"\s*>\s*", " > ", selector).split():
        if word == ">":
            joint = ">"
        else:
            out.append((joint, word))
            joint = " "
    return out


def _fits(simple: str, node: str) -> bool:
    """Whether one node, written like 'dialog.background.csd:backdrop', is meant by a simple selector."""
    name, *marks = re.findall(r"^[\w-]*|[.:#][\w-]+(?:\([^)]*\))?", simple) or [""]
    own_name, *own = re.findall(r"^[\w-]*|[.:#][\w-]+", node)
    if name not in ("", own_name):
        return False
    return all(not _fits(m[5:-1], node) if m.startswith(":not(") else m in own for m in marks)


def _meant(selector: str, path: list[str]) -> bool:
    parts = _parts(selector)

    def back(i: int, at: int) -> bool:       # parts[i] stands for path[at]
        if at < 0 or not _fits(parts[i][1], path[at]):
            return False
        if i == 0:
            return True
        return back(i - 1, at - 1) if parts[i][0] == ">" else any(back(i - 1, j) for j in range(at))
    return back(len(parts) - 1, len(path) - 1)


def _weight(selector: str) -> tuple[int, int]:
    return (len(re.findall(r"[.:](?!not\()[\w-]+", selector)), len(re.findall(r"(?:^|[\s>(])[a-z][\w-]*", selector)))


def style(css: str, *path: str) -> dict[str, str]:
    """What GTK 3 gives the last node of a path from the window down to it."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    won: dict[str, tuple] = {}
    for n, m in enumerate(re.finditer(r"([^{};]+)\{([^{}]*)\}", css)):
        for sel in m.group(1).split(","):
            sel = " ".join(sel.split())
            if "(" in sel and ")" not in sel or not _meant(sel, list(path)):
                continue
            for decl in m.group(2).split(";"):
                key, _, value = (x.strip() for x in decl.partition(":"))
                if value and (*_weight(sel), n) >= won.get(key, ((-1, 0, 0), ""))[0]:
                    won[key] = ((*_weight(sel), n), " ".join(value.split()))
    return {k: v for k, (_, v) in won.items()}


def test_the_reader_itself():
    css = "a.x { c: 1 } a.x:not(.y) > b { c: 2 } b { c: 3; d: 4 } a c b { e: 5 } a > b { f: 6 }"
    assert style(css, "a.x") == {"c": "1"}
    assert style(css, "a.x", "b") == {"c": "2", "d": "4", "f": "6"}
    assert style(css, "a.x.y", "b") == {"c": "3", "d": "4", "f": "6"}
    assert style(css, "a", "c", "d", "b") == {"c": "3", "d": "4", "e": "5"}


# ---- corners --------------------------------------------------------------------------------
def test_every_kind_of_window_is_round_once():
    css, r = gtk3.render(toks()), gtk4._geometry(toks())["r_l"]
    for kind in WINDOWS:
        for state in ("", ":backdrop"):
            win = f"{kind}.background.csd{state}"
            # The title bar has the upper two, the window (drawn below the bar only) the lower two.
            assert style(css, win)["border-radius"] == f"0 0 {r} {r}", win
            assert style(css, win, f"headerbar.titlebar{state}")["border-radius"] == f"{r} {r} 0 0", win
            assert style(css, win, f"decoration{state}")["border-radius"] == r, win
    # libhandy draws a window's background under its title bar too, and a menu has none.
    assert style(css, "window.background.csd.unified")["border-radius"] == r
    assert style(css, "window.background.csd.popup")["border-radius"] == r


def test_maximized_and_snapped_windows_are_square():
    css = gtk3.render(toks())
    for kind in WINDOWS:
        for state in SQUARE:
            for focus in ("", ":backdrop"):
                win = f"{kind}.background.csd.{state}{focus}"
                for path in ((win,), (win, f"headerbar.titlebar{focus}"), (win, f"decoration{focus}")):
                    assert style(css, *path)["border-radius"] == "0", path
    for state in ("maximized", "fullscreen", "tiled"):
        for focus in ("", ":backdrop"):
            shadow = style(css, f"window.background.csd.{state}{focus}", f"decoration{focus}")
            assert (shadow["box-shadow"], shadow["margin"]) == ("none", "0"), (state, focus)


# ---- the shadow, which GNOME continues where it cuts a corner ---------------------------------
def _shadow(css: str, focused: bool, dark: bool) -> list[dict]:
    named = dict(re.findall(r"@define-color (\w+) rgba\([\d, ]+,\s*([\d.]+)\)", css))
    state = "" if focused else ":backdrop"
    shadow = style(css, f"window.background.csd{state}", f"decoration{state}")["box-shadow"]
    out = []
    for layer in re.split(r",\s*(?![^()]*\))", shadow):
        x, y, blur, spread, colour = layer.split(None, 4)
        down, blur, spread = (float(v.removesuffix("px")) for v in (y, blur, spread))
        assert x == "0"
        black = re.fullmatch(r"rgba\(0, 0, 0, ([\d.]+)\)", colour)
        strength = black.group(1) if black else 0 if colour == "transparent" else named[colour.removeprefix("@")]
        out.append({"down": down, "blur": blur, "spread": spread, "dark" if dark else "light": float(strength)})
    return out


def _extension(name: str):
    src = (EXT / "corners.js").read_text(encoding="utf-8")
    value = re.search(rf"export const {name} = (.*?);\n", src, re.S).group(1)
    return json.loads(re.sub(r",(\s*[}\]])", r"\1", re.sub(r"(\w+):", r'"\1":', value)))


@pytest.mark.parametrize("dark", (True, False))
@pytest.mark.parametrize("look", PRESETS)
def test_the_extension_draws_the_very_shadow_of_the_sheet(look, dark):
    css = gtk3.render(palette.build(apply_preset(Settings(), look), dark=dark))
    ours = _extension("SHADOWS")
    for name, focused in (("focused", True), ("other", False)):
        other = "light" if dark else "dark"
        layers = [q for q in _shadow(css, focused, dark) if q["dark" if dark else "light"]]
        assert layers == [{k: v for k, v in q.items() if k != other} for q in ours[name]], name


def test_the_extension_knows_a_gtk3_window_by_the_room_of_that_shadow():
    # What GTK 3 leaves around a window: a blur reaches 1.5 times its own scale factor of 1.88
    # (gtkcairoblur.c), further than GTK 4's, so the numbers are GTK 3's alone.
    css = gtk3.render(toks())
    rooms = []
    for focused in (True, False):
        far = [0.0] * 4
        for q in _shadow(css, focused, True):
            reach = math.floor(q["blur"] * 3 * math.sqrt(2 * math.pi) / 4 * 1.5 + 0.5) + q["spread"]
            far = [max(a, b) for a, b in zip(far, (reach, reach - q["down"], reach, reach + q["down"]))]
        margin = float(style(css, "window.background.csd", "decoration")["margin"].removesuffix("px"))
        rooms.append([max(v, margin) for v in far])
    assert rooms[0] == rooms[1] == _extension("GTK3_ROOM")


def test_the_corners_come_with_the_extension():
    assert "corners.js" in glass.FILES


# ---- dialogs --------------------------------------------------------------------------------
@pytest.mark.parametrize("dark", (True, False))
@pytest.mark.parametrize("look", PRESETS)
def test_dialogs_and_their_title_bars_are_solid(look, dark):
    t = palette.build(apply_preset(Settings(), look), dark=dark)
    css = gtk3.render(t)
    assert gtk3.named_colors(t)["dialog_bg_color"].a == 1
    for kind in WINDOWS[1:]:
        for state in ("", ":backdrop"):
            win = f"{kind}.background.csd{state}"
            for path in ((win,), (win, f"headerbar.titlebar{state}")):
                assert style(css, *path)["background-color"] == "@dialog_bg_color", path
    # A window stays glass, and so does its bar.
    assert style(css, "window.background.csd")["background-color"] == "@window_bg_color"
    assert style(css, "window.background.csd", "headerbar.titlebar")["background-color"] != "@dialog_bg_color"


def test_the_answers_of_a_question_are_buttons_of_their_own():
    css, r = gtk3.render(toks()), gtk4._geometry(toks())["r_s"]
    path = ("messagedialog.background.csd", "box.dialog-vbox", "buttonbox.linked.dialog-action-area",
            "button.text-button")
    assert style(css, *path)["border-radius"] == r
    assert style(css, *path)["margin"].endswith("12px"), "clear of the lower edge and its round corners"


def test_the_file_dialog_is_one_surface():
    css = gtk3.render(toks())
    chooser = ("dialog.background.csd", "box.dialog-vbox", "filechooser")
    panes = (("placessidebar", "scrolledwindow"), ("scrolledwindow",), ("scrolledwindow", "treeview.view"))
    for path in (chooser, *((*chooser, "paned", *pane) for pane in panes)):
        assert style(css, *path)["background-color"] == "transparent", path


# ---- small parts ----------------------------------------------------------------------------
def test_the_line_between_two_panes_is_a_line():
    # A handle 9 px wide, of which GTK 3 draws 1 px (the image). Filled, it was a grey strip.
    got = style(gtk3.render(toks()), "window.background.csd", "paned.horizontal", "separator")
    assert (got["background-color"], got["background-image"]) == ("transparent", "image(@lg_divider)")
    assert style(gtk3.render(toks()), "window.background.csd", "box", "separator")["background-color"] == "@lg_divider"


@pytest.mark.parametrize("box", ("check", "radio"))
def test_switched_off_boxes_are_fainter(box):
    # GTK 3 fades whole widgets only: `opacity` on a box inside a check button did nothing.
    css = gtk3.render(toks())
    on, off = (style(css, "window.background", f"checkbutton{s}", f"{box}{s}") for s in ("", ":disabled"))
    strong, faint = (float(re.search(r"alpha\(@window_fg_color, ([\d.]+)\)", got["box-shadow"]).group(1))
                     for got in (on, off))
    assert faint == pytest.approx(strong / 2)
    assert "opacity" not in off
    for mark in (":checked", ":indeterminate"):
        on, off = (style(css, "window.background", f"checkbutton{s}", f"{box}{mark}{s}") for s in ("", ":disabled"))
        assert off["background-color"] == "alpha(@accent_bg_color, 0.5)" and off["background-image"] == "none"
        assert off["color"] == "alpha(@accent_fg_color, 0.75)" != on["color"]
