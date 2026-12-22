// Apps that get glass behind their title bar only (windows.js): not where the app draws its
// own frame, and the line along the edge runs out softly under the title bar. And the strips
// of every window's line meet on whole px of the screen.
import assert from 'node:assert/strict';
import {test, beforeEach} from 'node:test';

class Emitter {
    constructor() { this._h = new Map(); this._n = 1; }
    connect(sig, fn) { const id = this._n++; this._h.set(id, [sig, fn]); return id; }
    disconnect(id) { this._h.delete(id); }
    emit(sig, ...a) { for (const [s, fn] of [...this._h.values()]) if (s === sig) fn(this, ...a); }
}

class Actor extends Emitter {
    constructor(p = {}) {
        super();
        Object.assign(this, {x: 0, y: 0, width: 0, height: 0, visible: true, opacity: 255, scale_x: 1, scale_y: 1,
            translation_x: 0, translation_y: 0, rotation_angle_x: 0, rotation_angle_y: 0, rotation_angle_z: 0}, p);
        this._children = [];
        this._parent = null;
        this._effects = new Map();
    }
    add_child(c) { this._children.push(c); c._parent = this; }
    insert_child_at_index(c, i) { this._children.splice(i, 0, c); c._parent = this; }
    remove_child(c) { this._children = this._children.filter(x => x !== c); c._parent = null; }
    get_parent() { return this._parent; }
    get_children() { return [...this._children]; }
    set_position(x, y) { this.x = x; this.y = y; }
    set_size(w, h) { this.width = w; this.height = h; }
    set_style() {}
    show() { this.visible = true; }
    hide() { this.visible = false; }
    destroy() { this._parent?.remove_child(this); this.emit('destroy'); this._h.clear(); }
    add_effect_with_name(n, e) { this._effects.set(n, e); }
    get_effect(n) { return this._effects.get(n) ?? null; }
    remove_effect_by_name(n) { this._effects.delete(n); }
    get_effects() { return [...this._effects.values()]; }
    get_transition() { return null; }
    is_in_clone_paint() { return false; }
}

class Win extends Emitter {
    constructor(id, rect, wmClass, shadow) {
        super();
        Object.assign(this, {id, rect, wmClass, shadow, decorated: false, minimized: false, fullscreen: false,
            maximized: false});
    }
    get_frame_rect() { return {...this.rect}; }
    get_buffer_rect() {
        const {x, y, width, height} = this.rect, s = this.maximized ? 0 : this.shadow;
        return {x: x - s, y: y - s, width: width + 2 * s, height: height + 2 * s};
    }
    get_monitor() { return 0; }
    located_on_workspace() { return true; }
    get_window_type() { return 0; }
    get_client_type() { return this.decorated ? 1 : 0; }     // only X11 windows get GNOME's frame
    get_work_area_current_monitor() { return {x: 0, y: 0, width: 2048, height: 1100}; }
    is_maximized() { return this.maximized; }
    get_wm_class() { return this.wmClass; }
    get_wm_class_instance() { return null; }
    get_gtk_application_id() { return null; }
    get_sandboxed_app_id() { return null; }
}

const laters = new Map();
let nextLater = 1;
const runLaters = () => {
    while (laters.size) {
        const now = [...laters.values()];
        laters.clear();
        now.forEach(fn => fn());
    }
};
const timers = new Map();
let nextTimer = 1;
const runTimers = () => {
    const now = [...timers.values()];
    timers.clear();
    now.forEach(fn => fn());
};
const display = Object.assign(new Emitter(), {focus_window: null});
globalThis.fake = {Actor, Widget: Actor, ui: new Actor(), uiGroup: new Actor(), overview: new Emitter(),
    themeContext: {scale_factor: 1}, timeouts: {add: (ms, fn) => { timers.set(nextTimer, fn); return nextTimer++; },
        remove: id => timers.delete(id)},
    layoutManager: {monitors: [{inFullscreen: false}], findMonitorForActor: () => null, _backgroundGroup: new Actor()},
    // A screen at 125 %: every fourth px of the stage lies between two of its px.
    wholePx: (_x, y, dir) => { while (y % 4) y += dir; return y; }};
let actors = [];
globalThis.global = {
    display, stage: new Emitter(), workspace_manager: Object.assign(new Emitter(), {get_active_workspace: () => ({})}),
    get_window_actors: () => actors,
    compositor: {get_laters: () => ({add: (_t, fn) => { const id = nextLater++; laters.set(id, fn); return id; },
        remove: id => laters.delete(id)})},
};

const EXT = '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io';
const {Windows} = await import(`${EXT}/windows.js`);
const {parse} = await import(`${EXT}/config.js`);
const {windowWatch} = await import(`${EXT}/common.js`);
const {GlassPane} = await import('./glass.js');     // the stand-in (see shell-stubs.mjs)
GlassPane.prototype.place = function (...at) { this.placed = at; };     // x, y, width, height, radii ...
const cfg = parse(JSON.stringify({windows: {skip: ['Slack', 'discord'], solidFrom: 2, radius: 20}}));

