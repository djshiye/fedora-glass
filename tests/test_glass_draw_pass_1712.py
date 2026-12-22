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
    own = s.index("glow *= 1.0 - paintNear(px);")
    mirrored = s.index("mc *= 1.0 - paintNear(mp);")
    assert "vec3 vbox = vec3(veil_r, veil_g, veil_b) * veil_a;" in s[:own]
    assert s[:own].rstrip().endswith("if (WORTH(need > 0.004 + 2.6 * vChroma))")
    assert s[:mirrored].rstrip().endswith("if (WORTH(max(mc.r, max(mc.g, mc.b)) > 0.0005 + 1.6 * vChroma))")


def test_text_shade_search_runs_only_where_it_can_shade_by_half_a_step():
    s = main_body()
    assert "float shMost = text_shade * smoothstep(0.01, 0.12, lit);" in s
    # WORTH(): the release check "twins" can force every shortcut off (exact > 0.5).
    assert "if (WORTH(shMost > 0.002)) {" in s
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


# Finding glass-look-6 -------------------------------------------------------------


def test_dispersion_reads_once_where_its_rainbow_is_under_a_third_of_a_px():
    s = main_body()
    i = s.index("bool split = ")
    gate = s[i:s.index("if (th > 0.01) {", i)]
    # The two ends are pure maths, worked out before any read.
    assert "at(" not in gate
    assert "o450 = throughGlass(N, cauchy(0.45, B), th) * keep;" in gate
    assert "oRed = throughGlass(N, cauchy(lite > 0.5 ? 0.63 : 0.65, B), th) * keep;" in gate
    assert "split = WORTH(dot(o450 - oRed, o450 - oRed) >= 0.1225);" in gate
    block = s[s.index("if (th > 0.01) {", i):s.index("if (solid > 0.5)", i)]
    assert "if (split && lite > 0.5) {" in block and "} else if (split) {" in block
    # The two ends are reused, not refracted again.
    assert "cauchy(0.45" not in block and "cauchy(0.65" not in block and "cauchy(0.63" not in block
    assert "at(pxi + o450)" in block and "at(pxi + oRed)" in block


# Finding glass-look-7 -------------------------------------------------------------


def test_dither_lies_on_the_px_drawn_into_and_is_triangular():
    d = func("dither")
    assert "gl_FragCoord.xy" in d
    assert d.count("grain(") == 2
    s = main_body()
    assert "col.rgb += vec3(dither() / 255.0) * col.a;" in s
    assert "grain(px) / 255.0" not in s


def test_content_light_is_dithered_too():
    assert "min(c * 255.0, vec3(1.0))" in func("dithered")
    s = main_body()
    mode2 = s[s.index("if (mode > 1.5) {"):s.index("float shortIce")]
    assert "vec4(dithered(hue * a), a)" in mode2
    assert "vec4(dithered((glow + thin.rgb) * (1.0 - sh) + edgeLight + iceLight)" in mode2


# Finding glass-look-5 -------------------------------------------------------------


def test_edge_line_is_averaged_across_the_px():
    s = shader()
    assert "uniform float px_size;" in s
    e = func("edgeLines")
    # Never tested against 0.0 (a uniform never set): 1 px then.
    assert "px_size > OFF ? min(px_size, 2.0) : 1.0" in e
    assert "float a = d - fw / 3.0;" in e and "linesAt(a, n, L)" in e
    assert "linesAt(d, n, L)" in e and "linesAt(d + fw / 3.0, n, L)" in e
    assert "clamp(0.5 + d / fw, 0.0, 1.0)" in e
    # Both places that draw the line (panel and menus, the rim over a window) use it.
    m = main_body()
    assert m.count("float ln = min(1.0, edgeLines(-sd, n, L) * rim);") == 2
    assert "rimLine(inside" not in m


def _line(i: float) -> float:
    """rimLine * 0.42 + edgeLine * 0.12 on a side facing the light (glass.js)."""
    if i <= 0:
        return 0.0
    along = i / (1.22 * 1.25)
    rim = (1 - along ** 1.5) * smoothstep(0.0, 0.25, i) if along < 1 else 0.0
    edge = smoothstep(0.0, 0.2, i) * (1 - smoothstep(0.4, 0.9, i))
    return rim * 0.42 + edge * 0.12


def _energy(scale: float, phase: float, aa: bool) -> float:
    """How much line a side shows, summed over the screen px across it."""
    fw, tot = 1 / scale, 0.0
    for j in range(-3, 8):
        d = (j + 0.5 - phase) * fw              # the px's centre, px in from the edge
        cov = min(max(0.5 + d, 0.0), 1.0)
        if cov <= 0:
            continue
        if aa:
            covered = min(max(0.5 + d / fw, 0.0), 1.0)
            s = _line(d - fw / 3) + _line(d) + _line(d + fw / 3)
            ln = min(1.0, s * 1.09 / 3 / max(covered, 0.25))
        else:
            ln = min(1.0, _line(max(d, 0.0)))
        tot += ln * cov * fw
    return tot


def test_edge_line_is_as_bright_wherever_the_edge_falls_between_px():
    for scale in (1.0, 1.25, 1.5, 2.0):
        new = [_energy(scale, p, True) for p in (0, 0.25, 0.5, 0.75)]
        assert max(new) / min(new) < 1.2, (scale, new)
    old = [_energy(1.25, p, False) for p in (0, 0.25, 0.5, 0.75)]
    assert max(old) / min(old) > 2.0        # as it was: up to 2.6 times
    # At 100 % with the edge on a px boundary the line is as bright as before.
    assert abs(_energy(1.0, 0, True) / _energy(1.0, 0, False) - 1) < 0.02
