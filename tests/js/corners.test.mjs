// GTK 3 draws a window into one picture, square lower corners and all: a list, a text area or
// a terminal that reached the lower edge stuck out of the round glass (up to 1.7.20). The
// extension cuts them with a mask on that picture (corners.js, windows.js).
import assert from 'node:assert/strict';
import {test, beforeEach} from 'node:test';

class Emitter {
    constructor() { this._h = new Map(); this._n = 1; }
    connect(sig, fn) { const id = this._n++; this._h.set(id, [sig, fn]); return id; }
    disconnect(id) { this._h.delete(id); }
    emit(sig, ...a) { for (const [s, fn] of [...this._h.values()]) if (s === sig) fn(this, ...a); }
    listens(sig) { return [...this._h.values()].some(([s]) => s === sig); }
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
    get_child_at_index(i) { return this._children[i] ?? null; }
    set_child_at_index(c, i) { this._children = this._children.filter(x => x !== c); this._children.splice(i, 0, c); }
    get_parent() { return this._parent; }
    get_children() { return [...this._children]; }
    set_position(x, y) { this.x = x; this.y = y; }
    set_size(w, h) { this.width = w; this.height = h; }
    set_translation(x, y) { this.translation_x = x; this.translation_y = y; }
    set_content(c) { this.content = c; }
    set_style(s) { this.style = s; }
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

// Textures that keep their bytes, one per point, as the mask's do.
const made = [];
class Texture {
    constructor(w, h, bytes = null) {
        Object.assign(this, {w, h, bytes: bytes ? Uint8Array.from(bytes) : new Uint8Array(w * h)});
        assert.equal(this.bytes.length, w * h, 'as many bytes as points');
        made.push(this);
    }
    set_region(srcX, srcY, x, y, w, h, bw, bh, format, stride, bytes) {
        assert.deepEqual([srcX, srcY, bw, bh, format, stride], [0, 0, w, h, 'A8', w]);
        assert.ok(x >= 0 && y >= 0 && x + w <= this.w && y + h <= this.h, 'inside the texture');
        assert.ok(bytes.length >= w * h);
        for (let j = 0; j < h; j++)
            this.bytes.set(bytes.subarray(j * w, (j + 1) * w), (y + j) * this.w + x);
        return true;
    }
}
class Piece {
    constructor(next, x, y, w, h) { Object.assign(this, {next, x, y, w, h}); }
    at(x, y) { return this.next.bytes[(this.y + y) * this.next.w + this.x + x]; }
}

// A window's picture, as Mutter's MetaShapedTexture goes about a mask: it takes no null, and drops the
// mask when its size has changed, which it notes only once somebody asks for its size.
class Picture extends Emitter {
    constructor(win) { super(); this.win = win; this.mask = null; this.masks = 0; this.size = this._now(); }
    _now() { const b = this.win.get_buffer_rect(); return `${b.width}x${b.height}`; }
    get_preferred_size() {
        if (this.size !== this._now() || this.dirty)
            this.resized();
        return [true, 0, 0];
    }
    resized() { this.size = this._now(); this.dirty = false; this.mask = null; this.emit('size-changed'); }
    set_mask_texture(m) {
        assert.ok(m, 'Argument mask_texture may not be null');
        this.mask = m;
        this.masks++;
    }
}

const GTK3 = [126, 108, 126, 144];
class Win extends Emitter {
    constructor(rect, wmClass, room) {
        super();
        Object.assign(this, {rect, wmClass, room, minimized: false, fullscreen: false, maximized: false, client: 0, appears_focused: true});
    }
    get_frame_rect() { return {...this.rect}; }
    get_buffer_rect() {
        const {x, y, width, height} = this.rect, [l, t, r, b] = this.room;
        return {x: x - l, y: y - t, width: width + l + r, height: height + t + b};
    }
    get_monitor() { return this.monitor ?? 0; }
    located_on_workspace() { return true; }
    get_window_type() { return 0; }
    get_client_type() { return this.client; }
    get_work_area_current_monitor() { return {x: 0, y: 0, width: 2048, height: 1152}; }
    is_maximized() { return this.maximized; }
    get_wm_class() { return this.wmClass; }
    get_wm_class_instance() { return null; }
    get_gtk_application_id() { return null; }
    get_sandboxed_app_id() { return null; }
}

const laters = new Map();
let nextLater = 1;
const runLaters = () => {
    for (let i = 0; laters.size && i < 20; i++) {
        const now = [...laters.values()];
        laters.clear();
        now.forEach(fn => fn());
    }
    assert.equal(laters.size, 0, 'comes to rest');
};
const timers = new Map();
let nextTimer = 1;
const display = Object.assign(new Emitter(), {focus_window: null});
globalThis.fake = {Actor, Widget: Actor, ui: new Actor(), uiGroup: new Actor(), overview: new Emitter(),
    Texture2D: {new_with_format: (_c, w, h, f) => { assert.equal(f, 'A8'); return new Texture(w, h); },
        new_from_data: (_c, w, h, f, stride, bytes) => { assert.deepEqual([f, stride], ['A8', w]); return new Texture(w, h, bytes); }},
    SubTexture: {new: (_c, next, x, y, w, h) => new Piece(next, x, y, w, h)},
    themeContext: {scale_factor: 1}, timeouts: {add: (ms, fn) => { timers.set(nextTimer, fn); return nextTimer++; },
        remove: id => timers.delete(id)},
    layoutManager: {monitors: [{inFullscreen: false}], findMonitorForActor: () => null, _backgroundGroup: new Actor()}};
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
const {isGtk3, corner} = await import(`${EXT}/corners.js`);

const config = (more = {}) => parse(JSON.stringify({windows: {skip: ['firefox'], solidFrom: 1, solidColor: '#1d1e23', radius: 24, ...more}}));

/** A window of 420 by 468 px, as big as a small GTK 3 dialog, on a screen where a px is two points. */
function windowAt({room = GTK3, wmClass = 'org.gnome.gedit', rect = {x: 500, y: 300, width: 420, height: 468}, points = 2} = {}) {
    const win = new Win(rect, wmClass, room);
    const {x, y, width, height} = win.get_buffer_rect();
    const a = new Actor({x, y, width, height, meta_window: win});
    const picture = new Picture(win);
    Object.assign(a, {get_texture: () => picture, get_resource_scale: () => points, picture});
    win.get_compositor_private = () => a;
    a.add_child(new Actor({name: 'surface'}));
    actors.push(a);
    display.focus_window = win;
    return a;
}
const pieces = a => a.get_children().filter(c => c.name === 'fedora-glass-corner');
const moveTo = (a, rect) => {
    const w = a.meta_window;
    const was = w.rect;
    w.rect = {...was, ...rect};
    w.emit(rect.width || rect.height ? 'size-changed' : 'position-changed');
    runLaters();
};

beforeEach(() => {
    actors = [];
    made.length = 0;
    laters.clear();
    timers.clear();
    delete globalThis.fake.pictureRect;
    windowWatch.current = {listeners: new Set()};
});

test('GTK 3\'s windows are known by the room of their shadow', () => {
    const rects = ([l, t, r, b]) => [{x: 500, y: 300, width: 420, height: 468}, {x: 500 - l, y: 300 - t, width: 420 + l + r, height: 468 + t + b}];
    assert.ok(isGtk3(...rects(GTK3)));
    assert.ok(isGtk3(...rects(GTK3.map(v => v * 2)), 2), 'on a screen GNOME scales as a whole');
    for (const other of [[63, 45, 63, 81], [0, 0, 0, 0], [126, 108, 126, 100], [126, 0, 126, 144], [16, 16, 16, 16]])
        assert.ok(!isGtk3(...rects(other)), `${other}`);
});

test('a GTK 3 window: its picture is masked, white but for two round corners, and a piece of shadow lies below each', () => {
    const a = windowAt();
    const w = new Windows(config());
    runLaters();
    const {mask, masks} = a.picture;
    assert.deepEqual([mask.w, mask.h, masks], [672 * 2, 720 * 2, 1], 'a mask as big as the picture');
    const [L, R, B] = [252, 252 + 840, (108 + 468) * 2];
    assert.equal(mask.at(L, B - 1), 0, 'the ear at the left is gone');
    assert.equal(mask.at(R - 1, B - 1), 0, 'and at the right');
    assert.equal(mask.at(L + 48, B - 1), 255, 'the lower edge between them stays');
    assert.equal(mask.at(L, B - 49), 255, 'and the side above them');
    assert.equal(mask.at(L + 48 - 34, B - 48 + 33), 255, 'all inside the round corner stays');
    assert.equal(mask.at(L + 48 - 36, B - 48 + 35), 0, 'nothing outside of it does');
    for (const [x, y] of [[0, 0], [L, 216], [R - 1, 216], [mask.w - 1, mask.h - 1], [L - 5, B + 5], [R + 5, B + 5], [mask.w >> 1, B >> 1]])
        assert.equal(mask.at(x, y), 255, `white at ${x},${y}`);
    let grey = 0;
    for (let y = 0; y < mask.h; y++)
        for (let x = 0; x < mask.w; x++)
            grey += mask.at(x, y) < 255;
    assert.ok(grey < 2 * 53 * 53, 'and white everywhere else');
    // The two pieces of shadow: lowest of all, below the glass, where the mask has its corners.
    const [left, right] = pieces(a);
    assert.deepEqual(a.get_children().slice(0, 2), [left, right]);
    assert.ok(a.get_children()[2].name === 'fedora-glass-holder' || !a.get_children()[2].name?.includes('corner'));
    assert.ok(left.x < 126 && left.x + left.width > 126 + 24, 'over the left corner');
    assert.ok(right.x + right.width > 126 + 420 && right.x < 126 + 420 - 24, 'over the right one');
    assert.ok(left.y + left.height > 108 + 468 && left.y + left.height < 108 + 468 + 4);
    assert.equal(left.reactive, false, 'clicks go to the window');
    w.destroy();
});

test('together, what the mask leaves and the shadow below it are as strong as a shadow should be, without a step', () => {
    const [n, side, bottom, r] = [53, 252, 1152, 24];
    const [x0, y0] = [side - 4, bottom + 4 - n];
    for (const dark of [true, false]) {
        for (const focused of [true, false]) {
            const left = corner(x0, y0, n, side, bottom, r, 2, 1, dark, focused);
            const right = corner(side + 840 + 4 - n, y0, n, side + 840, bottom, r, 2, -1, dark, focused);
            for (let j = 0; j < n; j++)
                for (let i = 0; i < n; i++)
                    assert.equal(left.shade[j * n + i], right.shade[j * n + n - 1 - i], 'the right corner is the left one, mirrored');
            // Along the row 4 points above the lower edge, from the side in: it gets darker, step by step.
            const row = Array.from(left.shade.subarray((n - 9) * n, (n - 8) * n));
            const inside = row.slice(6, 24);
            assert.ok(inside.every((v, i) => !i || (v >= inside[i - 1] && v - inside[i - 1] <= 3)), inside.join(' '));
            assert.ok(inside[0] > 5 && inside.at(-1) < 120, inside.join(' '));
            // Where the mask gives all of GTK 3's picture back, there is none of ours.
            left.mask.forEach((m, i) => assert.ok(m < 255 || left.shade[i] === 0));
        }
    }
    const at = (...a) => corner(x0, y0, n, side, bottom, r, 2, 1, ...a).shade[(n - 9) * n + 20];
    assert.ok(at(true, true) > at(false, true), 'darker in a dark look');
    assert.ok(at(true, true) > at(true, false), 'and under the focused window');
});

test('only those: not GTK 4\'s, not one in GNOME\'s frame, not an app\'s own body, not where the corners are square', () => {
    const all = {
        'one that is cut': windowAt(),
        'one that is cut, under X11': windowAt(),
        'GTK 4': windowAt({room: [63, 45, 63, 81]}),
        'no room at all': windowAt({room: [0, 0, 0, 0]}),
        'an app that paints its own body': windowAt({wmClass: 'firefox'}),
        'in GNOME\'s frame': windowAt(),
        maximized: windowAt(),
        'as wide as the screen': windowAt({rect: {x: 0, y: 300, width: 2048, height: 400}}),
        tiny: windowAt({rect: {x: 500, y: 300, width: 50, height: 468}}),
    };
    all['one that is cut, under X11'].meta_window.client = 1;
    Object.assign(all['in GNOME\'s frame'].meta_window, {client: 1, decorated: true});
    all.maximized.meta_window.maximized = true;
    const w = new Windows(config());
    w.previewing = true;     // so that none of them is left out for lying under another
    w.sync();
    runLaters();
    for (const [name, a] of Object.entries(all)) {
        const cut = name.startsWith('one that is cut');
        assert.equal(a.picture.masks, cut ? 1 : 0, name);
        assert.equal(pieces(a).length, cut ? 2 : 0, name);
    }
    w.destroy();
    // An app with a solid window instead of glass has the same round corners.
    actors = [];
    const a = windowAt();
    const v = new Windows(config({skip: ['firefox', 'org.gnome.gedit']}));
    runLaters();
    assert.equal(a.picture.masks, 1, 'a solid window');
    assert.deepEqual(a.get_children().map(c => c.name), ['fedora-glass-corner', 'fedora-glass-corner', 'fedora-glass-solid', 'surface']);
    v.destroy();
});

test('resizing makes no new big texture for each step, and leaves no old corner behind', () => {
    const a = windowAt();
    const w = new Windows(config());
    runLaters();
    const sheet = a.picture.mask.next, before = made.length;
    for (let i = 1; i <= 20; i++)
        moveTo(a, {width: 420 + i, height: 468 - i});
    assert.equal(made.length, before, 'not one texture more');
    const {mask} = a.picture;
    assert.equal(mask.next, sheet);
    assert.deepEqual([mask.w, mask.h], [(440 + 252) * 2, (448 + 252) * 2]);
    let left = Infinity, right = 0, top = Infinity, bottom = 0;
    for (let y = 0; y < sheet.h; y++) {
        for (let x = 0; x < sheet.w; x++) {
            if (sheet.bytes[y * sheet.w + x] < 255)
                [left, right, top, bottom] = [Math.min(left, x), Math.max(right, x), Math.min(top, y), Math.max(bottom, y)];
        }
    }
    const B = (108 + 448) * 2;
    assert.deepEqual([left, right, bottom], [252 - 3, 252 + 880 + 2, B + 2], 'only the corners of the size it has now');
    assert.ok(top >= B - 49);
    // Much bigger: one new sheet, with room to grow.
    moveTo(a, {width: 1200, height: 800});
    assert.equal(made.length, before + 1);
    assert.ok(a.picture.mask.next.w >= 1452 * 2 && a.picture.mask.next.w % 512 === 0);
    w.destroy();
});

test('GNOME drops the mask when a window changes size: a new one goes on after that, also when the size is the old one again', () => {
    const a = windowAt();
    const w = new Windows(config());
    runLaters();
    moveTo(a, {width: 500});
    assert.equal(a.picture.mask.w, (500 + 252) * 2, 'the old size was asked for first, so the new mask stays');
    // Two changes of size within a frame, and only the picture tells.
    a.picture.resized();
    assert.equal(a.picture.mask, null);
    runLaters();
    assert.equal(a.picture.mask?.w, (500 + 252) * 2);
    w.destroy();
});

test('a move only moves the two pieces along with the picture, which GNOME puts on whole points of the screen', () => {
    const at125 = (_frame, b) => {
        const whole = v => Math.round(v * 1.25) / 1.25;
        return {x: whole(b.x), y: whole(b.y), width: whole(b.width), height: whole(b.height)};
    };
    globalThis.fake.pictureRect = at125;
    const a = windowAt({rect: {x: 500, y: 300, width: 420, height: 470}});
    const x11 = windowAt({rect: {x: 1000, y: 301, width: 420, height: 470}});
    x11.meta_window.client = 1;
    const w = new Windows(config());
    runLaters();
    const near = (x, y) => assert.ok(Math.abs(x - y) < 1e-6, `${x} is ${y}`);
    for (const p of pieces(a)) {
        near(p.translation_x, 374.4 - 374);     // 374 px are 467.5 points: drawn from 468 on
        near(p.translation_y, 0);
    }
    // 722 px are 902.5 points: GNOME draws the picture 903 points high, and the pieces lie on it.
    const y0 = (108 + 470) * 2 + 4 - 53;
    near(pieces(a)[0].y, y0 / (722 * 2) * 722.4);
    // Under X11 it draws the picture where the window is, between two points or not.
    for (const p of pieces(x11))
        assert.deepEqual([p.translation_x, p.translation_y, p.y], [0, 0, y0 / 2]);
    const {masks} = a.picture, content = pieces(a).map(p => p.content);
    moveTo(a, {x: 501, y: 301});
    for (const p of pieces(a)) {
        near(p.translation_x, 375.2 - 375);
        near(p.translation_y, 192.8 - 193);
    }
    assert.equal(a.picture.masks, masks, 'no new mask for a move');
    assert.deepEqual(pieces(a).map(p => p.content), content);
    w.destroy();
});

test('focus and a new look change the shadow, not the mask\'s texture', () => {
    const a = windowAt();
    const w = new Windows(config());
    runLaters();
    const first = pieces(a)[0].content;
    a.meta_window.appears_focused = false;
    display.focus_window = null;
    w.sync();
    runLaters();
    const other = pieces(a)[0].content;
    assert.notEqual(other, first);
    w.update(config({solidColor: '#f6f6f8'}));
    runLaters();
    assert.notEqual(pieces(a)[0].content, other);
    assert.equal(made.filter(t => t.w > 500).length, 1);
    w.destroy();
});

test('maximized and back: nothing of ours is left on it, and the corners come back', () => {
    const a = windowAt();
    const w = new Windows(config());
    runLaters();
    const win = a.meta_window, rect = win.rect;
    Object.assign(win, {maximized: true, room: [0, 0, 0, 0], rect: {x: 0, y: 0, width: 2048, height: 1152}});
    win.emit('size-changed');
    runLaters();
    assert.equal(a.picture.mask, null, 'GNOME has dropped the mask with the size, and no white one costs time');
    assert.equal(pieces(a).length, 0);
    assert.ok(!a.picture.listens('size-changed'));
    Object.assign(win, {maximized: false, room: GTK3, rect});
    win.emit('size-changed');
    runLaters();
    assert.equal(a.picture.mask.w, 672 * 2);
    assert.equal(pieces(a).length, 2);
    w.destroy();
});

test('the graphics driver threw all pictures away: new ones before the next frame, or the window would be gone', () => {
    globalThis.fake.stageSignals = ['gl-video-memory-purged'];
    const a = windowAt();
    const w = new Windows(config());
    runLaters();
    const {mask} = a.picture, shadow = pieces(a)[0].content;
    global.stage.emit('gl-video-memory-purged');
    runLaters();
    assert.notEqual(a.picture.mask.next, mask.next);
    assert.equal(a.picture.mask.at(400, 400), 255);
    assert.notEqual(pieces(a)[0].content, shadow);
    assert.equal(pieces(a).length, 2);
    w.destroy();
    assert.ok(!global.stage.listens('gl-video-memory-purged'));
    delete globalThis.fake.stageSignals;
});

test('switched off: a mask that hides nothing, since GNOME takes no null', () => {
    const a = windowAt();
    const w = new Windows(config());
    runLaters();
    w.destroy();
    assert.deepEqual([a.picture.mask.w, a.picture.mask.h, [...a.picture.mask.bytes]], [1, 1, [255]]);
    assert.equal(pieces(a).length, 0);
    assert.ok(!a.picture.listens('size-changed'));
});

test('a closing window keeps its corners for the close animation', () => {
    const a = windowAt();
    const w = new Windows(config());
    runLaters();
    const {mask} = a.picture;
    a.meta_window.monitor = -1;
    a.meta_window.emit('unmanaging');
    assert.equal(a.picture.mask, mask);
    assert.equal(pieces(a).length, 2);
    assert.ok(!a.picture.listens('size-changed'), 'and asks nothing of it any more');
    w.destroy();
});

// The last test here: from the first refusal on, no window is tried again.
test('an app that draws its body under a title bar from our GTK 4 sheet (Slack): round below too, its page at 254', () => {
    // GNOME draws what an app calls opaque (Electron: its whole page) past the mask while the window is at
    // full strength: one step below it the mask reaches every point.
    class MetaSurfaceActorWayland extends Actor {}
    const a = windowAt({room: [64, 64, 64, 64], wmClass: 'slack'});
    a.remove_child(a.get_children()[0]);
    const page = new MetaSurfaceActorWayland({name: 'surface'});
    a.add_child(page);
    const w = new Windows(config({skip: ['slack']}));
    w.previewing = true;     // as in the tests above: not left out for lying under another
    w.sync();
    runLaters();
    assert.equal(a.picture.masks, 1);
    assert.equal(pieces(a).length, 2, 'the sheet\'s own window shadow below each corner');
    assert.equal(page.opacity, 254);
    w.destroy();
    assert.equal(page.opacity, 255, 'as it was');
    // Its own room is GTK 3's (Firefox): it draws its lower edge itself, as up to 1.8.0.
    actors = [];
    const fox = windowAt({wmClass: 'firefox'});
    const v = new Windows(config({skip: ['firefox']}));
    v.previewing = true;
    v.sync();
    runLaters();
    assert.equal(fox.picture.masks, 0);
    v.destroy();
});

test('GTK 4\'s window shadow for those apps is a set of its own, focused or not', () => {
    const args = [0, 0, 40, 0, 30, 12, 2, 1];
    const focused = corner(...args, true, 'gtk4'), other = corner(...args, true, 'gtk4Other');
    assert.notDeepEqual(focused.shade, other.shade);
    assert.deepEqual(corner(...args, true, 'focused').shade, corner(...args, true, true).shade);
    assert.deepEqual(corner(...args, true, 'other').shade, corner(...args, true, false).shade);
});


test('a GNOME that will not do it: said once, the corners stay square, and the glass goes on', () => {
    const [a, b] = [windowAt(), windowAt({rect: {x: 1100, y: 300, width: 420, height: 468}})];
    const said = [], {warn} = console;
    console.warn = m => said.push(m);
    const w = new Windows(config());
    runLaters();
    assert.deepEqual([pieces(a).length, pieces(b).length, said.length], [2, 2, 0]);
    const {new_with_format} = globalThis.fake.Texture2D;
    globalThis.fake.Texture2D.new_with_format = () => { throw new Error('no such thing'); };
    moveTo(a, {width: 1800});     // needs a bigger sheet
    globalThis.fake.Texture2D.new_with_format = new_with_format;
    assert.deepEqual([said.length, pieces(a).length, a.picture.mask], [1, 0, null], 'as GTK 3 draws it, no piece of shadow left behind');
    assert.match(said[0], /square lower corners.*no such thing/);
    moveTo(a, {width: 420});
    moveTo(b, {width: 430});
    assert.deepEqual([said.length, pieces(a).length, pieces(b).length, b.picture.mask], [1, 0, 0, null]);
    for (const x of [a, b])
        assert.ok(w.glassOf(x).shown, 'its glass is there');
    w.destroy();
    console.warn = warn;
});
