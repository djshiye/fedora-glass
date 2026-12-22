// The looks in the Glass tile's menu (quicktoggle.js + lookmenu.js): which look is checked,
// what a click runs (an argument list, never a shell line), and every state of an Apply from
// there: under way, done, stopped, a log out to finish, paused, a look that is gone, safe mode,
// no saved looks, and no fedora-glass program at all (then the tile is the plain switch).
import assert from 'node:assert/strict';
import {test, beforeEach} from 'node:test';

class Emitter {
    constructor() { this._h = new Map(); this._n = 1; }
    connect(sig, fn) { const id = this._n++; this._h.set(id, [sig, fn]); return id; }
    disconnect(id) { this._h.delete(id); }
    emit(sig, ...a) { for (const [s, fn] of [...this._h.values()]) if (s === sig) fn(this, ...a); }
}

class Label {
    constructor(p = {}) {
        Object.assign(this, {text: '', classes: []}, p);
        this.clutter_text = {set: o => Object.assign(this.clutter_text, o)};
    }
    add_style_class_name(c) { if (!this.classes.includes(c)) this.classes.push(c); }
    remove_style_class_name(c) { this.classes = this.classes.filter(x => x !== c); }
}

class Item extends Emitter {
    constructor(text, p = {}) {
        super();
        this.label = new Label({text});
        this.params = p;
        this.visible = true;
        this.sensitive = true;
        this.ornament = 3;
        this._ornament = 3;
        this.children = [];
        // GNOME's check sits in its own icon, first in the row until it is moved.
        this._ornamentIcon = {visible: false};
        this.order = ['check', 'label'];
        this.classes = [];
    }
    get_preferred_height() { return [0, 35]; }
    setOrnament(o) {
        this.ornament = this._ornament = o;
        this._ornamentIcon.visible = o !== 3;
        if (o === 0 || o === 2)
            this._updateOrnamentStyle();
    }
    _updateOrnamentStyle() { this.classes.push('popup-ornamented-menu-item'); }
    remove_style_class_name(c) { this.classes = this.classes.filter(x => x !== c); }
    set_child_above_sibling(a, b) {
        if (a === this._ornamentIcon && b === this.label)
            this.order = ['label', 'check'];
    }
    setSensitive(s) { this.sensitive = s; }
    add_child(c) { this.children.push(c); c._parent = this; }
    setIcon(i) { this.icon = i; }
    activate() { if (this.sensitive) this.emit('activate'); }
    destroy() { this.destroyed = true; }
}
class ImageItem extends Item {
    constructor(text, icon, p) { super(text, p); this.icon = icon; }
}
class Separator extends Item {}
class Section {
    constructor() { this.items = []; }
    addMenuItem(i) { this.items.push(i); }
    removeAll() { this.items.forEach(i => i.destroy()); this.items = []; }
}
class Menu extends Emitter {
    constructor() {
        super();
        this.items = [];
        this.isOpen = false;
        this.actor = {height: 0, get_preferred_height: () => [0, globalThis.fake.menuHeight ?? 480]};
    }
    setHeader(icon, title, subtitle) { this.header = {icon, title, subtitle}; }
    addMenuItem(i) { this.items.push(i); }
    addAction(text, fn) {
        const i = new Item(text);
        i.connect('activate', fn);
        this.items.push(i);
        return i;
    }
    moveMenuItem(item, at) { this.moved = [item, at]; }
    open() { this.isOpen = true; this.emit('open-state-changed', true); }
    close() { this.isOpen = false; this.emit('open-state-changed', false); }
}
const made = [];
class QuickMenuToggle extends Emitter {
    constructor(p) {
        super();
        Object.assign(this, {checked: false, subtitle: null, menuEnabled: false}, p);
        this.menu = new Menu();
        made.push(this);
    }
    click() {
        if (this.toggleMode)
            this.checked = !this.checked;
        this.emit('clicked');
    }
    destroy() { this.destroyed = true; }
}
class SystemIndicator {
    constructor() { this.quickSettingsItems = []; }
    destroy() {}
}
class Spinner {
    constructor(size, p) { Object.assign(this, {size, p, playing: false}); }
    play() { this.playing = true; }
    stop() { this.playing = false; }
    get_parent() { return this._parent ?? null; }
}

