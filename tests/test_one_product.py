"""One product: what GNOME shows on the desktop and on the lock and login screen too (menus,
questions, the volume display) has the same corners and colours on both sides.

The desktop's rules are the Shell theme's (glass.css.tpl). Those of the lock and login screen are in
lock.css (menuRules in locklook.js, which the login add-on uses too, and shotRules for the lock screen
alone)."""
from __future__ import annotations

import re

import pytest

from fedoraglass import palette
from fedoraglass.color import Color, from_hsl, hsl
from fedoraglass.render import glass as rg
from fedoraglass.render import shell
from fedoraglass.settings import Settings

EXT = rg.SOURCE
BLUE = palette.build(Settings(), dark=True).accent_picked
Rules = dict[str, dict[str, str]]


def rules(css: str) -> Rules:
    """Each selector's declarations, the last one of a name winning."""
    out: Rules = {}
    for sels, body in re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)):
        decls = {k.strip(): " ".join(v.replace("!important", "").split())
                 for k, v in (d.split(":", 1) for d in body.split(";") if ":" in d)}
        for sel in sels.split(","):
            out.setdefault(" ".join(sel.split()), {}).update(decls)
    return out


def desktop(**kw) -> Rules:
    return rules(shell.render_css(palette.build(Settings(**kw), dark=True)))


def lock() -> Rules:
    return rules((EXT / "lock.css").read_text())


# ---------------------------------------------------------------- corners
ON_BOTH = [".popup-menu-content", ".popup-menu-item", ".popup-menu-item:checked", ".popup-sub-menu", ".quick-toggle-menu",
           ".osd-window", ".switcher-list", ".switcher-list .item-box", ".modal-dialog",
           ".screenshot-ui-panel", ".screenshot-ui-type-button", ".screenshot-ui-tooltip"]


def test_menus_and_questions_have_the_desktops_corners():
    here, there = desktop(), lock()
    assert {k: there[k]["border-radius"] for k in ON_BOTH} == {k: here[k]["border-radius"] for k in ON_BOTH}
    # The quick settings pane is a .popup-menu-content too. An extension's rule for that wins
    # over GNOME's 36 px for .quick-settings, so lock.css needs none for it.
    assert here[".quick-settings"]["border-radius"] == there[".popup-menu-content"]["border-radius"]
    assert ".quick-settings" not in there
    # Messages: the notification on the desktop, the cards on the lock screen. And a password field.
    assert here[".notification-banner"]["border-radius"] == there[".unlock-dialog-notifications-container .message"]["border-radius"]
    assert here["StEntry"]["border-radius"] == there[".prompt-dialog .prompt-dialog-password-entry"]["border-radius"]


@pytest.mark.parametrize("base", [0, 9, 18, 32])
def test_the_lock_screen_follows_the_corner_roundness_slider(base):
    here = {k: v["border-radius"] for k, v in desktop(radius=base).items() if "border-radius" in v}
    s = Settings(radius=base)
    c = rg.config(s, palette.build(s, dark=True))["lock"]["corners"]
    assert {k: f"{v}px" for k, v in c.items()} == {"xs": here[".popup-menu-item"], "s": here[".switcher-list .item-box"],
                                                   "m": here[".quick-settings"], "l": here[".modal-dialog"]}


def test_the_previews_small_panes_have_those_corners_too():
    qml = (EXT.parents[2] / "gui/qml/FedoraGlass/LockPreview.qml").read_text()
    m = int(re.search(r"export const LADDER = \{xs: 8, s: 12, m: (\d+), l: 24\};", (EXT / "locklook.js").read_text())[1])
    assert f'corner: screen === "lock" && glass ? Math.round({m} * Backend.tokens.menu_radius / 18) : {m}' in qml


@pytest.mark.parametrize("sheet, name", [(desktop, ".modal-dialog"), (desktop, ".run-dialog"), (desktop, ".app-folder-dialog"),
                                         (lock, ".modal-dialog"), (lock, ".popup-menu-content")])
def test_a_wide_shadow_fades_out_and_is_not_cut_off(sheet, name):
    """St draws a shadow 1.5 times as far as its blur but asks for new pixels only as far as the blur
    (st_shadow_get_box): over a bright wallpaper it ended in a straight line. A clear outline as wide as
    the shadow reaches counts for the size too."""
    d = sheet()[name]
    _x, down, blur, _spread = (int(n.removesuffix("px")) for n in d["box-shadow"].split()[:4])
    assert blur >= 40 and d["outline"] == f"{round(1.5 * blur) + down}px solid transparent"


