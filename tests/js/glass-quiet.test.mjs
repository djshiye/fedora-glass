// Two quiet-time rules of the glass (1.7.12 polish pass), each a stop or a call into the
// extension on frames where nothing of the glass changes:
// - closing or hiding ONE big window at 125 % made the glass run its own full collection
//   (a second stop of the desktop on top of GJS's own 10 s later): now only heavy churn does.
// - a once-a-second glass paint (a taskbar clock with seconds) kept the stage handlers on for
//   three quarters of a 120 Hz game's frames on the other screen: the watch now stops by time.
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
    set_child_above_sibling() {}
    set_child_below_sibling() {}
    set_position(x, y) { this.x = x; this.y = y; }
    set_size(w, h) { this.width = w; this.height = h; }
    set_clip(...c) { this.has_clip = true; this.clip = c; }
    remove_clip() { this.has_clip = false; }
    show() { this.visible = true; }
    hide() { this.visible = false; }
    queue_redraw() {}
    get_stage() { return global.stage; }
    destroy() { this.emit('destroy'); }
    get_paint_opacity() { return this.paintOpacity ?? 255; }
    get_transformed_position() { return [this.x, this.y]; }
    get_transformed_size() { return [this.width, this.height]; }
    get_transformed_extents() {
        return {get_x: () => this.x, get_y: () => this.y, get_width: () => this.width, get_height: () => this.height};
    }
}

let T = 0;     // GLib.get_monotonic_time(), in us
const view = (x, scale = 1) => ({scale, get_scale() { return this.scale; },
    get_layout(r) { Object.assign(r, {x, y: 0, width: 2560, height: 1440}); }});
const views = [view(0, 1.25), view(2560, 1.25)];
const timers = new Map();
let nextTimer = 1;
const stage = Object.assign(new Actor(), {get_size: () => [5120, 1440],
    get_context: () => ({get_backend: () => ({get_cogl_context: () => ({})})}), peek_stage_views: () => views});
globalThis.fake = {Actor, ui: new Actor(), made: {}, now: () => T,
    timeouts: {add: (ms, fn) => { const id = nextTimer++; timers.set(id, {ms, fn}); return id; }, remove: id => timers.delete(id)}};
globalThis.global = {stage, display: {get_n_monitors: () => 2, get_monitor_geometry: i => ({x: 2560 * i, y: 0, width: 2560, height: 1440})},
    compositor: {get_laters: () => ({add: () => 1, remove() {}})}};

const {GlassPane, enterPaint, paintWatch, pictureStats, moving, stopCollecting, holdPaints} = await loadGlass({paint: true});
const DIRTY = 1;
const root = () => ({kids: [], add_child(c) { this.kids.push(c); }});

// Let `ms` go by: every timer due by then runs (in order), the clock moves on.
function wait(ms) {
    const end = T + ms * 1000;
    for (;;) {
        const due = [...timers.entries()].map(([id, t]) => [id, t, t.at ??= T + t.ms * 1000])
            .filter(([, , at]) => at <= end).sort((a, b) => a[2] - b[2])[0];
        if (!due)
            break;
        const [id, t, at] = due;
        timers.delete(id);
        T = Math.max(T, at);
        if (t.fn())
            timers.set(nextTimer++, {ms: t.ms, fn: t.fn});
    }
    T = end;
}

// A maximized window's glass at 125 % (2048 x 1100 logical, Liquid blur 3 px), kept by the
// lens: about 25 MB of pictures (plus as much again in the framebuffers' unused depth, which
// goes at once, see glass-buffers.test.mjs), let go of when the window closes or hides.
function bigWindow() {
    const win = new GlassPane('full');
    win.setLook({blur: 3});
    win.place(34, 34, 2048, 1100, [0, 0, 0, 0], 0, 0);
    win.setKeep(true);
    win._glass.vfunc_paint_node(root(), {get_redraw_clip: () => null}, DIRTY);
    return win;
}

const panel = new GlassPane('glass');      // some glass stays (the taskbar)
panel.place(2560, 1388, 2048, 52, [0, 0, 0, 0], 2560, 1388);

test('closing one maximized window at 125 % runs no extra collection', () => {
    T += 60e6;
    const before = pictureStats().collections;
    const win = bigWindow();
    assert.ok(pictureStats().px > 5e6, 'the window glass holds its big pictures');
    win.destroy();
    wait(20000);
    assert.equal(pictureStats().collections - before, 0);
});