/** A started program: the test answers it with what it prints and how it ends. */
class Proc {
    constructor(argv, flags) { Object.assign(this, {argv, flags, code: null}); }
    communicate_utf8_async(_in, cancel, cb) { this.cancel = cancel; this.cb = cb; }
    answer(out, code = 0, err = '') {
        this.out = out;
        this.err = err;
        this.code = code;
        this.cb(this, 'res');
    }
    communicate_utf8_finish() {
        if (this.cancel?.is_cancelled())
            throw new Error('Operation was cancelled');
        return [true, this.out, this.err];
    }
    get_if_exited() { return true; }
    get_exit_status() { return this.code; }
}

const timers = new Map();
let nextTimer = 1;
const spawned = [];
const LOCAL = '/home/u/.local/bin/fedora-glass';
globalThis.fake = {
    QuickToggle: QuickMenuToggle, QuickMenuToggle, SystemIndicator, Spinner, Actor: class {},
    St: {Label},
    popup: {PopupMenuSection: Section, PopupMenuItem: Item, PopupImageMenuItem: ImageItem, PopupSeparatorMenuItem: Separator},
    panel: {statusArea: {quickSettings: {addExternalIndicator: () => {}}}, closeQuickSettings: () => { globalThis.fake.closed = true; }},
    overview: {hide: () => {}},
    sessionMode: {allowSettings: true},
    layoutManager: {primaryIndex: 0, getWorkAreaForMonitor: () => ({height: globalThis.fake.screenHeight ?? 0}),
        findMonitorForActor: () => ({y: 0, height: 1152})},
    fs: new Map(),
    monitors: [],
    timeouts: {
        add: (ms, fn) => { const id = nextTimer++; timers.set(id, fn); fn.ms = ms; return id; },
        remove: id => timers.delete(id),
    },
    spawn: (argv, flags) => {
        const p = new Proc(argv, flags);
        spawned.push(p);
        return p;
    },
};
globalThis.logError = () => {};
const {GlassSwitch, subtitleFor} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/quicktoggle.js');
const L = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/lookmenu.js');

const CHECK = 2, NONE = 0;

function looksJson({current = 'abend-violett', preset = 'Balanced', looks = null, step = null} = {}) {
    return JSON.stringify({
        version: 1, applied: true,
        looks: looks ?? [
            {id: 'abend-violett', name: 'Abend Violett ✨', current: current === 'abend-violett'},
            {id: 'ete-bleu', name: 'Été bleu', current: current === 'ete-bleu'},
        ],
        presets: ['Liquid', 'Clear', 'Balanced', 'Frosted', 'Solid'].map(id => ({id, name: id, current: id === preset})),
        step,
    });
}

function rowsOf(section) {
    return section.items.map(i => [i.label.text, i.ornament === CHECK]);
}

/** A tile with the program found, its first `looks` answered. */
function ready(answer = looksJson()) {
    globalThis.fake.fs = new Map([[LOCAL, {text: '', exec: true}]]);
    const sw = new GlassSwitch('/ext', () => {});
    const t = made.at(-1);
    const read = spawned.at(-1);
    assert.deepEqual(read.argv, [LOCAL, 'looks', '--json']);
    read.answer(answer);
    return {sw, t, m: sw._looks};
}

beforeEach(() => {
    made.length = 0;
    spawned.length = 0;
    timers.clear();
    globalThis.fake.fs = new Map();
    globalThis.fake.programs = {};
    globalThis.fake.monitors = [];
    globalThis.fake.closed = false;
});

// ---- lookmenu.js on its own ------------------------------------------------------------
test('the program: ~/.local/bin first (the Shell\'s PATH often lacks it), then PATH, else none', () => {
    assert.equal(L.findProgram(), null);
    globalThis.fake.programs = {'fedora-glass': '/usr/bin/fedora-glass'};
    assert.equal(L.findProgram(), '/usr/bin/fedora-glass');
    globalThis.fake.fs = new Map([[LOCAL, {text: '', exec: true}]]);
    assert.equal(L.findProgram(), LOCAL);
    globalThis.fake.fs = new Map([[LOCAL, {text: '', exec: false}]]);
    assert.equal(L.findProgram(), '/usr/bin/fedora-glass', 'a file there that can\'t run is no program');
});

