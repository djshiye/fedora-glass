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
const view = x => ({fb: fb(), get_scale: () => 1.25, get_framebuffer() { return this.fb; },
    get_layout(r) { Object.assign(r, {x, y: 0, width: 2560, height: 1440}); }});
const views = [view(0), view(2560)];
let asked = 0;
const stage = Object.assign(new Actor(), {get_size: () => [5120, 1440],
    get_context: () => ({get_backend: () => ({get_cogl_context: () => ({})})}), peek_stage_views: () => views});
globalThis.fake = {Actor, ui: new Actor(), made: {}, now: () => T, timeouts: {add: () => 1, remove() {}}};
globalThis.global = {stage, display: {get_n_monitors: () => 2, get_monitor_geometry: i => ({x: 2560 * i, y: 0, width: 2560, height: 1440})},
    compositor: {get_laters: () => ({add: () => 1, remove() {}})},
    backend: {is_rendering_hardware_accelerated: () => { asked++; return true; }}};

const {GlassPane} = await loadGlass({paint: true, version: '51.0'});
const DIRTY = 1;
const IN = 0, PART = 2;     // Mtk.RegionOverlap
const root = () => ({kids: [], add_child(c) { this.kids.push(c); }});
const made = n => globalThis.fake.made[n] ?? 0;
const find = (node, kind) => node.kind === kind ? node : node.kids?.map(k => find(k, kind)).find(Boolean) ?? null;

// One frame of screen v: the redraw area holds all of the menu (whole) or only part of it.
function frame(pane, v, {whole = true, into = v.fb} = {}) {
    const node = root();
    const clip = {contains_rectangle: () => (whole ? IN : PART)};
    stage.emit('before-paint', v);
    pane._glass.vfunc_paint_node(node, {get_redraw_clip: () => clip, get_framebuffer: () => into}, DIRTY);
    stage.emit('after-paint', v);
    T += 16667;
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

test('on a graphics card a menu reads the screen, and the card is asked only once', () => {
    const a = menu(), b = menu(300, 300);
    assert.equal(a._reads, true);
    assert.equal(b._reads, true);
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
    assert.ok(find(node, 'BlurNode'), 'and blurred as the copies are');
    // The video behind plays on: each frame that redraws all of the menu reads again, none held.
    for (let i = 0; i < 5; i++)
        frame(pane, views[0]);
    assert.equal(pane._glass.reads, 6);
    assert.equal(pane._glass.throttled ?? 0, 0);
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
