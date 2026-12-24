"""One GTK 3 sheet that is light over the light half of a GTK 3 theme and dark over its dark half.

~/.config/gtk-3.0/gtk.css is the same file for every app, and GTK 3 has no media queries. But an
app may ask for the dark half of the theme on a light desktop: GIMP and Lutris always do, many
picture and video viewers too. GTK then puts our light sheet on top of the dark theme, and up to
1.7.20 GIMP's title and disabled menu items and Lutris' first page could not be read.

One thing does know the half an app runs with: `theme_text_color`, which every GTK 3 theme defines,
is close to black in the light half and close to white in the dark one. And GTK 3 can add colours
up: mix(a, b, w) is a + (b - a) * w for each channel, w may be more than 1, and the result is cut
off at 0 and 1. So:

    lg_half = mix(grey, theme_text_color, 100)        black in the light half, white in the dark
    mix(lg_half, L / 2, 2)      = L - lg_half         L in the light half, black in the dark
    mix(1 - D, lg_half / 2, 2)  = lg_half - (1 - D)   black in the light half, D in the dark
    the sum of the last two                           L in the light half, D in the dark

In the light half that gives the very colours of the light sheet. How see-through a colour is
cannot be calculated from another one, so in the dark half it stays the light sheet's too, and D
is moved until it looks as it should on what lies behind it.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from ..color import Color

_COLOR = re.compile(r"rgba?\(\d+,\d+,\d+(?:,[\d.]+)?\)")

_HALF = """\
/* The colours that differ between light and dark. An app that asks for the dark half of the GTK 3
   theme by itself (GIMP, Lutris) gets the dark ones. How this works: render/halves.py */
@define-color lg_half mix(rgb(50%,50%,50%), alpha(@theme_text_color, 100), 100);
@define-color lg_half_2 mix(rgb(0,0,0), @lg_half, 0.5);
"""


def _parse(css: str) -> Color:
    r, g, b, *a = css[css.index("(") + 1:-1].split(",")
    return Color(int(r) / 255, int(g) / 255, int(b) / 255, float(a[0]) if a else 1.0)


def over(c: Color, behind: Color) -> Color:
    """What `c` looks like on top of the solid colour `behind`."""
    return behind.mix(c.with_alpha(1), c.a).with_alpha(1)


def _as_dense(c: Color, alpha: float, behind: Color) -> Color:
    """The colour that looks like `c` over `behind` while it is `alpha` solid."""
    seen = over(c, behind)

    def channel(s: float, b: float) -> float:
        return min(1.0, max(0.0, b + (s - b) / alpha))
    return Color(channel(seen.r, behind.r), channel(seen.g, behind.g), channel(seen.b, behind.b))


def either(light: Color, dark: Color, behind: Color) -> str:
    """The GTK 3 expression for `light` in the light half and `dark`, over `behind`, in the dark.
    Just `light` where the two look the same, as most shadows do."""
    d = _as_dense(dark, light.a, behind)
    if d.css == light.with_alpha(1).css:
        return light.css
    rest = Color(1 - d.r, 1 - d.g, 1 - d.b)
    as_light = f"mix(@lg_half, mix(rgb(0,0,0), {light.with_alpha(1).css}, 0.5), 2)"
    as_dark = f"mix({rest.css}, @lg_half_2, 2)"
    both = f"mix(rgb(0,0,0), mix({as_light}, {as_dark}, 0.5), 2)"
    return both if light.a >= 0.999 else f"alpha({both}, {light.a:g})"


def join(light: str, dark: str, behind: Callable[[Color], Color]) -> str:
    """The light sheet with every colour that is another one in the dark sheet made to follow the
    half of the theme. Both come from one template, so they differ only in their numbers.
    behind: what a colour of the dark sheet lies on."""
    texts, others = _COLOR.split(light), _COLOR.split(dark)
    if len(texts) != len(others):       # not the same rules: rather only the light half than a mix-up
        return light
    names: dict[str, str] = {}
    out = [texts[0]]
    for a, b, text in zip(_COLOR.findall(light), _COLOR.findall(dark), texts[1:]):
        if a != b and _parse(a).a > 0 and (both := either(_parse(a), _parse(b), behind(_parse(b)))) != a:
            a = "@" + names.setdefault(both, f"lg_either_{len(names) + 1}")
        out += [a, text]
    lines = [f"@define-color {name} {both};\n" for both, name in names.items()]
    head, start, rest = "".join(out).partition("@define-color ")
    return "".join([head, _HALF, *lines, "\n", start, rest])
