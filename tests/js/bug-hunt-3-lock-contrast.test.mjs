// The lock screen with High Contrast on: GNOME's own, with no glass. Up to 1.7.17 lock.js
// still drew the frosted sheet and the card and loaded lock.css, whose see-through pill
// border replaced GNOME's high-contrast password field border; the login add-on already
// drew nothing then. Switching High Contrast on or off while locked follows at once.
import assert from 'node:assert/strict';
import {test} from 'node:test';

class Actor {
    constructor(p = {}) {
        Object.assign(this, {visible: true, opacity: 255, translation_y: 0}, p);
        this._h = new Map();
        this._n = 1;
        this._children = [];
    }
    connect(sig, fn) { const id = this._n++; this._h.set(id, [sig, fn]); return id; }
    disconnect(id) { this._h.delete(id); }
    emit(sig, ...a) { for (const [s, fn] of [...this._h.values()]) if (s === sig) fn(this, ...a); }
    handlers(sig) { return [...this._h.values()].filter(([s]) => s === sig).length; }
    add_child(c) { this._children.push(c); c.parent = this; }
    insert_child_at_index(c, i) { this._children.splice(i, 0, c); c.parent = this; }
    insert_child_above(c, above) {
        const i = this._children.indexOf(above);
        this._children.splice(i + 1, 0, c);
        c.parent = this;
    }
    remove_child(c) { this._children = this._children.filter(x => x !== c); }
    get_children() { return [...this._children]; }
    get_n_children() { return this._children.length; }
    get_first_child() { return this._children[0] ?? null; }
    get_parent() { return this.parent ?? null; }
    get_allocation_box() { return {x1: 0, y1: 100, x2: 400, y2: 300}; }
    add_constraint(c) { (this.constraints ??= []).push(c); }
    get_style() { return this._style ?? null; }
    set_style(s) { this._style = s; }
    show() { this.visible = true; }
    hide() { this.visible = false; }
    set_size() {}
    destroy() {
        if (this.destroyed)
            return;
        this.destroyed = true;
        this.parent?.remove_child(this);
        this.emit('destroy');
        this._h.clear();
    }
}
class Label extends Actor {
    constructor(p) { super(p); this.clutter_text = {}; this.text = ''; }
}

function lockDialog() {
    const clock = new Actor();
    clock._time = new Label();
    clock._date = new Label();
    clock.add_child(clock._time);
    clock.add_child(clock._date);
    clock._wallClock = new Actor();
    const d = new Actor();
    d._backgroundGroup = new Actor();
    d.add_child(d._backgroundGroup);
    d._promptBox = new Actor();
    d._stack = new Actor();
    d._clock = clock;
    d._notificationsBox = new Actor({visible: false});
    d._stack.parent = new Actor({height: 900});
    return d;
}

// GNOME's text size, which the card goes by.
class Settings extends Actor {
    get_double() { return 1; }
}

const stylesheets = [];
const theme = {
    get_custom_stylesheets: () => [...stylesheets],
    load_stylesheet(f) { stylesheets.push(f); return true; },
    unload_stylesheet(f) {
        const i = stylesheets.findIndex(x => x.equal(f));
        if (i >= 0)
            stylesheets.splice(i, 1);
    },
};
const themeContext = Object.assign(new Actor(), {get_theme: () => theme});
const stSettings = Object.assign(new Actor(), {high_contrast: false, enable_animations: true});
const shield = {_dialog: null, _lockDialogGroup: new Actor()};
const laters = [];
const layoutManager = Object.assign(new Actor(), {monitors: [{x: 0, y: 0, width: 1920, height: 1080}], uiGroup: new Actor()});

globalThis.fake = {
    timeouts: {add: () => 1, remove() {}}, Actor, Widget: Actor, St: {Label, Icon: Actor, BoxLayout: Actor},
    stSettings, themeContext, screenShield: shield, layoutManager, sessionMode: {isLocked: true},
    BackgroundManager: class { destroy() {} }, Settings,
    panel: {statusArea: {}},
};
globalThis.global = {
    stage: {get_size: () => [1920, 1080]},
    compositor: {get_laters: () => ({add: (_t, fn) => laters.push(fn), remove() {}})},
};
const errors = [];
console.error = m => errors.push(String(m));

