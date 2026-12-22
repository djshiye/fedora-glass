// Pop-ups that had no glass or the wrong part before the 1.7.12 polish pass: the workspace
// switcher and the window-size label (thin theme paint over sharp windows), and Dash to
// Panel's Quick Settings and clock menus on a second screen's taskbar.
import assert from 'node:assert/strict';
import {test, beforeEach} from 'node:test';

class Actor {
    constructor(...classes) {
        this._handlers = new Map();
        this._next = 1;
        this._children = [];
        this._parent = null;
        this._classes = classes;
        this.mapped = false;
        this.visible = true;
        this.opacity = 255;
        this.width = 0;
        this.height = 0;
        this.name = '';
    }
    connect(signal, fn) {
        const id = this._next++;
        this._handlers.set(id, [signal, fn]);
        return id;
    }
    disconnect(id) {
        this._handlers.delete(id);
    }
    emit(signal, ...args) {
        for (const [s, fn] of [...this._handlers.values()]) {
            if (s === signal)
                fn(this, ...args);
        }
    }
    add_child(c) {
        c._parent = this;
        this._children.push(c);
    }
    insert_child_below(c, sibling) {
        c._parent = this;
        this._children.splice(Math.max(0, this._children.indexOf(sibling)), 0, c);
    }
    remove_child(c) {
        this._children = this._children.filter(x => x !== c);
        c._parent = null;
    }
    get_parent() {
        return this._parent;
    }
    get_children() {
        return [...this._children];
    }
    has_style_class_name(c) {
        return this._classes.includes(c);
    }
    show() {
        this.visible = true;
    }
    hide() {
        this.visible = false;
    }
    set_scale() {}
    destroy() {
        this._parent?.remove_child(this);
        this.emit('destroy');
    }
    map() {
        this.mapped = true;
        this.emit('notify::mapped');
    }
}

class Laters {
    constructor() {
        this._fns = new Map();
        this._next = 1;
    }
    add(_when, fn) {
        const id = this._next++;
        this._fns.set(id, fn);
        return id;
    }
    remove(id) {
        this._fns.delete(id);
    }
    run() {
        const fns = [...this._fns.values()];
        this._fns.clear();
        fns.forEach(fn => fn());
    }
}

const fake = {Actor, ui: new Actor(), timeouts: {add: () => 1, remove: () => {}}, panel: {statusArea: {}}};
globalThis.fake = fake;
const laters = new Laters();
globalThis.global = {compositor: {get_laters: () => laters}, stage: Object.assign(new Actor(), {queue_redraw() {}})};

const Clutter = (await import('gi://Clutter')).default;
const {BoxPointer} = await import('resource:///org/gnome/shell/ui/boxpointer.js');
const {Popups, partOf, quickSettingsOf, showsApps, workspaceLists} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/popups.js');

const look = {enabled: true, look: {}};
const cfg = {menus: look, parts: {quicksettings: look, calendar: look}};

beforeEach(() => {
    fake.ui._children = [];
    fake.panel.statusArea = {};
});

// What GNOME adds to the UI group: the pop-up is looked at a moment later (Popups._soon).
function add(child) {
    fake.ui.add_child(child);
    fake.ui.emit('child-added', child);
    laters.run();
}

test('the window-size label shown while resizing gets glass, like the volume OSD', () => {
    const p = new Popups(cfg);
    // windowManager.js ResizePopup: a widget the size of the window, a centred .resize-popup label in it.
    const popup = new Actor();
    const label = new Actor('resize-popup');
    label.mapped = true;
    popup.add_child(label);
    add(popup);
    assert.equal(p._followers.size, 1, 'the label has its glass');
    const f = p._followers.get(label);
    assert.equal(f.anchor, popup);
    assert.equal(f.part, 'quicksettings');
    assert.equal(fake.ui.get_children().indexOf(f.pane) < fake.ui.get_children().indexOf(popup), true, 'glass under the label');
    popup.destroy();     // GNOME destroys it when the resize ends
    assert.equal(p._followers.size, 0, 'no glass box is left where the label was');
    p.destroy();
});

test('the workspace switcher gets glass on each screen once it shows, and nothing before', () => {
    const p = new Popups(cfg);
    // workspaceSwitcherPopup.js: a hidden pop-up with one child per screen, each with its _list of dots.
    const popup = new Actor();
    const screens = [new Actor(), new Actor()];
    for (const m of screens) {
        m._list = new Actor('workspace-switcher');
        m.add_child(m._list);
        m.redisplay = () => {};
        popup.add_child(m);
    }
    add(popup);
    assert.equal(workspaceLists(popup).length, 2);
    assert.equal(p._followers.size, 0, 'no glass work while it is not shown');
    assert.equal(p._waiting.size, 2);
    screens.forEach(m => m._list.map());   // display(): it shows
    assert.equal(p._followers.size, 2);
    // GNOME calls redisplay() on every child of the pop-up: no pane may sit among them.
    assert.deepEqual(popup.get_children(), screens, 'the panes are not inside the pop-up');
    for (const f of p._followers.values())
        assert.equal(f.pane.get_parent(), fake.ui);
    popup.destroy();
    screens.forEach(m => m._list.destroy());
    assert.equal(p._followers.size, 0);
    p.destroy();
});

