// The thin line of light along the glass's edge is averaged over each px it is drawn
// into (glass.js edgeLines): the lens is told how many of those px make one px of the
// pane (px_size). Up to 1.7.12 the line was read at the px's centre only, and at 125 %
// it was bright on one menu and a third as bright on another.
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

// Two screens side by side, as Mutter tells of them.
let asked = 0;
const view = (x, scale = 1) => ({scale, get_scale() { return this.scale; },
    get_layout(r) { asked++; Object.assign(r, {x, y: 0, width: 2560, height: 1440}); }});
let views = [view(0), view(2560)];
const timers = new Map();
let nextTimer = 1;
const stage = Object.assign(new Actor(), {get_size: () => [5120, 1440],
    get_context: () => ({get_backend: () => ({get_cogl_context: () => ({})})}), peek_stage_views: () => views});
globalThis.fake = {Actor, ui: new Actor(), made: {}, now: () => 0,
    timeouts: {add: (ms, fn) => { const id = nextTimer++; timers.set(id, {ms, fn}); return id; }, remove: id => timers.delete(id)}};
globalThis.global = {stage, display: {get_n_monitors: () => 2, get_monitor_geometry: i => ({x: 2560 * i, y: 0, width: 2560, height: 1440})},
    compositor: {get_laters: () => ({add: () => 1, remove() {}})}};

const {GlassPane, pictureRect, wholePx} = await loadGlass({paint: true});

const DIRTY = 1;
const root = () => ({kids: [], add_child(c) { this.kids.push(c); }});
const ctx = {get_redraw_clip: () => null};
const pxSize = pane => pane._glass._pipeline.uniforms.get('px_size');
const screens = (...scales) => {
    views = scales.map((s, i) => view(2560 * i, s));
    stage.emit('notify::width');
};

test('drawn straight onto the screen: one px of the screen', () => {
    screens(1.25, 1.25);
    const pane = new GlassPane('glass');
    pane.place(100, 100, 400, 300, [8, 8, 8, 8], 100, 100);
    pane._glass.vfunc_paint_node(root(), ctx, DIRTY);
    assert.equal(pxSize(pane), 0.8);
    screens(1, 1);
    pane._glass.vfunc_paint_node(root(), ctx, 0);
    assert.equal(pxSize(pane), 1);
    screens(2, 2);
    pane._glass.vfunc_paint_node(root(), ctx, 0);
    assert.equal(pxSize(pane), 0.5);
    pane.destroy();
});

test('kept by Clutter: its picture is at the scale rounded up (2 at 125 %)', () => {
    screens(1.25, 1);
    const pane = new GlassPane('glass');
    pane.place(100, 100, 400, 300, [8, 8, 8, 8], 100, 100);
    pane.setKeep(true);
    assert.ok(pane._keeper, 'Clutter keeps this one');
    pane._glass.vfunc_paint_node(root(), ctx, DIRTY);
    assert.equal(pxSize(pane), 0.5);
    pane.destroy();
});

test('kept by the lens itself: at the screen px', () => {
    screens(1.25, 1);
    const pane = new GlassPane('glass');
    pane.place(100, 100, 1600, 900, [8, 8, 8, 8], 100, 100);
    pane.setKeep(true);
    assert.equal(pane._glass.keep, true);
    pane._glass.vfunc_paint_node(root(), ctx, DIRTY);
    assert.equal(pxSize(pane), 0.8);
    pane.destroy();
});

test('set once, not on every frame', () => {
    screens(1.25, 1.25);
    const pane = new GlassPane('glass');
    pane.place(100, 100, 400, 300, [8, 8, 8, 8], 100, 100);
    pane._glass.vfunc_paint_node(root(), ctx, DIRTY);
    let sets = 0;
    const set = pane._glass._pipeline.set_uniform_1f.bind(pane._glass._pipeline);
    pane._glass._pipeline.set_uniform_1f = (i, v) => { sets += pane._glass._pipeline.names[i] === 'px_size'; set(i, v); };
    for (let i = 0; i < 10; i++)
        pane._glass.vfunc_paint_node(root(), ctx, 0);
    assert.equal(sets, 0);
    pane.destroy();
});

