// Each picture the glass draws into has a framebuffer, and Cogl gives every framebuffer a
// depth and stencil buffer as big as the picture's colours. The glass never uses those: up to
// 2.0.2 they doubled its graphics memory for as long as it was on screen. A picture at rest
// lets go of its framebuffer and keeps showing; the next change makes a new one.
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
    get_paint_opacity() { return 255; }
    get_transformed_position() { return [this.x, this.y]; }
    get_transformed_size() { return [this.width, this.height]; }
    get_transformed_extents() {
        return {get_x: () => this.x, get_y: () => this.y, get_width: () => this.width, get_height: () => this.height};
    }
}

const views = [{scale: 1.25, get_scale() { return this.scale; },
    get_layout(r) { Object.assign(r, {x: 0, y: 0, width: 2048, height: 1152}); }}];
const timers = new Map();
let nextTimer = 1, T = 100e6;
const stage = Object.assign(new Actor(), {get_size: () => [2048, 1152],
    get_context: () => ({get_backend: () => ({get_cogl_context: () => ({})})}), peek_stage_views: () => views});
globalThis.fake = {Actor, ui: new Actor(), made: {}, now: () => T,
    timeouts: {add: (ms, fn) => { const id = nextTimer++; timers.set(id, {ms, fn}); return id; }, remove: id => timers.delete(id)}};
globalThis.global = {stage, display: {get_n_monitors: () => 1, get_monitor_geometry: () => ({x: 0, y: 0, width: 2048, height: 1152})},
    compositor: {get_laters: () => ({add: () => 1, remove() {}})}};

const {GlassPane, pictureStats, stopMoving} = await loadGlass({paint: true});
const Cogl = (await import('gi://Cogl')).default;

// Framebuffers alive, and a switch that makes the next ones fail (graphics memory all used).
let alive = 0, fail = false;
const makeOne = Cogl.Offscreen.new_with_texture;
Cogl.Offscreen.new_with_texture = tex => {
    if (fail)
        throw new Error('no memory');
    alive++;
    return Object.assign(makeOne(tex), {gone: 0, run_dispose() { if (!this.gone++) alive--; }});
};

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

const DIRTY = 1;
const root = () => ({kids: [], add_child(c) { this.kids.push(c); }});
const ctx = {get_redraw_clip: () => null};
const paint = (pane, flags = 0) => {
    const node = root();
    pane._glass.vfunc_paint_node(node, ctx, flags);
    return node.kids.map(k => k.kind);
};
// Something behind it changed, and this frame redraws all of the pane (as queueFull asks).
const change = pane => { pane._glass._full = true; return paint(pane, DIRTY); };
function bigWindow() {
    const win = new GlassPane('full');
    win.setLook({blur: 3});
    win.place(34, 34, 1700, 1000, [0, 0, 0, 0], 0, 0);
    win.setKeep(true);
    paint(win, DIRTY);
    return win;
}

test('a window at rest keeps its pictures and lets go of what drew them', () => {
    const win = bigWindow();
    assert.equal(alive, 4, 'its two pictures, and the two its blur passes through');
    const {px, drawPx} = pictureStats();
    assert.equal(drawPx, px);
    wait(12000);
    assert.equal(alive, 0);
    assert.equal(win._glass._soft, null, 'the blur keeps nothing at rest');
    assert.deepEqual({px: pictureStats().px, drawPx: pictureStats().drawPx}, {px, drawPx: 0});
    assert.equal([...timers.values()].length, 0, 'and nothing wakes up while it rests');

    // It still shows, without drawing anything new or making a framebuffer.
    assert.deepEqual(paint(win), ['PipelineNode']);
    assert.equal(alive, 0);

    // The next change draws again, into the same pictures (and two new ones for the blur).
    const textures = fake.made.Texture2D;
    const kinds = change(win);
    assert.ok(kinds.filter(k => k === 'LayerNode').length === 4, String(kinds));
    assert.equal(alive, 4);
    assert.equal(fake.made.Texture2D, textures + 2);
    change(win);
    assert.equal(fake.made.Texture2D, textures + 2, 'and keeps to those while it changes');
    win.destroy();
    assert.equal(alive, 0, 'gone at once with the window, not at the next collection');
    wait(12000);
});

test('glass that keeps changing keeps them', () => {
    const win = bigWindow();
    const first = win._glass._target.fb;
    for (let i = 0; i < 20; i++) {
        wait(500);
        change(win);
    }
    assert.equal(win._glass._target.fb, first);
    win.destroy();
    wait(12000);
});

test('a window being resized does not make new pictures for the blur in every frame', () => {
    const win = bigWindow();
    const before = fake.made.Texture2D;
    const {pics: [first]} = win._glass._soft;
    for (let i = 0; i < 30; i++) {
        win.place(34, 34, 1690 - i, 995 - i, [0, 0, 0, 0], 0, 0);
        change(win);
    }
    assert.equal(win._glass._soft.pics[0], first);
    assert.equal(fake.made.Texture2D, before);
    // The blur still ends where the glass does: past the last px in use, that px repeats.
    const {w, h, pics, pipes} = win._glass._soft;
    assert.ok(w < pics[0].w);
    assert.equal(pipes[0].uniforms.get('end_x'), (w - 0.5) / pics[0].w);
    assert.equal(pipes[1].uniforms.get('end_y'), (h - 0.5) / pics[1].h);
    win.destroy();
    wait(12000);
});

test('glass that moves and settles again goes back to the effect that kept it', () => {
    const pane = new GlassPane('glass');
    pane.place(100, 100, 300, 200, [12, 12, 12, 12], 100, 100);
    pane.setKeep(true);
    const keeper = pane._keeper;
    assert.ok(keeper);
    pane.setKeep(false);
    assert.equal(pane._keeper, null);
    pane.setKeep(true);
    assert.equal(pane._keeper, keeper);
    pane.destroy();
    wait(12000);
});

test('small glass on its own never starts a timer', () => {
    const bar = new GlassPane('glass');
    bar.place(0, 1100, 2048, 52, [0, 0, 0, 0], 0, 1100);
    paint(bar, DIRTY);
    assert.ok(![...timers.values()].some(t => t.ms === 5000));
    bar.destroy();
    wait(12000);
});

test('no graphics memory for a new framebuffer: the last picture stays up', () => {
    const win = bigWindow();
    wait(12000);
    fail = true;
    assert.deepEqual(change(win).at(-1), 'PipelineNode');
    fail = false;
    win.destroy();
    wait(12000);
});

test('no graphics memory for the blur: GNOME blurs instead', () => {
    const win = bigWindow();
    const make = Cogl.Texture2D.new_with_size;
    win._glass._dropSoft();
    Cogl.Texture2D.new_with_size = () => { throw new Error('no memory'); };
    const blurs = fake.made.BlurNode ?? 0;
    change(win);
    Cogl.Texture2D.new_with_size = make;
    assert.equal(fake.made.BlurNode, blurs + 1);
    change(win);
    assert.equal(fake.made.BlurNode, blurs + 1, 'and ours again once there is room');
    win.destroy();
    wait(12000);
});

test('turning off stops the timer', () => {
    const win = bigWindow();
    assert.ok([...timers.values()].some(t => t.ms === 5000));
    stopMoving();
    assert.ok(![...timers.values()].some(t => t.ms === 5000));
    win.destroy();
});
