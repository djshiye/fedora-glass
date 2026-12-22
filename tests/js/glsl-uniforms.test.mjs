// Shader uniforms (glsl.js): every uniform the glass and genie shaders declare is
// set from JavaScript, and only ever through Shader.set, which hands GL typed
// floats (set_uniform_float). 0 arrives as 0, with no nudge.
import assert from 'node:assert/strict';
import {readFileSync, readdirSync} from 'node:fs';
import {test} from 'node:test';

import {Shader, ShaderBase, snippet, textureFrame, uniformNames, withShader} from '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/glsl.js';

const EXT = new URL('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/', import.meta.url);
const read = f => readFileSync(new URL(f, EXT), 'utf8');
// The source without its // comments (shader text included).
const code = f => read(f).replace(/\/\/[^\n]*/g, '');

function shaderSource(file, name) {
    const m = read(file).match(new RegExp(`(?:export )?const ${name} = \`([^\`]*)\`;`));
    assert.ok(m, `${name} in ${file}`);
    return m[1];
}

// The keys of every object literal passed to one of `calls`, e.g. setFloats({a: 1})
// or GLASS.set(this, {a: 1}).
function keysSet(file, calls) {
    const src = code(file);
    const keys = new Set();
    for (const call of calls) {
        const re = new RegExp(`${call.replace('.', '\\.')}\\((?:this,\\s*)?\\{`, 'g');
        for (const m of src.matchAll(re)) {
            let i = m.index + m[0].length, depth = 1, body = '';
            for (; depth > 0; i++) {
                const ch = src[i];
                depth += '([{'.includes(ch) ? 1 : ')]}'.includes(ch) ? -1 : 0;
                body += depth === 1 ? ch : ' ';
            }
            for (const k of body.matchAll(/(?:^|,)\s*([A-Za-z_]\w*)\s*:/g))
                keys.add(k[1]);
        }
    }
    return keys;
}

class FakeEffect {
    constructor() {
        this.slots = new Map();
        this.calls = [];
    }
    get_uniform_location(name) {
        if (!this.slots.has(name))
            this.slots.set(name, this.slots.size);
        return this.slots.get(name);
    }
    set_uniform_float(loc, n, values) {
        this.calls.push({loc, n, values});
    }
    add_glsl_snippet(hook, decls, code, replace) {
        this.snippet = {hook, decls, code, replace};
    }
}

const SHADERS = [
    {file: 'glass.js', name: 'SHADER', calls: ['setFloats', '_set', 'GLASS.setOn']},
    {file: 'animations.js', name: 'GENIE_SHADER', calls: ['_set', 'GENIE.set']},
    {file: 'backdrop.js', name: 'TONE_SHADER', calls: ['setTone', 'TONE.set']},
];