# ---------------------------------------------------------------- colours
def _args(text: str) -> list[str]:
    """What is between the brackets of a CSS function, split at its own commas."""
    out, depth = [""], 0
    for ch in text[text.index("(") + 1:text.rindex(")")]:
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if ch == "," and depth == 0:
            out.append("")
        else:
            out[-1] += ch
    return [a.strip() for a in out]


def colour(text: str) -> Color:
    """A colour as St reads it, with GNOME's functions; the accent is GNOME's blue."""
    if text == "transparent":
        return Color(0, 0, 0, 0)
    if text == "-st-accent-color":
        return BLUE
    if text.startswith("#"):
        return Color.hex(text)
    a = _args(text)
    if text.startswith("rgb"):
        r, g, b = (int(x) / 255 for x in a[:3])
        return Color(r, g, b, float(a[3]) if len(a) > 3 else 1.0)
    if text.startswith("st-darken"):
        c, (h, s, l) = colour(a[0]), hsl(colour(a[0]))
        return from_hsl(h, s, l - float(a[1].rstrip("%")) / 100).with_alpha(c.a)
    if text.startswith("st-mix"):
        return colour(a[1]).mix(colour(a[0]), float(a[2].rstrip("%")) / 100)
    assert text.startswith("st-transparentize"), text
    c = colour(a[0])
    return c.with_alpha(c.a - float(a[1]))


def apart(one: str, two: str) -> float:
    """How far two colours are from each other in a menu's dark glass, in 1/255."""
    glass = Color.hex("#24222e")
    a, b = ((c.r * c.a + glass.r * (1 - c.a), c.g * c.a + glass.g * (1 - c.a), c.b * c.a + glass.b * (1 - c.a))
            for c in map(colour, (one, two)))
    return max(abs(x - y) for x, y in zip(a, b)) * 255


COLOUR = re.compile(r"#[0-9a-f]{3,8}\b|(?:rgba?|st-\w+)\(|transparent|-st-accent-color")


def colours(decls: dict[str, str]) -> dict[str, str]:
    """The colour in each declaration, under one name for both ways to write it."""
    out = {}
    for name, value in decls.items():
        m = COLOUR.search(value)
        if m:
            out[{"background": "background-color", "border": "border-color"}.get(name, name)] = value[m.start():]
    return out


TILES = (".quick-toggle", ".quick-toggle-has-menu .quick-toggle-menu-button")
LEVEL = ".keyboard-brightness-level .icon-button"       # how bright a laptop's keyboard is: off, low, high
ANSWER = ".modal-dialog .modal-dialog-button-box .modal-dialog-button"
# The screenshot tool: what of, the pointer or not, picture or video, the shutter and its disc.
SHOTS = (".screenshot-ui-type-button", ".screenshot-ui-show-pointer-button")
HALF, SHUTTER = ".screenshot-ui-shot-cast-button", ".screenshot-ui-capture-button"
STATES = ("", ":hover", ":active", ":insensitive", ":focus")
SAME = [
    ".popup-menu", ".popup-menu-item", *(f".popup-menu-item:{s}" for s in ("hover", "focus", "selected", "checked", "active", "insensitive")),
    ".popup-sub-menu", ".device-subtitle", ".popup-separator-menu-item .popup-separator-menu-item-separator",
    ".quick-toggle-menu", ".quick-toggle-menu .header .icon", ".quick-toggle-menu .header .icon.active",
    ".quick-toggle-menu .header .subtitle", ".quick-toggle-has-menu .quick-toggle-separator", ".quick-slider .slider-bin:focus",
    ".quick-settings-system-item .power-item:insensitive", ".slider", ".osd-window .level",
    *(f".toggle-switch{s}" for s in ("", ":hover", " .handle", ":checked", ":checked:hover")),
    ".message-dialog-content .message-dialog-description",
    ".dialog-list .dialog-list-box .dialog-list-item .dialog-list-item-description",
    ".end-session-dialog .end-session-dialog-battery-warning", ".switcher-list .item-box:selected", ".switcher-list .item-box:highlighted",
    *(f".check-box{s} StIcon" for s in ("", ":hover", ":active", ":checked", ":checked:hover", ":checked:active")), ".check-box:focus StBin",
    *(b + on + s for b, on in [*((t, on) for t in TILES + SHOTS for on in ("", ":checked")), (ANSWER, ""), (ANSWER, ":default"), (LEVEL, ":checked")] for s in STATES),
    *(HALF + s for s in (*STATES, ":checked")), SHUTTER, f"{SHUTTER}:focus",
    *(f"{SHUTTER}{s} {SHUTTER}-circle" for on in ("", ":cast") for s in (on, f"{on}:hover", f"{on}:focus", f"{on}:active")),
]
# Solid greys, which get lighter with Frost on the desktop.
GREY = [".screenshot-ui-shot-cast-container", ".screenshot-ui-tooltip", *(f".screenshot-ui-close-button{s}" for s in ("", ":hover", ":focus", ":active"))]
# What the lock and login screen have under a name of their own.
OTHER_NAME = {
    **{f"{LEVEL}{s}": f".icon-button{s}" for s in STATES},
    **{f".quick-settings .icon-button{s}": f".icon-button{s}" for s in STATES},
    **{f".quick-settings .icon-button.flat{s}": f".icon-button.flat{s}" for s in ("", ":hover", ":active")},     # beside a slider
}


