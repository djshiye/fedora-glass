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
from fedoraglass.color import Color
from fedoraglass.render import glass, gtk3, gtk4
from fedoraglass.render.halves import over
from fedoraglass.settings import PRESETS, Settings, apply_preset
from tests.gtk3sheet import colour, style

EXT = Path(glass.__file__).parent.parent / "data/extension/liquid-glass@djshiye.github.io"
ROOT = Path(glass.__file__).resolve().parent.parent.parent
WINDOWS = ("window", "dialog", "messagedialog", "assistant")
SQUARE = ("maximized", "fullscreen", "tiled", "tiled-top", "tiled-right", "tiled-bottom", "tiled-left")


def toks(dark=True, **kw):
    return palette.build(Settings(**kw), dark=dark)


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
    value = re.sub(r"//[^\n]*", "", value)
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


@pytest.mark.parametrize("dark", (True, False))
@pytest.mark.parametrize("look", PRESETS)
def test_links_can_be_read(look, dark):
    """The dark sheet gave a link the accent colour of a button: 3.1 to 1 on a dialog."""
    css = gtk3.render(palette.build(apply_preset(Settings(), look), dark=dark))
    for ground in ("@dialog_bg_color", "@popover_bg_color"):
        ground = colour(css, ground)
        for state in (":link", ":visited", ":link:hover", ":visited:hover"):
            link = colour(css, style(css, "dialog.background.csd", "label", f"link{state}")["color"])
            assert link.contrast(ground) >= 4.5, state
    # On a bar in the accent colour, and in a picked row, a link is written like the text around it.
    assert style(css, "window.background", "infobar", "label", "link:link")["color"] == "inherit"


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
    strong, faint = (float(re.search(r"alpha\(@lg_fg, ([\d.]+)\)", got["box-shadow"]).group(1))
                     for got in (on, off))
    assert faint == pytest.approx(strong / 2)
    assert "opacity" not in off
    for mark in (":checked", ":indeterminate"):
        on, off = (style(css, "window.background", f"checkbutton{s}", f"{box}{mark}{s}") for s in ("", ":disabled"))
        assert off["background-color"] == "alpha(@accent_bg_color, 0.5)" and off["background-image"] == "none"
        assert off["color"] == "alpha(@accent_fg_color, 0.75)" != on["color"]


# ---- nothing of the theme below shows through -----------------------------------------------------
# GTK's own theme writes its colours out, light or dark, and the half an app runs with need not be
# ours. Whatever our sheet does not set comes from there. Each kind of part below was looked at over
# both halves; these are the ones that differed.
FROM_GTK = {
    "theme": ("bg", "fg", "base", "text", "selected_bg", "selected_fg"),
    "theme_unfocused": ("bg", "fg", "base", "text", "selected_bg", "selected_fg"),
    "insensitive": ("bg", "fg", "base"), "unfocused_insensitive": ("",),
}


@pytest.mark.parametrize("dark", (True, False))
def test_every_colour_gtk_names_for_apps_is_ours(dark):
    # Meld draws its lines with `borders`: hard and white in a dark window.
    colors = gtk3.named_colors(toks(dark))
    names = [f"{a}_{b}_color".replace("__", "_") for a, parts in FROM_GTK.items() for b in parts]
    names += ["borders", "unfocused_borders", "content_view_bg", "text_view_bg"]
    assert [n for n in names if n not in colors] == []
    assert colors["borders"] == colors["lg_divider"]
    # GTK drops the alpha of this one (gtkentry.c), so it has to be the colour as it is seen.
    hint = colors["placeholder_text_color"]
    assert hint.a == 1 and hint.contrast(colors["dialog_bg_color"]) >= 4.5


