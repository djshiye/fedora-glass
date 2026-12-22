"""The app's preview draws the Shell's glass (glass.frag next to glass.js): the lens's profile and
the light on the edge are one GLSL text, optics.js, pasted word for word into the preview; the
smoke, the brightness ceiling and the clear lens edge are the Shell's lines; the light rests where
the Shell's does and turns to the pointer once per pane. So the preview shows what Apply gives."""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from fedoraglass.palette import build
from fedoraglass.render import glass as render_glass
from fedoraglass.settings import Settings

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "fedoraglass/data/extension/liquid-glass@djshiye.github.io"
SHADERS = ROOT / "fedoraglass/gui/qml/FedoraGlass/shaders"
FRAG = SHADERS / "glass.frag"


def _optics() -> dict:
    if not shutil.which("node"):
        pytest.skip("needs node")
    script = (f"import('{(EXT / 'optics.js').as_uri()}').then(M => process.stdout.write(JSON.stringify("
              "{lens: M.LENS_PROFILE, optics: M.OPTICS_GLSL, dark: M.PANE_DARK})))")
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def test_the_preview_shares_the_shells_optics_word_for_word():
    """One lens and one light: optics.js in glass.js (pixel and vertex stage) and in glass.frag."""
    o = _optics()
    for name in ("float squircleSlope(", "float bendAt(float x, float squircle)", "float lensDepth(",
                 "float lensBevel(", "float unfoldKnee("):
        assert name in o["lens"], name
    for name in ("vec2 throughGlass(", "float cauchy(", "float grain(", "vec2 jitter(", "vec2 lightDir(",
                 "vec3 caustic(", "float rimLine(", "float edgeLine(", "float glint(", "vec3 vivid("):
        assert name in o["optics"], name
    frag = FRAG.read_text()
    assert o["optics"] in frag, "glass.frag's optics differ from optics.js OPTICS_GLSL: copy it over"
    assert o["lens"] in frag, "glass.frag's lens differs from optics.js LENS_PROFILE: copy it over"
    assert o["dark"] in frag, "glass.frag's paneDark differs from optics.js PANE_DARK: copy it over"
    js = (EXT / "glass.js").read_text()
    assert js.count("${LENS_PROFILE}") == 2 and js.count("${PANE_DARK}") == 1 and "${OPTICS_GLSL}" in js
    # No second copy of a shared function left behind in either shader.
    for name in ("float rimLine(", "float glint(", "vec3 caustic(", "float squircleSlope(", "vec2 lightDir(", "float paneDark("):
        assert name not in js, name
        assert frag.count(name) == 1, name


def test_the_preview_draws_the_shells_smoke_ceiling_and_clear_edge():
    """Over a bright wallpaper dark glass is the calm smoke the desktop draws: the same lines."""
    js, frag = _squash((EXT / "glass.js").read_text()), _squash(FRAG.read_text())
    for line in (
        "float clearEdge = lens_share > 0.5 ? smoothstep(0.35, 0.95, x) : 0.0;",
        "col.rgb = min(vivid(col.rgb, 1.0 + 0.3 * clearEdge), vec3(col.a));",
        "col.rgb = mix(col.rgb, vec3(0.157, 0.157, 0.165) * col.a, haze * (1.0 - 0.75 * clearEdge));",
        "float cy = ceil_y * (1.0 + 1.6 * clearEdge * clearEdge * smoothstep(0.06, 0.3, hue));",
        "cy *= mix(0.7, 1.0, smoothstep(-0.9, 0.9, dot(sq2, L",
        "float Yc = knee + room * (1.0 - exp(-(Yl - knee) / room));",
        "Yl = max(min(Yp, Ya * 1.5), 1e-5);",
        # the reflections: faded in from the flat top, a press catches more, matt under ice
        "a *= smoothstep(0.0, 0.25, x);",
        "float spec = near + tch;",
        "a *= 1.0 - 0.8 * iceF.x * iceOn;",
        # the sheen: even along a long bar, dark glass only (the preview's names on the right)
        ("if (rim > OFF && light_glass < 0.5) {", "if (rimL > OFF && lightGlass < 0.5) {"),
        ("col.rgb = min(col.rgb + vec3(0.07 * rim * smoothstep(-0.4, 1.1, dot(sq, L))) * col.a, vec3(col.a));",
         "col.rgb = min(col.rgb + vec3(0.07 * rimL * smoothstep(-0.4, 1.1, dot(sq, LIGHT))) * col.a, vec3(col.a));"),
        # the glint: 60 % weaker on light glass
        ("* 0.85 * rim * (1.0 - 0.6 * light_glass)", "* 0.85 * rimL * (1.0 - 0.6 * lightGlass)"),
    ):
        shell, preview = line if isinstance(line, tuple) else (line, line.replace("dot(sq2, L", "dot(sq2, LIGHT"))
        assert _squash(shell) in js, shell
        assert _squash(preview) in frag, preview


