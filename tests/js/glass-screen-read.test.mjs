// A menu's glass reading what is behind it from the screen (GNOME 51, see SCREEN_READ in
// glass.js), on a graphics card: video behind a menu stays as smooth as it plays, where the
// copies were held to a few redraws a second. Two screens at 125 %, side by side.
import assert from 'node:assert/strict';
import {test} from 'node:test';

import {loadGlass} from './glass-harness.mjs';

class Actor {
    constructor(...a) {
        this._h = new Map();
        this._n = 1;
        this._kids = [];
        Object.assign(this, {x: 0, y: 0, width: 0, height: 0, visible: true, mapped: true, has_clip: false, effects: []});
        this._init?.(...a);
    }
    _init(props = {}) { Object.assign(this, props); }
    connect(s, fn) { const id = this._n++; this._h.set(id, [s, fn]); return id; }
    disconnect(id) { this._h.delete(id); }
    emit(s, ...a) { for (const [n, fn] of [...this._h.values()]) if (n === s) fn(this, ...a); }
    add_effect_with_name(n, e) { e.name = n; this.effects.push(e); e.get_actor = () => this; }
    remove_effect(e) { this.effects = this.effects.filter(x => x !== e); e.get_actor = () => null; }
    add_child(c) { this._kids.push(c); }
    get_children() { return this._kids; }
    set_child_above_sibling() {}
    set_child_below_sibling() {}
    set_position(x, y) { this.x = x; this.y = y; }
    set_size(w, h) { this.width = w; this.height = h; }
    set_clip(...c) { this.has_clip = true; this.clip = c; }
    remove_clip() { this.has_clip = false; }
    get_clip() { return this.clip; }
    show() { this.visible = true; }
    hide() { this.visible = false; }
    queue_redraw() {}
    get_stage() { return global.stage; }
    destroy() { this.emit('destroy'); }
    get_paint_opacity() { return 255; }
    get_transformed_position() { return [this.x, this.y]; }
    get_transformed_size() { return [this.width, this.height]; }
    get_transformed_extents() {
        return {get_x: () => this.x, get_y: () => this.y, get_width: () => this.width, get_height: () => this.height};
    }
}

// A window that tells of each new picture its app sends ('damaged', as a Wayland window does).
class Window extends Actor {
    static $gtype = {signals: ['damaged']};
}

let T = 1e9;     // GLib.get_monotonic_time(), in us
const fb = () => ({get_width: () => 3200, get_height: () => 1800});
const view = (x, hz = 60) => ({fb: fb(), get_scale: () => 1.25, get_framebuffer() { return this.fb; },
    get_refresh_rate: () => hz, get_layout(r) { Object.assign(r, {x, y: 0, width: 2560, height: 1440}); }});
const views = [view(0), view(2560)];
let asked = 0;
const stage = Object.assign(new Actor(), {get_size: () => [5120, 1440],
    get_context: () => ({get_backend: () => ({get_cogl_context: () => ({})})}), peek_stage_views: () => views});
globalThis.fake = {Actor, ui: new Actor(), made: {}, now: () => T, timeouts: {add: () => 1, remove() {}}};
globalThis.global = {stage, display: {get_n_monitors: () => 2, get_monitor_geometry: i => ({x: 2560 * i, y: 0, width: 2560, height: 1440})},
    compositor: {get_laters: () => ({add: () => 1, remove() {}})},
    backend: {is_rendering_hardware_accelerated: () => { asked++; return true; }}};

const {GlassPane, setSmoothGlass, screenReadState} = await loadGlass({paint: true, version: '51.0'});
const DIRTY = 1;
const IN = 0, PART = 2;     // Mtk.RegionOverlap
const root = () => ({kids: [], add_child(c) { this.kids.push(c); }});
const made = n => globalThis.fake.made[n] ?? 0;
const find = (node, kind) => node.kind === kind ? node : node.kids?.map(k => find(k, kind)).find(Boolean) ?? null;