test('what `looks --json` says is taken only in its own shape', () => {
    const d = L.readLooks(looksJson({step: {kind: 'back', to: 'Été bleu', when: 'today at 14:05'}}));
    assert.deepEqual(d.looks.map(x => [x.id, x.current]), [['abend-violett', true], ['ete-bleu', false]]);
    assert.equal(d.presets.find(x => x.current).id, 'Balanced');
    assert.deepEqual(d.step, {kind: 'back', to: 'Été bleu', when: 'today at 14:05'});
    for (const bad of ['', 'Traceback (most recent call last):', '{"version": 2, "looks": [], "presets": []}', '[]', 'null'])
        assert.equal(L.readLooks(bad), null, bad);
    const odd = L.readLooks(JSON.stringify({version: 1, looks: [
        {id: '--frost', name: 'an option in disguise'}, {id: '../x', name: 'a path'}, {id: 'ok', name: 'line\none\u0007 ' + 'x'.repeat(80)},
    ], presets: [{id: '-x', name: 'n'}], step: {kind: 'sideways'}}));
    assert.deepEqual(odd.looks.map(x => x.id), ['ok'], 'only ids the way the app names its files');
    assert.equal(odd.looks[0].name.length, 40, 'one line, at most 40 letters');
    assert.ok(!/[\n\u0007]/.test(odd.looks[0].name));
    assert.deepEqual(odd.presets, []);
    assert.equal(odd.step, null);
});

test('which look is on the desktop: a saved one before a preset, else nothing', () => {
    assert.equal(L.currentName(L.readLooks(looksJson())), 'Abend Violett ✨');
    assert.equal(L.currentName(L.readLooks(looksJson({current: ''}))), 'Balanced');
    assert.equal(L.currentName(L.readLooks(looksJson({current: '', preset: ''}))), null);
    assert.equal(L.currentName(null), null);
});

test('at most 5 saved looks (the open menu fits the screen), and the one on the desktop is always among them', () => {
    const many = Array.from({length: 12}, (_, i) => ({id: `l${i}`, name: `Look ${i}`, current: i === 10}));
    const shown = L.shownLooks(many);
    assert.equal(shown.length, 5);
    assert.ok(shown.some(x => x.current));
    assert.equal(L.shownLooks(many.slice(0, 3)).length, 3);
});

test('the open menu stays on the screen: fewer saved looks when it is short, never fewer than one', () => {
    const fit = o => L.looksThatFit({shown: 5, rowHeight: 35, menuHeight: 480, quickSettingsHeight: 420, reserve: 160, ...o});
    assert.equal(fit({screenHeight: 1104}), 5, '2560x1440 at 125 % (Dino\'s), room to spare');
    assert.equal(fit({screenHeight: 1032}), 4, '1920x1080 at 100 %, a top bar: one look less');
    assert.equal(fit({screenHeight: 720}), 1, 'a small laptop: the look on the desktop at least');
    assert.equal(fit({screenHeight: 1104, rowHeight: 44, menuHeight: 600, quickSettingsHeight: 520}), 1, 'Large Text');
    assert.equal(fit({screenHeight: 0}), 5, 'nothing measured: as many as ever');
    assert.equal(fit({rowHeight: 0, screenHeight: 500}), 5);
});

test('on a short screen the menu lists fewer saved looks as it opens, the one on the desktop among them', () => {
    const seven = Array.from({length: 7}, (_, i) => ({id: `look-${i}`, name: `Look ${i}`, current: i === 6}));
    const {sw, t, m} = ready(looksJson({looks: seven}));
    assert.equal(m._saved.items.length, 5);
    const qs = globalThis.fake.panel.statusArea.quickSettings;
    qs.menu = {box: {get_preferred_height: () => [0, 420]}};
    globalThis.fake.screenHeight = 1000 + 24;      // a short screen: 420 + 480 + 3 rows kept is 1005
    try {
        t.menu.open();
        assert.equal(m._saved.items.length, 4, 'room kept for a note, its action and Go back');
        assert.ok(rowsOf(m._saved).some(([, on]) => on), 'the look on the desktop is listed');
        assert.equal(t.menu.actor.height, 0, 'the menu\'s own height is left as GNOME had it');
        t.menu.close();
        globalThis.fake.screenHeight = 2000;
        t.menu.open();
        assert.equal(m._saved.items.length, 5, 'measured anew each time it opens');
    } finally {
        delete qs.menu;
        delete globalThis.fake.screenHeight;
    }
    sw.destroy();
});