for (const {file, name, calls} of SHADERS) {
    test(`${name}: splits into a Cogl snippet that reads cogl_sampler0`, () => {
        const src = shaderSource(file, name);
        const {decls, code} = snippet(src);
        assert.doesNotMatch(src, /\btex\b\s*,|sampler2D/);
        assert.match(src, /texture2D\(cogl_sampler0,/);
        assert.doesNotMatch(src, /texture2D\((?!cogl_sampler0,)/);
        assert.doesNotMatch(decls, /void main/);
        assert.match(code, /cogl_color_out/);
    });

    test(`${name}: every uniform it declares is set from ${file}, and nothing else`, () => {
        const declared = new Set(uniformNames(shaderSource(file, name)));
        const set = keysSet(file, calls);
        // The texture frame comes from glsl.js's textureFrame, handed straight to a set call.
        if (new RegExp(`(${calls.map(c => c.replace('.', '\\.')).join('|')})\\((this, )?textureFrame\\(`).test(code(file)))
            for (const k of Object.keys(textureFrame(3, 3, {width: 0, height: 0})))
                set.add(k);
        assert.ok(declared.size >= 3);
        assert.deepEqual([...declared].filter(k => !set.has(k)), [], 'declared but never set');
        assert.deepEqual([...set].filter(k => !declared.has(k)), [], 'set but not declared');
    });
}

test('no module sets a uniform any other way', () => {
    for (const f of readdirSync(EXT).filter(n => n.endsWith('.js'))) {
        const src = code(f);
        // GNOME 50's Clutter.ShaderEffect source API compiles one program per pane.
        assert.doesNotMatch(src, /set_uniform_value|set_shader_source|get_static_shader_source/, f);
        if (f !== 'glsl.js')
            assert.doesNotMatch(src, /Clutter\.ShaderEffect|Shell\.GLSLEffect\b(?! copies)/, `${f} must extend ShaderBase`);
        if (f !== 'glsl.js')
            assert.doesNotMatch(src, /set_uniform_float/, `${f} must go through Shader.set`);
    }
});

test('whole numbers arrive as typed floats, 0 as exactly 0', () => {
    const shader = new Shader(shaderSource('glass.js', 'SHADER'));
    const e = new FakeEffect();
    shader.set(e, {ceil_y: 0, mode: 3, width: 1920, hl: 0.55});
    assert.deepEqual(e.calls.map(c => [c.n, c.values]), [[1, [0]], [1, [3]], [1, [1920]], [1, [0.55]]]);
    assert.ok(Object.is(e.calls[0].values[0], 0));
});

test('each effect keeps its own uniform slots; looked up once', () => {
    const shader = new Shader(shaderSource('animations.js', 'GENIE_SHADER'));
    const a = new FakeEffect(), b = new FakeEffect();
    let lookups = 0;
    const count = e => {
        const get = e.get_uniform_location.bind(e);
        e.get_uniform_location = n => (lookups++, get(n));
    };
    count(a);
    count(b);
    for (let p = 0; p <= 1; p += 0.25) {
        shader.set(a, {progress: p});
        shader.set(b, {progress: 1 - p});
    }
    assert.equal(lookups, 2);
    assert.deepEqual(a.calls.map(c => c.values[0]), [0, 0.25, 0.5, 0.75, 1]);
    assert.deepEqual(b.calls.map(c => c.values[0]), [1, 0.75, 0.5, 0.25, 0]);
});

function quietly(fn) {
    const warn = console.warn;
    const warned = [];
    console.warn = m => warned.push(m);
    try {
        fn();
    } finally {
        console.warn = warn;
    }
    return warned;
}

test('a bad name or value is skipped with one warning, never thrown (it runs mid-paint)', () => {
    const shader = new Shader(shaderSource('glass.js', 'SHADER'));
    const e = new FakeEffect();
    const warned = quietly(() => {
        assert.doesNotThrow(() => shader.set(e, {nope: 1, ptr_x: NaN, ptr_y: Infinity, ptr_k: 0.5, press: undefined}));
        assert.doesNotThrow(() => shader.set(e, {nope: 2, hl: 0.25}));
    });
    assert.deepEqual(e.calls.map(c => c.values[0]), [0.5, 0.25]);
    assert.ok(!e.slots.has('nope'));
    assert.equal(warned.length, 1);
    assert.match(warned[0], /no uniform nope/);
});

test('build adds one replacing fragment snippet', () => {
    const shader = new Shader(shaderSource('glass.js', 'SHADER'));
    const e = new FakeEffect();
    shader.build(e);
    assert.equal(e.snippet.hook, 'fragment');
    assert.equal(e.snippet.replace, true);
    assert.equal(e.snippet.code.trim().endsWith(';'), true);
});

// At a fractional display scale (Dino's 125 %) the effect texture is in screen
// pixels and the pane in logical ones; the shader works in logical pixels, or the
// glass is drawn at the wrong size and place (a stray box in menus and the panel).

test('the texture frame is in the pane\'s own pixels at any display scale', () => {
    const pane = (width, height, scale) => ({width, height, get_resource_scale: () => scale});
    assert.deepEqual(textureFrame(203, 53, pane(200, 50, 1)), {tex_w: 203, tex_h: 53, org_x: 2, org_y: 2});
    const f = textureFrame(Math.ceil(203 * 1.25), Math.ceil(53 * 1.25), pane(200, 50, 1.25));
    assert.ok(Math.abs(f.tex_w - 203) < 1 && Math.abs(f.tex_h - 53) < 1, JSON.stringify(f));
    assert.equal(f.org_x, 2);
    assert.equal(f.org_y, 2);
    assert.deepEqual(textureFrame(406, 106, pane(200, 50, 2)), {tex_w: 203, tex_h: 53, org_x: 2, org_y: 2});
});

test('the genie maps its offscreen texture with textureFrame', () => {
    for (const f of ['animations.js']) {
        assert.match(code(f), /textureFrame\(w, h, a\)/, f);
        assert.doesNotMatch(code(f), /tex_w: w/, f);
    }
});

test('a clipped pane starts where Clutter frames its clip', () => {
    // Clutter frames the clip, grown as _clutter_actor_box_enlarge_for_effects does.
    const pane = {width: 300, height: 200, has_clip: true, get_clip: () => [47, 0, 253, 200], get_resource_scale: () => 1};
    const f = textureFrame(256, 203, pane);
    assert.equal(f.org_x, -45);    // the texture starts 2 px before the clip, 45 px into the pane
    assert.equal(f.org_y, 2);
});


// The glass draws with a Cogl pipeline of its own (one program for every pane).
test('glass uniforms go to its pipeline as 1f, looked up once, 0 as exactly 0', () => {
    const shader = new Shader(shaderSource('glass.js', 'SHADER'));
    const looked = [], calls = [];
    const p = {
        get_uniform_location: name => (looked.push(name), name === 'width' ? 7 : looked.length),
        set_uniform_1f: (loc, v) => calls.push([loc, v]),
    };
    const at = new Map();
    shader.setOn(p, at, {width: 1920, ceil_y: 0, nope: 1, hl: NaN});
    shader.setOn(p, at, {width: 800});
    assert.deepEqual(calls, [[7, 1920], [2, 0], [7, 800]]);
    assert.ok(Object.is(calls[1][1], 0));
    assert.deepEqual(looked, ['width', 'ceil_y']);
});

// GNOME 51 removed Shell.GLSLEffect; the same shaders run as a Clutter.ShaderEffect.
test('on GNOME 51 uniforms are set by name, as floats', () => {
    const shader = new Shader(shaderSource('glass.js', 'SHADER'));
    const calls = [];
    const e = {set_uniform_float: (name, n, values) => calls.push([name, n, values])};
    shader.set(e, {ceil_y: 0, width: 1920, nope: 1, hl: NaN});
    assert.deepEqual(calls, [['ceil_y', 1, [0]], ['width', 1, [1920]]]);
});

test('each GNOME gets the one shader vfunc its base class has', () => {
    const shader = new Shader(shaderSource('glass.js', 'SHADER'));
    const K = withShader(class extends ShaderBase {}, shader);
    // The test stubs have no Shell.GLSLEffect, like GNOME 51.
    assert.equal(typeof K.prototype.vfunc_get_static_snippet, 'function');
    assert.equal(K.prototype.vfunc_build_pipeline, undefined);
});

test('the GNOME 51 snippet carries the same shader, replacing the fragment hook', () => {
    const src = shaderSource('glass.js', 'SHADER');
    const shader = new Shader(src);
    const snip = shader.cogl();
    const parts = snippet(src);
    assert.equal(snip.hook, 'fragment');
    assert.equal(snip.decls, parts.decls);
    assert.equal(snip.post, null);
    assert.equal(snip.replace, parts.code);
});

// The glass's overall backdrop brightness ("adapt", "lift") is the same for every
// pixel of a pane, so its four texture reads run once per corner in a vertex snippet
// and reach the fragment shader as the varying fg_bl (they were four reads per pixel).
function adaptVertex() {
    const m = read('glass.js').match(/const ADAPT_VERTEX = \{\s*decls: `([^`]*)`,\s*code: `([^`]*)`,\s*\};/);
    assert.ok(m, 'ADAPT_VERTEX in glass.js');
    return {decls: m[1], code: m[2]};
}

test('the backdrop brightness is read once per corner, not per pixel', () => {
    const frag = shaderSource('glass.js', 'SHADER');
    const v = adaptVertex();
    assert.match(frag, /varying float fg_bl;/);
    assert.match(v.decls, /varying float fg_bl;/);
    assert.match(frag, /float bl = fg_bl;/);
    assert.doesNotMatch(frag, /at\(size \* 0\.5/);
    assert.match(v.code, /fg_bl = 0\.0;/);
    // Cogl already declares the sampler in the vertex stage: declaring it again is a
    // compile error, and then no glass draws at all.
    assert.doesNotMatch(v.decls, /sampler2D/);
    assert.match(v.decls, /texture2DLod\(cogl_sampler0,/);
    // Its uniforms are the fragment shader's own, so the JS sets them already.
    const fragNames = new Set(uniformNames(frag));
    for (const n of uniformNames(v.decls))
        assert.ok(fragNames.has(n), `vertex uniform ${n} is declared by the glass shader too`);
});

// A light menu half over a white window was a dull grey on its other half: the milk goes by the
// whole pane, which was bright enough. How much of the pane lies over something dark now lifts
// the floor of light glass. The same sums as the shader's, in linear light.
test('light glass over a window and a dark wallpaper has no grey half', () => {
    const frag = shaderSource('glass.js', 'SHADER');
    const v = adaptVertex();
    for (const s of [frag, v.decls])
        assert.match(s, /varying float fg_dark;/);
    assert.match(v.decls, /\$\{PANE_DARK\}/);
    assert.match(v.code, /if \(lift > 0\.001\) \{[^}]*fg_dark = paneDark\(four, corner, side\);/);
    const rule = shaderSource('optics.js', 'PANE_DARK');
    const [, lo, hi] = rule.match(/vec4 d = vec4\(1\.0\) - smoothstep\(vec4\(([\d.]+)\), vec4\(([\d.]+)\), four\);/).map(Number);
    assert.match(rule, new RegExp(`vec4 e = vec4\\(1\\.0\\) - smoothstep\\(vec4\\(${lo.toFixed(2)}\\), vec4\\(${hi.toFixed(2)}\\), edge\\);`));
    assert.match(rule, /vec4 edge = max\(side, max\(corner\.xzxy, corner\.ywzw\)\);/);
    assert.match(rule, /return min\(dot\(d, vec4\(0\.5\)\) \+ dot\(e, vec4\(1\.0\)\), 1\.0\);/);
    const LIGHT_FLOOR = Number(frag.match(/const float LIGHT_FLOOR = ([\d.]+);/)[1]);
    // Asked of what the floor comes to, not of the look's own: a frosted look has next to none
    // (0.001, its veil alone keeps the text readable), and kept its grey half.
    assert.match(frag, /float least = light_glass > 0\.5 \? mix\(floor_y, max\(floor_y, LIGHT_FLOOR\), fg_dark\) : 0\.0;\s*if \(least > OFF\) \{/);
    const smooth = (a, b, x) => { const t = Math.min(Math.max((x - a) / (b - a), 0), 1); return t * t * (3 - 2 * t); };
    // Corners: top left, top right, bottom left, bottom right. Sides: top, bottom, left, right.
    const LIGHT = [0.95, 0.95, 0.95, 0.95];
    const dark = (four, corner = LIGHT, side = LIGHT) => {
        const [tl, tr, bl, br] = corner, [t, b, l, r] = side;
        const edge = [Math.max(t, tl, tr), Math.max(b, bl, br), Math.max(l, tl, bl), Math.max(r, tr, br)];
        const d = y => 1 - smooth(lo, hi, y);
        return Math.min(four.reduce((n, y) => n + d(y) * 0.5, 0) + edge.reduce((n, y) => n + d(y), 0), 1);
    };
    const eased = (Y, floor, d) => {
        const least = floor + (Math.max(floor, LIGHT_FLOOR) - floor) * d, knee = Math.min(1.5 * least, 0.95);
        return Y < knee ? knee - (knee - least) * (1 - Math.exp(-(knee - Y) / (knee - least))) : Y;
    };
    // Two quarters over the starfield, two over a white window: the dark half is light glass too.
    assert.equal(dark([0.04, 0.95, 0.06, 0.95]), 1);
    for (const floor of [0.104, 0.001, 0])
        assert.ok(eased(0.003, floor, dark([0.04, 0.95, 0.06, 0.95])) >= LIGHT_FLOOR, `floor ${floor}`);
    // One quarter of the four: on the way there, so a window dragged behind it brings no jump.
    assert.equal(dark([0.04, 0.95, 0.95, 0.95]), 0.5);
    // Nearly all of it over the window, with a strip of the dark wallpaper along the bottom: no
    // quarter sees the strip, and it was the same dull grey. Something small and dark near an
    // edge (a heading, a picture in the window) is no strip and changes nothing.
    assert.equal(dark(LIGHT, [0.95, 0.95, 0.01, 0.02], [0.95, 0.01, 0.95, 0.95]), 1);
    assert.equal(dark(LIGHT, [0.01, 0.95, 0.01, 0.95], [0.95, 0.95, 0.02, 0.95]), 1);
    assert.equal(dark(LIGHT, LIGHT, [0.95, 0.01, 0.95, 0.95]), 0);
    assert.equal(dark(LIGHT, [0.95, 0.95, 0.95, 0.01], LIGHT), 0);
    // A vivid wallpaper all over: the floor stays where the text needs it, the glass keeps its colour.
    assert.equal(dark([0.5, 0.5, 0.5, 0.5], [0.5, 0.5, 0.5, 0.5], [0.5, 0.5, 0.5, 0.5]), 0);
    assert.ok(eased(0.2, 0.104, 0) < 0.22);
    // Darker behind is never lighter in front.
    for (const d of [0, 0.5, 1]) {
        for (let Y = 0; Y < 0.99; Y += 0.01)
            assert.ok(eased(Y + 0.01, 0.104, d) > eased(Y, 0.104, d), `Y ${Y} dark ${d}`);
    }
});

// Where the edge's bend is held back from (unfold) is the same for every pixel of a pane
// at rest: found once per corner in the vertex stage, not by 18 refractions per pixel of
// the edge. Both stages use the one lens profile, so they can never disagree.
test('the edge\'s knee is found once per corner; only pixels under a press find their own', () => {
    const src = read('glass.js');
    const frag = shaderSource('glass.js', 'SHADER');
    const v = adaptVertex();
    // The profile lives in optics.js, which the app's preview pastes in too.
    const profile = shaderSource('optics.js', 'LENS_PROFILE');
    assert.match(src, /import \{LENS_PROFILE, OPTICS_GLSL, PANE_DARK\} from '\.\/optics\.js';/);
    for (const fn of ['float squircleSlope(float x)', 'float bendAt(float x, float squircle)', 'float lensDepth(vec2 h)',
        'float lensBevel(vec2 h)', 'float unfoldKnee(float K, float squircle)'])
        assert.ok(profile.includes(fn), fn);
    assert.equal(frag.split('${LENS_PROFILE}').length, 2, 'the pixel stage has the profile, once');
    assert.equal(v.decls.split('${LENS_PROFILE}').length, 2, 'and so has the vertex stage');
    for (const stage of [frag, v.decls]) {
        assert.match(stage, /varying float fg_knee;/);
        assert.match(stage, /varying float fg_knee_bend;/);
        assert.match(stage, /const float IOR = 1\.5;/);
        assert.ok(stage.indexOf('const float IOR') < stage.indexOf('${LENS_PROFILE}'), 'IOR is declared before the profile reads it');
    }
    // The same rest thickness and edge width in both stages.
    assert.match(v.code, /fg_knee = unfoldKnee\(0\.85 \* lensBevel\(fg_h\) \/ max\(lensDepth\(fg_h\), 1e-3\), lens_share\);/);
    assert.match(v.code, /fg_knee_bend = bendAt\(fg_knee, lens_share\);/);
    assert.match(v.code, /vec2 fg_h = max\(vec2\(shape_w, shape_h\) \* 0\.5 - vec2\(pad\), vec2\(1\.0\)\);/);
    assert.match(frag, /vec2 h = max\(whole \* 0\.5 - vec2\(pad\), vec2\(1\.0\)\);/);
    assert.match(frag, /float th = lensDepth\(h\) \* \(1\.0 \+ deep \* tch\);/);
    assert.match(frag, /float bevel = lensBevel\(h\);\s*bevel \*= 1\.0 \+ 0\.6 \* deep \* tch;/);
    // At rest the pixel takes the corner's; under a press (the glass is thicker there) its own.
    const unfold = frag.slice(frag.indexOf('float unfold('), frag.indexOf('// A Gaussian-blurred edge'));
    assert.match(unfold, /float lo = fg_knee, bent = fg_knee_bend;\s*if \(given > 1e-4\) \{\s*lo = unfoldKnee\(K, squircle\);\s*bent = bendAt\(lo, squircle\);/);
    assert.doesNotMatch(unfold, /for \(/, 'no search per pixel outside unfoldKnee');
    assert.match(frag, /unfold\(x, th, bevel, lens_share, deep \* tch\)/);
    // The profile is spliced in by name: no second copy of it anywhere.
    assert.equal(src.split('float unfoldKnee(').length, 1);
    assert.equal(read('optics.js').split('float unfoldKnee(').length, 2);
});

test('build adds the vertex snippet, then the replacing fragment snippet', () => {
    const v = adaptVertex();
    const shader = new Shader(shaderSource('glass.js', 'SHADER'), v);
    const added = [];
    shader.build({add_glsl_snippet: (hook, decls, code, replace) => added.push({hook, decls, code, replace})});
    assert.deepEqual(added.map(s => [s.hook, s.replace]), [['vertex', false], ['fragment', true]]);
    assert.equal(added[0].code, v.code);
    const snip = shader.coglVertex();
    assert.equal(snip.hook, 'vertex');
    assert.equal(snip.post, v.code);
    assert.equal(shader.coglVertex(), snip);    // one snippet, shared by every pane
    assert.equal(new Shader(shaderSource('glass.js', 'SHADER')).coglVertex(), null);
});

test('the lens pipeline every pane copies has the vertex snippet too', () => {
    const src = code('glass.js');
    assert.match(src, /lensTemplate\.add_snippet\(GLASS\.cogl\(\)\);\s*lensTemplate\.add_snippet\(GLASS\.coglVertex\(\)\);/);
});

// NVIDIA's driver gets a newer GLSL from Cogl than Mesa does, and rejects the texture
// functions removed after GLSL 1.40 ("texture2DLod is removed after version 140"): the
// whole glass program then failed to link and no glass was drawn anywhere (2026-11-17).
// texture2DLod may only stand in the old-GLSL branch of a __VERSION__ check.
test('no texture2DLod outside a GLSL version check (NVIDIA rejects it)', () => {
    for (const file of readdirSync(EXT).filter(f => f.endsWith('.js'))) {
        const lines = read(file).split('\n');
        let oldBranch = false;
        lines.forEach((line, i) => {
            if (/^#if __VERSION__ >= 130/.test(line))
                oldBranch = false;
            else if (/^#else/.test(line))
                oldBranch = true;
            else if (/^#endif/.test(line))
                oldBranch = false;
            if (/\btexture2DLod\s*\(/.test(line) && !line.trim().startsWith('//'))
                assert.ok(oldBranch, `${file}:${i + 1} uses texture2DLod outside "#if __VERSION__ >= 130 ... #else"`);
        });
    }
});

test("the far side's shade lies on dark glass only: on light glass it was a grey frame inside the edge", () => {
    const m = code('glass.js').match(/if \(shadow > OFF && x > 0\.0 && light_glass < 0\.5\) \{[^}]*col\.rgb \*= 1\.0 - (\S+) \* away/);
    assert.ok(m, 'the shade asks how light the glass is');
    assert.equal(Number(m[1]), 0.08);
});

// optics.js caustic(), on the side away from the light of a menu: the colour (0..1) at x.
function caustic(c, x) {
    const smooth = (a, b, v) => {
        const t = Math.min(1, Math.max(0, (v - a) / (b - a)));
        return t * t * (3 - 2 * t);
    };
    const luma = v => 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2];
    const L = y => 116 * Math.cbrt(y) - 16;
    const gather = x * smooth(1, 0.88, x);
    if (gather <= 0)
        return c;
    let dL = 15 * gather;
    let lin = c.map(v => v ** 2.2);
    const Y = Math.max(luma(lin), 1e-6);
    lin = lin.map(v => Y + (v - Y) * (1 - 0.25 * gather));
    const mc = Math.max(...lin, 1e-6), soft = Math.min(...lin) / mc;
    let most = Math.min(Y / mc, 1);
    most += (1 - most) * 0.08 * soft * soft;
    dL *= Math.min(1, Math.max(0, (L(most) - L(Y)) / 15));
    const Yn = ((L(Y) + dL * smooth(0, 20, L(Y)) + 16) / 116) ** 3;
    let up = lin.map(v => v * Math.min(Yn / Y, 1 / mc));
    const k = Math.min(0.08 * soft * soft, Math.max(0, (Yn - luma(up)) / Math.max(1 - luma(up), 1e-4)));
    up = up.map(v => v + (1 - v) * k);
    return up.map(v => v ** (1 / 2.2));
}

test('the light at the edge comes up evenly on light glass, and as ever on dark', () => {
    // The model above, held to the shader's own lines.
    const src = read('optics.js');
    for (const line of ['most += (1.0 - most) * 0.08 * soft * soft;',
        'dL *= clamp((116.0 * pow(most, 1.0 / 3.0) - 16.0 - Ls) / 15.0, 0.0, 1.0);',
        'float gather = x * smoothstep(1.0, 0.88, x);', 'float dL = 15.0 * facing * gather * mix(0.85, 1.0, wide);'])
        assert.ok(src.includes(line), line);
    const across = c => Array.from({length: 19}, (_, px) => caustic(c.map(v => v / 255), px / 18 * 0.88)[1] * 255);
    // Light glass over a dark wallpaper, a blue and a warm one: near white, with little room above
    // it. Cut off at the top, the light was full 2 px in: a paler band with a hard inner line.
    for (const c of [[236, 237, 247], [226, 236, 250], [246, 238, 226]]) {
        const row = across(c), steps = row.slice(1).map((v, i) => v - row[i]);
        assert.ok(Math.min(...steps) > -0.01 && Math.max(...steps) < 1, `${c}: ${steps.map(v => v.toFixed(2))}`);
        const half = row[9] - row[0], all = row[18] - row[0];
        assert.ok(all > 0.5 && half < 0.65 * all, `${c}: still rising past the middle`);
    }
    // Dark glass has all the room it needs: 15 steps of lightness, as before.
    const L = v => 116 * Math.cbrt((v / 255) ** 2.2) - 16;
    const dark = across([70, 72, 80]);
    assert.ok(Math.abs(L(dark[18]) - L(dark[0]) - 15 * 0.88) < 0.6);
});
