// lock.js: the way from the clock to the password on GNOME's lock screen. Even steps although
// GNOME builds its password view on the way, no place asked for before GNOME has one, the card
// gone behind a question, and which messages show what is in them.
import assert from 'node:assert/strict';
import {test} from 'node:test';

class Box {
    constructor(p) {
        Object.assign(this, {orientation: 0, kids: [], classes: new Set()}, p);
    }
    get_children() { return this.kids; }
    get_first_child() { return this.kids[0] ?? null; }
    get_child_at_index(i) { return this.kids[i] ?? null; }
    has_style_class_name(c) { return this.classes.has(c); }
    add_style_class_name(c) { this.classes.add(c); }
    remove_style_class_name(c) { this.classes.delete(c); }
}
const stSettings = {enable_animations: true, slow_down_factor: 1};
globalThis.fake = {timeouts: {add: () => 1, remove() {}}, Actor: class {}, St: {BoxLayout: Box}, stSettings,
    layoutManager: {panelBox: {allocation: {y1: 0, y2: 32}}}};
globalThis.global = {stage: {}};

const {LockGlass} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/lock.js');
const {promptSize} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/locklook.js');
const {evenWay, stage, showCard, markDetails, pictureTop} = Object.fromEntries(
    Object.entries({evenWay: '_evenWay', stage: '_stage', showCard: '_showCard', markDetails: '_markDetails', pictureTop: '_pictureTop'})
        .map(([k, v]) => [k, LockGlass.prototype[v]]));

/** GNOME's adjustment on its way from 0 to 1 in 300 ms, and the lock glass that follows it. */
function onTheWay() {
    let at = 0;
    const t = {get_elapsed_time: () => at, advance: v => { at = v; }, get_progress: () => Math.min(1, at / 300),
        get_interval: () => ({peek_initial_value: () => 0, peek_final_value: () => 1})};
    const a = {value: 0, get_transition: () => t};
    const lock = {_dialog: {_adjustment: a}, _first: {at: 0, spare: 500}};
    /** A frame comes ms after the last one. Returns how far the way has come (ms). */
    const step = ms => {
        at += ms;
        a.value = t.get_progress();
        evenWay.call(lock);
        assert.equal(a.value, t.get_progress(), 'GNOME\'s value says where it is');
        return at;
    };
    return {lock, step};
}

test('building the password view holds a step up: the way goes on from where it was, without a jump', () => {
    const {step} = onTheWay();
    // As measured on a slow machine: 190 ms for the first frame, 174 for the next, then 60 a second.
    assert.deepEqual([0, 190, 174, 17, 17, 38].map(step), [0, 8, 16, 33, 50, 88]);
});

test('it takes at most half a second longer, however slow every step is', () => {
    const {lock, step} = onTheWay();
    let time = 0, at = 0;
    while (at < 300) {
        time += 100;
        at = step(100);
    }
    assert.equal(lock._first.spare, 0);
    assert.ok(time - at <= 500, `${time} ms for ${at}`);
});

test('steps in time are left alone, and so is a way without a new password view', () => {
    const {lock, step} = onTheWay();
    assert.deepEqual([0, 8, 17, 33].map(step), [0, 8, 25, 58]);
    assert.equal(lock._first.spare, 500);
    const again = onTheWay();
    again.lock._first = null;
    assert.deepEqual([0, 190].map(again.step), [0, 190]);
    // Someone looks at it in slow motion.
    stSettings.slow_down_factor = 8;
    const slow = onTheWay();
    assert.deepEqual([0, 190].map(slow.step), [0, 190]);
    stSettings.slow_down_factor = 1;
    // GNOME sets it at once (animations off): nothing is on its way.
    const none = onTheWay();
    none.lock._dialog._adjustment.get_transition = () => null;
    evenWay.call(none.lock);
});

const place = (x1, y1, w, h) => ({x1, y1, x2: x1 + w, y2: y1 + h});
// Clutter's own word for an actor it has not laid out yet.
const NOWHERE = {x1: Infinity, y1: Infinity, x2: -Infinity, y2: -Infinity};

/** GNOME's lock screen, laid out but for its password view, and a lock glass that has taken its places over. */
function lockScreen() {
    const time = {visible: true, allocation: place(0, 0, 360, 160)};
    const clock = {visible: true, opacity: 255, translation_x: 0, translation_y: 0, scale_x: 1, scale_y: 1,
        allocation: place(0, 300, 1920, 160), _time: time, get_children: () => [time]};
    const box = {opacity: 0, translation_x: 0, translation_y: 0, scale_x: 0, scale_y: 0, allocation: NOWHERE,
        prompt: null, get_first_child() { return this.prompt; }};
    const all = {allocation: place(0, 0, 1920, 1080)};
    const stack = {allocation: place(0, 0, 1920, 1080), get_parent: () => all};
    const lock = {_dialog: {_stack: stack, _clock: clock, _promptBox: box, _adjustment: {value: 0}}, _staged: true, _rise: 0,
        _rest: null, _top: null, _tall: 0, cfg: {clockPosition: 'center'}, _card: null, _aside: null, _scale: () => 1, _textScale: () => 1,
        _pictureTop: pictureTop, _showCard: showCard};
    return {lock, clock, box};
}