const {LockGlass} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/lock.js');
const {LockWidgets} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/lockwidgets.js');
const {parse} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/config.js');

function runLaters() {
    while (laters.length)
        laters.shift()();
}

const cfg = {lock: {enabled: true, wanted: true, card: true, clockPosition: 'top', clockStyle: 'bold', blur: 30, dim: 0.8,
    tint: [0, 0, 0, 0.2], slide: 'gnome', slideMs: 500, bounce: 0,
    widgets: {battery: false, weather: false, weatherPlace: false, greeting: false, message: 'Back soon',
        style: 'chips', hideNotifications: false}}};

const glassIn = d => d.get_children().filter(c => c.name === 'fedora-glass-lock-sheet' || c.name === 'full');
const plainIn = d => d.get_children().filter(c => c.name === 'fedora-glass-lock-plain');

function lock(highContrast) {
    stSettings.high_contrast = highContrast;
    stylesheets.length = 0;
    shield._dialog = lockDialog();
    return shield._dialog;
}

test('with High Contrast on, the lock screen has no glass, no stylesheet and GNOME\'s own clock', () => {
    const d = lock(true);
    const g = new LockGlass(cfg);
    runLaters();
    assert.deepEqual(glassIn(d), []);
    assert.equal(stylesheets.length, 0);
    assert.equal(d._clock._time.get_style(), null);
    assert.equal(d._stack.translation_y, 0);
    g.destroy();
});

test('without High Contrast the glass is there (the same fakes draw it)', () => {
    const d = lock(false);
    const g = new LockGlass(cfg);
    runLaters();
    assert.ok(glassIn(d).length >= 2);           // the sheet and the card
    assert.equal(stylesheets.length, 1);
    assert.notEqual(d._clock._time.get_style(), null);
    g.destroy();
    assert.equal(stylesheets.length, 0);
});

test('High Contrast switched on while locked takes the glass away, and off brings it back', () => {
    const d = lock(false);
    const g = new LockGlass(cfg);
    runLaters();
    assert.ok(glassIn(d).length >= 2);
    stSettings.high_contrast = true;
    stSettings.emit('notify::high-contrast');
    themeContext.emit('changed');                // GNOME reloads the theme for High Contrast
    runLaters();
    assert.deepEqual(glassIn(d), []);
    assert.equal(stylesheets.length, 0);
    assert.equal(d._clock._time.get_style(), null);
    stSettings.high_contrast = false;
    stSettings.emit('notify::high-contrast');
    runLaters();
    assert.ok(glassIn(d).length >= 2);
    assert.equal(stylesheets.length, 1);
    g.destroy();
    assert.equal(stSettings.handlers('notify::high-contrast'), 0);
});

