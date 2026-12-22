// Fedora Glass's own window (windows.js, ownwindow.js): it gets glass, and the app is told
// only while the glass really is behind it.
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
        this.styles = [];
    }
    add_child(c) { this._children.push(c); c._parent = this; }
    insert_child_at_index(c, i) { this._children.splice(i, 0, c); c._parent = this; }
    remove_child(c) { this._children = this._children.filter(x => x !== c); c._parent = null; }
    get_parent() { return this._parent; }
    get_children() { return [...this._children]; }
    set_position(x, y) { this.x = x; this.y = y; }
    set_size(w, h) { this.width = w; this.height = h; }
    set_style(s) { this.styles.push(s); }
    show() { this.visible = true; }
    hide() { this.visible = false; }
    destroy() { this._parent?.remove_child(this); this.destroyed = true; this.emit('destroy'); this._h.clear(); }
    add_effect_with_name(n, e) { this._effects.set(n, e); }
    get_effect(n) { return this._effects.get(n) ?? null; }
    remove_effect_by_name(n) { this._effects.delete(n); }
    get_effects() { return [...this._effects.values()]; }
    get_transition() { return null; }
    is_in_clone_paint() { return false; }
}

class Win extends Emitter {
    constructor(id, rect, wmClass) {
        super();
        Object.assign(this, {id, rect, wmClass, minimized: false, fullscreen: false, maximized: false, shadow: 0});
    }
    get_frame_rect() { return {...this.rect}; }
    // A CSD window's buffer holds its shadow around the frame.
    get_buffer_rect() {
        const {x, y, width, height} = this.rect, s = this.shadow;
        return {x: x - s, y: y - s, width: width + 2 * s, height: height + 2 * s};
    }
    get_monitor() { return 0; }
    located_on_workspace() { return true; }
    get_window_type() { return 0; }
    get_work_area_current_monitor() { return {x: 0, y: 0, width: 4000, height: 3000}; }
    is_maximized() { return this.maximized; }
    get_wm_class() { return this.wmClass; }
    get_wm_class_instance() { return null; }
    get_gtk_application_id() { return null; }
    get_sandboxed_app_id() { return null; }
    get_pid() { return 4242; }
}

const laters = new Map();
let nextLater = 1;
const runLaters = () => {
    while (laters.size) {
        const now = [...laters.entries()];
        laters.clear();
        now.forEach(([, fn]) => fn());
    }
};
const timers = new Map();
let nextTimer = 1;
const display = Object.assign(new Emitter(), {focus_window: null});
const monitors = [{inFullscreen: false}];
globalThis.fake = {Actor, Widget: Actor, ui: new Actor(), uiGroup: new Actor(), overview: new Emitter(),
    themeContext: {scale_factor: 1}, timeouts: {add: (ms, fn) => { timers.set(nextTimer, fn); return nextTimer++; },
        remove: id => timers.delete(id)},
    layoutManager: {monitors, findMonitorForActor: () => null, _backgroundGroup: new Actor()}};
let actors = [];
globalThis.global = {
    display, stage: new Emitter(), workspace_manager: Object.assign(new Emitter(), {get_active_workspace: () => ({})}),
    get_window_actors: () => actors,
    compositor: {get_laters: () => ({add: (_t, fn) => { const id = nextLater++; laters.set(id, fn); return id; },
        remove: id => laters.delete(id)})},
};

const EXT = '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io';
const {Windows, windowKind, allSolid} = await import(`${EXT}/windows.js`);
const {parse, cleanSkip} = await import(`${EXT}/config.js`);
const {windowWatch} = await import(`${EXT}/common.js`);

// As the app writes it: the built-in ones first, then the user's own from solidFrom on.
const BUILT_IN = ['steam', 'Code', 'code', 'firefox', 'Slack'];
function config(own, color = '#1d1e23') {
    return parse(JSON.stringify({windows: {skip: [...BUILT_IN, ...own], solidFrom: BUILT_IN.length,
        solidColor: color, radius: 12}}));
}

