// Alt+Tab with app icons only ("Alt+Tab without window previews", alttab.js) shows no
// copies of windows, so it must not build the glass of hidden windows (other workspaces,
// covered ones): up to 1.7.12 each press built it all and let it go 2 s after it closed.
// Once Alt+` shows an app's windows, or with that setting off, the glass is kept as for
// the overview.
import assert from 'node:assert/strict';
import {test, afterEach} from 'node:test';

class Clock {
    constructor() { this.now = 0; this._next = 1; this._due = new Map(); }
    add(ms, fn) { const id = this._next++; this._due.set(id, {at: this.now + ms, fn}); return id; }
    remove(id) { this._due.delete(id); }
    advance(ms) {
        const end = this.now + ms;
        for (;;) {
            const next = [...this._due.entries()].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
            if (!next)
                break;
            this._due.delete(next[0]);
            this.now = next[1].at;
            if (next[1].fn())
                this._due.set(next[0], {at: this.now + 1, fn: next[1].fn});
        }
        this.now = end;
    }
    get pending() { return this._due.size; }
}

class Emitter {
    constructor() { this._h = new Map(); this._n = 1; }
    connect(sig, fn) { const id = this._n++; this._h.set(id, [sig, fn]); return id; }
    disconnect(id) { this._h.delete(id); }
    emit(sig, ...a) { for (const [s, fn] of [...this._h.values()]) if (s === sig) fn(this, ...a); }
    get count() { return this._h.size; }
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
    constructor(rect, wmClass) {
        super();
        Object.assign(this, {rect, wmClass, minimized: false, fullscreen: false, maximized: false, here: true});
    }
    get_frame_rect() { return {...this.rect}; }
    get_buffer_rect() { return {...this.rect}; }
    get_monitor() { return 0; }
    located_on_workspace() { return this.here; }
    get_window_type() { return 0; }
    get_work_area_current_monitor() { return {x: 0, y: 0, width: 4000, height: 3000}; }
    is_maximized() { return this.maximized; }
    get_wm_class() { return this.wmClass; }
    get_wm_class_instance() { return null; }
    get_gtk_application_id() { return null; }
    get_sandboxed_app_id() { return null; }
}

// ---- one fake GNOME Shell for every part below (main.js reads it once) ----------------
const laters = new Map();
let nextLater = 1;
const runLaters = () => {
    while (laters.size) {
        const now = [...laters.entries()];
        laters.clear();
        now.forEach(([, fn]) => fn());
    }
};
let clock = new Clock();
const stage = new Emitter();
const display = Object.assign(new Emitter(), {focus_window: null});
const overview = Object.assign(new Emitter(), {visible: false});
const layoutManager = Object.assign(new Emitter(), {monitors: [{x: 0, y: 0, width: 4000, height: 3000, inFullscreen: false}],
    findMonitorForActor: () => null, _backgroundGroup: new Actor()});
const weather = {client: null};
globalThis.fake = {
    Actor, Widget: Actor, ui: new Actor(), uiGroup: new Actor(), overview, layoutManager,
    themeContext: {scale_factor: 1},
    timeouts: {add: (ms, fn) => clock.add(ms, fn), remove: id => clock.remove(id)},
    now: () => clock.now * 1000,
    realNow: () => 1e15 + clock.now * 1000,
    fs: new Map(), monitors: [],
    sessionMode: {isLocked: false, connect: () => 1, disconnect() {}},
    // GNOME's calendar menu, which holds its weather.
    panel: {statusArea: {dateMenu: {_weatherItem: {get _weatherClient() { return weather.client; }}}}},
};
let actors = [];
const shutdown = new Map();
globalThis.global = {
    stage, display,
    workspace_manager: Object.assign(new Emitter(), {get_active_workspace: () => ({})}),
    get_window_actors: () => actors,
    compositor: {get_laters: () => ({add: (_t, fn) => { const id = nextLater++; laters.set(id, fn); return id; },
        remove: id => laters.delete(id)})},
    connect: (_sig, fn) => { shutdown.set(shutdown.size + 1, fn); return shutdown.size; },
    disconnect: id => shutdown.delete(id),
};
globalThis.logError = () => {};