function windowAt(rect, wmClass, shadow) {
    const win = new Win(actors.length, rect, wmClass, shadow);
    const a = new Actor({x: rect.x, y: rect.y, width: rect.width, height: rect.height, meta_window: win});
    win.get_compositor_private = () => a;
    a.add_child(new Actor({name: 'surface'}));
    return a;
}
const AT = {x: 101, y: 103, width: 800, height: 601};

beforeEach(() => {
    actors = [];
    laters.clear();
    timers.clear();
    display.focus_window = null;
    windowWatch.current = {listeners: new Set()};
});

function start(...list) {
    actors = list;
    const ws = new Windows(cfg);
    runLaters();
    return ws;
}

test('an app that draws its own frame gets no glass; one with a title bar from the theme does', () => {
    const own = windowAt(AT, 'discord', 16), bare = windowAt(AT, 'discord', 0), themed = windowAt(AT, 'Slack', 46);
    const framed = windowAt(AT, 'Slack', 0);
    framed.meta_window.decorated = true;    // GNOME's frame around an X11 window
    const ws = start(own, bare, themed, framed);
    for (const a of [own, bare]) {
        assert.ok(!ws.glassOf(a).shown, 'its page covers it, corners and all');
        assert.equal(a.get_children().length, 1, 'nothing of ours in it');
    }
    for (const a of [themed, framed])
        assert.ok(ws.glassOf(a).shown);
    ws.destroy();
});

test('maximized, its shadow is gone: it goes by what the window was', () => {
    const own = windowAt(AT, 'discord', 16), themed = windowAt(AT, 'Slack', 46);
    const ws = start(own, themed);
    for (const a of [own, themed]) {
        Object.assign(a.meta_window, {maximized: true, rect: {x: 0, y: 0, width: 2048, height: 1100}});
        a.meta_window.emit('size-changed');
    }
    runLaters();
    assert.ok(!ws.glassOf(own).shown);
    assert.ok(ws.glassOf(themed).shown);
    ws.destroy();
});

test('its page still hides the windows below it, but not while it moves', () => {
    const below = windowAt({x: 300, y: 300, width: 300, height: 200}, 'org.gnome.gedit', 46);
    const own = windowAt(AT, 'discord', 16);
    const ws = start(below, own);
    assert.equal(ws.glassOf(below)._whyNot(), 'hidden', 'nobody can see its glass');
    display.focus_window = own.meta_window;
    assert.equal(ws.glassOf(below)._whyNot(), 'hidden', 'focused, a page shows nothing of what is behind it');
    own.meta_window.rect = {...AT, x: 111};
    own.meta_window.emit('position-changed');
    runLaters();
    assert.equal(ws.glassOf(below)._whyNot(), null);
    runTimers();
    runLaters();
    assert.equal(ws.glassOf(below)._whyNot(), 'hidden', 'and again once it lies still');
    ws.destroy();
});

test('the line along a title band runs down to its bottom and runs out there', () => {
    const themed = windowAt(AT, 'Slack', 46), gedit = windowAt(AT, 'org.gnome.gedit', 46);
    const ws = start(themed, gedit);
    const {rims} = ws.glassOf(themed);
    const [, y, , h] = rims[2].part;
    assert.equal(y + h, 88, 'to where the band is cut');
    assert.ok(rims.filter(r => r.visible).every(r => r.rimEnd === 44));
    assert.equal(rims[1].visible, false, 'no line across the app');
    assert.ok(ws.glassOf(gedit).rims.every(r => r.rimEnd === 0), 'other windows: a line all round');
    ws.destroy();
});

// GNOME's own frame around an X11 window (an app without a title bar of its own, or Qt with "same
// title bar") is round at the top and square below. Up to 1.7.20 the glass was round all the way,
// and its line cut both lower corners off, plain to see in a light window.
test('an X11 window with GNOME\'s frame: glass behind all of it, round at the top and square below', () => {
    const framed = windowAt(AT, 'Audacity', 72), own = windowAt(AT, 'org.gnome.gedit', 126);
    framed.meta_window.decorated = true;
    const ws = start(framed, own);
    const corners = a => {
        const {pane, rims} = ws.glassOf(a);
        return [pane, ...rims].filter(g => g.visible).map(g => g.placed.slice(2, 5));
    };
    assert.equal(corners(framed).length, 5, 'the glass and its line, all round');
    for (const [w, h, radii] of corners(framed))
        assert.deepEqual([w, h, radii], [AT.width, AT.height, [20, 20, 0, 0]]);
    for (const [, , radii] of corners(own))
        assert.deepEqual(radii, [20, 20, 20, 20], 'any other window: round at every corner');
    framed.meta_window.maximized = true;
    framed.meta_window.emit('notify::maximized-vertically');
    runLaters();
    assert.ok(corners(framed).every(([, , radii]) => radii.join() === '0,0,0,0'), 'maximized: square, as ever');
    ws.destroy();
});

