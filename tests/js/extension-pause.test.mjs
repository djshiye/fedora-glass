// Pausing the glass from Quick Settings (extension.js): the glass and the animations come
// down as in safe mode, the pause is said for the app (pausestate.js, which can also ask for
// the glass back), the pause lasts through a lock, and the next
// login (a fresh enable) starts with the glass on. The tile is there only while the
// setting says so.
import assert from 'node:assert/strict';
import {register} from 'node:module';
import {test, beforeEach} from 'node:test';

register('./extension-stubs.mjs', import.meta.url);

const made = [];
let live = new Set();
const part = name => function () {
    made.push(name);
    live.add(name);
    return {destroy() { made.push(`${name} gone`); live.delete(name); }, update() {}};
};
let switches = [];
let safety;
let pauseState;
let config;
globalThis.fakeMods = {
    'animations.js': {Animations: part('animations')},
    'arcrescue.js': {ArcMenuRescue: part('rescue')},
    'config.js': {Config: onChange => {
        config = {value: {desktop: {}, quickToggle: {enabled: true}}, destroy() {}, onChange};
        return config;
    }},
    'frost.js': {WeatherFrost: () => ({update() {}, destroy() {}})},
    'desktop.js': {DesktopBehaviour: part('desktop')},
    'lock.js': {LockGlass: part('lock')},
    'lockwidgets.js': {LockWidgets: part('widgets')},
    'popupstyle.js': {PopupStyle: part('popups')},
    'pausestate.js': {PauseState: onResume => {
        pauseState = {onResume, said: [], gone: false, set(p) { this.said.push(p); }, destroy() { this.gone = true; }};
        return pauseState;
    }},
    'safety.js': {Safety: onChange => {
        safety = {tripped: false, onChange, calls: [], glassStarted() { this.calls.push('started'); },
            glassStopped() { this.calls.push('stopped'); }, startFailed() {}, destroy() {}};
        return safety;
    }, guarded: (_w, fn) => fn},
    'speed.js': {Speed: part('speed')},
    'surfaces.js': {GlassManager: part('glass')},
    'themetidy.js': {UserThemesTidy: part('tidy')},
    'gcsweep.js': {SettingsSweep: part('sweep')},
    'windows.js': {Windows: function () { return {update() {}, destroy() {}}; }, allSolid: cfg => cfg},
    'tuning.js': {effectiveConfig: cfg => cfg},
    'quicktoggle.js': {GlassSwitch: (dir, onPause) => {
        const sw = {dir, onPause, state: null, gone: false,
            setState(p, safe) { this.state = {paused: p, safe}; }, destroy() { this.gone = true; }};
        switches.push(sw);
        return sw;
    }},
    'Extension': {Extension: function () { return {}; }},
};
// Each start() is a new login, a minute after the last one went (see the rebase in extension.js).
let clock = 0;
globalThis.fake = {now: () => clock, sessionMode: {isLocked: false, connect: () => 1, disconnect() {}}};
globalThis.logError = () => {};
// Mutter's laters: a quick return (rebase) starts just before the next frame (extension.js).
const laters = new Map();
let nextLater = 1;
globalThis.global = {compositor: {get_laters: () => ({add: (_t, fn) => { laters.set(nextLater, fn); return nextLater++; },
    remove: id => laters.delete(id)})}};
const frame = () => {
    const now = [...laters.values()];
    laters.clear();
    now.forEach(fn => fn());
};

const {default: FedoraGlassExtension} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/extension.js');

beforeEach(() => {
    made.length = 0;
    live = new Set();
    switches = [];
    globalThis.fake.sessionMode.isLocked = false;
});

function start(rebase = false) {
    clock += rebase ? 0.2e6 : 60e6;
    const ext = Object.create(FedoraGlassExtension.prototype);
    ext.path = '/ext';
    ext.enable();
    if (rebase)
        frame();
    return ext;
}
const shown = () => switches.filter(s => !s.gone);

test('the tile is there with the glass on', () => {
    const ext = start();
    assert.equal(shown().length, 1);
    assert.equal(shown()[0].dir, '/ext', 'it finds its icon in the extension folder');
    assert.deepEqual(shown()[0].state, {paused: false, safe: false});
    assert.ok(live.has('glass') && live.has('animations'));
    ext.disable();
    assert.equal(shown().length, 0);
});

test('pause: glass, animations and pop-up styles come down; the rest stays; back on, they return', () => {
    const ext = start();
    shown()[0].onPause(true);
    assert.ok(!live.has('glass') && !live.has('animations') && !live.has('popups'), 'the safe mode path');
    assert.ok(live.has('desktop') && live.has('speed'), 'desktop behaviour carries on');
    assert.equal(safety.calls.at(-1), 'stopped', 'a Shell stop while paused is no glass crash');
    assert.deepEqual(shown()[0].state, {paused: true, safe: false});
    // A settings change while paused does not bring the glass back.
    config.onChange({desktop: {}, quickToggle: {enabled: true}});
    assert.ok(!live.has('glass'));
    shown()[0].onPause(false);
    assert.ok(live.has('glass') && live.has('animations') && live.has('popups'));
    assert.deepEqual(shown()[0].state, {paused: false, safe: false});
    ext.disable();
});

test('safe mode turning off while paused keeps the glass paused', () => {
    const ext = start();
    shown()[0].onPause(true);
    safety.onChange(false);
    assert.ok(!live.has('glass'));
    ext.disable();
});

