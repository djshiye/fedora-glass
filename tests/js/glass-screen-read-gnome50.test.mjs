// GNOME before 51 has no way to read the screen behind a menu (no Clutter.BlitNode, and
// windows still redraw their copies): there Smoother glass changes nothing, menus keep to the
// copies as before, and the app is told why its switch does nothing (screenReadState 'old').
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
    backend: {is_rendering_hardware_accelerated: () => { asked++; return true; }}};

// GNOME 50 on a graphics card, the harness's Clutter has a BlitNode all the same.
const {GlassPane, qaScreenRead, setSmoothGlass, screenReadState} = await loadGlass({paint: true, version: '50.2'});

function menu() {
    const pane = new GlassPane('glass');
    stage.add_child(pane);
    pane.place(2500, 100, 400, 200, [12, 12, 12, 12], 2500, 100);
    pane.setReadable(true);
    return pane;
}

test('on GNOME 50 Smoother glass changes nothing: menus keep to the copies', () => {
    setSmoothGlass(true);
    const pane = menu();
    assert.equal(pane._reads, false);
    assert.equal(qaScreenRead(true), 0, 'not even where the test desktop allows it');
    assert.equal(pane._reads, false);
    assert.equal(menu()._reads, false, 'nor a menu opened later');
    assert.equal(pane._glass._sent.get('valid_x0'), 0, 'its samples reach across the seam, as before');
    assert.equal(screenReadState(), 'old', 'so the app can say it needs GNOME 51');
    assert.equal(asked, 0, 'the driver is not even asked');
    qaScreenRead(false);
    setSmoothGlass(false);
});