test('the strips of the line meet on whole px of the screen once the window lies still', () => {
    const gedit = windowAt(AT, 'org.gnome.gedit', 46);
    const ws = start(gedit);
    const g = ws.glassOf(gedit);
    const seams = () => {
        const [top, low, left, right] = g.rims.map(r => r.part);
        assert.equal(left[1], top[3], 'the sides start where the top ends');
        assert.equal(left[1] + left[3], low[1], 'and end where the bottom starts');
        assert.deepEqual([right[1], right[3]], [left[1], left[3]]);
        const y = gedit.meta_window.rect.y;
        return [y + left[1], y + low[1]];
    };
    for (const y of [103, 104, 105, 106]) {
        gedit.meta_window.rect = {...AT, y};
        gedit.meta_window.emit('position-changed');
        runLaters();
        const [, top0] = g.rims[0].part, h0 = g.rims[0].part[3];
        assert.equal(top0, 0);
        if (y !== 103)
            assert.equal(h0, 22, 'moving: always the same size');
        runTimers();
        runLaters();
        const [a, b] = seams();
        assert.equal(a % 4, 0);
        assert.equal(b % 4, 0);
        assert.ok(a - y >= 22 && a - y < 26 && y + AT.height - b >= 22 && y + AT.height - b < 26,
            'the rounded corners stay in the top and bottom strips');
    }
    ws.destroy();
});

test('a snapped window: its edge line ends at its lower corner, and does not hang out below', () => {
    globalThis.fake.pads = {rim: 10};
    const [W, H] = [1024, 1092];
    const snapped = windowAt({x: 0, y: 0, width: W, height: H}, 'org.gnome.gedit', 0), free = windowAt(AT, 'org.gnome.gedit', 46);
    for (const a of [snapped, free])
        a.meta_window.get_work_area_current_monitor = () => ({x: 0, y: 0, width: 2048, height: H});
    const ws = start(snapped, free);
    ws.previewing = true;
    ws.sync();
    runLaters();
    // Where the strips lie, in the px of the window: from, to.
    const reach = a => {
        const parts = ws.glassOf(a).rims.map(r => r.part);
        return [Math.min(...parts.map(q => q[0])) - 10, Math.min(...parts.map(q => q[1])) - 10,
            Math.max(...parts.map(q => q[0] + q[2])) - 10, Math.max(...parts.map(q => q[1] + q[3])) - 10];
    };
    assert.deepEqual(reach(snapped), [0, 0, W + 10, H], 'only its free side, the right one, has room for a line');
    assert.deepEqual(reach(free), [-10, -10, AT.width + 10, AT.height + 10], 'a free window: all round');
    delete globalThis.fake.pads;
    ws.destroy();
});

test('snapped or maximized, the glass stops with the window where that meets the taskbar', () => {
    const [W, H] = [1024, 1092], find = globalThis.fake.layoutManager.findMonitorForActor;
    globalThis.fake.layoutManager.findMonitorForActor = () => ({x: 0, y: 0, width: 2048, height: 1152});
    // At 125 % GNOME draws a window from one whole px of the screen to another.
    globalThis.fake.pictureRect = (_f, b) => ({...b, height: b.height - 0.2});
    const half = windowAt({x: 0, y: 0, width: W, height: H}, 'org.gnome.gedit', 0);
    const full = windowAt({x: 0, y: 0, width: 2048, height: H}, 'org.gnome.gedit', 0);
    full.meta_window.maximized = true;
    const band = windowAt({x: 0, y: 0, width: 2048, height: H}, 'Slack', 0);
    Object.assign(band.meta_window, {maximized: true, decorated: true});
    const free = windowAt({...AT, y: H - AT.height}, 'org.gnome.gedit', 46);
    const list = [half, full, band, free];
    for (const a of list)
        a.meta_window.get_work_area_current_monitor = () => ({x: 0, y: 0, width: 2048, height: H});
    const ws = start(...list);
    ws.previewing = true;
    ws.sync();
    runLaters();
    const ends = a => ws.glassOf(a).pane.ends;
    assert.deepEqual(ends(half), [null, null, null, H - 0.2], 'at the screen\'s own edges it runs on, as before');
    assert.deepEqual(ends(full), [null, null, null, H - 0.2]);
    assert.equal(ends(band), null, 'a title band\'s glass runs on under the app\'s own body');
    assert.equal(ends(free), null, 'a window that only happens to stand there has its line and shadow');
    globalThis.fake.layoutManager.findMonitorForActor = find;
    delete globalThis.fake.pictureRect;
    ws.destroy();
});