// One frame of screen v: the redraw area holds all of the menu (whole) or only part of it.
// dirty: whether the pane drew itself anew (asked to: queueFull); a frame that redraws part of
// the menu for the window behind it and nothing else draws the pane as it was.
function frame(pane, v, {whole = true, into = v.fb, us = 16667, dirty = true, clip = null} = {}) {
    const node = root();
    clip ??= {contains_rectangle: () => (whole ? IN : PART)};
    stage.emit('before-paint', v);
    pane._glass.vfunc_paint_node(node, {get_redraw_clip: () => clip, get_framebuffer: () => into}, dirty ? DIRTY : 0);
    stage.emit('after-paint', v);
    T += us;
    return node;
}

function menu(x = 100, y = 100, w = 400, h = 200) {
    const pane = new GlassPane('glass');
    stage.add_child(pane);
    pane.place(x, y, w, h, [12, 12, 12, 12], x, y);
    pane.setReadable(true);
    let queued = 0;
    pane.queueFull = () => { queued++; };
    pane.queued = () => queued;
    return pane;
}

test('with Smoother glass off (as it ships) a menu keeps to the copies, and the card is not asked', () => {
    const pane = menu();
    assert.equal(pane._reads, false);
    const blits = made('BlitNode');
    frame(pane, views[0]);
    assert.equal(made('BlitNode') - blits, 0, 'no read');
    assert.equal(asked, 0, 'nothing asked of the driver for a setting that is off');
    pane.destroy();
    stage._kids = stage._kids.filter(k => k !== pane);
});

test('turned on, a menu already open reads the screen at once; turned off, it goes back to the copies', () => {
    const pane = menu();
    assert.equal(pane._reads, false);
    setSmoothGlass(true);
    assert.equal(pane._reads, true, 'the open menu took it up');
    const blits = made('BlitNode');
    frame(pane, views[0]);
    assert.equal(made('BlitNode') - blits, 1, 'and reads in its next frame');
    setSmoothGlass(false);
    assert.equal(pane._reads, false);
    setSmoothGlass(true);       // on for the tests below
    assert.equal(pane._reads, true);
    pane.destroy();
    stage._kids = stage._kids.filter(k => k !== pane);
});

test('on a graphics card a menu reads the screen, and the card is asked only once', () => {
    const a = menu(), b = menu(300, 300);
    assert.equal(a._reads, true);
    assert.equal(b._reads, true);
    assert.equal(asked, 1);
    assert.equal(screenReadState(), 'yes', 'what the app is told: menus can read here');
    assert.equal(asked, 1);
});

test('a frame that redraws all of the menu reads what is behind it, in the screen\'s own px', () => {
    const pane = menu();
    const blits = made('BlitNode');
    const node = frame(pane, views[0]);
    assert.equal(made('BlitNode') - blits, 1, 'one read');
    assert.equal(pane._glass.reads, 1);
    const blit = find(node, 'BlitNode');
    assert.equal(blit.args[0], views[0].fb, 'from the screen being drawn');
    const x0 = Math.floor(pane.x * 1.25), y0 = Math.floor(pane.y * 1.25);
    assert.deepEqual(blit.blit, [x0, y0, 0, 0, Math.ceil((pane.x + pane.width) * 1.25) - x0,
        Math.ceil((pane.y + pane.height) * 1.25) - y0]);
    const passes = node.kids.filter(k => k.kind === 'LayerNode').map(k => find(k, 'PipelineNode')?.args[0]);
    const {pics, pipes} = pane._glass._soft;
    assert.deepEqual(passes.slice(-2), pipes, 'and blurred as the copies are');
    assert.deepEqual(pipes.map(p => p.tex), pics.map(p => p.tex));
    const {step_x, step_y, sigma} = Object.fromEntries(pipes[0].uniforms);
    assert.deepEqual([step_x, step_y, sigma > 0], [0, 1 / pics[0].h, true], 'up and down');
    assert.equal(pipes[1].uniforms.get('step_x'), 1 / pics[0].w, 'then sideways');
    // The video behind plays on: each frame that redraws all of the menu reads again, none held.
    for (let i = 0; i < 5; i++)
        frame(pane, views[0]);
    assert.equal(pane._glass.reads, 6);
    assert.equal(pane._glass.throttled ?? 0, 0);
});