CLEAR = {"frost": 0.0, "highlight": 0.9}      # the look the lock and login screen's fixed numbers come from


@pytest.mark.parametrize("look", [CLEAR, {}], ids=["clear", "as it comes"])
def test_menus_and_questions_have_the_desktops_colours(look):
    here, there = desktop(**look), lock()
    far = {}
    for sel, name in [*((s, s) for s in SAME + (GREY if look == CLEAR else [])), *OTHER_NAME.items()]:
        ours, theirs = colours(there[sel]), colours(here[name])
        both = ours.keys() & theirs.keys()
        assert both, sel
        if look != CLEAR:       # lines and the light on them follow "Edge reflections" and Frost on the desktop
            both -= {"border-color", "box-shadow"}
        far |= {f"{sel} {n}": (ours[n], theirs[n]) for n in both if apart(ours[n], theirs[n]) > 3}
    assert not far


def test_a_button_beside_a_slider_is_a_plain_icon_on_both_sides():
    # GNOME calls it .icon-button.flat. The round buttons' rules name it too, so each state takes theirs away.
    here, there = desktop(), lock()
    for state in ("", ":active", ":active:hover"):
        assert there[f".quick-settings .icon-button.flat{state}"]["background-gradient-direction"] == "none", state
    assert here[".icon-button.flat"]["background-gradient-direction"] == "none"
    assert here[".icon-button.flat"]["box-shadow"] == there[".quick-settings .icon-button.flat"]["box-shadow"] == "none"


def test_a_tile_with_an_arrow_is_one_pill_cut_in_two():
    """GNOME's shape for the two halves, which the round corners we give all tiles would undo: St ranks
    GNOME's sheet below ours, whatever the weight of its rules."""
    here = desktop()
    tile, arrow = (f".quick-toggle-has-menu .{c}" for c in ("quick-toggle", "quick-toggle-menu-button"))
    left, right = "999px 0 0 999px", "0 999px 999px 0"
    assert [here[s]["border-radius"] for s in (f"{tile}:ltr", f"{arrow}:ltr")] == [left, right]
    assert [here[s]["border-radius"] for s in (f"{tile}:rtl", f"{arrow}:rtl")] == [right, left]
    # GNOME hides the arrow of a tile whose menu has nothing in it: a whole pill then.
    assert {here[f"{tile}:{side}:last-child"]["border-radius"] for side in ("ltr", "rtl")} == {"999px"}
    # An extension's sheet ranks above GNOME's too: the lock screen's says nothing about these corners.
    assert not [s for s, d in lock().items() if ".quick-toggle" in s and ".quick-toggle-menu" != s.split()[-1] and "border-radius" in d]


def test_a_password_question_has_the_desktops_field():
    here, there = desktop(**CLEAR), lock()
    for state in ("", ":hover", ":focus"):
        ours, theirs = colours(there[f".prompt-dialog .prompt-dialog-password-entry{state}"]), colours(here[f"StEntry{state}"])
        assert {n for n in ours if apart(ours[n], theirs[n]) > 3} == set(), state


def test_nothing_shines_through_what_comes_over_the_clock_and_the_messages():
    """No pane of blurred glass is behind these on the lock and login screen: the messages stood
    sharp in the volume display. A question is see-through only while nothing is behind it."""
    # A menu that opens over them is marked for that (solidMenus in promptcard.js).
    for sel in (".osd-window", ".switcher-list", ".screenshot-ui-panel", ".modal-dialog", ".popup-menu-content.fedora-glass-solid"):
        assert colour(lock()[sel]["background-color"]).a == 1, sel
    assert colour(lock()[".popup-menu-content"]["background-color"]).a < 0.5, "over the soft sky alone it is glass"