test('a note after an Apply goes where the menu grows from, so the looks stay under the pointer', () => {
    const {sw, t, m} = ready();
    const qs = globalThis.fake.panel.statusArea.quickSettings;
    const at = y => ({get_transformed_position: () => [2000, y], get_transformed_size: () => [40, 48]});
    try {
        qs.menu = {sourceActor: at(1104)};      // Dash to Panel at the bottom: the menu grows upwards
        t.menu.open();
        assert.deepEqual(t.menu.moved, [m._said, 0], 'right under the header');
        assert.ok(m._said.items.includes(m._note) && m._said.items.includes(m._logOut), 'with its action');
        t.menu.close();
        qs.menu = {sourceActor: at(0)};         // GNOME's top bar: it grows down
        t.menu.open();
        assert.deepEqual(t.menu.moved, [m._said, 4], 'after the looks');
    } finally {
        delete qs.menu;
    }
    sw.destroy();
});

test('a click runs words in a list, and only for what the program listed', () => {
    const d = L.readLooks(looksJson({step: {kind: 'forward', to: '', when: ''}}));
    assert.deepEqual(L.argsFor('look', 'ete-bleu', d), ['apply', '--look', 'ete-bleu', '--json']);
    assert.deepEqual(L.argsFor('preset', 'Solid', d), ['apply', '--preset', 'Solid', '--json']);
    assert.deepEqual(L.argsFor('step', '', d), ['apply', '--forward', '--json']);
    assert.equal(L.argsFor('look', 'not-listed', d), null);
    assert.equal(L.argsFor('look', '--back', d), null);
    assert.equal(L.argsFor('preset', 'Shiny', d), null);
    assert.equal(L.argsFor('step', '', L.readLooks(looksJson())), null);
});

test('how an Apply ended: the program\'s own words, else its exit code', () => {
    const j = o => JSON.stringify({outcome: o, logout: false, failed: [], message: ''});
    assert.deepEqual(L.outcomeOf(j('applied'), 0), {outcome: 'applied', logout: false});
    assert.deepEqual(L.outcomeOf('✓ GTK\n' + JSON.stringify({outcome: 'applied', logout: true}), 0), {outcome: 'applied', logout: true});
    assert.equal(L.outcomeOf(j('partly'), 1).outcome, 'partly');
    assert.equal(L.outcomeOf('', 0).outcome, 'applied');
    assert.equal(L.outcomeOf('', 2).outcome, 'refused');
    assert.equal(L.outcomeOf('Traceback', 1).outcome, 'stopped');
    assert.equal(L.outcomeOf('', -1).outcome, 'stopped', 'killed: nothing to say it went through');
});

// ---- the tile and its menu ---------------------------------------------------------------
test('without the fedora-glass program the tile is the plain switch it always was', () => {
    const asked = [];
    const sw = new GlassSwitch('/ext', p => { asked.push(p); sw.setState(p, false); });
    const t = made[0];
    assert.equal(spawned.length, 0, 'nothing started');
    assert.equal(t.menuEnabled, false, 'no arrow');
    assert.equal(t.subtitle, null);
    t.click();
    assert.deepEqual(asked, [true], 'a click still pauses');
    assert.equal(t.subtitle, 'Paused');
    sw.destroy();
});