@pytest.mark.parametrize("path", [
    ("toolbar",), ("searchbar", "revealer", "box"), ("actionbar", "revealer", "box"), ("menubar",),
    ("scrollbar",), ("scrolledwindow", "junction"),
    ("headerbar.titlebar", "box.vertical"),             # GIMP puts its title in one, on a grey box
    ("menu", "menuitem"),                               # GIMP gives each a tile of its own grey
])
def test_parts_without_a_fill_of_their_own(path):
    got = style(gtk3.render(toks()), "window.background.csd", *path)
    assert got["background-color"] == "transparent"


@pytest.mark.parametrize("path,part,want", [
    (("filechooser", "actionbar#pathbarbox"), "border-color", "@lg_divider"),
    (("filechooser", "box.dialog-action-box"), "border-color", "@lg_divider"),
    (("calendar",), "color", "@lg_fg"), (("calendar:indeterminate",), "color", "@lg_fg_faint"),
    (("label:disabled",), "color", "@lg_fg_faint"), (("label.error",), "color", "@error_color"),
    ((".keycap",), "color", "@lg_fg"), (("menubar", "menuitem:hover"), "background-color", "@lg_hover"),
    (("notebook", "header", "tabs", "arrow"), "color", "@lg_fg_dim"),
])
def test_parts_with_a_colour_of_their_own(path, part, want):
    assert style(gtk3.render(toks()), "dialog.background.csd", *path)[part] == want


def test_the_pages_of_an_assistant_are_the_window_itself():
    css = gtk3.render(toks())
    assert style(css, "assistant.background.csd", "box", "notebook", "stack")["background-color"] == "transparent"
    assert style(css, "dialog.background.csd", "box", "notebook", "stack")["background-color"] == "@view_bg_color"


@pytest.mark.parametrize("part", ("switch", "scale", "progressbar", "levelbar", "entry", "spinbutton"))
def test_switched_off_parts_look_switched_off(part):
    css = gtk3.render(toks())
    assert style(css, "window.background", f"{part}:disabled")["opacity"] == "0.5"
    assert "opacity" not in style(css, "window.background", part)


def test_a_number_field_is_one_field():
    css = gtk3.render(toks())
    inner = style(css, "window.background", "spinbutton:focus", "entry")
    assert (inner["background-color"], inner["box-shadow"], inner["padding"]) == ("transparent", "none", "0")
    ring = [style(css, "window.background", f"{kind}:focus")["box-shadow"] for kind in ("spinbutton", "entry")]
    assert ring[0] == ring[1] != "none"


def test_a_popovers_shadow_ends_inside_its_room():
    # GTK leaves 12 px around a popover and cuts there: a longer shadow drew a grey box around it.
    css = gtk3.render(toks())
    last = re.split(r",\s*(?![^()]*\))", style(css, "popover.background")["box-shadow"])[-1]
    x, down, blur, spread, shade = last.split()
    down, blur = (float(v.removesuffix("px")) for v in (down, blur))
    left = 0.5 * math.erfc((12 - down) / (blur / 2 * math.sqrt(2))) * colour(css, shade).a
    assert (x, spread) == ("0", "0") and left < 0.01


def test_a_picked_row_of_a_table_is_one_strip():
    # GTK 3 paints it column by column: with round corners it was one pill for each.
    css = gtk3.render(toks())
    assert style(css, "window.background", "treeview.view:selected")["border-radius"] == "0"


@pytest.mark.parametrize("dark", (True, False))
def test_a_message_bar_is_filled_once_and_can_be_read(dark):
    css = gtk3.render(toks(dark))
    window, seen = colour(css, "@window_bg_color"), {}
    # Glass lets some of what lies below through: the least and the most of it.
    greys = (0, 0.55) if dark else (0.65, 1)
    for kind, grey in [(k, g) for k in ("info", "question", "warning", "error") for g in greys]:
        bar = ("window.background", f"infobar.{kind}")
        assert style(css, *bar)["background-color"] == "transparent"
        fill = colour(css, style(css, *bar, "revealer", "box")["background-color"])
        ground = over(fill, over(window, Color(grey, grey, grey)))
        assert colour(css, style(css, *bar, "revealer", "box", "label")["color"]).contrast(ground) >= 4.5, (kind, grey)
        seen[kind] = fill
    # A warning is amber and an error red. Both were as blue as a mere note.
    assert seen["info"] == seen["question"]
    note, amber, red = seen["info"], seen["warning"], seen["error"]
    assert note.b > max(note.r, note.g) and red.r > 3 * max(red.g, red.b)
    assert amber.r > amber.g > 1.5 * amber.b and amber.g > 0.6 * amber.r