const EXT = '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io';
const {SwitcherPopup} = await import('resource:///org/gnome/shell/ui/switcherPopup.js');
// GNOME's AppSwitcherPopup as far as this goes: it adds its window previews as a child.
class AppSwitcherPopup extends SwitcherPopup {
    constructor() { super(); this._thumbnails = null; }
    _select() {}
    _timeoutPopupThumbnails() {}
    showPreviews() {
        this._thumbnails = new Actor({name: 'thumbnails'});
        this.add_child(this._thumbnails);
        this.emit('child-added', this._thumbnails);
    }
}
globalThis.fake.AppSwitcherPopup = AppSwitcherPopup;
const {Windows} = await import(`${EXT}/windows.js`);
const {AltTabApps} = await import(`${EXT}/alttab.js`);
const {parse} = await import(`${EXT}/config.js`);

function windowAt(x, y, width, height) {
    const win = new Win({x, y, width, height}, 'org.gnome.gedit');
    const a = new Actor({x, y, width, height, meta_window: win});
    win.get_compositor_private = () => a;
    a.add_child(new Actor({name: 'surface'}));
    return a;
}

// Dino's kind of desktop: 10 windows, 7 on other workspaces.
function desktop() {
    const list = [];
    for (let i = 0; i < 10; i++) {
        const a = windowAt(100 + i * 10, 100, 800, 600);
        a.meta_window.here = i >= 7;
        list.push(a);
    }
    actors = list;
    const ws = new Windows(parse('{}'));
    runLaters();
    return {ws, withGlass: () => list.filter(a => ws.glassOf(a)?.pane).length};
}

function open(popup) {
    globalThis.fake.uiGroup.add_child(popup);
    globalThis.fake.uiGroup.emit('child-added', popup);
    runLaters();
}

function close(popup) {
    globalThis.fake.uiGroup.remove_child(popup);
    globalThis.fake.uiGroup.emit('child-removed', popup);
    const left = popup.count;     // handlers still connected to it
    popup.destroy();
    runLaters();
    return left;
}

let alt = null;
afterEach(() => {
    alt?.destroy();
    alt = null;
});

test('Alt+Tab with app icons only builds no glass for hidden windows', () => {
    alt = new AltTabApps({desktop: {altTabApps: true}});
    const {ws, withGlass} = desktop();
    assert.equal(withGlass(), 3);
    const p = new AppSwitcherPopup();
    open(p);
    assert.equal(ws.previewing, false, 'nothing shows copies of windows');
    assert.equal(withGlass(), 3, 'the 7 windows on other workspaces get none');
    assert.equal(close(p), 0, 'nothing left connected to the closed popup');
    clock.advance(2100);
    runLaters();
    assert.equal(withGlass(), 3);
    ws.destroy();
});

test('Alt+` (or ` in Alt+Tab) shows an app\'s windows: their glass is made then', () => {
    alt = new AltTabApps({desktop: {altTabApps: true}});
    const {ws, withGlass} = desktop();
    const p = new AppSwitcherPopup();
    open(p);
    p.showPreviews();
    runLaters();
    assert.equal(ws.previewing, true);
    assert.equal(withGlass(), 10);
    close(p);
    assert.equal(ws.previewing, false);
    ws.destroy();
});

test('with the setting off, and for other switchers, the glass is kept as before', () => {
    const {ws, withGlass} = desktop();
    const p = new AppSwitcherPopup();
    open(p);
    assert.equal(ws.previewing, true, 'GNOME\'s own Alt+Tab opens previews after a pause');
    assert.equal(withGlass(), 10);
    close(p);
    alt = new AltTabApps({desktop: {altTabApps: true}});
    const other = new SwitcherPopup();      // Alt+Esc, Super+Tab with window switching, ...
    open(other);
    assert.equal(ws.previewing, true);
    close(other);
    ws.destroy();
});

test('glass turned off with an icon-only Alt+Tab open: nothing left connected to it', () => {
    alt = new AltTabApps({desktop: {altTabApps: true}});
    const {ws} = desktop();
    const p = new AppSwitcherPopup();
    open(p);
    ws.destroy();
    assert.equal(p.count, 0);
    close(p);
});
