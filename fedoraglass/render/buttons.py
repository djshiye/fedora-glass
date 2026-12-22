"""How a button looks: one table for every place that draws one.

GNOME's menus and dialogs (render/shell.py), GTK apps (gtk4.py, gtk3.py), Qt apps
(kvantum.py), the app's own window and its preview (gui/backend.py) all read the numbers
here, so a button is the same button everywhere. The login screen works its own out in
JavaScript from the same rules (docs/TOKENS.md, "Buttons").

Three styles, picked in the app (Settings.button_style). They share their shapes, their
colours and what they do under the pointer, and differ only in how they catch the light:

* "soft": a thin light on the edge that faces the light, and a calm shade from top to bottom.
* "shiny": a bright line and a strong shade, as every version up to 1.7.20 drew them.
* "flat": no light at all, one even colour.

The rules behind the numbers:

* The light comes from the top left, where the glass panes get theirs (optics.js), and it is
  a hairline on the edge, never a stripe.
* A button that is on, or the main one in a dialog, is filled with the accent. The palette has
  made that deep enough for its text (palette.accent_fill), and no state here takes it back:
  pointing at one lets the light reach further down instead of making all of it paler (up to
  1.7.20 white text on a hovered blue tile had 2.9:1, where 4.5 is the least).
* Pressing turns the shade upside down: the button goes in, its light goes out.
* A button that can't be used says so in every state. One that was on kept its full blue up to
  1.7.20 and looked like any other that is on.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..color import BLACK, WHITE, Color
from ..palette import Tokens, accent_fill

CLEAR = Color(1, 1, 1, 0.0)

# A button that deletes: red under white text, made deep enough for it like the accent is. The
# palette's own red is for text on glass, and pale in the dark style: as a fill it was salmon.
RED = accent_fill(Color.hex("#e62d42"), WHITE)


@dataclass(frozen=True)
class Face:
    """One state: the fill at its top and its bottom, and the light on its edge."""
    top: Color
    bottom: Color
    light: Color = CLEAR

    @property
    def flat(self) -> bool:
        return self.top == self.bottom


@dataclass(frozen=True)
class Buttons:
    """A glass button, and one filled with the accent (on, or the main one), in every state."""
    style: str
    rest: Face
    hover: Face
    press: Face
    off: Face            # can't be used
    edge: Color          # the hairline around a glass button
    on_rest: Face
    on_hover: Face
    on_press: Face
    on_off: Face
    on_edge: Color
    on_off_fg: Color     # the text on an accent button that can't be used
    ring: Color          # keyboard focus on a glass button
    on_ring: Color       # and on an accent one: a ring in its own blue would not show
    # Cards that can be pressed (a message, the weather, the world clocks): their hairline
    # and the light on it.
    card_edge: Color
    card_light: Color
    # Where the light falls, in px: how far it reaches in from the left and from the top, and
    # how soft it ends.
    light_at: tuple[int, int, int]

    def face(self, name: str) -> Face:
        """One state by its name: rest, hover, press or off, and the same with on_ in front."""
        return getattr(self, name)


def accent_washes(style: str) -> dict[str, tuple[Color, Color]]:
    """Each state of an accent button as what lies over its colour, top and bottom (see wash)."""
    return {state: (wash(top), wash(bottom)) for state, (top, bottom) in _ACCENT[style].items()}


def red(t: Tokens, window: bool = False) -> Buttons:
    """The table with RED in the accent's place: its on_... faces are a Delete button's."""
    return of(replace(t, accent=RED, accent_picked=RED, accent_fg=WHITE), window=window)


def _shade(c: Color, k: float) -> Color:
    """`c` a little lighter (k > 0) or darker (k < 0)."""
    return c.mix(WHITE, k) if k >= 0 else c.mix(BLACK, -k)


def wash(k: float) -> Color:
    """What to lay over a colour to get _shade(colour, k): for a fill whose colour is only
    known where it is drawn (an app's own accent, the red of a Delete button)."""
    return WHITE.with_alpha(k) if k >= 0 else BLACK.with_alpha(-k)


# Glass buttons: how strong the white is at the top and at the bottom of each state.
_GLASS = {
    ("soft", True): {"rest": (0.15, 0.09), "hover": (0.23, 0.16), "press": (0.07, 0.11), "off": (0.06, 0.06)},
    ("shiny", True): {"rest": (0.14, 0.10), "hover": (0.21, 0.16), "press": (0.08, 0.12), "off": (0.07, 0.07)},
    ("flat", True): {"rest": (0.12, 0.12), "hover": (0.19, 0.19), "press": (0.08, 0.08), "off": (0.06, 0.06)},
    ("soft", False): {"rest": (0.62, 0.46), "hover": (0.96, 0.84), "press": (0.26, 0.40), "off": (0.26, 0.26)},
    ("shiny", False): {"rest": (0.78, 0.40), "hover": (0.98, 0.80), "press": (0.36, 0.56), "off": (0.30, 0.30)},
    ("flat", False): {"rest": (0.55, 0.55), "hover": (0.92, 0.92), "press": (0.32, 0.32), "off": (0.26, 0.26)},
}

# The same in the windows of the light style, which are white themselves: there it is black, and
# the light on the edge does the lifting.
_WINDOW = {
    "soft": {"rest": (0.040, 0.075), "hover": (0.085, 0.120), "press": (0.165, 0.135), "off": (0.035, 0.035)},
    "shiny": {"rest": (0.025, 0.090), "hover": (0.070, 0.130), "press": (0.170, 0.135), "off": (0.040, 0.040)},
    "flat": {"rest": (0.065, 0.065), "hover": (0.110, 0.110), "press": (0.160, 0.160), "off": (0.035, 0.035)},
}

# Accent buttons: how far their top and bottom are from the accent, towards white (+) or black (-).
_ACCENT = {
    "soft": {"rest": (0.06, -0.10), "hover": (0.07, 0.03), "press": (-0.12, -0.05)},
    "shiny": {"rest": (0.09, -0.18), "hover": (0.09, -0.06), "press": (-0.18, -0.08)},
    "flat": {"rest": (0.0, 0.0), "hover": (0.06, 0.06), "press": (-0.12, -0.12)},
}


def of(t: Tokens, window: bool = False) -> Buttons:
    """The table for one look, in the style and the scheme (dark or light) `t` has. `window`: for
    a button in an app's window; without it, one on the glass of GNOME's menus."""
    style = t.button_style
    paper = window and not t.dark
    glass, accent = _WINDOW[style] if paper else _GLASS[style, t.dark], _ACCENT[style]
    ink = BLACK if paper else WHITE
    rim, edge = t.highlight, t.edge
    # On light glass an accent button gets an edge of its own colour, a little deeper. Without
    # one its light runs out into the glass around it, and the shape looks smeared.
    deep = _shade(t.accent, -0.18)
    # A softer light, about half of the rim's. It follows "Edge reflections" and Frost, as the panes do.
    soft_light = rim.with_alpha(rim.a * (0.52 if t.dark else 0.90))
    soft_hair = edge.with_alpha(edge.a * (0.5 if t.dark else 0.6))
    # Cards never have more than that: a card must not outshine the buttons on it.
    card_edge, card_light = soft_hair, soft_light
    if t.outline.a > 0:     # High Contrast: a clear line all round, and no light on it
        light = on_light = card_light = CLEAR
        hair = on_edge = card_edge = t.outline
    elif style == "shiny":
        light, on_light, hair = rim, rim, edge
        on_edge = t.accent_picked.mix(WHITE, 0.35).with_alpha(0.7) if t.dark else deep
    elif style == "soft":
        light, hair = soft_light, soft_hair
        on_light = WHITE.with_alpha(rim.a * (0.75 if t.dark else 0.30))
        on_edge = WHITE.with_alpha(0.12) if t.dark else deep
    else:
        light = on_light = hair = on_edge = card_edge = card_light = CLEAR

    def face(state: str, lit: float) -> Face:
        top, bottom = glass[state]
        return Face(ink.with_alpha(top), ink.with_alpha(bottom), light.with_alpha(min(1.0, light.a * lit)))

    def on(state: str, lit: float) -> Face:
        top, bottom = accent[state]
        return Face(_shade(t.accent, top), _shade(t.accent, bottom), on_light.with_alpha(min(1.0, on_light.a * lit)))

    shiny = style == "shiny"
    dim = t.accent.with_alpha(0.38 if t.dark else 0.24)
    return Buttons(
        style=style,
        rest=face("rest", 1.0), hover=face("hover", 1.0 if shiny else 1.4),
        press=face("press", 1.0 if shiny else 0.35), off=face("off", 1.0 if shiny else 0.5),
        edge=hair,
        on_rest=on("rest", 1.0), on_hover=on("hover", 1.0 if shiny else 1.35),
        on_press=on("press", 1.0 if shiny else 0.35), on_off=Face(dim, dim),
        on_edge=on_edge, on_off_fg=t.fg_dim if t.dark else t.fg.with_alpha(0.55),
        ring=t.accent_picked.mix(WHITE, 0.3).with_alpha(0.9) if t.dark else t.accent,
        on_ring=t.accent_fg.with_alpha(0.92),
        card_edge=card_edge, card_light=card_light,
        light_at=(0, 1, 0) if shiny else (1, 1, 1),
    )