const solidOf = a => a.get_children().find(c => c.name === 'fedora-glass-solid') ?? null;
const STATE = '/home/u/.cache/liquid-glass/own-window.json';
const APP = 'io.github.djshiye.LiquidGlass';

let writes;
const read = () => JSON.parse(globalThis.fake.fs.get(STATE)?.text ?? 'null');

function appWindow(wmClass = APP) {
    const win = new Win(0, {x: 100, y: 100, width: 800, height: 600}, wmClass);
    const a = new Actor({x: 100, y: 100, width: 800, height: 600, meta_window: win});
    win.get_compositor_private = () => a;
    a.add_child(new Actor({name: 'surface'}));
    return a;
}

beforeEach(() => {
    actors = [];
    laters.clear();
    timers.clear();
    writes = 0;
    const fs = new Map();
    const set = fs.set.bind(fs);
    fs.set = (k, v) => {
        writes++;
        return set(k, v);
    };
    globalThis.fake.fs = fs;
    windowWatch.current = {listeners: new Set()};
});

function start(cfg = config([])) {
    const ws = new Windows(cfg);
    runLaters();
    return ws;
}

test('the app is told once it has its glass, with its pid, and once it goes for good', () => {
    const a = appWindow();
    actors = [a];
    const ws = start();
    assert.ok(ws.glassOf(a).pane, 'our own window gets glass');
    assert.deepEqual(read(), {version: 1, pid: 4242, glass: true});
    assert.equal(globalThis.fake.fs.get(STATE).mode, 0o600);
    ws.sync();
    runLaters();
    a.meta_window.minimized = true;
    ws.sync();
    runLaters();
    // Its pictures are let go of a little later: still not gone for good.
    [...timers.values()].forEach(fn => fn());
    assert.equal(writes, 1, 'nothing written twice, nor for a minimised window');
    ws.destroy();
    assert.deepEqual(read(), {version: 1, pid: 4242, glass: false});
    assert.equal(writes, 2);
});

test('glass turned off, or the app put on the list: told there is none', () => {
    for (const off of [{enabled: false}, {skip: [APP], solid: [APP]}, {allSolid: true}]) {
        const a = appWindow();
        actors = [a];
        const cfg = config([]);
        const ws = start(cfg);
        assert.equal(read().glass, true);
        ws.update({...cfg, windows: {...cfg.windows, ...off}});
        runLaters();
        assert.equal(read().glass, false, JSON.stringify(off));
        assert.equal(solidOf(a), null, 'and nothing else behind it');
        ws.destroy();
    }
});

test('a second window of the app closing leaves the first one\'s glass said; other apps write nothing', () => {
    const [a, b] = [appWindow(), appWindow()];
    actors = [a, b];
    const ws = start();
    b.meta_window.emit('unmanaging');
    assert.equal(read().glass, true);
    ws.destroy();
    assert.equal(read().glass, false);
    writes = 0;
    actors = [appWindow('org.gnome.gedit')];
    start().destroy();
    assert.equal(writes, 0);
});

test('its dark glass stays as dark as a menu\'s, whatever other windows allow', () => {
    const bright = look => {
        const [own, other] = [appWindow(), appWindow('org.gnome.gedit')];
        actors = [own, other];
        const cfg = config([]);
        const ws = start({...cfg, windows: {...cfg.windows, look: {...cfg.windows.look, ...look}}});
        const out = [own, other].map(a => ws.glassOf(a).pane._look.ceiling);
        ws.destroy();
        return out;
    };
    assert.deepEqual(bright({ceiling: 0.28}), [0.15, 0.28]);
    assert.deepEqual(bright({ceiling: 0.1}), [0.1, 0.1], 'a darker one is left as it is');
    assert.deepEqual(bright({ceiling: 0, floor: 0.25}), [0, 0], 'and light glass has none');
});
