// The list of words for typing Japanese, Chinese or Korean (ibusCandidatePopup.js). GNOME 51 moved
// it out of the UI group, to the on-screen keyboard, and it lost its glass: the theme still
// painted it see-through, so the text of the app came through the words.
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
        this.visible = new.target.name !== 'GlassPane';     // a pane starts hidden, as the real one
        this.opacity = 255;
        this.name = '';
        [this.x, this.y, this.width, this.height] = [0, 0, 0, 0];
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
        [...this._handlers.values()].filter(([s]) => s === signal).forEach(([, fn]) => fn(this, ...args));
    }
    add_child(c) {
        this._children.push(c);
        c._parent = this;
    }
    insert_child_below(c, sibling) {
        this._children.splice(Math.max(0, this._children.indexOf(sibling)), 0, c);
        c._parent = this;
    }
    set_child_below_sibling(c, sibling) {
        this._children = this._children.filter(x => x !== c);
        this.insert_child_below(c, sibling);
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
    get_next_sibling() {
        const all = this._parent?._children ?? [];
        return all[all.indexOf(this) + 1] ?? null;
    }
    contains(a) {
        for (; a; a = a._parent) {
            if (a === this)
                return true;
        }
        return false;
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
    set_scale(...s) {
        this.scale = s;
    }
    get_scale() {
        return this.scale ?? [1, 1];
    }
    set_pivot_point() {}
    get_pivot_point() {
        return [0, 0];
    }
    get_transformed_position() {
        return [this.x, this.y];
    }
    get_allocation_box() {
        return {x1: this.x, y1: this.y, get_width: () => this.width, get_height: () => this.height};
    }
    apply_transform_to_point() {     // only ever asked for the far corner
        return {x: this.x + this.width, y: this.y + this.height};
    }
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
        this._fns.set(this._next, fn);
        return this._next++;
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

const ui = Object.assign(new Actor(), {transform_stage_point: (x, y) => [true, x, y]});
const fake = {Actor, ui, timeouts: {add: () => 1, remove: () => {}}, panel: {statusArea: {}},
    overview: {visible: false},
    layoutManager: {uiGroup: ui, _backgroundGroup: new Actor(), findMonitorForActor: () => null}};
globalThis.fake = fake;
const laters = new Laters();
// The group GNOME keeps the on-screen keyboard and, from 51 on, this list in. Like the window
// group it can't map a stage point into itself.
const typing = Object.assign(new Actor(), {transform_stage_point: () => [false, 0, 0]});
globalThis.global = {compositor: {get_laters: () => laters, get_input_panel_group: () => typing},
    stage: Object.assign(new Actor(), {queue_redraw() {}})};

const {BoxPointer} = await import('resource:///org/gnome/shell/ui/boxpointer.js');
const {motion} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/common.js');
const {Popups} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/popups.js');

const look = {enabled: true, behind: 'wallpaper', look: {}};
const cfg = {menus: look, parts: {quicksettings: look, calendar: look}};

/** GNOME's list: a box pointer that points at the text caret, with the words in a box. */
function wordList() {
    const list = new BoxPointer('candidate-popup-boxpointer');
    const box = new Actor('candidate-popup-content');
    Object.assign(box, {x: 700, y: 448, width: 108, height: 198});
    list.add_child(box);
    list.bin = {get_child: () => box};
    list._sourceActor = new Actor();
    return [list, box];
}

const opened = [];

beforeEach(() => {
    fake.ui._children = [];
    typing._children = [];
    opened.length = 0;
    // Motion opens each menu with its springs: which ones it is asked to is what counts here.
    motion.current = {opened: f => opened.push(f), forget() {}, event() {}};
});

test('GNOME 51: the list lies in the group of the on-screen keyboard, and gets glass there', () => {
    const [list, box] = wordList();
    typing.add_child(new Actor());       // the keyboard's own box: not ours to touch
    typing.add_child(list);              // made with the Shell, long before our glass
    const p = new Popups(cfg);
    assert.equal(p._followers.size, 0, 'no glass before it first opens');
    box.map();
    const f = p._followers.get(box);
    assert.ok(f, 'glass behind the words');
    assert.equal(f.part, 'quicksettings', 'the look of the menus');
    assert.equal(f.pane.get_parent(), typing);
    const order = typing.get_children();
    assert.ok(order.indexOf(f.pane) < order.indexOf(list), 'under the words');
    assert.equal(p._followers.size, 1);
    assert.deepEqual(f.rect, [700, 448, 108, 198], 'placed, though the group can not map a stage point');
    p.destroy();
    assert.equal(typing.get_children().length, 2, 'nothing of ours is left there');
});

test('a list that is made later is found too', () => {
    const p = new Popups(cfg);
    const [list, box] = wordList();
    typing.add_child(list);
    typing.emit('child-added', list);
    laters.run();
    box.map();
    assert.ok(p._followers.get(box));
    p.destroy();
});

test('it is simply there: it opens with every word, so nothing grows or springs', () => {
    for (const group of [typing, fake.ui]) {     // GNOME 51, GNOME 50
        const [list, box] = wordList();
        group.add_child(list);
        const p = new Popups(cfg);
        box.map();
        const f = p._followers.get(box);
        assert.ok(f, 'glass on both versions');
        assert.deepEqual(opened, [], 'no opening motion');
        assert.ok(!f.condense, 'and no condensing');
        assert.equal(f.source, null, 'the text caret is not a button it grows out of');
        assert.equal(box.scale, undefined);
        assert.equal(box.opacity, 255, 'shown in the same frame as its glass');
        p.destroy();
    }
});

test('a menu still opens with its springs', () => {
    const menu = new BoxPointer();
    const box = new Actor('popup-menu-content');
    Object.assign(box, {x: 10, y: 10, width: 200, height: 300});
    menu.add_child(box);
    menu.bin = {get_child: () => box};
    fake.ui.add_child(menu);
    const p = new Popups(cfg);
    box.map();
    assert.equal(opened.length, 1);
    assert.ok(p._followers.get(box).condense);
    p.destroy();
});

test('GNOME without that group: nothing breaks', () => {
    const {get_input_panel_group: was} = global.compositor;
    delete global.compositor.get_input_panel_group;
    try {
        new Popups(cfg).destroy();
    } finally {
        global.compositor.get_input_panel_group = was;
    }
});