test('the menu: GNOME\'s header with a hint that a click applies, presets, then your looks, the one on checked', () => {
    globalThis.fake.fs = new Map([[LOCAL, {text: '', exec: true}]]);
    const sw = new GlassSwitch('/ext', () => {});
    const t = made[0];
    assert.equal(t.menuEnabled, false, 'no arrow until the program said what there is');
    spawned[0].answer(looksJson());
    assert.equal(t.menuEnabled, true);
    const m = sw._looks;
    assert.deepEqual(t.menu.header, {icon: 'display-brightness-symbolic', title: 'Glass', subtitle: 'Click a look to apply it'});
    assert.deepEqual(rowsOf(m._presets), [['Liquid', false], ['Clear', false], ['Balanced', true], ['Frosted', false], ['Solid', false]]);
    assert.equal(m._heading.label.text, 'Your looks');
    assert.deepEqual(rowsOf(m._saved), [['Abend Violett ✨', true], ['Été bleu', false]]);
    assert.ok(m._saved.items.every(i => i.ornament === CHECK || i.ornament === NONE), 'room for the check on every row');
    assert.ok([...m._presets.items, ...m._saved.items].every(i => i.order.join() === 'label,check' && !i.classes.includes('popup-ornamented-menu-item')),
        'the check after the name, the names in line with the rest, as in GNOME\'s Wi-Fi and Power Mode menus');
    assert.equal(m._empty.visible, false);
    assert.equal(m._step.visible, false, 'no Go back before an Apply');
    assert.equal(m._note.visible, false);
    assert.equal(m._logOut.visible, false);
    assert.equal(t.subtitle, 'Abend Violett ✨', 'the tile names the look on the desktop, as Power Mode names its mode');
    assert.equal(t.menuButtonAccessibleName, 'Open the looks menu');
    sw.destroy();
});

test('a click: the row turns at once, nothing else can be clicked, then the check moves and Go back is there', () => {
    const {sw, t, m} = ready();
    t.menu.open();
    spawned.at(-1).answer(looksJson());          // the menu reads again as it opens
    const blue = m._saved.items[1];
    blue.activate();
    // Within the same frame, before the program answers.
    const apply = spawned.at(-1);
    assert.deepEqual(apply.argv, [LOCAL, 'apply', '--look', 'ete-bleu', '--json'], 'the id as one word, never the name');
    assert.equal(blue._fgSpinner.playing, true);
    assert.equal(blue._ornamentIcon.visible, false, 'the spinner turns where the check goes');
    assert.equal(blue.sensitive, true, 'the row that works is not greyed');
    assert.ok([...m._presets.items, m._saved.items[0]].every(i => i.sensitive === false), 'the others wait');
    assert.equal(t.menu.header.subtitle, 'Applying…');
    assert.equal(t.subtitle, 'Applying…');
    const count = spawned.length;
    m._saved.items[0].emit('activate');           // a click that gets through anyway
    m._presets.items[0].emit('activate');
    blue.emit('activate');
    assert.equal(spawned.length, count, 'one Apply at a time');
    // Done: the program is asked what is on now, and the row turns on until it has said so,
    // so the check moves in one step and the tile never names the old look in between.
    apply.answer(JSON.stringify({outcome: 'applied', logout: false, failed: [], message: ''}));
    const reread = spawned.at(-1);
    assert.deepEqual(reread.argv, [LOCAL, 'looks', '--json']);
    assert.equal(blue._fgSpinner.playing, true);
    assert.equal(t.subtitle, 'Applying…');
    const rows = [...m._saved.items];
    reread.answer(looksJson({current: 'ete-bleu', step: {kind: 'back', to: 'Abend Violett ✨', when: 'today at 14:05'}}));
    assert.equal(blue._fgSpinner.playing, false);
    assert.equal(blue._ornamentIcon.visible, true);
    assert.ok([...m._presets.items, ...m._saved.items].every(i => i.sensitive));
    assert.equal(t.menu.header.subtitle, 'Click a look to apply it');
    assert.equal(m._note.visible, false, 'nothing to say: the check moving says it');
    assert.deepEqual(rowsOf(m._saved), [['Abend Violett ✨', false], ['Été bleu', true]]);
    assert.ok(m._saved.items.every((i, n) => i === rows[n]), 'the same rows: keyboard focus stays where it was');
    assert.equal(m._step.visible, true);
    assert.equal(m._step.label.text, 'Go back');
    assert.equal(m._stepTo.text, 'Abend Violett ✨', 'and where it leads');
    assert.ok(m._stepTo.classes.includes('device-subtitle'), 'in GNOME\'s dim words');
    m._presets.items[0].activate();
    assert.ok(!m._stepTo.classes.includes('device-subtitle'), 'as faint as its row while another look applies');
    spawned.at(-1).answer(JSON.stringify({outcome: 'applied', logout: false}));
    spawned.at(-1).answer(looksJson({current: 'ete-bleu', step: {kind: 'back', to: 'Abend Violett ✨', when: 'today at 14:05'}}));
    assert.ok(m._stepTo.classes.includes('device-subtitle'));
    assert.equal(t.subtitle, 'Été bleu');
    // Go back is one click too, and turns into Go forward.
    m._step.activate();
    assert.deepEqual(spawned.at(-1).argv, [LOCAL, 'apply', '--back', '--json']);
    assert.equal(m._stepTo.visible, false, 'its spinner turns in place of where it leads, as Bluetooth\'s rows do');
    spawned.at(-1).answer(JSON.stringify({outcome: 'applied', logout: false}));
    spawned.at(-1).answer(looksJson({current: 'abend-violett', step: {kind: 'forward', to: 'Été bleu', when: ''}}));
    assert.equal(m._step.label.text, 'Go forward');
    assert.equal(m._stepTo.visible, true);
    sw.destroy();
});

