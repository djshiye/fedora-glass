// The corners of GNOME's menus, questions and messages on the lock screen: the desktop's, which the
// Corner roundness slider moves. lock.css has the usual ones. For others the lock screen loads a
// copy with those from the user's private runtime folder, and takes it away with itself.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {rulesOf} from './css-rules.mjs';

class Actor {
    constructor(p = {}) { Object.assign(this, p); this._h = new Map(); this._n = 1; }
    connect(sig, fn) { this._h.set(this._n, [sig, fn]); return this._n++; }
    disconnect(id) { this._h.delete(id); }
    emit(sig, ...a) { for (const [s, fn] of [...this._h.values()]) if (s === sig) fn(this, ...a); }
}
const EXT = '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/';
const OWN = '/run/user/1000/fedora-glass/lock.css';
const same = (a, b) => (a.path ?? a.uri) === (b.path ?? b.uri);

// A theme of GNOME's: it reads a sheet as it takes it in, and a new one gets the old one's sheets.
class Theme {
    constructor(old = []) { this.sheets = []; this.done = []; old.forEach(f => this.sheets.push(f)); }
    get_custom_stylesheets() { return this.sheets.map(f => ({...f, equal: o => same(f, o)})); }
    load_stylesheet(f) {
        this.done.push(`load ${f.path === OWN ? 'own' : 'ours'}`);
        this.sheets.push(f);
        context.emit('changed');
        return true;
    }
    unload_stylesheet(f) {
        this.done.push(`unload ${f.path === OWN ? 'own' : 'ours'}`);
        this.sheets = this.sheets.filter(s => !same(s, f));
        context.emit('changed');
    }
}
let theme = new Theme();
const context = Object.assign(new Actor(), {get_theme: () => theme});
const fs = new Map();
globalThis.fake = {fs, Actor, Widget: Actor, timeouts: {add: () => 1, remove() {}}, themeContext: context,
    stSettings: Object.assign(new Actor(), {high_contrast: false}), screenShield: {_dialog: null, _lockDialogGroup: new Actor()},
    layoutManager: Object.assign(new Actor(), {monitors: []}), sessionMode: {isLocked: true}};
globalThis.global = {stage: {}, compositor: {get_laters: () => ({add: () => 1, remove() {}})}};
const errors = [];
console.error = m => errors.push(String(m));

const {LockGlass, stylesheetWith} = await import(`${EXT}lock.js`);
const {LADDER, cornerRules, menuRules} = await import(`${EXT}locklook.js`);
const {DEFAULTS, parse} = await import(`${EXT}config.js`);
const CSS = readFileSync(new URL(`${EXT}lock.css`, import.meta.url), 'utf8');
fs.set(new URL(`${EXT}lock.css`, import.meta.url).href, {text: CSS});
const ROUND = {xs: 14, s: 21, m: 28, l: 43};       // the slider at its end

/** What St makes of the corners in `css`: the last rule that names the box wins. */
const corner = (css, box) => rulesOf(css).filter(r => r.selectors.includes(box) && r.decls['border-radius']).at(-1)?.decls['border-radius'];

test('the usual corners: lock.css as it is, and no file is written', () => {
    const was = [...fs.keys()];
    for (const corners of [undefined, {...LADDER}, parse('{}').lock.corners])
        assert.notEqual(stylesheetWith(corners).path, OWN);
    assert.deepEqual([...fs.keys()], was);
    assert.deepEqual(DEFAULTS.lock.corners, LADDER, 'config.js and locklook.js agree');
});

test('other corners: a private copy with the same rules, and those corners win in it', () => {
    assert.equal(stylesheetWith(ROUND).path, OWN);
    const {text, flags} = fs.get(OWN);
    assert.ok(flags & 1, 'private to the user');
    assert.ok(text.startsWith(CSS), 'all of lock.css is in it');
    for (const [box, step] of [['.popup-menu-content', 'm'], ['.quick-toggle-menu', 'm'], ['.popup-menu-item', 'xs'], ['.osd-window', 'm'],
        ['.modal-dialog', 'l'], ['.modal-dialog .modal-dialog-button-box .modal-dialog-button', 's'], ['.unlock-dialog-notifications-container .message', 'm']]) {
        assert.equal(corner(CSS, box), `${LADDER[step]}px`, box);
        assert.equal(corner(text, box), `${ROUND[step]}px`, box);
    }
    assert.equal(corner(text, '.popup-menu-item:checked'), '14px !important', 'GNOME\'s own rule for it is !important');
    fs.delete(OWN);
});

test('the copy can\'t be written: the usual corners, and the lock screen keeps its look', () => {
    const keep = globalThis.fake.fs;
    globalThis.fake.fs = {get() { throw new Error('disk full'); }, set() { throw new Error('disk full'); }};
    try {
        assert.notEqual(stylesheetWith(ROUND).path, OWN);
    } finally {
        globalThis.fake.fs = keep;
    }
    assert.match(errors.splice(0).join(), /keeps the usual corners/);
});

test('it is loaded with the lock screen, stays through a new theme, and goes with its file', () => {
    const g = new LockGlass({lock: {...DEFAULTS.lock, corners: ROUND}});
    g._dialog = {};                                 // GNOME's lock screen is there
    g._loadStyle();
    assert.deepEqual(theme.done, ['load own']);
    theme = new Theme(theme.sheets);                // GNOME loads the theme again: it takes the sheet along
    context.emit('changed');
    assert.deepEqual([theme.done, fs.has(OWN)], [[], true]);
    g._unloadStyle();
    assert.deepEqual([theme.done, theme.sheets, fs.has(OWN)], [['unload own'], [], false]);
    // The next lock, with the slider back where it was: the plain one.
    g.cfg = DEFAULTS.lock;
    theme.done.length = 0;
    g._loadStyle();
    assert.deepEqual([theme.done, fs.has(OWN)], [['load ours'], false]);
    g._unloadStyle();
    assert.deepEqual(errors, []);
});

test('only whole px from 0 to 48 come in from the settings', () => {
    const read = corners => parse(JSON.stringify({lock: {corners}})).lock.corners;
    assert.deepEqual(read(ROUND), ROUND);
    assert.deepEqual(read({xs: -4, s: 1e9, m: '16px; } * { color: red', l: 24.4, more: 5}), {xs: 0, s: 48, m: 16, l: 24});
    for (const bad of [null, 7, 'x', []])
        assert.deepEqual(read(bad), LADDER);
    assert.ok(menuRules('#3584e4').endsWith(cornerRules(LADDER)), 'the login screen has the usual ones');
});