test('GNOME\'s password view gets its place once GNOME has laid it out, and never an endless one', () => {
    const {lock, box} = lockScreen();
    stage.call(lock, true);
    assert.deepEqual([box.opacity, box.translation_x, box.translation_y, box.scale_x], [0, 0, 0, 1]);
    // The box is there, what is in it is not yet.
    box.allocation = place(0, 0, 1920, 1080);
    box.prompt = {visible: true, allocation: NOWHERE, _userWell: null, get_children: () => [], get_parent: () => box};
    lock._dialog._adjustment.value = 0.5;
    stage.call(lock);
    assert.equal(box.translation_y, 0);
    box.prompt.allocation = place(760, 400, 400, 300);
    stage.call(lock);
    assert.ok(Number.isFinite(box.translation_y) && box.translation_y !== 0);
});

test('the password field stays above GNOME\'s on-screen keyboard, and a tall prompt on the screen', () => {
    const {lock, clock, box} = lockScreen();
    const l = fake.layoutManager;
    box.allocation = place(0, 0, 1920, 1080);
    box.prompt = {visible: true, allocation: place(760, 400, 400, 300), _userWell: null, get_children: () => [], get_parent: () => box};
    const all = lock._dialog._stack.get_parent();
    lock._dialog._adjustment.value = 1;
    for (const H of [720, 768, 800, 1080, 1152, 1440]) {
        all.allocation = place(0, 0, 1920, H);
        stage.call(lock);
        const usual = lock._top;
        assert.ok(usual > 0.3 * H);
        const keys = {translation_y: 0};
        Object.assign(l, {primaryIndex: 0, keyboardIndex: 0, primaryMonitor: {x: 0, y: 0, width: 1920, height: H},
            keyboardBox: {visible: true, y: H, get_first_child: () => keys}});
        // It rises by a third of the screen, and takes the prompt along.
        let last = usual;
        for (let up = 0; up <= H / 3; up += 5) {
            keys.translation_y = -up;
            stage.call(lock);
            assert.ok(lock._top <= last);
            last = lock._top;
        }
        const field = last + promptSize().content;
        assert.ok(field + 60 <= 2 * H / 3, `${H}: the field ends at ${field}, the keyboard begins at ${2 * H / 3}`);
        assert.ok(last >= 0);
        l.keyboardBox.visible = false;
        stage.call(lock);
        assert.equal(lock._top, usual, 'gone: back where it was');
        // A list of ways to log in, or a login in the browser (GNOME gives it 550 px).
        lock._tall = 550;
        stage.call(lock);
        assert.ok(lock._top + 550 + 36 <= H, `${H}: ${lock._top}`);
        lock._tall = promptSize().content + 30;     // a wrong password: there is room for that already
        stage.call(lock);
        assert.equal(lock._top, usual);
        lock._tall = 0;
    }
    assert.ok(clock.translation_y !== 0);
    delete l.keyboardBox;
});

test('the card is there as far as the prompt on it is, and not behind a question of GNOME\'s', () => {
    const {lock, box} = lockScreen();
    lock._card = {opacity: 0};
    box.opacity = 200;
    showCard.call(lock);
    assert.equal(lock._card.opacity, 200);
    lock._aside = {k: 0.25};
    showCard.call(lock);
    assert.equal(lock._card.opacity, 50);
    lock._aside.k = 0;
    showCard.call(lock);
    assert.equal(lock._card.opacity, 0);
    showCard.call({_dialog: null, _card: lock._card});
});

test('a message that shows what is in it is marked, one with a number is not', () => {
    const number = new Box({kids: [{}, new Box({orientation: 0}), {}]});
    const details = new Box({kids: [{}, new Box({orientation: 1})]});
    const music = {};       // not one of GNOME's rows
    const lock = {_dialog: {_notificationsBox: {_notificationBox: new Box({kids: [number, details, music]})}}};
    markDetails.call(lock);
    const marked = () => [number, details].map(m => m.has_style_class_name('fedora-glass-details'));
    assert.deepEqual(marked(), [false, true]);
    // The person switches the details off and on.
    details.kids[1].orientation = 0;
    number.kids[1].orientation = 1;
    markDetails.call(lock);
    assert.deepEqual(marked(), [true, false]);
    markDetails.call({_dialog: {}});
});