def test_the_preview_draws_the_shells_milk_and_its_floor():
    """Light glass is as milky in the preview as on the desktop: the taskbar was grey there and white here."""
    js, frag = _squash((EXT / "glass.js").read_text()), _squash(FRAG.read_text())
    for shell, preview in (
        ("const float LIGHT_FLOOR = 0.70;",) * 2,
        ("float m = lift * (1.0 - smoothstep(0.06, 0.5, bl));",) * 2,
        ("vec3 up = col.rgb + vec3(gap * m) * col.a;",) * 2,
        ("col.rgb = min(mix(up, milk * col.a, 0.3 * m), vec3(col.a));",
         "col.rgb = min(mix(up, milk.rgb * col.a, 0.3 * m), vec3(col.a));"),
        ("vec2 e = q * 1.86;", "vec2 e = c * 0.93;"),       # q is half of c: the same points
        ("fg_dark = paneDark(four, corner, side);", "dark = paneDark(four, corner, side);"),
        ("float least = light_glass > 0.5 ? mix(floor_y, max(floor_y, LIGHT_FLOOR), fg_dark) : 0.0; if (least > OFF) {",
         "float least = lift > OFF ? mix(floor_y, max(floor_y, LIGHT_FLOOR), dark) : 0.0; if (least > OFF) {"),
        ("float knee = min(1.5 * least, 0.95);",) * 2,
        ("float Yc = knee - room * (1.0 - exp(-(knee - Yp) / room));",) * 2,
    ):
        assert shell in js, shell
        assert preview in frag, preview
    looks = render_glass.preview_looks(build(Settings(), dark=False))
    # The preview's panes, its close-up of an edge and the look tiles all draw LookGlass,
    # which hands the lift, milk and floor on; the veil asks for the lift (glassrecipe.js).
    qml = (SHADERS.parent / "LookGlass.qml").read_text()
    recipe = (SHADERS.parent / "glassrecipe.js").read_text()
    preview = (SHADERS.parent / "PreviewDesktop.qml").read_text()
    for part in ("panel", "arcmenu", "quicksettings", "calendar", "windows"):
        assert looks[part]["lift"] > 0 and looks[part]["floor"] > 0 and len(looks[part]["milk"]) == 3, part
    assert qml.count('"lift", 0)') == 1 and qml.count('"milk", [') == 1 and qml.count('"floor", 0)') == 1
    assert recipe.count('"lift", 0)') == 1
    assert preview.count("LookGlass {") == 2 and "GlassSurface {" not in preview
    for part, look in render_glass.preview_looks(build(Settings(), dark=True)).items():
        assert "lift" not in look and "floor" not in look, part


def test_the_line_of_light_ends_at_the_edge():
    """rimLine raises how far in a pixel lies to a power: outside the edge (the soft outer half px) that
    has no value, and the round corners got a row of white dots. Both shaders ask first."""
    js, frag = _squash((EXT / "glass.js").read_text()), _squash(FRAG.read_text())
    assert "return d <= 0.0 ? 0.0 : rimLine(d, n, L)" in js
    assert re.search(r"float ln = rimL > OFF && inside > 0\.0 \? .*rimLine\(inside, n, LIGHT\)", frag)
    assert frag.count("rimLine(") == 2      # what it is, and the one place that draws it


def test_the_preview_light_rests_and_turns_as_the_shells():
    """The room's light comes from DEFAULT_LOOK.lightAngle, and turns towards the pointer once
    per pane (lightDir), not from each pixel: that drew a spot following the pointer."""
    js, frag = (EXT / "glass.js").read_text(), FRAG.read_text()
    angle = math.radians(float(re.search(r"lightAngle: (-?\d+(?:\.\d+)?),", js).group(1)))
    x, y = (float(v) for v in re.search(r"const vec2 ROOM = vec2\(([-\d.]+), ([-\d.]+)\);", frag).groups())
    assert x == pytest.approx(math.cos(angle), abs=1e-5) and y == pytest.approx(math.sin(angle), abs=1e-5)
    assert "LIGHT = lightDir(toPtr, c, ROOM, ptrK);" in frag
    assert "vec2 L = lightDir(toPtr, h, vec2(hl_x, hl_y), ptr_k);" in js
    assert "/ max(length(toPtr)" not in frag
    # The edge sees as far as on the desktop, in preview px.
    reach = float(re.search(r"^const ENV_REACH = (\d+);", js, re.M).group(1))
    assert f"const float ENV_REACH = {reach:.1f};" in frag and "REACH = ENV_REACH * k;" in frag


def test_the_compiled_preview_shader_is_up_to_date(tmp_path):
    """glass.frag.qsb is what the app loads: it must be built from glass.frag as it is now."""
    qsb = next((p for p in (Path("/opt/qsbv/lib/python3.12/site-packages/PySide6/qsb"), Path("/opt/qtv/bin/pyside6-qsb"))
                if p.exists()), None) or shutil.which("pyside6-qsb")
    if not qsb:
        pytest.skip("needs Qt's qsb")
    out = tmp_path / "glass.frag.qsb"
    subprocess.run([str(qsb), "--qt6", "-o", str(out), str(FRAG)], check=True, capture_output=True,
                   env={"LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin"})
    assert out.read_bytes() == (SHADERS / "glass.frag.qsb").read_bytes(), \
        "rebuild glass.frag.qsb: qsb --qt6 -o glass.frag.qsb glass.frag"


@pytest.mark.parametrize("dark", [True, False])
def test_the_preview_gets_each_parts_look_as_the_extension_does(dark):
    """preview_looks is config()'s per-part look: the app's preview reads its glare, rim, smoke,
    ceiling and veil from there, never from a second recipe of its own."""
    s = Settings()
    t = build(s, dark=dark)
    looks, cfg = render_glass.preview_looks(t), render_glass.config(s, t)
    for name, part in cfg["parts"].items():
        assert looks[name] == part["look"], name
    assert looks["panel"] == cfg["panel"]["look"]
    assert looks["windows"] == cfg["windows"]["look"]
    assert looks["panel"]["highlight"] == t.parts["panel"]["glare"]
    assert ("haze" in looks["panel"]) == dark and ("ceiling" in looks["panel"]) == dark
