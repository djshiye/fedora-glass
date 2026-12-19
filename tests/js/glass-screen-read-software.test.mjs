// A menu's glass on software rendering (llvmpipe: a virtual machine without 3D, a broken
// driver) does not read the screen (see screenReadOn in glass.js): reading every frame of a
// video there cost the whole desktop a third of its frames. The test desktop renders in
// software, so it turns the read on itself (qaScreenRead).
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

let asked = 0;
const stage = Object.assign(new Actor(), {get_size: () => [5120, 1440],
    get_context: () => ({get_backend: () => ({get_cogl_context: () => ({})})}), peek_stage_views: () => []});
globalThis.fake = {Actor, ui: new Actor(), made: {}, now: () => 1e9, timeouts: {add: () => 1, remove() {}}};
globalThis.global = {stage, display: {get_n_monitors: () => 2, get_monitor_geometry: i => ({x: 2560 * i, y: 0, width: 2560, height: 1440})},
    compositor: {get_laters: () => ({add: () => 1, remove() {}})},
    backend: {is_rendering_hardware_accelerated: () => { asked++; return false; }}};

const {GlassPane, qaScreenRead, setSmoothGlass, screenReadState} = await loadGlass({paint: true, version: '51.0'});
setSmoothGlass(true);   // the user turned Smoother glass on

// Mostly on the right screen, 60 px over the seam onto the left one.
function menu(readable = true) {
    const pane = new GlassPane('glass');
    stage.add_child(pane);
    pane.place(2500, 100, 400, 200, [12, 12, 12, 12], 2500, 100);
    pane.setReadable(readable);
    return pane;
}
const validX0 = pane => pane._glass._sent.get('valid_x0');

test('on software rendering a menu keeps to the copies, as before', () => {
    const pane = menu();
    assert.equal(pane._reads, false);
    assert.equal(validX0(pane), 0, 'its samples reach across the seam, as before');
    menu();
    assert.equal(asked, 1, 'the driver is asked once');
    assert.equal(screenReadState(), 'software', 'so the app can say why Smoother glass does nothing here');
});

test('the test desktop can let menus read anyway, and take that back', () => {
    for (const p of stage.get_children())
        p.destroy();
    stage._kids = [];
    const pane = menu(), panel = menu(false);
    assert.equal(qaScreenRead(true), 1, 'the menu reads; the panel never does');
    assert.equal(pane._reads, true);
    assert.equal(panel._reads, false);
    assert.equal(validX0(pane), 2560 - pane._stage[0], 'cut at the seam while it reads');
    const later = menu();
    assert.equal(later._reads, true, 'a menu opened later reads too');
    assert.equal(qaScreenRead(false), 0);
    assert.equal(pane._reads, false);
    assert.equal(later._reads, false);
    assert.equal(validX0(pane), 0);
});

test('the test desktop\'s switch does nothing while Smoother glass is off', () => {
    const pane = menu();
    setSmoothGlass(false);
    assert.equal(qaScreenRead(true), 0);
    assert.equal(pane._reads, false);
    setSmoothGlass(true);
    assert.equal(pane._reads, true, 'Smoother glass on: it reads');
    assert.equal(qaScreenRead(false), 0);
});