// GNOME's blur node made three textures for every read, and each stayed until GJS next collected:
// a video under an open menu left hundreds of MB behind every ten seconds.
test('a video under the menu makes no new textures, however long it plays', () => {
    const pane = menu();
    frame(pane, views[0]);
    const textures = made('Texture2D'), reads = pane._glass.reads;
    for (let i = 0; i < 120; i++)
        frame(pane, views[0]);
    assert.equal(pane._glass.reads - reads, 120);
    assert.equal(made('Texture2D'), textures);
    assert.equal(made('BlurNode'), 0);
    // Another size needs its own; closed, the menu holds none.
    pane.place(100, 100, 500, 300, [12, 12, 12, 12], 100, 100);
    frame(pane, views[0]);
    assert.ok(made('Texture2D') > textures);
    pane._glass.drop();
    assert.equal(pane._glass._soft, null);
});

test('a frame that redraws only part of the menu keeps its picture and asks for all of it', () => {
    const pane = menu();
    frame(pane, views[0]);
    const blits = made('BlitNode');
    frame(pane, views[0], {whole: false});
    assert.equal(made('BlitNode') - blits, 0, 'no read of a half-drawn screen');
    assert.equal(pane._glass.deferred, 1);
    assert.equal(pane.queued(), 1, 'the next frame redraws all of it, and reads it');
    assert.equal(pane._glass._stale, true);
});

test('drawn into anything but its screen (a screenshot), the menu keeps to the copies', () => {
    const pane = menu();
    frame(pane, views[0]);
    const blits = made('BlitNode');
    frame(pane, views[0], {into: fb()});
    assert.equal(made('BlitNode') - blits, 0);
    assert.equal(pane._glass.throttled, 1, 'the copies, held to their redraw limit as before');
});

test('a window behind with a new picture asks a reading menu for all of it, at once', () => {
    const pane = menu();
    const win = new Window();
    win.meta_window = {get_buffer_rect: () => ({x: 0, y: 0, width: 800, height: 600})};
    pane.setSources([win]);
    const asks = () => {
        const before = pane.queued();
        win.emit('damaged');
        return pane.queued() - before;
    };
    assert.equal(asks(), 1);
    pane.mapped = false;
    assert.equal(asks(), 0, 'not while the menu is hidden');
    pane.mapped = true;
    pane.setReadable(false);
    assert.equal(asks(), 0, 'nor once it no longer reads (its copies follow the window)');
});

function windowBehind(pane) {
    const win = new Window();
    win.meta_window = {get_buffer_rect: () => ({x: 0, y: 0, width: 800, height: 600})};
    pane.setSources([win]);
    return () => {      // the window has a new picture: did the menu ask for all of itself?
        const before = pane.queued();
        win.emit('damaged');
        return pane.queued() - before;
    };
}

test('a window whose changes land away from the menu soon stops asking for all of it', () => {
    const pane = menu();
    frame(pane, views[0]);
    const change = windowBehind(pane);
    let asked = 0;
    for (let i = 0; i < 50; i++, T += 16667)
        asked += change();
    assert.equal(asked, 50, 'at first every change asks, so a video behind is read in its own frame');
    T += 300e3;     // a second on
    assert.equal(change(), 0, 'one change goes by unasked');
    // GNOME draws nothing of the menu for it: the window changes elsewhere (a chat beside it).
    for (let i = 0; i < 120; i++, T += 16667)
        assert.equal(change(), 0);
    assert.ok(pane.unasked >= 121);
    // A change of it lands on the menu after all: GNOME draws that part (the menu keeps its
    // picture and asks for all of itself, see the frame that redraws only part of it).
    frame(pane, views[0], {whole: false});
    assert.equal(change(), 1, 'its changes ask again');
});

test('a window whose changes reach the menu keeps asking, and checks ever more seldom', () => {
    const pane = menu();
    frame(pane, views[0]);
    const change = windowBehind(pane);
    const t0 = T, unasked = [];
    // A video behind the menu, 60 frames a second for 40 s: each frame redraws part of it.
    for (let i = 0; i < 2400; i++) {
        const t = T, asked = change();
        if (!asked)
            unasked.push((t - t0) / 1e6);
        frame(pane, views[0], {whole: asked > 0});
    }
    assert.equal(unasked.length, 5, `one frame shown late, at ${unasked.map(t => t.toFixed(2))} s`);
    const gaps = unasked.slice(1).map((t, i) => t - unasked[i]);
    for (const [gap, want] of gaps.map((g, i) => [g, [2, 4, 8, 16][i]]))
        assert.ok(Math.abs(gap - want) < 0.1, `checks ${gaps.map(g => g.toFixed(2))} s apart`);
    assert.ok(Math.abs(unasked[0] - 1) < 0.1);
    assert.equal(pane._glass.reads, 1 + 2400 - 5, 'every other frame read in its own frame');
});

