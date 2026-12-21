// The speed status file (speed.js): written at a quiet moment, without waiting for the
// disk, one write for several changes; and the last window drag's frame times in it.
import assert from 'node:assert/strict';
import {test, beforeEach} from 'node:test';

class Clock {
    constructor() { this.now = 0; this._next = 1; this._due = new Map(); }
    add(ms, fn) { const id = this._next++; this._due.set(id, {at: this.now + ms, fn}); return id; }
    remove(id) { this._due.delete(id); }
    advance(ms) {
        const end = this.now + ms;
        for (;;) {
            const next = [...this._due.entries()].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
            if (!next)
                break;
            this._due.delete(next[0]);
            this.now = next[1].at;
            if (next[1].fn())
                this._due.set(next[0], {at: this.now + 1, fn: next[1].fn});
        }
        this.now = end;
    }
}

class Emitter {
    constructor() { this._h = new Map(); this._n = 1; }
    connect(sig, fn) { const id = this._n++; this._h.set(id, [sig, fn]); return id; }
    disconnect(id) { this._h.delete(id); }
    emit(sig, ...a) { for (const [s, fn] of [...this._h.values()]) if (s === sig) fn(this, ...a); }
    get count() { return this._h.size; }
}

let usNow = 0;
globalThis.fake = {Actor: class {}, ui: {}, layoutManager: new Emitter()};
const stage = new Emitter();
const display = new Emitter();
globalThis.global = {stage, display, get_window_actors: () => []};
const SPEED = '/home/u/.cache/liquid-glass/speed.json';
const EXT = '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io';
const {Speed} = await import(`${EXT}/speed.js`);
const {menuWatch} = await import(`${EXT}/common.js`);

let clock, writes;
beforeEach(() => {
    clock = new Clock();
    usNow = 0;
    writes = 0;
    const fs = new Map();
    const set = fs.set.bind(fs);
    fs.set = (k, v) => {
        if (k.startsWith(SPEED))
            writes++;
        return set(k, v);
    };
    Object.assign(globalThis.fake, {timeouts: clock, now: () => usNow, fs, monitors: [], renders: 0, shown: 0});
    console.warn = () => {};
});
const status = () => JSON.parse(globalThis.fake.fs.get(SPEED).text);
const view = {get_refresh_rate: () => 144};
// One frame on `v` that takes `ms` to draw, 7 ms after the last.
function frame(ms, v = view) {
    usNow += 7000;
    stage.emit('before-paint', v);
    usNow += ms * 1000;
    stage.emit('after-paint', v);
}

test('the status is written at a quiet moment, once for several changes, and not waited for on the disk', () => {
    const s = new Speed({speed: 'auto'}, () => {});
    assert.equal(writes, 0, 'not in the middle of starting up');
    s._writeStatus();
    s._writeStatus();
    s.update({speed: 'lighter'});
    clock.advance(0);
    assert.equal(writes, 2, 'one write (of the file beside it, then moved over it)');
    const f = globalThis.fake.fs.get(SPEED);
    assert.equal(f.flags, 0, 'no fsync: the app reads it again on the next change');
    assert.equal(f.moved, true, 'moved over the old one, so the app never reads half of it');
    assert.equal(f.mode, 0o600);
    assert.equal(status().quality, 'lighter', 'the latest state');
    s.destroy();
});

test('Smoother glass follows the setting, and the status says whether menus can read the screen here', () => {
    globalThis.fake.screenRead = 'software';
    const s = new Speed({speed: {quality: 'full', smooth: true}}, () => {});
    assert.equal(globalThis.fake.smooth, true, 'on from the start');
    clock.advance(0);
    assert.equal(status().smooth, true);
    assert.equal(status().screenRead, 'software', 'so the app can say why it does nothing here');
    const before = writes;
    s.update({speed: {quality: 'full', smooth: true}});
    clock.advance(0);
    assert.equal(writes, before, 'nothing changed, nothing written');
    s.update({speed: {quality: 'full'}});
    assert.equal(globalThis.fake.smooth, false, 'off unless the config says on');
    clock.advance(0);
    assert.equal(status().smooth, false);
    s.update({speed: {quality: 'full', smooth: true}});
    assert.equal(globalThis.fake.smooth, true);
    s.destroy();
    assert.equal(globalThis.fake.smooth, false, 'and off when the speed watch goes away');
    delete globalThis.fake.screenRead;
});