test('the Apply starts once the turning row is on screen (starting a program takes GNOME Shell a while)', () => {
    const {sw, m} = ready();
    const handlers = new Map();
    globalThis.global = {stage: {
        connect: (name, fn) => { handlers.set(name, fn); return 7; },
        disconnect: id => { if (id === 7) handlers.clear(); },
    }};
    try {
        const before = spawned.length;
        timers.clear();
        m._saved.items[1].activate();
        assert.equal(m._saved.items[1]._fgSpinner.playing, true, 'the row turns at once');
        assert.equal(spawned.length, before, 'not yet: the frame with the turning row comes first');
        assert.ok(m._presets.items.every(i => i.sensitive), 'the others grey out a frame later (a restyle each)');
        m._presets.items[0].activate();
        assert.equal(spawned.length, before, 'though none can be clicked meanwhile');
        handlers.get('after-paint')();
        assert.equal(handlers.size, 0, 'once');
        const idle = [...timers.entries()].find(([, fn]) => fn.ms === 0);
        assert.ok(idle, 'out of the frame\'s own work');
        assert.ok([...timers.values()].every(fn => fn.ms === 0), 'the fallback wait is gone');
        idle[1]();
        assert.deepEqual(spawned.at(-1).argv, [LOCAL, 'apply', '--look', 'ete-bleu', '--json']);
        assert.ok(m._presets.items.every(i => !i.sensitive));
        // No frame at all (the screen went off): it starts after a short wait anyway.
        spawned.at(-1).answer(JSON.stringify({outcome: 'applied'}));
        spawned.at(-1).answer(looksJson({current: 'ete-bleu'}));
        timers.clear();
        m._saved.items[0].activate();
        const wait = [...timers.values()].find(fn => fn.ms === 100);
        wait();
        [...timers.values()].find(fn => fn.ms === 0)();
        assert.deepEqual(spawned.at(-1).argv, [LOCAL, 'apply', '--look', 'abend-violett', '--json']);
    } finally {
        delete globalThis.global;
    }
    sw.destroy();
});

test('a read that was under way when the Apply ended does not end it: only one started after it', () => {
    const {sw, t, m} = ready();
    t.menu.open();
    const early = spawned.at(-1);                 // the menu reads as it opens, slowly
    m._saved.items[1].activate();
    const apply = spawned.at(-1);
    apply.answer(JSON.stringify({outcome: 'applied', logout: false}));
    assert.equal(spawned.at(-1), apply, 'no second read while one is under way');
    early.answer(looksJson());                    // what was on before the Apply
    assert.equal(t.subtitle, 'Applying…', 'the old look is never named in between');
    assert.equal(m._saved.items[1]._fgSpinner.playing, true);
    const late = spawned.at(-1);
    assert.deepEqual(late.argv, [LOCAL, 'looks', '--json']);
    late.answer(looksJson({current: 'ete-bleu'}));
    assert.equal(t.subtitle, 'Été bleu');
    assert.equal(m._saved.items[1]._fgSpinner.playing, false);
    sw.destroy();
});