def test_a_notice_over_the_page_has_corners_and_plain_text():
    got = style(gtk3.render(toks()), "window.background.csd", "overlay", "revealer", "frame.app-notification")
    assert (got["border-radius"], got["text-shadow"]) == (gtk4._geometry(toks())["r_s"], "none")


# ---- the small windows GTK 3 opens over an app ----------------------------------------------
@pytest.mark.parametrize("state", ("", ":backdrop"))
@pytest.mark.parametrize("window,inside,radius,blur", [
    ("window.background.csd.popup", "menu", "pop_m", "32px"),
    ("tooltip.background.csd", None, "r_xs", "18px"),
])
def test_a_menu_and_a_tooltip_are_one_box_with_one_shadow(window, inside, radius, blur, state):
    """Their window draws the shadow. It had the corners of an app's window, and in a tooltip it lay
    four pixels outside the box, so that a second box was to be seen around it. A shadow of the menu
    itself ends at the edge of its window: a darker square in each corner."""
    css, r = gtk3.render(toks()), gtk4._geometry(toks())[radius]
    frame = style(css, window + state, "decoration")
    assert (frame["border-radius"], frame["margin"], frame["padding"]) == (r, "0", "0")
    assert f" {blur} 0 @lg_deep_shadow" in frame["box-shadow"]
    box = style(css, *([window + state, inside] if inside else [window + state]))
    assert box["border-radius"] == r
    assert all(s.strip().startswith("inset") for s in box["box-shadow"].split(","))


def test_a_tooltip_has_no_window_corners():
    """Its upper corners were square and its lower ones as round as a window's, and black: GTK had told
    GNOME that all but the corners of the shadow is solid."""
    css = gtk3.render(toks())
    for state in ("", ":backdrop"):
        assert style(css, "tooltip.background.csd" + state)["border-radius"] == gtk4._geometry(toks())["r_xs"]


@pytest.mark.parametrize("dark", (True, False))
@pytest.mark.parametrize("look", PRESETS)
def test_what_a_field_offers_while_you_type_is_solid(look, dark):
    """GTK gives this window no name, only a frame, and the app's own text showed through the words in it."""
    t = palette.build(apply_preset(Settings(), look), dark=dark)
    css = gtk3.render(t)
    small = ("window.background:backdrop", "frame")
    ground = colour(css, style(css, *small)["background-color"])
    assert ground.a == 1
    rows = (*small, "box.vertical", "scrolledwindow", "treeview.view", "treeview.view")   # as GTK paints them
    assert style(css, *rows)["background-color"] == "transparent"
    assert colour(css, style(css, *rows)["color"]).contrast(ground) >= 7
    assert style(css, *rows[:-1], "treeview.view:selected")["border-radius"] == gtk4._geometry(t)["r_xs"]
    assert style(css, "window.background.csd", "frame").get("background-color") != "@popover_bg_color"


@pytest.mark.parametrize("dark", (True, False))
def test_gedits_search_bar_is_solid(dark):
    """It lies over the text, and gedit paints it with theme_bg_color, which is our glass."""
    css = gtk3.render(toks(dark))
    bar = style(css, "window.background.csd", "overlay", "revealer", "frame.gedit-search-slider")
    assert colour(css, bar["background-color"]).a == 1


