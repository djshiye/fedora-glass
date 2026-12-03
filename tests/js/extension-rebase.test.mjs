// GNOME's rebase at the first lock of a session: for each extension started before this
// one that leaves for the lock screen (Dash to Panel, Just Perfection, User Themes, ...),
// GNOME switches this extension off and straight on again, all before the lock screen's
// first frame. Up to 1.7.12 every turn built the lock screen glass (its stylesheet, a
// full Shell restyle, and a wallpaper copy) and the widgets anew, only for the next turn
// to take them down. Now a quick return builds once, just before the next frame.
// A plain start, a real switch-off, and unlock/lock afterwards work as before.
import assert from 'node:assert/strict';
import {register} from 'node:module';
import {test, beforeEach} from 'node:test';

register('./extension-stubs.mjs', import.meta.url);

const built = new Map();        // part -> times made
const live = new Set();
const part = name => function () {
    built.set(name, (built.get(name) ?? 0) + 1);
    live.add(name);
    return {update() {}, unlocking() { live.delete(name); }, destroyLater(done) { this.destroy(); done(); },
        destroy() { live.delete(name); }, level: 0};
};
globalThis.fakeMods = {
    'animations.js': {Animations: part('animations')},
    'arcrescue.js': {ArcMenuRescue: part('rescue')},
    'config.js': {Config: () => ({value: {desktop: {}, quickToggle: {enabled: true}}, destroy() {}})},
    'frost.js': {WeatherFrost: Object.assign(part('frost'), {forget() {}})},
    'desktop.js': {DesktopBehaviour: part('desktop')},
    'lock.js': {LockGlass: part('lock')},
    'lockwidgets.js': {LockWidgets: part('widgets')},
    'popupstyle.js': {PopupStyle: part('popups')},
    'paused.js': {PausedStyle: part('paused')},
    'pausestate.js': {PauseState: () => ({set() {}, destroy() {}})},
    'safety.js': {Safety: () => ({tripped: false, glassStarted() {}, glassStopped() {}, startFailed() {}, destroy() {}}),
        guarded: (_w, fn) => fn},
    'speed.js': {Speed: Object.assign(part('speed'), {forget() {}})},
    'surfaces.js': {GlassManager: part('glass')},
    'themetidy.js': {UserThemesTidy: part('tidy')},
    'gcsweep.js': {SettingsSweep: part('sweep')},
    'windows.js': {Windows: part('solid'), allSolid: cfg => cfg},
    'tuning.js': {effectiveConfig: cfg => cfg},
    'quicktoggle.js': {GlassSwitch: part('switch')},
    'Extension': {Extension: function () { return {}; }},
};

// GNOME's session mode: 'updated' handlers, as extension.js connects one.
const modeHandlers = new Map();
let nextMode = 1;
const sessionMode = {
    isLocked: false,
    connect(_s, fn) { modeHandlers.set(nextMode, fn); return nextMode++; },
    disconnect(id) { modeHandlers.delete(id); },
    update(locked) { this.isLocked = locked; [...modeHandlers.values()].forEach(fn => fn()); },
};
let clock = 0;
globalThis.fake = {now: () => clock, sessionMode};
// Mutter's laters: BEFORE_REDRAW ones run just before the next frame.
const laters = new Map();
let nextLater = 1;
let latersBroken = false;
globalThis.global = {compositor: {get_laters: () => {
    if (latersBroken)
        throw new Error('no laters');
    return {add: (_t, fn) => { laters.set(nextLater, fn); return nextLater++; }, remove: id => laters.delete(id)};
}}};
const frame = () => {
    const now = [...laters.values()];
    laters.clear();
    now.forEach(fn => fn());
};
globalThis.logError = () => {};
const errors = [];
console.error = m => errors.push(String(m));

const {default: FedoraGlassExtension} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/extension.js');

function start(soon = false) {
    clock += soon ? 0.2e6 : 60e6;      // a quick return, or a login / a switch-on by hand
    const ext = Object.create(FedoraGlassExtension.prototype);
    ext.path = '/ext';
    ext.enable();
    return ext;
}

// The first lock: GNOME's 'updated' switches each earlier extension off; each time this
// one goes off and comes straight back.
function firstLock(ext, rebases) {
    sessionMode.isLocked = true;
    for (let i = 0; i < rebases; i++) {
        ext.disable();
        ext = start(true);
    }
    return ext;
}

beforeEach(() => {
    built.clear();
    live.clear();
    laters.clear();
    modeHandlers.clear();
    sessionMode.isLocked = false;
    latersBroken = false;
    errors.length = 0;
});

test('a plain start builds the glass at once, as before', () => {
    const ext = start();
    assert.ok(live.has('glass') && live.has('speed') && live.has('desktop'));
    assert.equal(laters.size, 0);
    ext.disable();
    assert.deepEqual([...live], []);
});

test('the first lock with four extensions before ours builds the lock screen glass once', () => {
    let ext = start();
    ext = firstLock(ext, 4);
    assert.equal(built.get('lock') ?? 0, 0, 'nothing built inside GNOME\'s loop');
    assert.equal(laters.size, 1, 'one start waiting for the next frame');
    frame();
    assert.equal(built.get('lock'), 1, 'lock screen glass built once');
    assert.equal(built.get('widgets'), 1, 'widgets built once');
    assert.ok(live.has('lock') && live.has('widgets'));
    assert.ok(!live.has('glass') && !live.has('desktop') && !live.has('speed'), 'nothing of the desktop while locked');
    // Unlock: the desktop glass comes back; lock again: the lock screen glass too.
    sessionMode.update(false);
    assert.ok(live.has('glass') && live.has('desktop') && live.has('speed'));
    assert.ok(!live.has('lock'), 'the sheet slid away');
    sessionMode.update(true);
    assert.ok(live.has('lock') && live.has('widgets'));
    assert.equal(built.get('lock'), 2);
    assert.ok(!live.has('glass'));
    ext.disable();
    assert.deepEqual([...live], [], 'a real switch-off still takes everything down');
});

test('a real switch-off right after a quick return takes everything down, and nothing is built later', () => {
    let ext = start();
    ext = firstLock(ext, 2);
    ext.disable();
    assert.equal(laters.size, 0, 'the waiting start is dropped');
    frame();
    assert.deepEqual([...live], []);
    assert.equal(built.get('lock') ?? 0, 0);
});

test('GNOME\'s own update before that frame builds once; the waiting start then changes nothing', () => {
    let ext = start();
    ext = firstLock(ext, 3);
    sessionMode.update(true);
    assert.equal(built.get('lock'), 1);
    frame();
    assert.equal(built.get('lock'), 1);
    ext.disable();
    assert.deepEqual([...live], []);
});

test('a quick return on the desktop (another extension restarted) builds the glass once too', () => {
    let ext = start();
    built.clear();
    for (let i = 0; i < 3; i++) {
        ext.disable();
        ext = start(true);
    }
    assert.equal(built.get('glass') ?? 0, 0);
    frame();
    assert.equal(built.get('glass'), 1);
    assert.ok(live.has('glass') && live.has('desktop') && live.has('switch'));
    ext.disable();
    assert.deepEqual([...live], []);
});

test('without laters, a quick return builds at once, as before', () => {
    let ext = start();
    latersBroken = true;
    ext = firstLock(ext, 2);
    assert.equal(built.get('lock'), 2);
    assert.ok(live.has('lock'));
    assert.ok(errors.some(e => e.includes('starting at once')));
    ext.disable();
    assert.deepEqual([...live], []);
});