test('a program that stops answering after an Apply: the rows still come back', () => {
    const {sw, t, m} = ready();
    m._saved.items[1].activate();
    spawned.at(-1).answer(JSON.stringify({outcome: 'applied', logout: false}));
    spawned.at(-1).answer('Traceback (most recent call last): ...', 1);
    assert.ok([...m._presets.items, ...m._saved.items].every(i => i.sensitive));
    assert.equal(t.menu.header.subtitle, 'Click a look to apply it');
    sw.destroy();
});

test('a preset is one click as well', () => {
    const {sw, m} = ready();
    m._presets.items[4].activate();
    assert.deepEqual(spawned.at(-1).argv, [LOCAL, 'apply', '--preset', 'Solid', '--json']);
    sw.destroy();
});

test('stopped: a plain line says the desktop keeps its look, and the check stays', () => {
    const {sw, t, m} = ready();
    t.menu.open();
    spawned.at(-1).answer(looksJson());
    m._saved.items[1].activate();
    spawned.at(-1).answer(JSON.stringify({outcome: 'stopped', logout: false, message: 'Apply stopped: [Errno 28]'}), 1);
    assert.equal(m._note.visible, false, 'not before the program said what is on now');
    spawned.at(-1).answer(looksJson());
    assert.equal(m._note.visible, true);
    assert.equal(m._note.label.text, 'This look couldn\'t be applied. Your desktop keeps the look it had.');
    assert.equal(m._note.icon, 'dialog-warning-symbolic');
    assert.ok(!m._note.label.text.includes('Errno'), 'no error codes in the menu');
    assert.deepEqual(rowsOf(m._saved), [['Abend Violett ✨', true], ['Été bleu', false]]);
    // Said once: the next time the menu opens it starts fresh.
    t.menu.close();
    assert.equal(m._note.visible, false);
    sw.destroy();
});

test('a log out finishes it: said in the app\'s words, with GNOME\'s own log out a click away', () => {
    const {sw, t, m} = ready();
    t.menu.open();
    spawned.at(-1).answer(looksJson());
    m._saved.items[1].activate();
    spawned.at(-1).answer(JSON.stringify({outcome: 'applied', logout: true}));
    spawned.at(-1).answer(looksJson({current: 'ete-bleu'}));
    assert.equal(m._note.label.text, 'Applied. Log out to finish');
    assert.equal(m._note.icon, 'system-log-out-symbolic');
    assert.equal(m._logOut.visible, true);
    assert.equal(m._logOut.label.text, 'Log out now…');
    const calls = [];
    globalThis.fake.sessionBus = {call: (...a) => calls.push(a)};
    m._logOut.activate();
    assert.equal(calls[0][3], 'Logout');
    assert.deepEqual(calls[0][4].value, [0], 'mode 0: GNOME asks first');
    assert.equal(globalThis.fake.closed, true);
    sw.destroy();
});

test('partly applied, and a look gone meanwhile: each says so plainly', () => {
    const {sw, t, m} = ready();
    t.menu.open();
    spawned.at(-1).answer(looksJson());
    m._saved.items[1].activate();
    spawned.at(-1).answer(JSON.stringify({outcome: 'partly', logout: false, failed: ['GTK 4 apps']}), 1);
    spawned.at(-1).answer(looksJson({current: 'ete-bleu'}));
    assert.equal(m._note.label.text, 'Applied, but some parts didn\'t change. Fedora Glass shows which.');
    m._saved.items[1].activate();
    spawned.findLast(p => p.argv[1] === 'apply').answer(JSON.stringify({outcome: 'refused', logout: false}), 2);
    spawned.at(-1).answer(looksJson({looks: [], current: ''}));
    assert.equal(m._note.label.text, 'That look isn\'t there any more.');
    sw.destroy();
});

test('paused: the looks still work (apps take them now), and the menu says the glass shows them on resume', () => {
    const {sw, t, m} = ready();
    sw.setState(true, false);
    assert.equal(t.menuEnabled, true);
    assert.equal(t.subtitle, 'Paused');
    t.menu.open();
    spawned.at(-1).answer(looksJson());
    m._saved.items[1].activate();
    spawned.at(-1).answer(JSON.stringify({outcome: 'applied', logout: false}));
    spawned.at(-1).answer(looksJson({current: 'ete-bleu'}));
    assert.match(m._note.label.text, /once you resume it/);
    assert.equal(m._note.icon, 'dialog-information-symbolic');
    sw.destroy();
});