test('a reading menu keeps its samples on its own screen', () => {
    // Mostly on the right screen, 60 px over the seam onto the left one.
    const pane = menu(2500, 100, 400, 200);
    const sent = k => pane._glass._sent.get(k);
    assert.equal(sent('valid_x0'), 2560 - pane._stage[0], 'cut at the seam');
    pane.setReadable(false);
    assert.equal(sent('valid_x0'), 0, 'copies reach across, as before');
    pane.setReadable(true);
    assert.equal(sent('valid_x0'), 2560 - pane._stage[0]);
});

test('on a screen faster than 120 Hz a menu reads every 2nd or 3rd frame, about 120 times a second', () => {
    const old = views[0];
    try {
        for (const [hz, want] of [[60, 60], [120, 120], [144, 72], [165, 83], [240, 120], [360, 120]]) {
            views[0] = view(0, hz);     // a screen the glass has not seen: it looks the screens up again
            const pane = menu();
            const us = 1e6 / hz;
            frame(pane, views[0], {us});
            const reads = pane._glass.reads;
            // A game behind the menu changes every frame, each frame painted a little early or late.
            for (let i = 0; i < hz; i++)
                frame(pane, views[0], {us: us + (i % 2 ? 0.2 : -0.2) * us});
            const got = pane._glass.reads - reads;
            assert.ok(Math.abs(got - want) <= 1, `${hz} Hz: ${got} reads in a second, want ${want}`);
            if (want < hz)
                assert.ok(pane._glass.spaced >= hz - want - 1, 'the frames between keep the picture');
        }
    } finally {
        views[0] = old;
    }
});

test('a menu that moves reads at once, also on a fast screen', () => {
    const old = views[0];
    try {
        views[0] = view(0, 240);
        const pane = menu();
        frame(pane, views[0], {us: 4167});
        const reads = pane._glass.reads;
        pane.place(140, 100, 400, 200, [12, 12, 12, 12], 140, 100);
        frame(pane, views[0], {us: 4167});
        assert.equal(pane._glass.reads - reads, 1, 'no picture of where it was');
    } finally {
        views[0] = old;
    }
});

test('on a fast screen a window behind asks for all of the menu only for the frames that read', () => {
    const old = views[0];
    try {
        views[0] = view(0, 240);
        const pane = menu();
        const us = 1e6 / 240;
        frame(pane, views[0], {us});
        const change = windowBehind(pane);
        const reads = pane._glass.reads;
        let asked = 0, whole = 0, owed = false;
        // A game behind the menu: a new picture before every frame.
        for (let i = 0; i < 240; i++) {
            const early = 300 + (i % 3) * 1700;     // its pictures come 0.3 to 3.7 ms before a frame
            T -= early;
            const got = change();
            T += early;
            asked += got;
            owed ||= got > 0;
            whole += owed;
            const before = pane.queued();
            frame(pane, views[0], {whole: owed, dirty: owed, us});
            owed = pane.queued() > before;      // the frame asked for all of the pane in the next
        }
        const got = pane._glass.reads - reads;
        assert.ok(Math.abs(got - 120) <= 2, `${got} reads in a second`);
        assert.ok(asked <= 122, `the window asked for all of the menu ${asked} times, not for every frame`);
        assert.ok(whole <= 122, `${whole} frames redrew all of the menu`);
    } finally {
        views[0] = old;
    }
});

