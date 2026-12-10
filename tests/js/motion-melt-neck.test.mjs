// A menu melting out of the panel (grow.melt, opt-in): its neck holds while the menu starts to
// grow, thins once the menu is a tenth open, and once it no longer joins the menu to the panel
// (the follower's neckBreak) what is left pulls back fast, so the menu stops redrawing soon
// after the neck is gone instead of most of a second later.
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {register} from 'node:module';

register('data:text/javascript,' + encodeURIComponent(`
export async function resolve(s, c, next) {
    if (s === './glass.js' && c.parentURL?.endsWith('motion.js'))
        return {url: 'stub:nglass', shortCircuit: true};
    return next(s, c);
}
export async function load(u, c, next) {
    if (u === 'stub:nglass')
        return {format: 'module', shortCircuit: true, source: 'export const getFrost = () => ({flakes: 0}); export const liquidNow = l => l; export function moving() {}'};
    return next(u, c);
}`));

class Sig {
    constructor() { this.h = new Map(); this.n = 1; }
    connect(s, f) { const i = this.n++; this.h.set(i, [s, f]); return i; }
    disconnect(i) { this.h.delete(i); }
    emit(s, ...a) { for (const [n, f] of [...this.h.values()]) if (n === s) f(this, ...a); }
}
const laters = [];
let now = 0;
globalThis.fake = {Actor: class {}, now: () => now, stSettings: Object.assign(new Sig(), {enable_animations: true}),
    timeouts: {add: () => 1, remove() {}}};
const stage = Object.assign(new Sig(), {get_event_actor: () => null});
globalThis.global = {stage, backend: {get_cursor_tracker: () => new Sig()}, get_pointer: () => [2000, 200, 0],
    compositor: {get_laters: () => ({add: (_t, fn) => laters.push(fn), remove() {}})}};

const EXT = '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io';
await import('gi://Clutter');
const {followers} = await import(`${EXT}/common.js`);
const {Motion} = await import(`${EXT}/motion.js`);

// Steps a frame (16 ms) at a time until the controller stops asking for frames.
const run = (most = 400) => { let n = 0; for (; n < most && laters.length; n++) { now += 16000; laters.shift()(); } return n; };

// Opens a melting menu and lets it settle: the neck strengths the glass is sent, and frames.
function open(neckBreak, melting = true) {
    const sent = [];
    const menu = {rect: [0, 900, 600, 494], settings: {look: {motion: 1}}, setMotion: m => sent.push(m),
        target: {contains: () => false}, anchor: {contains: () => false}, melting, neckBreak};
    followers.add(menu);
    const m = new Motion();
    m.opened(menu);
    // Frame by frame: the first frame that tells the glass of a thinner neck.
    let frames = 0, thinning = -1;
    while (frames < 400 && laters.length) {
        frames += run(1);
        if (thinning < 0 && sent.some(s => 'neck' in s && s.k === undefined && s.neck < 1))
            thinning = frames;
    }
    followers.delete(menu);
    m.destroy();
    laters.length = 0;
    return {frames, thinning, necks: sent.filter(s => 'neck' in s && s.k === undefined).map(s => s.neck)};
}

test('the neck thins, lets go, and what is left pulls back fast', () => {
    const slow = open(undefined);     // a follower with no break: thins at one pace to the end
    const fast = open(0.39);          // the bridge stops joining under 0.39 (2 x 6 px gap / 31)
    for (const r of [slow, fast]) {
        assert.ok(r.necks.length > 4, 'the glass is told as the neck thins');
        assert.equal(r.necks.at(-1), 0, 'and, last, that it is gone');
        assert.ok(r.necks.every((n, i) => i === 0 || n <= r.necks[i - 1]), 'it only ever thins');
    }
    // Above the break both thin alike: the part you see is not hurried.
    const above = fast.necks.filter(n => n >= 0.39);
    above.forEach((n, i) => assert.ok(Math.abs(n - slow.necks[i]) < 1e-9, `frame ${i}: ${n} and ${slow.necks[i]}`));
    assert.ok(above.length >= 8, `the neck holds on for a while (${above.length} frames)`);
    // Under it the rest goes about four times as fast.
    const gone = r => r.necks.indexOf(0);
    assert.ok(gone(fast) <= gone(slow) - 20, `gone after ${gone(fast)} frames, not ${gone(slow)}`);
    assert.ok(fast.frames < slow.frames, `the menu stops redrawing sooner (${fast.frames} < ${slow.frames} frames)`);
    // It holds on at full strength until the menu is all but grown (seen at its size), and is
    // gone about when the menu's own spring settles: a melting menu draws no frames of its own.
    assert.ok(fast.thinning >= 5, `joined while the menu grows (thins from frame ${fast.thinning})`);
    const plain = open(undefined, false);
    assert.ok(fast.frames <= plain.frames + 3, `${fast.frames} frames melting, ${plain.frames} not`);
});

test('with animations off a melting menu has no neck at all', () => {
    globalThis.fake.stSettings.enable_animations = false;
    try {
        const r = open(0.39);
        assert.ok(r.necks.every(n => n === 0), 'nothing but "no neck" is sent');
        assert.ok(r.frames <= 2, `and nothing runs (${r.frames} frames)`);
    } finally {
        globalThis.fake.stSettings.enable_animations = true;
    }
});