test('a status still waiting is written when the speed watch goes away (the screen locks)', () => {
    const s = new Speed({speed: 'auto'}, () => {});
    s.destroy();
    assert.equal(status().version, 1);
    assert.equal(stage.count, 0);
    assert.equal(display.count, 0, 'no drag handler left behind');
});

test("a window drag's frame times go to the status once, when it ends", () => {
    globalThis.global.get_window_actors = () => [1, 2, 3].map(() => ({visible: true, meta_window: {minimized: false}}))
        .concat([{visible: true, meta_window: {minimized: true}}]);
    const s = new Speed({speed: 'full'}, () => {});
    clock.advance(0);
    const before = writes;
    display.emit('grab-op-begin');
    for (let i = 0; i < 100; i++)
        frame(i < 90 ? 5 : 40);
    // The other screen drew a few small frames too: the busy one counts.
    for (let i = 0; i < 12; i++)
        frame(1, {get_refresh_rate: () => 60});
    clock.advance(0);
    assert.equal(writes, before, 'nothing written while dragging');
    display.emit('grab-op-end');
    clock.advance(0);
    assert.deepEqual(Object.keys(status().drag).sort(), ['at', 'frames', 'median_ms', 'p95_ms', 'refresh', 'windows']);
    const d = status().drag;
    assert.equal(d.frames, 100);
    // The time between frames: 7 ms before each one plus its own 5 (or 40) ms.
    assert.equal(d.median_ms, 12);
    assert.equal(d.p95_ms, 47);
    assert.equal(d.refresh, 144);
    assert.equal(d.windows, 3, 'minimized windows do not count');
    const n = writes;
    clock.advance(0);
    assert.equal(writes, n, 'once per drag');
    // A click on a title bar is a grab too: too short to say anything, the last drag stays.
    display.emit('grab-op-begin');
    frame(3);
    display.emit('grab-op-end');
    clock.advance(0);
    assert.equal(writes, n);
    s.destroy();
    // It is still there after a restart.
    const again = new Speed({speed: 'full'}, () => {});
    again._writeStatus();
    clock.advance(0);
    assert.equal(status().drag.frames, 100);
    again.destroy();
});

// One frame on `v` that the CPU asks for in `paintMs`, `gapMs` after the last one ended.
function frameAfter(gapMs, paintMs, v = view) {
    usNow += (gapMs - paintMs) * 1000;
    stage.emit('before-paint', v);
    usNow += paintMs * 1000;
    stage.emit('after-paint', v);
}

test('a drag held up by the GPU reads as few frames, though each asks the CPU for little', () => {
    const s = new Speed({speed: 'full'}, () => {});
    const v = {get_refresh_rate: () => 60};
    frameAfter(10, 1, v);
    clock.advance(0);
    usNow += 5e6;                       // idle for a while before the drag
    display.emit('grab-op-begin');
    frameAfter(5000, 1, v);             // its gap reaches back to before the drag: left out
    for (let i = 0; i < 40; i++)
        frameAfter(i % 2 ? 50 : 34, 1, v);  // 1 ms of CPU, 20-30 frames a second on the screen
    usNow += 2e6;                       // the pointer held still: no frames, no stutter
    frameAfter(50, 1, v);
    display.emit('grab-op-end');
    clock.advance(0);
    const d = status().drag;
    assert.equal(d.frames, 42);
    assert.equal(d.median_ms, 50, 'the time between frames, not the 1 ms of CPU');
    assert.equal(d.p95_ms, 50, 'neither the first gap nor the pause counts');
    assert.equal(d.refresh, 60);
    s.destroy();
});