test('on a fast screen the last change before a pause is still read', () => {
    const old = views[0];
    try {
        views[0] = view(0, 240);
        const pane = menu();
        const us = 1e6 / 240;
        frame(pane, views[0], {us});
        frame(pane, views[0], {whole: false, dirty: false, us});
        const change = windowBehind(pane);
        T -= 1000;
        assert.equal(change(), 1, 'a change for the frame after next asks');
        T += 1000;
        frame(pane, views[0], {us});
        const reads = pane._glass.reads;
        // The game's last picture comes right after that read: too soon to ask for all of the menu.
        T -= 1000;
        assert.equal(change(), 0);
        T += 1000;
        const before = pane.queued();
        frame(pane, views[0], {whole: false, dirty: false, us});
        assert.equal(pane.queued() - before, 1, 'the frame that showed it asks for all of the next');
        frame(pane, views[0], {us});
        assert.equal(pane._glass.reads - reads, 1, 'and that one reads it');
    } finally {
        views[0] = old;
    }
});

// A window's glass as windows.js places it: the pane reaches past the window for its blur and
// rim, and is cut (set_clip) where the window meets the taskbar. Its queueFull is GNOME's:
// the next frame redraws the pane as a whole.
// cut: [left, top, right, bottom], how far in from the pane's edges it is cut.
function windowPane(x, y, w, h, cut) {
    const pane = menu(x, y, w, h);
    const [l, t, r, b] = cut;
    pane.set_clip(l, t, pane.width - l - r, pane.height - t - b);
    pane.queueFull = () => {
        pane._q = (pane._q ?? 0) + 1;
        pane._glass._full = true;
    };
    pane.queued = () => pane._q ?? 0;
    return pane;
}

// What GNOME redraws when a pane asks for all of itself: what it shows, its clip taken off
// (Clutter's paint volume of a clipped actor is its clip), and nothing more.
function redrawOf(pane) {
    const [cx, cy, cw, ch] = pane.has_clip ? pane.clip : [0, 0, pane.width, pane.height];
    const x1 = pane.x + cx, y1 = pane.y + cy, x2 = x1 + cw, y2 = y1 + ch;
    return {contains_rectangle: r => (r.x >= Math.floor(x1) && r.y >= Math.floor(y1) &&
        r.x + r.width <= Math.ceil(x2) && r.y + r.height <= Math.ceil(y2) ? IN : PART)};
}

test('the window in use, cut where it meets the taskbar, reads the screen when what it shows is redrawn', () => {
    // A maximized window on the left screen, above a 48 px taskbar: its glass is cut at the
    // screen's edges and at the taskbar, which its blur and rim reach under.
    const pane = windowPane(0, 0, 2560, 1392, [35, 35, 35, 35]);
    assert.ok(pane.x < 0 && pane.y + pane.height > 1392, 'the pane reaches past the window');
    const blits = made('BlitNode');
    for (let i = 0; i < 10; i++)
        frame(pane, views[0], {clip: redrawOf(pane)});
    assert.equal(made('BlitNode') - blits, 10, 'every frame of the video behind it is read');
    assert.equal(pane._glass.deferred ?? 0, 0);
    assert.equal(pane.queued(), 0, 'and nothing more is asked of GNOME');
});

test('glass that is never redrawn whole stops asking for it and follows the copies', () => {
    // 1.9.0: up to here the window in use asked for all of itself, got the same frame
    // again, and asked again, on every frame for as long as it was in use: the whole
    // desktop lagged with Smoother glass on.
    const pane = windowPane(200, 200, 800, 600, [0, 0, 0, 0]);
    const never = {contains_rectangle: () => PART};
    const change = windowBehind(pane);
    const blits = made('BlitNode');
    frame(pane, views[0], {clip: never});
    frame(pane, views[0], {clip: never});
    assert.equal(pane._glass.noRead, 1, 'it found out within two frames');
    const asked = pane.queued();
    for (let i = 0; i < 120; i++) {
        assert.equal(change(), 0, 'changes behind no longer ask');
        frame(pane, views[0], {clip: never, dirty: pane._glass._full});
    }
    assert.equal(made('BlitNode') - blits, 0, 'no reads');
    assert.ok((pane._glass.deferred ?? 0) <= 1, `kept its picture and asked ${pane._glass.deferred} times`);
    assert.ok(pane.queued() - asked <= 1, `asked ${pane.queued() - asked} times in two seconds`);
    // Moved, it tries the screen again.
    pane.place(300, 200, 800, 600, [12, 12, 12, 12], 300, 200);
    pane._placed = 'moved';
    assert.equal(pane._glass.readBlocked(pane), false);
    assert.equal(change(), 1);
});
