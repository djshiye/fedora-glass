// A press's light (look.pressLight, opt-in): light let into the glass where a press lands,
// after the press glow of Liquid Glass UI (MIT). It must come up where the press landed,
// stay while held without redrawing anything, fade out fully once let go, and cost nothing
// when it is off.
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {register} from 'node:module';

register('data:text/javascript,' + encodeURIComponent(`
export async function resolve(s, c, next) {
    if (s === './glass.js' && c.parentURL?.endsWith('motion.js'))
        return {url: 'stub:pglass', shortCircuit: true};
    return next(s, c);
}
export async function load(u, c, next) {
    if (u === 'stub:pglass')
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
let pointer = [1200, 1420, 0];
let pressedActor = null;
globalThis.fake = {Actor: class {}, now: () => now, stSettings: Object.assign(new Sig(), {enable_animations: true}),
    timeouts: {add: () => 1, remove() {}}};
const cursor = new Sig();
const stage = Object.assign(new Sig(), {get_event_actor: () => pressedActor});
globalThis.global = {stage, backend: {get_cursor_tracker: () => cursor}, get_pointer: () => pointer,
    compositor: {get_laters: () => ({add: (_t, fn) => laters.push(fn), remove() {}})}};

const EXT = '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io';
const {default: Clutter} = await import('gi://Clutter');
Clutter.ModifierType ??= {BUTTON1_MASK: 256, BUTTON2_MASK: 512, BUTTON3_MASK: 1024};
const {followers} = await import(`${EXT}/common.js`);
const {Motion} = await import(`${EXT}/motion.js`);

// Steps a frame (16 ms) at a time until the controller stops asking for frames.
const run = (most = 400) => { let n = 0; for (; n < most && laters.length; n++) { now += 16000; laters.shift()(); } return n; };
const press = (x, y) => stage.emit('captured-event', {type: () => Clutter.EventType.BUTTON_PRESS, get_coords: () => [x, y]});
const panelOf = (look, sent) => ({rect: [0, 1400, 2560, 40], settings: {look}, setMotion: m => sent.push(m),
    target: {contains: () => true}, anchor: {contains: () => true}});
const lights = sent => sent.filter(m => 'glow' in m);

test('a press lets light in where it landed, holds it while held, and fades it out fully', () => {
    const sent = [];
    const panel = panelOf({pointerLight: 0, motion: 1, pressLight: 1}, sent);
    followers.add(panel);
    const m = new Motion();
    pointer = [1200, 1420, 256];
    press(1200, 1420);
    const risen = run(30);        // about half a second, still held
    const up = lights(sent);
    assert.ok(up.length > 0, 'the glass is told about the light');
    const peak = Math.max(...up.map(s => s.glow));
    assert.ok(peak > 3.4 && peak <= 3.56, `one press at full strength (3.55), got ${peak}`);
    assert.equal(up.at(-1).gx, 1200, 'centred where the press landed');
    assert.equal(up.at(-1).gy, 1420);
    assert.ok(up.at(-1).gr > up[0].gr, 'it spreads');

    // Held still: it rests at full strength and asks for no more frames, soon: it opens
    // up only part of its spread while held.
    const resting = risen + run();
    assert.ok(resting <= 45, `held, it rests within about 0.7 s (${resting} frames)`);
    assert.equal(laters.length, 0, 'held still, no frame is asked for');
    const heldR = lights(sent).at(-1).gr;
    const before = lights(sent).length;
    run();
    assert.equal(lights(sent).length, before, 'and nothing is redrawn');

    // Let go: it spreads the rest of the way as it fades out completely, and the steps stop.
    pointer = [1200, 1420, 0];
    m._released();
    const steps = run();
    assert.ok(Math.max(...lights(sent).map(s => s.gr ?? 0)) > heldR * 1.3, 'let go, it spreads further');
    assert.ok(steps < 120, `it fades within about two seconds (${steps} frames)`);
    assert.equal(lights(sent).at(-1).glow, 0, 'the last word is: no light');
    assert.equal(laters.length, 0);
    const st = m._state.get(panel);
    assert.equal(st.glow, 0);
    assert.equal(st.level, 0);
    followers.delete(panel);
    m.destroy();
});

test('a quick click still shows the light for its hold, then lets it fade', () => {
    const sent = [];
    const panel = panelOf({pointerLight: 0, motion: 1, pressLight: 1}, sent);
    followers.add(panel);
    const m = new Motion();
    press(300, 1410);
    m._released();      // a click: let go at once
    run(6);             // ~100 ms: inside the 0.2 s hold
    assert.ok(lights(sent).at(-1).glow > 3.0, 'it comes up fully though the button is already up');
    run();
    assert.equal(lights(sent).at(-1).glow, 0);
    assert.equal(laters.length, 0);
    followers.delete(panel);
    m.destroy();
});

test('presses add up while the last one still glows, to three at most', () => {
    const sent = [];
    const panel = panelOf({pointerLight: 0, motion: 1, pressLight: 1}, sent);
    followers.add(panel);
    const m = new Motion();
    for (let i = 0; i < 5; i++) {
        press(800, 1420);
        m._released();
        run(4);
    }
    const peak = Math.max(...lights(sent).map(s => s.glow));
    assert.ok(peak > 3.55 * 1.5, `quick presses stack (${peak})`);
    assert.ok(peak <= 3.55 * 3 + 1e-6, 'never past three presses');
    run();
    followers.delete(panel);
    m.destroy();
});

test('a taskbar icon lights a tight area and a menu item a softer one of its own size', () => {
    const sent = [];
    const icon = {reactive: true, has_style_class_name: c => c === 'panel-button', get_parent: () => null,
        get_transformed_size: () => [48, 40], connect: () => 1, disconnect() {}, get_pivot_point: () => [0, 0],
        set_pivot_point() {}, set_scale() {}};
    const panel = panelOf({pointerLight: 0, motion: 1, pressLight: 1}, sent);
    followers.add(panel);
    const m = new Motion();
    pressedActor = icon;
    press(500, 1420);
    m._released();
    run(6);
    const small = lights(sent).at(-1);
    assert.ok(small.gr < 40 * 1.0, `an icon's light starts within about its own size (${small.gr})`);
    run();
    followers.delete(panel);

    sent.length = 0;
    const item = {...icon, has_style_class_name: c => c === 'popup-menu-item', get_transformed_size: () => [300, 36]};
    const menu = {rect: [400, 400, 320, 500], settings: {look: {pointerLight: 0, motion: 1, pressLight: 1}},
        setMotion: x => sent.push(x), target: {contains: () => true}, anchor: {contains: () => true}};
    followers.add(menu);
    pressedActor = item;
    press(560, 600);
    m._released();
    run(8);
    const choice = lights(sent);
    const top = Math.max(...choice.map(s => s.glow));
    assert.ok(top > 1.3 && top < 1.7, `a choice is 0.45 of a press (${top})`);
    assert.ok(choice.at(-1).gr >= 36 * 1.6 - 1e-6, 'its light is as wide as the item and more');
    run();
    pressedActor = null;
    followers.delete(menu);
    m.destroy();
});

