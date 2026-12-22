"""The light that the content of a menu gives the glass around it (glass.js, the reflections
layer): an icon lights the glass up, a large painted area (a lit tile) does not. Drawn here
over a small Quick Settings menu from the shader's own numbers.

Up to 1.7.20 a lit tile left a blue stain in the middle of the glass, about 40 px above it:
its light, mirrored at the menu's edge, was spread over the whole bevel, a quarter of the menu."""
from __future__ import annotations

import math
import re

import pytest
from test_glass_draw_pass_1712 import func, main_body

np = pytest.importorskip("numpy")

W, H = 374, 289                     # Quick Settings, logical px
SIGMA = 15.0                        # the copy of the content: a 30 px blur
BLEED = 0.492                       # the look as it comes (Colour glow 60 %)
BEVEL = 68.4                        # optics.js lensBevel() for this size
BLUE = (27 / 255, 106 / 255, 203 / 255)
TILE = (160, 45, 22.4)              # width, height, radius
TILES = ((193, 71), (19, 129), (193, 129))      # Dark Style, Do Not Disturb, Glass


def one(pattern: str, text: str) -> float:
    found = re.findall(pattern, text)
    assert len(found) == 1, (pattern, found)
    return float(found[0])


def numbers() -> dict[str, float]:
    search, body = func("paintNear"), main_body()
    body = body[body.index("if (mode > 1.5) {"):body.index("if (light_glass > 0.5) {")]
    assert "min(colourAt(p + 2.0 * d), max(colourAt(p + d), colourAt(p + 3.0 * d)))" in search
    assert "mc *= 1.0 - paintNear(mp);" in body and "glow *= 1.0 - paintNear(px);" in body
    return {"ring": one(r"vec2 d = ([\d.]+) \* vec2\(cos", search),
            "from": one(r"smoothstep\(([\d.]+), [\d.]+, paint\)", search),
            "to": one(r"smoothstep\([\d.]+, ([\d.]+), paint\)", search),
            "own": one(r"vec3 glow = .*\* ([\d.]+);", body),
            "mirrored": one(r"vec3 mc = .*\* ([\d.]+);", body),
            "band": one(r"float outer = max\(min\(bevel, ([\d.]+)\), 1\.0\);", body),
            "back": one(r"vec2 mp = px - n \* \(2\.0 \* inside \+ ([\d.]+)\);", body),
            "gain": one(r"max\(4\.0 \* xo \* \(1\.0 - xo\), xo\) \* ([\d.]+);", body),
            "soft": one(r"glow = vec3\(1\.0\) - exp\(-glow \* bleed \* ([\d.]+)\);", main_body())}


def shape(x: float, y: float, w: float, h: float, r: float):
    yy, xx = np.mgrid[0:H, 0:W] + 0.5
    qx, qy = abs(xx - x - w / 2) - w / 2 + r, abs(yy - y - h / 2) - h / 2 + r
    d = np.minimum(np.maximum(qx, qy), 0) + np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) - r
    return np.clip(0.5 - d, 0, 1)


def blurred(mask):
    reach = int(3.5 * SIGMA)
    k = np.exp(-0.5 * (np.arange(-reach, reach + 1) / SIGMA) ** 2)
    k /= k.sum()
    for axis in (0, 1):
        mask = np.apply_along_axis(lambda v: np.convolve(np.pad(v, reach, mode="edge"), k, "valid"), axis, mask)
    return mask


def glow(mask, colour, n: dict[str, float]):
    """The light the glass gets, in steps of 255, under the menu's veil."""
    picture = blurred(mask)[..., None] * np.asarray(colour)

    def at(x, y):
        return picture[np.clip(y, 0, H - 1).astype(int), np.clip(x, 0, W - 1).astype(int)]

    def colour_at(x, y):
        t = at(x, y)
        return ((x >= 0) & (y >= 0) & (x <= W) & (y <= H)) * (t.max(-1) - t.min(-1))

    def paint_near(x, y):
        most = np.zeros((H, W))
        for i in range(8):
            dx, dy = (n["ring"] * f(i * math.pi / 4) for f in (math.cos, math.sin))
            c1, c2, c3 = (colour_at(x + k * dx, y + k * dy) for k in (1, 2, 3))
            most = np.maximum(most, np.minimum(c2, np.maximum(c1, c3)))
        t = np.clip((most - n["from"]) / (n["to"] - n["from"]), 0, 1)
        return (t * t * (3 - 2 * t))[..., None]

    yy, xx = np.mgrid[0:H, 0:W] + 0.5
    sides = np.stack([xx, W - xx, yy, H - yy])
    inside, side = sides.min(0), sides.argmin(0)
    back = 2 * inside + n["back"]
    mx = xx + np.choose(side, [1, -1, 0, 0]) * back
    my = yy + np.choose(side, [0, 0, 1, -1]) * back
    own, mirrored = at(xx, yy), at(mx, my)
    xo = np.clip(1 - inside / max(min(BEVEL, n["band"]), 1), 0, 1)
    edge = 0.3 * np.maximum(4 * xo * (1 - xo), xo) * n["gain"]        # 0.25 + 0.75 F, F about 0.06
    light = (own - own.min(-1, keepdims=True)) * n["own"] * (1 - paint_near(xx, yy))
    light = light + (mirrored - mirrored.min(-1, keepdims=True)) * n["mirrored"] * (1 - paint_near(mx, my)) * edge[..., None]
    return 255 * (1 - np.exp(-light * BLEED * n["soft"])).max(-1)


def test_a_lit_tile_leaves_no_stain_in_the_glass():
    w, h, r = TILE
    tiles = sum(shape(x, y, w, h, r) for x, y in TILES)
    glass = sum(shape(x - 2, y - 2, w + 4, h + 4, r + 2) for x, y in TILES) == 0
    light = glow(tiles, BLUE, numbers()) * glass
    assert light.max() < 15                                   # was 137
    assert (light > 6).sum() < 200                            # was 25,692 px, a quarter of the menu
    # Spread over the whole bevel again, the mirrored light would come back.
    assert light[20:45, 200:350].max() < 2


def test_an_icon_still_lights_up_the_glass_around_it():
    light = glow(shape(170, 130, 32, 32, 6), (53 / 255, 132 / 255, 228 / 255), numbers())
    assert light[146, 160] > 100 and light[146, 150] > 40     # 10 and 20 px beside it
    assert light[146, 110] < 6                                # and it ends


def test_the_model_sees_the_stain_of_1_7_20():
    # The old numbers: the light spread over the whole bevel.
    n = numbers()
    w, h, r = TILE
    tiles = sum(shape(x, y, w, h, r) for x, y in TILES)
    assert glow(tiles, BLUE, n | {"band": BEVEL, "from": 0.9, "to": 1.0})[20:45, 200:350].max() > 80