test('the speed check starts each level clean and stirs the glass each frame, as a busy window behind would (1.7.6 got slower level by level)', () => {
    globalThis.fake.shown = 3;
    const cleanUps = [];
    globalThis.fake.gc = () => cleanUps.push(globalThis.fake.quality);
    const s = new Speed({speed: 'full'}, () => {});
    s._startCheck('0123456789abcdef');
    for (const ms of [800, 6000, 5000, 5000]) {
        globalThis.fake.stirs = 0;
        for (let i = 0; i < 10; i++)
            frame(2);
        assert.equal(globalThis.fake.stirs, 10, 'all the glass drawn again on every frame');
        usNow += 600e3;                 // past the frames left out as each level starts
        for (let i = 0; i < 20; i++)
            frame(2);
        clock.advance(ms);
    }
    assert.deepEqual(cleanUps, [0, 1, 2], 'one clean-up as each level starts, after it is set');
    assert.equal(s._result.state, 'done');
    assert.deepEqual(s._result.phases.map(p => p.level), ['full', 'lighter', 'lightest']);
    delete globalThis.fake.gc;
    s.destroy();
});

// Up to 1.7.7 the stage called in here before and after every frame of every screen, also
// with a game running and all the glass at rest. Now the glass tells of the frames it is
// drawn in (glass.js tellOfPaints; the stub here tells of every frame of the fake stage),
// and only a drag being timed or the speed check asks for all of them.
test('every frame is asked for only while a window is dragged or the check runs', () => {
    globalThis.fake.heldPaints = 0;
    globalThis.fake.shown = 3;
    const before = stage.count;
    const s = new Speed({speed: 'auto'}, () => {});
    assert.equal(globalThis.fake.heldPaints, 0, 'not at rest');
    display.emit('grab-op-begin');
    assert.equal(globalThis.fake.heldPaints, 1, 'a drag: every frame counts');
    display.emit('grab-op-begin');
    assert.equal(globalThis.fake.heldPaints, 1, 'asked for once');
    display.emit('grab-op-end');
    assert.equal(globalThis.fake.heldPaints, 0);
    s._startCheck('0123456789abcdef');
    assert.equal(globalThis.fake.heldPaints, 1, 'the check');
    s._endCheck('failed', 'busy');
    assert.equal(globalThis.fake.heldPaints, 0);
    // Going away in the middle of a drag lets go as well.
    display.emit('grab-op-begin');
    assert.equal(globalThis.fake.heldPaints, 1);
    s.destroy();
    assert.equal(globalThis.fake.heldPaints, 0);
    assert.equal(stage.count, before, 'and is told of no more frames');
});

test('the frame the glass wakes up in is timed from its first glass, and one without glass before it is left out', () => {
    const s = new Speed({speed: 'auto'}, () => {});
    const v = {get_refresh_rate: () => 60};
    // A frame that ends without anyone having been told of its start, nor of any glass in it.
    usNow += 1e6;
    stage.emit('after-paint', v);
    assert.equal(s._views.get(v).last, 0, 'tells nothing');
    // The glass is drawn in a frame that began while nobody was told (see enterPaint).
    usNow += 1e6;
    s._paints.woke();
    const woke = usNow;
    usNow += 30000;                 // 30 ms to draw it: late on any screen
    globalThis.fake.renders++;
    const late = s._tuner.frame;
    let judged = null;
    s._tuner.frame = (t, isLate) => { judged = isLate; return late.call(s._tuner, t, isLate); };
    stage.emit('after-paint', v);
    assert.equal(s._views.get(v).last, usNow);
    assert.equal(judged, true, 'judged by how long it drew since the glass woke');
    assert.equal(usNow - woke, 30000);
    // The next frame is told of from its start, as before; the wake is not used twice.
    usNow += 7000;
    stage.emit('before-paint', v);
    usNow += 1000;
    globalThis.fake.renders++;
    stage.emit('after-paint', v);
    assert.equal(judged, false);
    usNow += 5e6;
    stage.emit('after-paint', v);
    assert.equal(s._views.get(v).last, usNow - 5e6, 'an end without a start, long after: left out');
    s.destroy();
});

const REQ = '/home/u/.config/liquid-glass/speed-check.json';
const ask = id => {
    globalThis.fake.fs.set(REQ, {text: JSON.stringify({id})});
    for (const [path, m] of globalThis.fake.monitors)
        if (path === '/home/u/.config/liquid-glass')
            m.handlers.forEach(fn => fn(m, {get_basename: () => 'speed-check.json'}, null));
};
function runChecks(rounds = 2) {
    for (let r = 0; r < rounds; r++) {
        for (let i = 0; i < 2000; i++) { frame(2); clock.advance(16); }
        clock.advance(40000);
    }
}