def test_no_rule_calls_a_tree_the_child_of_anything():
    """GTK 3 paints each row of a tree as if it lay one step deeper, in the tree itself. A rule for
    "scrolledwindow > treeview" is right for the empty rest of the tree and never for its rows: the
    side pane of Disks had the colour of a list behind its rows, and a blue one behind the picked row."""
    css = re.sub(r"/\*.*?\*/", "", gtk3.render(toks()), flags=re.S)
    assert not re.findall(r"> *treeview[^{},]*", css)
    pane = ("window.background.csd", "leaflet", "box:first-child", "scrolledwindow", "treeview.view")
    assert style(css, *pane, "treeview.view")["background-color"] == "transparent"
    assert style(css, *pane, "treeview.view:selected")["background-color"] == "@lg_glass_hi"


# ---- parts that are joined --------------------------------------------------------------------
@pytest.mark.parametrize("row,ends", [
    ("box.linked", ("{r} 0 0 {r}", "0 {r} {r} 0")),
    ("box.linked.vertical", ("{r} {r} 0 0", "0 0 {r} {r}")),
])
@pytest.mark.parametrize("part", ("entry", "spinbutton", "button", "entry.search", "combobox"))
def test_joined_parts_are_one_shape(row, ends, part):
    """A field stayed round at both ends, so a gap opened between it and its button, and buttons one
    above the other were three pills."""
    css, r = gtk3.render(toks()), gtk4._geometry(toks())["r_s"]
    inner = ("box.linked", "button.combo") if part == "combobox" else ()
    for place, want in ((":first-child", ends[0]), (":last-child", ends[1]), ("", "0")):
        assert style(css, row, part + place, *inner)["border-radius"] == want.format(r=r), (part, place)
    if part != "combobox":
        alone = style(css, row, part + ":first-child:last-child")["border-radius"]
        assert alone == style(css, part)["border-radius"]


@pytest.mark.parametrize("part", ("entry:first-child", "button.combo:last-child"))
def test_the_arrow_of_a_field_lies_beside_the_field(part):
    """Orchis pulls the field under its arrow (margin-right: -36px). With our own field that was a half
    of a button over the field and the other half outside."""
    assert style(gtk3.render(toks()), "combobox", "box.linked", part)["margin"] == "0"


@pytest.mark.parametrize("dark", (True, False))
def test_apps_under_a_gtk4_title_bar_get_the_shadow_of_the_gtk4_sheet(dark):
    # Slack and VS Code draw their body under a title bar from our GTK 4 sheet, inside the room of that
    # sheet's window shadow (window.csd): the pieces below their cut corners are that shadow.
    from fedoraglass.render import gtk4
    tpl = (ROOT / "fedoraglass/data/gtk/gtk4.css.tpl").read_text(encoding="utf-8")
    colours = gtk4.glass_colors(palette.build(Settings(), dark=dark))
    ours = _extension("SHADOWS")
    for name, selector in (("gtk4", "window.csd {"), ("gtk4Other", "window.csd:backdrop {")):
        block = tpl[tpl.index(selector):]
        block = block[block.index("box-shadow:") + len("box-shadow:"):]
        shadow = block[:block.index(";")]
        layers = []
        for layer in re.split(r",\s*(?![^()]*\))", shadow.strip()):
            x, y, blur, spread, colour = layer.split(None, 4)
            assert x == "0"
            if colour == "transparent":
                continue
            black = re.fullmatch(r"rgba\(0, 0, 0, ([\d.]+)\)", colour)
            strength = float(black.group(1)) if black else colours[colour[len("var(--"):-1]].a
            # A CSS blur is twice the sigma that corners.js takes.
            layers.append({"down": float(y.removesuffix("px")), "blur": float(blur.removesuffix("px")) / 2,
                           "spread": float(spread.removesuffix("px")), "dark" if dark else "light": round(strength, 2)})
        key = "dark" if dark else "light"
        assert layers == [{"down": q["down"], "blur": q["blur"], "spread": q["spread"], key: q[key]} for q in ours[name]], name