test('where two pieces of glass may meet: on a whole px of the screen, a few px on at most', () => {
    const on = (y, s) => Math.abs(y * s - Math.round(y * s)) < 0.01;
    const pane = new GlassPane('rim');      // while there is glass, new screens are told of
    for (const [scale, steps] of [[1.25, 4], [1.5, 2], [1.75, 4], [4 / 3, 3], [5 / 3, 3], [1.3333333730697632, 3]]) {
        screens(scale);
        for (let y = 200; y < 240; y++) {
            const a = wholePx(100, y), b = wholePx(100, y, -1);
            assert.ok(on(a, scale) && a >= y && a < y + steps, `${scale}: ${y} -> ${a}`);
            assert.ok(on(b, scale) && b <= y && b > y - steps, `${scale}: ${y} <- ${b}`);
        }
    }
    for (const scale of [1, 2, 3]) {
        screens(scale);
        assert.equal(wholePx(100, 201), 201, 'every px is one');
    }
    // A scale with no whole px nearby: the nearest to one, never further than a few px.
    screens(1.7475728);
    const y = wholePx(100, 201);
    assert.ok(y >= 201 && y < 207);
    // Not on any screen (a window half off it): as it was.
    screens(1.25);
    assert.equal(wholePx(-50, 201), 201);
    pane.destroy();
    screens(1, 1);
});

// A window's picture starts and ends on whole px of the screen, whatever its rect says (Mutter):
// what has to lie on it to the px (the cut corners of GTK 3's windows) goes by pictureRect.
test('where GNOME draws a window\'s picture', () => {
    const near = (rect, [x, y, width, height]) => {
        for (const [k, v] of Object.entries({x, y, width, height}))
            assert.ok(Math.abs(rect[k] - v) < 1e-9, `${k}: ${rect[k]} is ${v}`);
    };
    const one = (scale, x = 0) => ({get_scale: () => scale, get_layout: r => Object.assign(r, {x, y: 0, width: 2560 / scale, height: 1440 / scale})});
    const frame = {x: 500, y: 300, width: 420, height: 470}, buffer = {x: 374, y: 192, width: 672, height: 722};
    // Without any glass (paused) nobody tells of new screens: they are looked up each time.
    views = [one(1)];
    near(pictureRect(frame, buffer), [374, 192, 672, 722]);
    views = [one(1.25)];
    near(pictureRect(frame, buffer), [468 / 1.25, 192, 672, 903 / 1.25]);
    const pane = new GlassPane('glass');
    views = [one(1)];
    stage.emit('notify::width');
    near(pictureRect(frame, buffer), [374, 192, 672, 722]);
    // At 125 %, 374 px are 467.5 points and 722 px are 902.5: a half goes up.
    views = [one(1.25)];
    stage.emit('notify::width');
    near(pictureRect(frame, buffer), [468 / 1.25, 192, 672, 903 / 1.25]);
    near(pictureRect({...frame, x: 501}, {...buffer, x: 375}), [469 / 1.25, 192, 672, 903 / 1.25]);
    // Partly off the left edge: away from nought, like C.
    near(pictureRect({...frame, x: 0}, {...buffer, x: -126}), [-158 / 1.25, 192, 672, 903 / 1.25]);
    // On two screens: by the one with the larger scale, counted from where that screen starts.
    views = [one(1), one(1.5, 2561)];
    stage.emit('notify::width');
    near(pictureRect({...frame, x: 2300}, {...buffer, x: 2174}), [2561 + Math.sign(2174 - 2561) * Math.round((2561 - 2174) * 1.5) / 1.5, 192, 672, 722]);
    near(pictureRect(frame, buffer), [374, 192, 672, 722]);
    // On none (a window being moved to a screen that has just gone): as its rect says.
    views = [];
    stage.emit('notify::width');
    near(pictureRect(frame, buffer), [374, 192, 672, 722]);
    pane.destroy();
    screens(1, 1);
});
