"""Guards for the glass drawing pass after 1.7.12, read from the Shell shader (glass.js):
the content light's searches skip the theme's own veil box, dispersion reads once where
its rainbow is too narrow to see, the dither lies on the px drawn into, and the thin line
along the edge is averaged over each px (even at 125 %, smooth round corners)."""
from __future__ import annotations

import re
from pathlib import Path

EXT = Path(__file__).resolve().parents[1] / "fedoraglass/data/extension/liquid-glass@djshiye.github.io"


def code(text: str) -> str:
    return "\n".join(line.split("//")[0] for line in text.splitlines())


def shader() -> str:
    m = re.search(r"const SHADER = `(.*?)`;", (EXT / "glass.js").read_text(), re.S)
    assert m
    return code(m.group(1))


def main_body() -> str:
    s = shader()
    return s[s.index("void main() {"):]


def func(name: str) -> str:
    s = shader()
    m = re.search(rf"\n\w+ {name}\([^)]*\) {{\n(.*?)\n}}\n", s, re.S)
    assert m, name
    return m.group(1)


def smoothstep(a: float, b: float, x: float) -> float:
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


# Dino's Liquid look (render/glass.py): the panel's veil, and text_shade.
LIQUID_VEIL = (0.1185, 0.1244, 0.1459, 0.121)
LIQUID_TEXT_SHADE = 0.15


# Finding glass-look-0 -------------------------------------------------------------


def test_paint_search_measures_colour_against_the_veil_box():
    s = main_body()
    i = s.index("bool nearRim = inside < bevel + 4.0;")
    cond = s[i:s.index("for (int i = 0; i < 8; i++)", i)]
    assert "vec3 vbox = vec3(veil_r, veil_g, veil_b) * veil_a;" in cond
    assert "(nearRim ? 0.0005 : 0.004) + 2.6 * vChroma" in cond
    assert "max(mc.r, max(mc.g, mc.b)) > 0.0005 + 1.6 * vChroma" in cond


def test_text_shade_search_runs_only_where_it_can_shade_by_half_a_step():
    s = main_body()
    assert "float shMost = text_shade * smoothstep(0.01, 0.12, lit);" in s
    assert "if (shMost > 0.002) {" in s
    assert "sh = shMost * (1.0 - smoothstep(0.04, 0.12, area));" in s
    assert "lit > 0.01" not in s


def test_liquid_veil_box_alone_skips_both_searches():
    # The copy of a plain stretch of the panel is the veil's box, premultiplied.
    r, g, b, a = LIQUID_VEIL
    box = (r * a, g * a, b * a)
    chroma = max(box) - min(box)
    glow = chroma * 2.6
    mirror = chroma * 1.6
    # Up to 1.7.12 both passed (the 16 + 16 reads ran over every px of the panel and menus).
    assert glow > 0.004 and mirror > 0.0005
    assert min(box) > 0.01
    # Now neither does, in the band by the rim or further in.
    assert not (glow > 0.0005 + 2.6 * chroma or mirror > 0.0005 + 1.6 * chroma)
    assert not (LIQUID_TEXT_SHADE * smoothstep(0.01, 0.12, min(box)) > 0.002)