// altTab.js: a pop-up whose first list has one icon per app (with that app's open windows).
function altTab(...lists) {
    const popup = new Actor();
    for (const list of lists)
        popup.add_child(Object.assign(list, {mapped: true}));
    popup._switcherList = lists[0];
    return popup;
}
const appList = () => Object.assign(new Actor('switcher-list'), {icons: [{cachedWindows: []}]});

test('the icons of Alt+Tab light up its glass a little; pictures of windows and keyboards do not', () => {
    const quiet = {enabled: true, look: {blur: 12, bleed: 0}};
    const lit = {look: {blur: 9, bleed: 0.492}, menus: quiet, parts: {quicksettings: quiet, calendar: quiet}};
    const p = new Popups(lit);
    const partFor = list => {
        const popup = altTab(list);
        add(popup);
        const part = p._followers.get(list).part;
        popup.destroy();
        list.destroy();
        return part;
    };
    assert.deepEqual(p._settings(partFor(appList())), {enabled: true, look: {blur: 12, bleed: 0.35 * 0.492}},
        "the menus' glass, with a third of the start menu's light: the icons are three times as big");
    // WindowSwitcherPopup has icons too, but each is one window; the keyboard switcher has none.
    for (const icons of [[{window: {}}], [], undefined]) {
        const list = Object.assign(new Actor('switcher-list'), {icons});
        assert.equal(showsApps(list), false);
        assert.equal(p._settings(partFor(list)).look.bleed, 0);
    }
    p.destroy();
});

test("the list of one app's windows has glass, also when GNOME made it before the pop-up was looked at", () => {
    const p = new Popups(cfg);
    // Alt+`: both lists are there at once. Up to 1.7.20 only the first got glass, and what is
    // behind the second showed sharp between the names of the windows.
    const [apps, windows, next] = [appList(), new Actor('switcher-list'), new Actor('switcher-list')];
    const glass = () => ['apps', 'windows', 'next'].filter((_n, i) => p._followers.has([apps, windows, next][i]));
    const popup = altTab(apps, windows);
    add(popup);
    assert.deepEqual(glass(), ['apps', 'windows']);
    assert.equal(p._followers.get(windows).part, 'quicksettings');
    // Another app's windows replace them (Alt+Tab, then the arrow keys): a new list, glass again.
    windows.destroy();
    popup.add_child(Object.assign(next, {mapped: true}));
    popup.emit('child-added', next);
    assert.deepEqual(glass(), ['apps', 'next']);
    popup.destroy();
    assert.equal(p._switchers.size, 0);
    p.destroy();
});

test("a second screen's clock menu (Dash to Panel) has the calendar look", () => {
    const menu = (...classes) => {
        const bp = new Actor();
        const box = new Actor(...classes);
        bp.bin = {get_child: () => box};
        return bp;
    };
    assert.equal(partOf(menu('popup-menu-content', 'datemenu-popover')), 'calendar');
    assert.equal(partOf(menu('popup-menu-content', 'quick-settings')), 'quicksettings');
    assert.equal(partOf(menu('popup-menu-content')), 'quicksettings');
});

test("a second screen's Quick Settings menu (Dash to Panel) gets the toggle-menu fix too", () => {
    const p = new Popups(cfg);
    const wrapper = new Actor();
    const bp = new BoxPointer();
    const box = new Actor('popup-menu-content', 'quick-settings');
    box.mapped = true;
    bp.bin = {get_child: () => box};
    bp.add_child(box);
    wrapper.add_child(bp);
    // Not Main.panel's: Dash to Panel built it for its own taskbar.
    fake.panel.statusArea = {quickSettings: {menu: {actor: new Actor()}}};
    const x = new Clutter.BindConstraint({coordinate: Clutter.BindCoordinate.X, source: bp, offset: 24.5});
    const qs = {
        _boxPointer: bp,
        _grid: {apply_relative_transform_to_point: () => ({x: 19, y: 19})},
        _overlay: {get_constraints: () => [x]},
    };
    wrapper._delegate = qs;
    assert.equal(quickSettingsOf(wrapper), qs);
    add(wrapper);
    const f = p._followers.get(box);
    assert.ok(f, 'the menu has its glass');
    assert.equal(typeof f.onFullSize, 'function', 'placed again at full size');
    f.onFullSize();
    assert.equal(x.offset, 19);
    p.destroy();
});

test('other menus get no toggle-menu fix', () => {
    assert.equal(quickSettingsOf(new Actor()), null);
    assert.equal(quickSettingsOf(null), null);
    const wrapper = new Actor();
    wrapper._delegate = {_boxPointer: {}};
    assert.equal(quickSettingsOf(wrapper), null);
});

test("Main.panel's own Quick Settings menu is still found when GNOME marks only its box pointer", () => {
    const wrapper = new Actor();
    const bp = new Actor();
    const qs = {_boxPointer: bp, _grid: {}, _overlay: {}};
    bp._delegate = qs;
    wrapper.add_child(bp);
    assert.equal(quickSettingsOf(wrapper), qs);
});