test('with High Contrast on, GNOME\'s white words stand on plain black, whatever the wallpaper is', () => {
    const d = lock(true);
    const g = new LockGlass(cfg);
    runLaters();
    const [plain] = plainIn(d);
    assert.match(plain.style, /background-color: #000000/);
    assert.equal(d.get_children().indexOf(plain), d.get_children().indexOf(d._backgroundGroup) + 1);   // under all else
    assert.ok(!plain.reactive);
    assert.equal(plain.constraints[0].source, global.stage);        // on every screen, whatever is plugged in
    shield._lockDialogGroup.emit('child-added');                    // a second look adds no second one
    runLaters();
    assert.equal(plainIn(d).length, 1);
    g.update({lock: {...cfg.lock, enabled: false}});                // the app writes this a moment after the switch
    assert.equal(plainIn(d).length, 1);
    stSettings.high_contrast = false;
    stSettings.emit('notify::high-contrast');
    assert.deepEqual([...plainIn(d), ...glassIn(d)], []);
    g.update(cfg);                                                  // ... and this after it went off again
    assert.ok(glassIn(d).length >= 2);
    stSettings.high_contrast = true;
    stSettings.emit('notify::high-contrast');
    assert.equal(plainIn(d).length, 1);
    g.update({lock: {...cfg.lock, enabled: false, wanted: false}}); // someone who has our lock screen switched off
    assert.deepEqual(plainIn(d), []);
    g.destroy();
    assert.deepEqual(errors, []);
});

test('GNOME\'s menus over the clock or the password view are solid, for as long as the glass is there', async () => {
    const {PopupMenu} = await import('resource:///org/gnome/shell/ui/popupMenu.js');
    const at = (a, x, w) => Object.assign(a, {mapped: true, allocation: {x1: x, x2: x + w},
        get_transformed_extents: () => ({origin: {x, y: 40}, size: {width: w, height: 90}})});
    const menu = (x, w) => {
        const m = Object.assign(new PopupMenu(), {box: at(new Actor({solid: false}), x, w)});
        m.box.add_style_class_name = () => (m.box.solid = true);
        m.box.remove_style_class_name = () => (m.box.solid = false);
        const says = new Actor();
        Object.assign(m, {connect: (...a) => says.connect(...a), disconnect: id => says.disconnect(id),
            open: () => says.emit('open-state-changed', true)});
        layoutManager.uiGroup.add_child(new Actor({_delegate: m}));
        return m;
    };
    const [overClock, overPrompt, beside] = [menu(1100, 400), menu(100, 400), menu(1500, 400)];
    const d = lock(false);
    at(d._clock._time, 760, 400);
    at(d._promptBox, 480, 100);
    const g = new LockGlass(cfg);
    runLaters();
    for (const m of [overClock, overPrompt, beside])
        m.open();
    runLaters();
    assert.deepEqual([overClock, overPrompt, beside].map(m => m.box.solid), [true, true, false]);
    g.destroy();
    assert.deepEqual([overClock, overPrompt, beside].map(m => m.box.solid), [false, false, false]);
    assert.deepEqual(errors, []);
});

test('a settings file from before the plain black: the glass switch says it', () => {
    const lockOf = lock => parse(JSON.stringify({lock})).lock;
    assert.equal(lockOf({enabled: true}).wanted, true);
    assert.equal(lockOf({enabled: false}).wanted, false);
    assert.equal(lockOf({enabled: false, wanted: true}).wanted, true);
    assert.equal(lockOf({enabled: true, wanted: 'yes'}).wanted, true);
});

test('the plain black stays under GNOME\'s words while they slide away, and goes with them', () => {
    const d = lock(true);
    const g = new LockGlass(cfg);
    runLaters();
    g.unlocking();
    assert.equal(plainIn(d).length, 1);
    assert.equal(stSettings.handlers('notify::high-contrast'), 0);  // and nothing else of ours is left
    const [plain] = plainIn(d);
    plain.destroy();                                                // GNOME takes its lock screen away
    g.destroy();
    assert.deepEqual(errors, []);
});

test('the lock widgets are plain text under High Contrast, without see-through boxes', () => {
    const d = lock(true);
    const w = new LockWidgets(cfg);
    const msg = () => d._clock.get_children().flatMap(c => c.get_children()).find(c => c.name === 'fedora-glass-lock-message');
    assert.ok(msg());
    assert.doesNotMatch(msg().style, /background|border|box-shadow/);
    stSettings.high_contrast = false;
    stSettings.emit('notify::high-contrast');
    assert.match(msg().style, /background|border|box-shadow/);
    stSettings.high_contrast = true;
    stSettings.emit('notify::high-contrast');
    assert.doesNotMatch(msg().style, /background|border|box-shadow/);
    w.destroy();
    assert.equal(stSettings.handlers('notify::high-contrast'), 0);
    assert.deepEqual(errors, []);
});

test('a new theme that came with our stylesheet keeps it: it is not taken out and loaded again', () => {
    lock(false);
    const g = new LockGlass(cfg);
    runLaters();
    assert.equal(stylesheets.length, 1);
    // GNOME loads the theme again while locked, and as it unlocks: each new one gets a copy.
    const copy = [...stylesheets], done = [];
    const next = {
        get_custom_stylesheets: () => [...copy],
        load_stylesheet(f) { done.push('load'); copy.push(f); return true; },
        unload_stylesheet(f) { done.push('unload'); copy.splice(copy.findIndex(x => x.equal(f)), 1); },
    };
    themeContext.get_theme = () => next;
    try {
        themeContext.emit('changed');
        runLaters();
        assert.deepEqual(done, []);
        g.destroy();                             // it goes with the lock screen
        assert.deepEqual([done, copy], [['unload'], []]);
    } finally {
        themeContext.get_theme = () => theme;
    }
});
