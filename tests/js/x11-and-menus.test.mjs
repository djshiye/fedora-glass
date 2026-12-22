// New windows (windows.js): an X11 window that draws its own frame has had its 'shown' when
// we first hear of it, and an app's menus must not hide parts of the window under them.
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
        Object.assign(this, {visible: true}, p);
        this.effects = new Map();
    }
    add_effect_with_name(n, e) { this.effects.set(n, e); }
    get_effect(n) { return this.effects.get(n) ?? null; }
    remove_effect_by_name(n) { this.effects.delete(n); }
}

class Win extends Emitter {
    constructor({type = 0, client = 0, actor = null} = {}) {
        super();
        Object.assign(this, {type, client, actor});
    }
    get_window_type() { return this.type; }
    get_client_type() { return this.client; }
    get_compositor_private() { return this.actor; }
}

const laters = new Map();
let nextLater = 1;
const runLaters = () => {
    const now = [...laters.values()];
    laters.clear();
    now.forEach(fn => fn());
};
const display = new Emitter();
globalThis.fake = {Actor, ui: new Actor(), uiGroup: new Actor(), overview: new Emitter(),
    layoutManager: {monitors: []}};
let actors = [];
globalThis.global = {
    display, stage: new Emitter(), workspace_manager: Object.assign(new Emitter(), {get_active_workspace: () => ({})}), get_window_actors: () => actors,
    compositor: {get_laters: () => ({add: (_t, fn) => { const id = nextLater++; laters.set(id, fn); return id; },
        remove: id => laters.delete(id)})},
};

const {Windows} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/windows.js');
const on = {windows: {enabled: true, skip: []}};
const MENU = 'fedora-glass-menu-no-cull';

let added;
beforeEach(() => {
    actors = [];
    laters.clear();
    added = [];
});

// The glass itself is not at stake here: note which windows it was asked for.
function start(cfg = on) {
    const ws = new Windows(cfg);
    const add = ws._add.bind(ws);
    ws._add = a => {
        if (a && a.meta_window.type !== 0)
            add(a);
        else
            added.push(a);
    };
    return ws;
}

function window(opts) {
    const actor = new Actor();
    const win = new Win({...opts, actor});
    actor.meta_window = win;
    return win;
}

// Traced on GNOME 51: no 'shown' any more, and its actor comes two frames or more after it was made.
test('an X11 window gets its glass when its actor comes on the screen, once', () => {
    const ws = start();
    const win = window({client: 1}), {actor} = win;
    actor.visible = false;
    display.emit('window-created', win);
    actor.emit('notify::visible');
    runLaters();
    assert.deepEqual(added, [], 'not there yet');
    actor.visible = true;
    actor.emit('notify::visible');
    assert.deepEqual(added, [actor]);
    actor.emit('notify::visible');
    win.emit('shown');
    assert.equal(added.length, 1, 'the handlers are gone');
    ws.destroy();
});

test('it is there already, or its shown comes first: glass at once', () => {
    const ws = start();
    const there = window({client: 1}), later = window({client: 1}), none = window({client: 1});
    display.emit('window-created', there);
    assert.deepEqual(added, [there.actor]);
    later.actor.visible = false;
    display.emit('window-created', later);
    later.emit('shown');
    assert.deepEqual(added.slice(1), [later.actor]);
    const {actor} = none;
    none.actor = null;
    display.emit('window-created', none);
    none.actor = actor;
    none.emit('shown');
    assert.deepEqual(added.slice(2), [actor], 'no actor at first: on shown');
    ws.destroy();
});

test('nothing runs after destroy or for a window that went, and Wayland windows are left to shown', () => {
    const ws = start();
    const wayland = window({client: 0}), gone = window({client: 1}), late = window({client: 1});
    for (const w of [gone, late])
        w.actor.visible = false;
    [wayland, gone, late].forEach(w => display.emit('window-created', w));
    assert.deepEqual(added, []);
    gone.emit('unmanaged');
    ws.destroy();
    for (const w of [gone, late]) {
        w.actor.visible = true;
        w.actor.emit('notify::visible');
        w.emit('shown');
        assert.equal(w._h.size + w.actor._h.size, 0, 'no handler left behind');
    }
    assert.deepEqual(added, []);
});

test('menus and tooltips hide nothing under them, only while windows have glass', () => {
    const before = window({type: 6});
    actors = [before.actor];
    const ws = start();
    assert.ok(before.actor.get_effect(MENU), 'one open as the glass starts');
    for (const type of [5, 6, 7, 8]) {
        const menu = window({type});
        display.emit('window-created', menu);
        assert.ok(menu.actor.get_effect(MENU), `type ${type}, at once`);
    }
    const late = window({type: 6});
    const actor = late.actor;
    late.actor = null;
    display.emit('window-created', late);
    late.actor = actor;
    late.emit('shown');
    assert.ok(actor.get_effect(MENU), 'no actor at first: on shown');
    ws.update({windows: {enabled: false, skip: []}});
    assert.equal(actor.get_effect(MENU), null);
    ws.update({windows: {enabled: true, skip: [], allSolid: true}});
    assert.equal(actor.get_effect(MENU), null, 'paused: no glass behind windows');
    ws.update(on);
    assert.ok(actor.get_effect(MENU));
    ws.destroy();
    assert.equal(actor.get_effect(MENU), null);
    assert.equal(before.actor.get_effect(MENU), null);
});