test('the pause lasts through a lock; the next login starts with the glass on', () => {
    const ext = start();
    shown()[0].onPause(true);
    globalThis.fake.sessionMode.isLocked = true;
    ext._sync();
    assert.equal(shown().length, 0, 'no tile on the lock screen');
    assert.ok(!live.has('lock'), 'no lock screen glass while paused: all glass is paused');
    assert.ok(live.has('widgets'), 'the lock screen widgets are no glass');
    globalThis.fake.sessionMode.isLocked = false;
    ext._sync();
    assert.ok(!live.has('glass'), 'still paused after unlocking');
    assert.deepEqual(shown()[0].state, {paused: true, safe: false});
    ext.disable();
    // The next login: a new session enables the extension afresh.
    live = new Set();
    const next = start();
    assert.ok(live.has('glass'));
    assert.deepEqual(shown()[0].state, {paused: false, safe: false});
    next.disable();
});

// GNOME switches the extension off and on again at the first lock of a session, when an
// extension started before it (Dash to Panel, ArcMenu, User Themes) leaves for the lock
// screen. Up to 1.7.8 that took the pause away: glass on the lock screen and after unlocking.
test('GNOME restarting the extension at a lock keeps the pause', () => {
    const ext = start();
    shown()[0].onPause(true);
    globalThis.fake.sessionMode.isLocked = true;
    ext.disable();
    live = new Set();
    const again = start(true);
    assert.ok(!live.has('lock'), 'no lock screen glass: the glass is still paused');
    globalThis.fake.sessionMode.isLocked = false;
    again._sync();
    assert.ok(!live.has('glass'), 'still paused after unlocking');
    assert.deepEqual(shown()[0].state, {paused: true, safe: false});
    shown()[0].onPause(false);
    assert.ok(live.has('glass'), 'and the tile brings it back');
    again.disable();
    live = new Set();
    const next = start();
    assert.ok(live.has('glass'), 'switched off and on later: a fresh start');
    next.disable();
});

test('GNOME restarting the extension on the desktop keeps the pause too', () => {
    const ext = start();
    shown()[0].onPause(true);
    ext.disable();
    live = new Set();
    const again = start(true);
    assert.ok(!live.has('glass'));
    assert.deepEqual(shown()[0].state, {paused: true, safe: false});
    again.disable();
});

test('the setting off: no tile, and a pause ends with it', () => {
    const ext = start();
    shown()[0].onPause(true);
    config.onChange({desktop: {}, quickToggle: {enabled: false}});
    assert.equal(shown().length, 0);
    assert.ok(live.has('glass'), 'no way to turn it back on, so the glass is back');
    config.onChange({desktop: {}, quickToggle: {enabled: true}});
    assert.equal(shown().length, 1);
    ext.disable();
});

test('a tile that fails to show leaves the glass running', () => {
    const was = globalThis.fakeMods['quicktoggle.js'].GlassSwitch;
    const err = console.error;
    console.error = () => {};
    globalThis.fakeMods['quicktoggle.js'].GlassSwitch = () => {
        throw new Error('forced test failure');
    };
    try {
        const ext = start();
        assert.ok(live.has('glass'));
        ext.disable();
    } finally {
        globalThis.fakeMods['quicktoggle.js'].GlassSwitch = was;
        console.error = err;
    }
});

test('the lock screen glass is there when not paused, and comes back on resume while still locked', () => {
    const ext = start();
    globalThis.fake.sessionMode.isLocked = true;
    ext._sync();
    assert.ok(live.has('lock'));
    globalThis.fake.sessionMode.isLocked = false;
    ext._sync();
    shown()[0].onPause(true);
    globalThis.fake.sessionMode.isLocked = true;
    ext._sync();
    assert.ok(!live.has('lock'));
    ext._setPaused(false);
    assert.ok(live.has('lock'), 'resumed while locked: the lock screen glass is back');
    assert.ok(!live.has('glass'), 'the desktop glass waits for the unlock');
    ext.disable();
});

test('the pause is said for the app, and its Resume brings the glass back', () => {
    const ext = start();
    assert.deepEqual(pauseState.said, [], 'nothing said while the glass simply runs');
    shown()[0].onPause(true);
    assert.deepEqual(pauseState.said, [true]);
    pauseState.onResume();
    assert.deepEqual(pauseState.said, [true, false]);
    assert.ok(live.has('glass') && live.has('animations') && live.has('popups'), 'the glass is back');
    assert.deepEqual(shown()[0].state, {paused: false, safe: false}, 'the tile shows it on again');
    ext.disable();
    assert.equal(pauseState.gone, true, 'turning off says no pause carries on');
});

test('the setting turning the tile off ends the pause for the app too', () => {
    const ext = start();
    shown()[0].onPause(true);
    config.onChange({desktop: {}, quickToggle: {enabled: false}});
    assert.deepEqual(pauseState.said, [true, false]);
    ext.disable();
});

test('a pause state that fails to start leaves the tile and the glass working', () => {
    const was = globalThis.fakeMods['pausestate.js'].PauseState;
    const err = console.error;
    console.error = () => {};
    globalThis.fakeMods['pausestate.js'].PauseState = () => {
        throw new Error('forced test failure');
    };
    try {
        const ext = start();
        shown()[0].onPause(true);
        assert.ok(!live.has('glass'));
        shown()[0].onPause(false);
        assert.ok(live.has('glass'));
        ext.disable();
    } finally {
        globalThis.fakeMods['pausestate.js'].PauseState = was;
        console.error = err;
    }
});