test('off (the default), with animations off, or with liquid motion off: no light and nothing sent', () => {
    for (const [look, anim] of [[{pointerLight: 0, motion: 1}, true], [{pointerLight: 0, motion: 1, pressLight: 0}, true],
        [{pointerLight: 0, motion: 1, pressLight: 1}, false], [{pointerLight: 0, motion: 0, pressLight: 1}, true]]) {
        globalThis.fake.stSettings.enable_animations = anim;
        const sent = [];
        const panel = panelOf(look, sent);
        followers.add(panel);
        const m = new Motion();
        press(1200, 1420);
        m._released();
        run();
        assert.deepEqual(lights(sent).filter(s => s.glow > 0), [], JSON.stringify(look) + ' animations ' + anim);
        assert.equal(m._state.get(panel)?.level ?? 0, 0);
        followers.delete(panel);
        m.destroy();
    }
    globalThis.fake.stSettings.enable_animations = true;
});

// GNOME 51: a press outside an open menu closes it, and the menu's manager takes it with a
// click gesture on the menu before any actor (the stage, the menu) sees it. It must light
// the glass all the same, through that gesture (asked whether it may recognize, after the
// manager), never stand in the way of the menu closing, and leave nothing connected behind.
test('a press that closes an open menu (GNOME 51) still lights the glass under it', () => {
    const sent = [];
    const panel = panelOf({pointerLight: 0, motion: 1, pressLight: 1}, sent);
    followers.add(panel);
    const m = new Motion();
    const gestureOf = () => Object.assign(new Sig(), {at: [0, 0],
        get_point_event() { const [x, y] = this.at; return {type: () => Clutter.EventType.BUTTON_PRESS, get_coords: () => [x, y]}; }});
    const closer = gestureOf();
    const menu = {get_action: name => (name === 'popup-manager-click-gesture' ? closer : null)};
    const grab = actor => { stage.is_grabbed = !!actor; stage.grabActor = actor; stage.emit('notify::is-grabbed'); };
    stage.get_grab_actor = () => stage.grabActor ?? null;
    const ask = g => [...g.h.values()].filter(([s]) => s === 'may-recognize').map(([, f]) => f(g));

    grab(menu);
    run(1);     // GNOME puts the gesture on the menu just after the grab: looked for before the frame
    assert.equal(closer.h.size, 1, 'the open menu\'s closer is listened to');
    closer.at = [700, 1420];
    assert.deepEqual(ask(closer), [true], 'never a no from us: the manager decides');
    grab(null);                 // it recognizes, the manager closes the menu and the grab ends
    run(6);
    const up = lights(sent);
    assert.ok(up.length && up.at(-1).glow > 3.0, 'the press lights the panel');
    assert.equal(up.at(-1).gx, 700, 'where it landed');
    m._released();
    run();
    assert.equal(lights(sent).at(-1).glow, 0);

    // Another menu of the same manager: the same gesture, still heard once. Another manager's
    // (ArcMenu's): it takes over, and the first is let go.
    grab(menu);
    run(1);
    assert.equal(closer.h.size, 1);
    grab(null);
    const other = gestureOf();
    grab({get_action: name => (name === 'popup-manager-click-gesture' ? other : null)});
    run(1);
    assert.equal(closer.h.size, 0, 'the first manager is let go');
    assert.equal(other.h.size, 1);
    // Should reading the press ever fail, the menu still closes.
    const quiet = console.error;
    const said = [];
    console.error = t => said.push(String(t));
    other.get_point_event = () => { throw new Error('gone'); };
    assert.deepEqual(ask(other), [true], 'an error of ours is no no');
    console.error = quiet;
    assert.ok(said.some(t => t.includes('a press that closes a menu')), 'and it is reported');
    // A grab of something else (GNOME 50's menus, Alt+Tab): nothing to listen to there.
    grab(null);
    grab({get_action: () => null});
    run(1);
    assert.equal(other.h.size, 1, 'kept: it only speaks while its own menu is open');

    // The press light turned off (the default): the next menu is not listened to, and the
    // last hook is let go. Turned on again, the next menu is.
    grab(null);
    panel.settings.look.pressLight = 0;
    grab(menu);
    run(1);
    assert.equal(closer.h.size, 0, 'off: nothing hooked');
    assert.equal(other.h.size, 0, 'off: the last hook is let go');
    grab(null);
    panel.settings.look.pressLight = 1;
    grab(menu);
    run(1);
    assert.equal(closer.h.size, 1, 'on again: hooked');
    grab(null);

    m.destroy();
    assert.equal(closer.h.size, 0, 'nothing left connected');
    assert.equal([...stage.h.values()].filter(([s]) => s === 'notify::is-grabbed').length, 0);
    grab(null);
    followers.delete(panel);
});

// With the press light off (the default) or animations off, a menu's closer is never hooked:
// GNOME 51 runs as before for everyone who has not switched the light on.
test('the press light off or animations off: no menu closer is listened to', () => {
    for (const [look, anim] of [[{pointerLight: 0, motion: 1}, true], [{pointerLight: 0, motion: 1, pressLight: 0}, true],
        [{pointerLight: 0, motion: 1, pressLight: 1}, false]]) {
        globalThis.fake.stSettings.enable_animations = anim;
        const panel = panelOf(look, []);
        followers.add(panel);
        const m = new Motion();
        const closer = new Sig();
        stage.get_grab_actor = () => ({get_action: () => closer});
        stage.is_grabbed = true;
        stage.emit('notify::is-grabbed');
        run();
        assert.equal(closer.h.size, 0, JSON.stringify(look) + ' animations ' + anim);
        stage.is_grabbed = false;
        stage.emit('notify::is-grabbed');
        m.destroy();
        followers.delete(panel);
    }
    globalThis.fake.stSettings.enable_animations = true;
});
