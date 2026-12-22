"""The light that the colours of app icons give the glass around them (glass.js, the reflections
layer; shaders/glass.frag for the app's preview). Drawn here from the shader's own numbers.

Up to 1.7.20 every colour in a menu was such a light. A lit tile left a blue stain in the glass, the
sliders of Quick Settings had one all round, and no rule about the pixels could tell a button from an
icon for good. Now the place decides: only glass that holds app icons is lit by them."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from test_glass_draw_pass_1712 import func, main_body

from fedoraglass import palette
from fedoraglass.render import glass as rg
from fedoraglass.settings import Settings

np = pytest.importorskip("numpy")

ROOT = Path(__file__).resolve().parents[1]
FRAG = (ROOT / "fedoraglass/gui/qml/FedoraGlass/shaders/glass.frag").read_text()
W, H = 300, 200                     # the lower left of a start menu, logical px
SIGMA = 15.0                        # the copy of the content: a 30 px blur
BLEED = 0.492                       # the look as it comes (Colour glow 60 %)
BEVEL = 120.0                       # optics.js lensBevel() for a menu this large
GREEN = (46 / 255, 200 / 255, 110 / 255)


def one(pattern: str, text: str) -> float:
    found = re.findall(pattern, text)
    assert len(found) == 1, (pattern, found)
    return float(found[0])


def desktop() -> dict[str, float]:
    body = main_body()
    body = body[body.index("if (mode > 1.5) {"):]
    return {"own": one(r"glow = lightOf\(g\) \* ([\d.]+);", body),
            "mirrored": one(r"glow \+= lightOf\(at\(px - n \* \(2\.0 \* inside \+ 6\.0\)\)\) \* ([\d.]+)\n", body),
            "band": one(r"float outer = max\(min\(bevel, ([\d.]+)\), 1\.0\);", body),
            "gain": one(r"max\(4\.0 \* xo \* \(1\.0 - xo\), xo\) \* ([\d.]+);", body),
            "soft": one(r"glow = vec3\(1\.0\) - exp\(-glow \* bleed \* ([\d.]+)\);", body),
            "tint": one(r"float a = \(1\.0 - exp\(-k \* bleed \* [\d.]+\)\) \* ([\d.]+);", body)}


def preview() -> dict[str, float]:
    body = FRAG[FRAG.index("vec4 glow("):]
    body = body[:body.index("\n}\n")]
    return {"own": one(r"c = lightOf\(px\) \* ([\d.]+);", body),
            "mirrored": one(r"c \+= lightOf\(px - n \* \(2\.0 \* inside \+ 6\.0 \* k\)\) \* ([\d.]+)\n", body),
            "band": one(r"float outer = max\(min\(bev, ([\d.]+) \* k\), 1\.0\);", body),
            "gain": one(r"max\(4\.0 \* xo \* \(1\.0 - xo\), xo\) \* ([\d.]+);", body),
            "soft": one(r"vec3\(1\.0\) - exp\(-c \* bleed \* ([\d.]+)\)", body),
            "tint": one(r"float a = \(1\.0 - exp\(-m \* bleed \* [\d.]+\)\) \* ([\d.]+);", body)}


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
    """The light the glass gets, in steps of 255, under the menu's veil. Only the left and the
    lower edge of the menu are in this cut-out."""
    picture = blurred(mask)[..., None] * np.asarray(colour)

    def light_of(x, y):
        t = picture[np.clip(y, 0, H - 1).astype(int), np.clip(x, 0, W - 1).astype(int)]
        return np.maximum(t - t.min(-1, keepdims=True) - 1 / 255, 0)

    yy, xx = np.mgrid[0:H, 0:W] + 0.5
    sides = np.stack([xx, H - yy])
    inside, side = sides.min(0), sides.argmin(0)
    back = 2 * inside + 6
    mx, my = xx + np.where(side == 0, back, 0), yy - np.where(side == 1, back, 0)
    xo = np.clip(1 - inside / max(min(BEVEL, n["band"]), 1), 0, 1)
    edge = 0.3 * np.maximum(4 * xo * (1 - xo), xo) * n["gain"]        # 0.25 + 0.75 F, F about 0.06
    light = light_of(xx, yy) * n["own"] + light_of(mx, my) * n["mirrored"] * edge[..., None]
    return 255 * (1 - np.exp(-light * BLEED * n["soft"])).max(-1)


@pytest.mark.parametrize("dark", [True, False])
def test_only_glass_that_holds_app_icons_is_lit(dark):
    s = Settings()
    t = palette.build(s, dark=dark)
    cfg = rg.config(s, t)
    lit = {name: part["look"]["bleed"] for name, part in cfg["parts"].items()}
    assert lit["arcmenu"] == cfg["look"]["bleed"] > 0.4
    assert lit["panel"] == pytest.approx(0.7 * lit["arcmenu"], abs=1e-3)      # close to both edges of a thin bar
    # Buttons, sliders, tiles and today's date live in these: they are paint, not lamps.
    assert {k: v for k, v in lit.items() if v} == {k: lit[k] for k in ("panel", "arcmenu")}
    assert set(lit) >= {"quicksettings", "calendar", "overview"} and cfg["menus"]["look"]["bleed"] == 0
    # The app's preview gets the very same numbers.
    looks = rg.preview_looks(t)
    assert {k: looks[k]["bleed"] for k in lit} == lit and not looks["windows"]["bleed"]


def test_a_part_with_its_own_glow_keeps_it():
    s = Settings(parts={"arcmenu": {"bleed": 0.1}, "quicksettings": {"bleed": 1.0}})
    cfg = rg.config(s, palette.build(s, dark=True))
    assert 0.05 < cfg["parts"]["arcmenu"]["look"]["bleed"] < 0.1
    assert cfg["parts"]["quicksettings"]["look"]["bleed"] == 0        # nothing in there may shine


def test_the_menus_own_veil_and_grey_things_give_no_light():
    # What the copy of the content shows is colour less its grey, less the veil's own colour (the
    # theme's box is in that copy too) and half a step for rounding.
    f = func("lightOf")
    assert "vec3 box = vec3(veil_r, veil_g, veil_b) * veil_a;" in f
    assert "vec3 own = box - vec3(min(box.r, min(box.g, box.b))) + vec3(1.0 / 255.0);" in f
    assert "return max(t.rgb - vec3(min(t.r, min(t.g, t.b))) - own, 0.0);" in f

    def light(picture, veil):
        rgb, box = np.array(picture), np.array(veil[:3]) * veil[3]
        return np.maximum(rgb - rgb.min() - (box - box.min() + 1 / 255), 0).max()

    for dark in (True, False):
        s = Settings()
        for part in rg.config(s, palette.build(s, dark=dark))["parts"].values():
            if veil := part["look"].get("veil"):
                r, g, b, a = veil
                eight_bits = [round(c * a * 255) / 255 for c in (r, g, b)]
                assert light(eight_bits, veil) == 0
    assert light((0.8, 0.8, 0.8), (0, 0, 0, 0)) == 0 and light((0.1, 0.4, 0.8), (0, 0, 0, 0)) > 0.6


def test_an_icon_lights_up_the_glass_around_it():
    light = glow(shape(170, 80, 32, 32, 6), (53 / 255, 132 / 255, 228 / 255), desktop())
    assert light[96, 160] > 100 and light[96, 150] > 40       # 10 and 20 px beside it
    assert light[96, 100] < 6                                 # and it ends


@pytest.mark.parametrize("shader", [desktop, preview])
def test_an_icon_has_one_light_and_no_second_spot(shader):
    # "Extensions", the last one of the start menu's list: 22 px from the left edge, 85 px above the
    # lower one. Up to 1.7.20 its light, mirrored at the lower edge, was spread over the whole bevel
    # and stood in the empty glass below it as a second green spot.
    icon = shape(22, H - 85 - 24, 24, 24, 5)
    below = glow(icon, GREEN, shader())[:, 34][H - 85:]
    assert below[0] > 60 and (np.diff(below) <= 1).all()      # it only fades
    old = glow(icon, GREEN, shader() | {"band": BEVEL})[:, 34][H - 85:]
    assert old[45:].max() > old[:60].min() + 8                # the model does see that spot


def test_the_preview_draws_the_desktops_light():
    want, got = desktop(), preview()
    # Half the mirrored light: Qt's blur has a sharper middle, which would show as a second icon.
    assert got == want | {"mirrored": want["mirrored"] / 2}
    # The preview's panes and the look tiles are LookGlass: one recipe for both.
    qml = (ROOT / "fedoraglass/gui/qml/FedoraGlass/LookGlass.qml").read_text()
    assert 'bleed: glass ? Recipe.look(t, part, "bleed", 0) : 0' in qml
    assert "component ShellGlass: LookGlass {" in (ROOT / "fedoraglass/gui/qml/FedoraGlass/PreviewDesktop.qml").read_text()
    assert "bleedGlobal" not in qml
