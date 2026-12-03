// After an update the watcher puts the look back by itself: one quiet note says so, at the
// first login with the new version. Never on a normal login, never twice, never on a fresh
// install, never when the extension is switched on in the middle of a session (Apply).
import assert from 'node:assert/strict';
import {test, beforeEach} from 'node:test';

const timers = new Map();
let nextTimer = 1;
const fake = {
    fs: new Map(),
    notes: [],
    layoutManager: {_startingUp: true},
    sessionMode: {isLocked: false},
    messageTray: {add: s => fake.sources.push(s)},
    sources: [],
    languages: ['C'],
    timeouts: {add: (ms, fn) => { const id = nextTimer++; timers.set(id, {ms, fn}); return id; }, remove: id => timers.delete(id)},
};
globalThis.fake = fake;

const {UpdateNote, decide, newer, forget} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/updatenote.js');

const FILE = '/home/u/.cache/liquid-glass/extension-version.json';
const seen = () => (fake.fs.has(FILE) ? JSON.parse(fake.fs.get(FILE).text).version : null);
const runTimers = () => {
    for (let i = 0; i < 10 && timers.size; i++) {
        const all = [...timers.entries()];
        timers.clear();
        all.forEach(([, t]) => t.fn());
    }
};

// A new Shell (login) with this version of the extension.
function login(version, {startingUp = true} = {}) {
    forget();
    fake.layoutManager._startingUp = startingUp;
    return new UpdateNote(version, '/ext/glass-symbolic.svg');
}

beforeEach(() => {
    fake.fs.clear();
    fake.notes = [];
    fake.sources = [];
    fake.sessionMode.isLocked = false;
    timers.clear();
});

test('versions compare by number', () => {
    assert.equal(newer('1.7.13', '1.7.12'), true);
    assert.equal(newer('1.10.0', '1.9.9'), true);
    assert.equal(newer('1.7.12', '1.7.12'), false);
    assert.equal(newer('1.7.11', '1.7.12'), false);
    assert.equal(newer('1.8', '1.7.12'), true);
    assert.equal(newer('garbage', '1.7.12'), false);
    assert.equal(newer(undefined, '1.7.12'), false);
});

test('decide: only a newer version at login is shown', () => {
    assert.equal(decide('1.7.13', '1.7.12', true), 'note');
    assert.equal(decide('1.7.13', '1.7.12', false), 'write', 'Apply in a session: only remembered');
    assert.equal(decide('1.7.13', null, true), 'write', 'fresh install: only remembered');
    assert.equal(decide('1.7.12', '1.7.13', true), 'write', 'a downgrade: only remembered');
    assert.equal(decide('1.7.13', '1.7.13', true), null, 'a normal login: nothing');
    assert.equal(decide(undefined, '1.7.13', true), null);
});

test('fresh install: the version is remembered, nothing is shown', () => {
    login('1.7.13');
    runTimers();
    assert.equal(seen(), '1.7.13');
    assert.equal(fake.notes.length, 0);
});

test('the first login after an update shows one note, the next logins none', () => {
    login('1.7.12');
    login('1.7.13');
    assert.equal(fake.notes.length, 0, 'not right away: once the desktop has settled');
    runTimers();
    assert.equal(fake.notes.length, 1);
    assert.equal(fake.notes[0].title, 'Fedora Glass updated to 1.7.13');
    assert.equal(fake.sources[0].title, 'Fedora Glass');
    assert.equal(seen(), '1.7.13');
    login('1.7.13');
    runTimers();
    assert.equal(fake.notes.length, 1, 'a normal login shows nothing');
});

test('GNOME switching the extension off and on again (first lock) shows it once', () => {
    login('1.7.12');
    login('1.7.13');
    runTimers();
    fake.layoutManager._startingUp = false;
    const again = new UpdateNote('1.7.13', '/ext/glass-symbolic.svg');
    runTimers();
    again.destroy();
    assert.equal(fake.notes.length, 1);
});

test('switched off before it shows (first lock): shown after it comes back on', () => {
    login('1.7.12');
    const first = login('1.7.13');
    first.destroy();
    assert.equal(timers.size, 0, 'no timer left behind');
    assert.equal(seen(), '1.7.12', 'not yet noted');
    fake.layoutManager._startingUp = false;      // the same Shell, later
    new UpdateNote('1.7.13', '/ext/glass-symbolic.svg');
    runTimers();
    assert.equal(fake.notes.length, 1);
});

test('Apply in a session after an update: remembered, not shown', () => {
    login('1.7.12');
    login('1.7.13', {startingUp: false});
    runTimers();
    assert.equal(fake.notes.length, 0);
    assert.equal(seen(), '1.7.13');
});

test('locked: waits until unlocked', () => {
    login('1.7.12');
    login('1.7.13');
    fake.sessionMode.isLocked = true;
    const t = [...timers.values()][0];
    timers.clear();
    t.fn();
    assert.equal(fake.notes.length, 0);
    assert.equal(timers.size, 1, 'looks again later');
    fake.sessionMode.isLocked = false;
    runTimers();
    assert.equal(fake.notes.length, 1);
});

test('the version cannot be written: no note, so it never comes back at every login', () => {
    login('1.7.12');
    login('1.7.13');
    const keep = globalThis.fake.fs.set;
    fake.fs.set = () => { throw new Error('read-only'); };
    const errors = [];
    const err = console.error;
    console.error = m => errors.push(String(m));
    try {
        runTimers();
    } finally {
        fake.fs.set = keep;
        console.error = err;
    }
    assert.equal(fake.notes.length, 0);
    assert.ok(errors.some(e => e.includes("can't note the version")));
});