test('safe mode: no arrow and nothing to click; the app is where it is explained', () => {
    const {sw, t} = ready();
    t.menu.open();
    sw.setState(false, true);
    assert.equal(t.menuEnabled, false);
    assert.equal(t.menu.isOpen, false, 'an open menu closes');
    assert.equal(t.reactive, false);
    assert.equal(t.subtitle, 'Safe mode');
    sw.setState(false, false);
    assert.equal(t.menuEnabled, true, 'back with the glass');
    sw.destroy();
});

test('no saved looks: the presets, and a dim line on where saved looks come from', () => {
    const {sw, m} = ready(looksJson({looks: [], current: ''}));
    assert.equal(m._saved.items.length, 0);
    assert.equal(m._empty.visible, true);
    assert.equal(m._empty.label.text, 'Looks you save in Fedora Glass show up here.');
    assert.ok(m._empty.label.classes.includes('device-subtitle'), 'GNOME\'s own dim words, no new style');
    assert.equal(m._empty.params.reactive, false);
    assert.equal(m._presets.items.length, 5);
    sw.destroy();
});

test('a program that can\'t say what there is (older, broken): the plain switch', () => {
    const {sw, t} = ready('usage: fedora-glass [-h] ... invalid choice: \'looks\'');
    assert.equal(t.menuEnabled, false);
    sw.destroy();
});

test('changes on disk are read again once they are quiet, and never while an Apply runs', () => {
    const {sw, m} = ready();
    assert.equal(globalThis.fake.monitors.length, 2, 'the settings folder and the saved looks');
    const [, settings] = globalThis.fake.monitors[0];
    const file = name => ({get_basename: () => name});
    settings.handlers.forEach(h => h(settings, file('.settings.json.Q2X9')));
    assert.equal(timers.size, 0, 'a temp file on its way is no change');
    settings.handlers.forEach(h => h(settings, file('settings.json')));
    settings.handlers.forEach(h => h(settings, file('settings.previous.json')));
    assert.equal(timers.size, 1, 'one read for a burst');
    const before = spawned.length;
    m._saved.items[1].activate();
    [...timers.values()][0]();
    assert.equal(spawned.length, before + 1, 'only the Apply: the read waits for it');
    spawned.at(-1).answer(JSON.stringify({outcome: 'applied'}));
    assert.deepEqual(spawned.at(-1).argv, [LOCAL, 'looks', '--json']);
    sw.destroy();
});

test('removed mid-Apply: the Apply runs on, and its end touches nothing that is gone', () => {
    const {sw, t, m} = ready();
    m._saved.items[1].activate();
    const apply = spawned.at(-1);
    assert.equal(apply.cancel, null, 'an Apply is never cancelled half way');
    const [, settings] = globalThis.fake.monitors[0];
    sw.destroy();
    assert.equal(settings.cancelled, true);
    assert.doesNotThrow(() => apply.answer(JSON.stringify({outcome: 'applied'})));
    assert.equal(t.destroyed, true);
    assert.equal(m._gone, true);
});

test('Open Fedora Glass closes Quick Settings and starts the app', () => {
    const {sw, m} = ready();
    const started = [];
    globalThis.fake.appSystem = {lookup_app: id => ({activate: () => started.push(id)})};
    m._open.activate();
    assert.deepEqual(started, ['io.github.djshiye.LiquidGlass.desktop']);
    assert.equal(globalThis.fake.closed, true);
    globalThis.fake.appSystem = {lookup_app: () => null};
    m._open.activate();
    assert.deepEqual(spawned.at(-1).argv, [LOCAL, 'gui'], 'no desktop file (run from its source): the program itself');
    sw.destroy();
});

test('the subtitle: pause and safe mode first, then an Apply under way, then the look', () => {
    assert.equal(subtitleFor(true, false, true, 'X'), 'Paused');
    assert.equal(subtitleFor(false, true, true, 'X'), 'Safe mode');
    assert.equal(subtitleFor(false, false, true, 'X'), 'Applying…');
    assert.equal(subtitleFor(false, false, false, 'X'), 'X');
    assert.equal(subtitleFor(false, false), null);
});