test('twelve closed within a few seconds still collect once', () => {
    T += 60e6;
    const before = pictureStats().collections;
    for (let i = 0; i < 12; i++) {
        bigWindow().destroy();
        wait(800);
    }
    wait(20000);
    assert.equal(pictureStats().collections - before, 1);
});

test('six closed far apart are left to GJS', () => {
    T += 60e6;
    const before = pictureStats().collections;
    for (let i = 0; i < 6; i++) {
        bigWindow().destroy();
        wait(15000);
    }
    assert.equal(pictureStats().collections - before, 0);
});

test('the collection waits while a window is dragged, but not for ever', () => {
    T += 60e6;
    const before = pictureStats().collections;
    moving(true);
    for (let i = 0; i < 12; i++)
        bigWindow().destroy();
    wait(5000);
    assert.equal(pictureStats().collections - before, 0, 'not mid-drag');
    moving(false);
    wait(3000);
    assert.equal(pictureStats().collections - before, 1, 'once the drag ended');
    moving(true);
    for (let i = 0; i < 12; i++)
        bigWindow().destroy();
    wait(15000);
    assert.equal(pictureStats().collections - before, 2, 'a drag that never ends does not hold it off');
    moving(false);
    wait(1000);
    stopCollecting();
});

test('a once-a-second glass paint on one screen leaves a game on the other almost alone', () => {
    T += 60e6;
    wait(1000);
    const ctx = {get_framebuffer: () => null,
        get_redraw_clip: () => ({get_extents: () => ({x: 2600, y: 1400, width: 60, height: 20})})};
    const handlers = () => [...stage._h.values()].filter(([s]) => s === 'before-paint' || s === 'after-paint').length;
    const wakes = paintWatch().wakes;
    let reached = 0;
    // 10 s: a game draws 120 frames a second on screen 1; the taskbar clock (seconds) on
    // screen 2 draws its glass once a second (and once more the frame after).
    for (let s = 0; s < 10; s++) {
        for (let k = 0; k < 2; k++) {
            stage.emit('before-paint', views[1]);
            enterPaint(ctx);
            stage.emit('after-paint', views[1]);
        }
        for (let f = 0; f < 120; f++) {
            T += 8333;
            reached += handlers() > 0 ? 1 : 0;
            stage.emit('before-paint', views[0]);
            stage.emit('after-paint', views[0]);
        }
    }
    // 1.7.12: 900 of 1200 (90 paints after each tick).
    assert.ok(reached <= 240, `game frames our handlers ran for: ${reached} of 1200`);
    assert.ok(paintWatch().wakes - wakes >= 9, 'woken again by each tick');
    assert.equal(paintWatch().watching, false);
});

test('glass drawn on every frame keeps the watch on', () => {
    const ctx = {get_framebuffer: () => null,
        get_redraw_clip: () => ({get_extents: () => ({x: 2600, y: 1400, width: 60, height: 20})})};
    const wakes = paintWatch().wakes;
    for (let f = 0; f < 600; f++) {
        T += 8333;
        stage.emit('before-paint', views[1]);
        enterPaint(ctx);
        stage.emit('after-paint', views[1]);
    }
    assert.equal(paintWatch().wakes - wakes, 1, 'woken once, then kept on');
    assert.equal(paintWatch().watching, true);
});

test('after a hold (drag, speed check) the quiet time counts from its end', () => {
    const ctx = {get_framebuffer: () => null,
        get_redraw_clip: () => ({get_extents: () => ({x: 2600, y: 1400, width: 60, height: 20})})};
    holdPaints(true);
    for (let f = 0; f < 240; f++) {        // 2 s held, glass drawn now and then
        T += 8333;
        stage.emit('before-paint', views[1]);
        if (f % 60 === 0)
            enterPaint(ctx);
        stage.emit('after-paint', views[1]);
    }
    holdPaints(false);
    for (let f = 0; f < 9; f++) {          // 75 ms of frames without glass: under the 150 ms
        T += 8333;
        stage.emit('before-paint', views[0]);
        stage.emit('after-paint', views[0]);
    }
    assert.equal(paintWatch().watching, true, 'stopped on the paint count, not after 150 ms of quiet');
});