test('a check asked for while another runs (the app closed and opened again) runs when the first ends', () => {
    globalThis.fake.shown = 3;
    const s = new Speed({speed: {quality: 'auto'}}, () => {});
    ask('00000000000000a1');
    assert.ok(s._check, 'the first check runs');
    for (let i = 0; i < 50; i++) { frame(2); clock.advance(16); }
    ask('00000000000000b2');            // the reopened app asks again
    assert.equal(s._check.id, '00000000000000a1', 'the running one is not cut short');
    runChecks(3);
    assert.equal(status().check.id, '00000000000000b2', 'the app gets the answer to its own check');
    assert.equal(status().check.state, 'done');
    s.destroy();
});

test('of several asked for during a check only the newest runs, and an answered one is not run again', () => {
    globalThis.fake.shown = 3;
    const ran = [];
    const s = new Speed({speed: {quality: 'auto'}}, () => {});
    const start = s._startCheck.bind(s);
    s._startCheck = id => { ran.push(id); start(id); };
    ask('00000000000000a1');
    ask('00000000000000b2');
    ask('00000000000000c3');
    runChecks(4);
    assert.deepEqual(ran, ['00000000000000a1', '00000000000000c3']);
    assert.equal(status().check.id, '00000000000000c3');
    s.destroy();
});

test('a check waiting for the first one to end does not start after the glass is let go', () => {
    globalThis.fake.shown = 3;
    const s = new Speed({speed: {quality: 'auto'}}, () => {});
    ask('00000000000000a1');
    ask('00000000000000b2');
    s._endCheck('failed', 'busy');      // the first ends; the second is about to start
    s.destroy();                        // the screen locks
    clock.advance(0);
    assert.equal(s._check, null, 'nothing started after destroy');
});

// A speed.json from the check of 1.7.6, before the check was made fair (1.7.7): every level slow.
const OLD_ALL_SLOW = '{"version":1,"quality":"auto","level":"full","reason":"setting","power":"","since":1795780801,"check":{"id":"796e1b326b47ff5e","state":"done","error":"","refresh":120,"phases":[{"level":"full","fps":34.2,"late":0.691,"verdict":"slow"},{"level":"lighter","fps":14.5,"late":0.954,"verdict":"slow"},{"level":"lightest","fps":9,"late":0.966,"verdict":"slow"}],"pick":"full"},"lastDone":{"id":"796e1b326b47ff5e","state":"done","error":"","refresh":120,"phases":[{"level":"full","fps":34.2,"late":0.691,"verdict":"slow"},{"level":"lighter","fps":14.5,"late":0.954,"verdict":"slow"},{"level":"lightest","fps":9,"late":0.966,"verdict":"slow"}],"pick":"full"},"drag":{"at":1795790093,"frames":27,"median_ms":8.3,"p95_ms":8.6,"refresh":120,"windows":2}}';
const phase = (level, verdict) => ({level, fps: 60, late: 0.01, verdict});
const stored = (phases, extra = {}) => {
    const c = {id: '00000000000000d4', state: 'done', error: '', refresh: 120, phases, pick: 'full', ...extra};
    return JSON.stringify({version: 1, quality: 'auto', level: 'full', check: c, lastDone: c});
};

test('a result of the old, unfair check with no smooth level is not carried on or used by auto', () => {
    globalThis.fake.fs.set(SPEED, {text: OLD_ALL_SLOW});
    const s = new Speed({speed: {quality: 'auto'}}, () => {});
    clock.advance(10);
    const st = status();
    assert.equal(st.lastDone, null, 'no verdict kept for the app to show');
    assert.equal(st.check, null);
    assert.equal(s._tuner.deepest, 2, 'auto as without a check');
    assert.equal(st.drag.frames, 27, 'the last drag stays');
    s.destroy();
});

test('a result of the old check with a smooth level still stands, and still limits auto', () => {
    globalThis.fake.fs.set(SPEED, {text: stored([phase('full', 'smooth'), phase('lighter', 'smooth'), phase('lightest', 'smooth')])});
    const s = new Speed({speed: {quality: 'auto'}}, () => {});
    clock.advance(10);
    assert.equal(status().lastDone.id, '00000000000000d4');
    assert.equal(s._tuner.deepest, 1, 'never down to the lightest glass');
    s.destroy();
});

test('a result with the mark of the fair check stands even with every level slow', () => {
    globalThis.fake.fs.set(SPEED, {text: stored([phase('full', 'slow'), phase('lighter', 'slow'), phase('lightest', 'slow')], {method: 2})});
    const s = new Speed({speed: {quality: 'auto'}}, () => {});
    clock.advance(10);
    assert.equal(status().lastDone.id, '00000000000000d4');
    assert.equal(status().lastDone.method, 2, 'the mark is kept');
    assert.equal(s._tuner.deepest, 2);
    s.destroy();
});

test('a check made now is marked as made the fair way', () => {
    globalThis.fake.shown = 3;
    const s = new Speed({speed: {quality: 'auto'}}, () => {});
    ask('00000000000000e5');
    runChecks(2);
    const st = status();
    assert.equal(st.check.state, 'done');
    assert.equal(st.check.method, 2);
    assert.equal(st.lastDone.method, 2);
    s.destroy();
});

test("the last menu's frame times and our part's name go to the status, only while a menu is open", () => {
    globalThis.fake.heldPaints = 0;
    const s = new Speed({speed: 'full'}, () => {});
    clock.advance(0);
    const menu = {};
    assert.equal(globalThis.fake.heldPaints, 0, 'nothing asked for while no menu is open');
    menuWatch.current(menu, 'calendar', true);
    assert.equal(globalThis.fake.heldPaints, 1);
    for (let i = 0; i < 20; i++)
        frame(5);
    menuWatch.current({}, 'arcmenu', false);    // some other menu closing
    menuWatch.current(menu, 'calendar', false);
    assert.equal(globalThis.fake.heldPaints, 0);
    clock.advance(0);
    const m = status().menu;
    assert.deepEqual(Object.keys(m).sort(),
        ['at', 'first_ms', 'frames', 'median_ms', 'p95_ms', 'part', 'refresh', 'windows']);
    assert.deepEqual([m.part, m.frames, m.median_ms, m.first_ms], ['calendar', 20, 12, 12]);
    s.destroy();
    assert.equal(menuWatch.current, null);
    const again = new Speed({speed: 'full'}, () => {});
    again._writeStatus();
    clock.advance(0);
    assert.equal(status().menu.part, 'calendar', 'kept over a restart');
    again.destroy();
});

test('a drag whose end never comes ends when nothing has moved for a while', () => {
    const s = new Speed({speed: 'full'}, () => {});
    clock.advance(0);
    const win = new Emitter();
    display.emit('grab-op-begin', win);
    win.emit('position-changed');
    for (let i = 0; i < 30; i++)
        frame(5);
    usNow += 6e6;
    clock.advance(5000);
    clock.advance(0);
    assert.equal(status().drag.frames, 30);
    for (let i = 0; i < 50; i++)
        frame(5);
    display.emit('grab-op-end', win);
    clock.advance(0);
    assert.equal(status().drag.frames, 30, 'nothing after it counts');
    s.destroy();
});

test('popups.js tells of a menu opening and closing, and of one that goes while open', async () => {
    const {Popups} = await import(`${EXT}/popups.js`);
    const told = [];
    menuWatch.current = (_s, part, open) => told.push([part, open]);
    const popups = {_menus: new Map(), _starting: false};
    const surface = Object.assign(new Emitter(), {mapped: true});
    Popups.prototype._tellMenu.call(popups, surface, 'arcmenu');
    surface.mapped = false;
    surface.emit('notify::mapped');
    surface.mapped = true;
    surface.emit('notify::mapped');
    Popups.prototype._forgetMenu.call(popups, surface, 'arcmenu');
    assert.deepEqual(told, [['arcmenu', true], ['arcmenu', false], ['arcmenu', true], ['arcmenu', false]]);
    assert.equal(surface.count, 0);
    menuWatch.current = null;
});
