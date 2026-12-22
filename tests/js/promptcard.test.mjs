// promptcard.js: what GNOME's password prompt shows, the glass card around it, the Back button
// in the card's corner, and how the card moves. Shared by the lock and the login screen.
import assert from 'node:assert/strict';
import {test} from 'node:test';

import {makeGreeter, registerStubs} from './login-fake.mjs';

let fake = makeGreeter();
registerStubs();
const {default: St} = await import('gi://St');
const P = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/promptcard.js');
const {SOLID} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/locklook.js');

const {Actor, Label, Entry, Button, Icon} = fake;

/** An actor on the stage (only what is in the stage's tree is mapped). */
function shown(a) {
    global.stage.add_child(a);
    return a;
}
const actor = (p, ...kids) => {
    const a = new (p.kind ?? Actor)({...p, kind: undefined});
    kids.forEach(k => a.add_child(k));
    return a;
};

test('a place is the one GNOME laid out last, not the size an actor would like while a layout is due', () => {
    const a = shown(actor({x: 1, y: 2, width: 443, height: 90}));
    a.get_transformed_extents = () => ({origin: {x: 10, y: 20}, size: {width: 425, height: 80}});
    assert.deepEqual(P.frameOf(a), [10, 20, 425, 80]);
    const none = shown(actor({x: 1, y: 2, width: 1, height: 80}));
    assert.equal(P.frameOf(none), null, 'not laid out yet');
    assert.equal(P.frameOf(new Actor({width: 50, height: 50})), null, 'not on screen');
    const faded = shown(actor({opacity: 0, width: 50, height: 50}));
    assert.deepEqual([P.frameOf(faded), P.boxOf(faded)], [[0, 0, 50, 50], null], 'it has a place, but nothing is seen');
});

/** A prompt with a picture, a short name in a wide box, a field, a Back button and a message. */
function prompt({align = 'center', words = 60} = {}) {
    const name = new Label({text: 'Dino', x: 0, y: 160, width: 396, height: 29, textW: words, textH: 29, textAlign: align});
    const avatar = new Icon({x: 126, y: 0, width: 144, height: 144});
    const entry = new Entry({x: 46, y: 205, width: 304, height: 44});
    const back = new Button({name: 'back', x: 0, y: 210, width: 34, height: 34});
    const message = new Label({text: '', x: 0, y: 249, width: 396, height: 70, pad: [10, 0], sidePad: 28, textW: 200, textH: 20});
    const widget = actor({x: 0, y: 0, width: 396, height: 189}, avatar, name);
    widget._avatar = avatar;
    const well = actor({x: 0, y: 0, width: 396, height: 205}, widget);
    const input = actor({x: 0, y: 205, width: 396, height: 114}, actor({x: 0, y: 205, width: 396, height: 44}, back, entry), message);
    const p = shown(actor({x: 0, y: 0, width: 396, height: 319}, well, input));
    return Object.assign(p, {_userWell: well, cancelButton: back, name_: name, avatar, entry, message});
}

test('the prompt shows its picture, name and field: a message only while it has words, the Back button never', () => {
    const p = prompt();
    assert.deepEqual(P.promptContent(p), {rect: [46, 0, 350, 249], text: false});
    // The message's words end 20 px under its 10 px of air, far above its box's end.
    p.message.text = 'Sorry';
    assert.deepEqual(P.promptContent(p), {rect: [28, 0, 368, 249 + 10 + 20], text: true});
    p.message.opacity = 0;
    assert.equal(P.promptContent(p).text, false, 'a message GNOME has faded out');
    p.entry.visible = false;
    p.avatar.visible = false;
    assert.deepEqual(P.promptContent(p).rect, [168, 160, 228, 189], 'only the name');
    p.name_.text = '';
    assert.equal(P.promptContent(p), null);
});

test('a short text in the middle of a wide box counts only as wide as its words', () => {
    const only = p => P.promptContent(p, [p._userWell]).rect;
    const centred = prompt({words: 180});
    centred.avatar.visible = false;
    assert.deepEqual(only(centred), [108, 160, 288, 189]);
    const left = prompt({words: 180, align: 'left'});
    left.avatar.visible = false;
    assert.deepEqual(only(left), [0, 160, 396, 189], 'text at its box\'s edge: the whole box');
});

test('the card begins at the picture\'s middle, is as wide as the prompt, and ends under the field', () => {
    const content = {rect: [46, 100, 350, 349], text: false};
    const portrait = [126, 100, 144, 144];
    assert.deepEqual(P.cardAround({content, portrait, across: [0, 396]}), [0, 172, 396, 349 + 36 - 172]);
    // A line of text has air of its own.
    assert.deepEqual(P.cardAround({content: {...content, text: true}, portrait, across: [0, 396]}), [0, 172, 396, 349 + 24 - 172]);
    // Something close to the prompt's edge: 28 px of card beside it, on both sides alike.
    assert.deepEqual(P.cardAround({content: {rect: [10, 100, 350, 349], text: false}, portrait, across: [0, 396]}),
        [-18, 172, 432, 213]);
    assert.deepEqual(P.cardAround({content, portrait: null, across: [0, 396]}), [0, 72, 396, 349 + 36 - 72], 'no picture: all around');
    const twice = {rect: [92, 200, 700, 698], text: false};
    assert.deepEqual(P.cardAround({content: twice, portrait: [252, 200, 288, 288], across: [0, 792], scale: 2}),
        [0, 344, 792, 698 + 72 - 344], 'at a scale factor of 2');
});

test('the card is as tall as with the field while GNOME has only the picture there', () => {
    const content = {rect: [126, 100, 270, 289], text: true};
    const portrait = [126, 100, 144, 144];
    assert.deepEqual(P.cardAround({content, portrait, across: [0, 396], usual: 247}), [0, 172, 396, 100 + 247 + 36 - 172]);
    // More than usual to show: as tall as that.
    const tall = {rect: [46, 100, 350, 500], text: false};
    assert.equal(P.cardAround({content: tall, portrait, across: [0, 396], usual: 247})[3], 500 + 36 - 172);
});

test('GNOME\'s Back button is shown in the card\'s corner, on the right where text runs right to left', () => {
    const card = [100, 200, 396, 211];
    for (const [direction, x] of [[1, 100 + 18], [2, 100 + 396 - 18 - 34]]) {
        const p = prompt();
        p.cancelButton.textDirection = direction;
        P.placeBack(p, card);
        assert.deepEqual(p.cancelButton.get_transformed_position(), [x, 218]);
        P.placeBack(p, card);
        assert.deepEqual(p.cancelButton.get_transformed_position(), [x, 218], 'asked again: it stays');
        assert.deepEqual([p.cancelButton.x, p.cancelButton.y], [0, 210], 'GNOME\'s own place is not touched');
        P.freeBack(p);
        assert.deepEqual(p.cancelButton.get_transformed_position(), [0, 210]);
    }
});

test('the picture in GNOME\'s prompt, while it shows', () => {
    const p = prompt();
    assert.deepEqual(P.portraitOf(p), [126, 0, 144, 144]);
    p.avatar.visible = false;
    assert.equal(P.portraitOf(p), null);
});

/** A card on its way, with every place it was given: [x, y, w, h] of the shape, the pane's, the radius. */
function moving() {
    fake = makeGreeter();
    const placed = [];
    const pane = {place: (x, y, w, h, r, _sx, _sy, shape) => placed.push({pane: [x, y, w, h], shape: shape ?? [x, y, w, h], r: r[0],
        moving: Boolean(shape)})};
    const move = new P.CardMove(pane, {local: (x, y) => [x, y], safe: fn => fn()});
    const frame = (n = 1) => {
        for (let i = 0; i < n; i++) {
            fake.now = (fake.now ?? 0) + 16000;
            fake.timeouts.run(16);
        }
    };
    return {move, placed, frame};
}

test('the card moves one step for each frame, in a pane that covers all of its way', () => {
    const {move, placed, frame} = moving();
    move.set([0, 100, 396, 100]);
    move.go([0, 100, 396, 200]);
    assert.equal(placed.length, 1, 'nothing before the first frame');
    frame(5);
    assert.equal(placed.length, 6);
    assert.equal(new Set(placed.slice(1).map(p => p.pane.join())).size, 1, 'the pane stays: only the shape changes');
    assert.ok(placed.every((p, i) => i === 0 || p.shape[3] > placed[i - 1].shape[3]));
    // Half the 160 ms: seven eighths of the way, slowing down.
    assert.equal(placed.at(-1).shape[3], 187.5);
    frame(5);
    assert.deepEqual([placed.at(-1).shape, placed.at(-1).moving], [[0, 100, 396, 200], false], 'there, the pane its size again');
    assert.equal(fake.timeouts.list.size, 0);
    assert.equal(placed.at(-1).r, 36);
});

test('a goal that shifts by a few px carries the same move on; more starts a new one', () => {
    const near = moving();
    near.move.set([0, 100, 396, 100]);
    near.move.go([0, 100, 396, 200]);
    near.frame(5);
    near.move.go([0, 100, 396, 208]);
    near.frame(5);
    assert.deepEqual(near.placed.at(-1).shape, [0, 100, 396, 208], 'done when the first move would have been');
    assert.equal(near.placed.at(-1).moving, false);

    const far = moving();
    far.move.set([0, 100, 396, 100]);
    far.move.go([0, 100, 396, 200]);
    far.frame(5);
    far.move.go([0, 100, 396, 300]);
    far.frame(5);
    assert.equal(far.placed.at(-1).moving, true, 'on its way again, from where it was');
    assert.deepEqual(far.move.goal, [0, 100, 396, 300]);
});

test('a pane that needs another margin around its glass (frost adds blur) is placed again where it is', () => {
    const {move, placed, frame} = moving();
    move.again();
    assert.equal(placed.length, 0, 'nowhere yet: nothing to place');
    move.set([0, 100, 396, 100]);
    move.again();
    assert.deepEqual([placed.length, placed.at(-1).shape], [2, [0, 100, 396, 100]]);
    move.go([0, 100, 396, 200]);
    frame(2);
    move.again();
    assert.equal(placed.length, 4, 'on its way the next frame places it anyhow');
});

test('with animations off or less motion asked for the card is there at once', () => {
    for (const settings of [{enable_animations: false}, {reduced_motion: 1}]) {
        const {move, placed} = moving();
        Object.assign(fake.stSettings, settings);
        if (settings.reduced_motion)
            Object.defineProperty(St, 'ReducedMotion', {value: {REDUCE: 1}, configurable: true});
        try {
            assert.equal(P.still(), true);
            move.set([0, 0, 396, 100]);
            move.go([0, 0, 396, 200]);
            assert.deepEqual([placed.length, placed.at(-1).shape, fake.timeouts.list.size], [2, [0, 0, 396, 200], 0]);
        } finally {
            delete St.ReducedMotion;
        }
    }
    moving();
    assert.equal(P.still(), false);
});

test('a card that was forgotten takes its next place at once, and nothing is left running', () => {
    const {move, placed, frame} = moving();
    move.set([0, 0, 396, 100]);
    move.go([0, 0, 396, 200]);
    frame(2);
    move.forget();
    assert.deepEqual([move.rect, move.goal, fake.timeouts.list.size], [null, null, 0]);
    move.go([500, 500, 396, 50]);
    assert.deepEqual(placed.at(-1).shape, [500, 500, 396, 50]);
    assert.equal(placed.at(-1).r, 25, 'never rounder than half its height');
    assert.equal(fake.timeouts.list.size, 0);
});

test('the Back button stands on whole pixels of the screen: half a pixel off, its round edge was cut flat', () => {
    const p = prompt();
    fake.monitorScale = 1.25;
    P.placeBack(p, [100.4, 592, 396, 211]);
    const [x, y] = p.cancelButton.get_transformed_position();
    assert.deepEqual([x, y], [118.4, 610.4], '148 and 763 of the screen\'s own');
    P.placeBack(p, [100.4, 592, 396, 211]);
    assert.deepEqual(p.cancelButton.get_transformed_position(), [x, y]);
    // A GNOME that cannot say it: as on a screen at 100 %.
    const {display} = global;
    global.display = {};
    P.placeBack(p, [100.4, 592.3, 396, 211]);
    assert.deepEqual(p.cancelButton.get_transformed_position(), [118, 610]);
    global.display = display;
    fake.monitorScale = 1;
});

test('GNOME\'s eye in the password field lights up under the pointer', () => {
    const eyes = [new Icon(), new Icon()];
    P.lightEye({_passwordEntry: {secondary_icon: eyes[0]}, _entry: {secondary_icon: eyes[1]}});
    assert.deepEqual(eyes.map(e => e.track_hover), [true, true]);
    P.lightEye({_passwordEntry: {secondary_icon: eyes[0]}, _entry: {secondary_icon: eyes[1]}}, false);
    assert.deepEqual(eyes.map(e => e.track_hover), [false, false], 'as GNOME has them');
    P.lightEye(null, false);
    P.lightEye({_entry: {secondary_icon: null}});
    P.lightEye({});
});

test('GNOME\'s on-screen keyboard: where it begins, with each step it takes, on the primary screen only', () => {
    fake = makeGreeter();
    const l = fake.layoutManager;
    const box = l.keyboardBox;
    delete l.keyboardBox;
    assert.equal(P.keyboardTop(), null, 'a GNOME without its box');
    P.watchKeyboard({on: () => assert.fail('nothing to follow')}, () => {});
    l.keyboardBox = box;
    let steps = 0;
    const signals = {on: (o, s, fn) => o.connect(s, fn)};
    P.watchKeyboard(signals, () => steps++);
    assert.equal(P.keyboardTop(), null, 'none made yet');
    const keys = new Actor({name: 'keyboard', height: 360});
    box.add_child(keys);
    box.show();
    assert.deepEqual([P.keyboardTop(), steps], [null, 1], 'about to come');
    for (const up of [100, 360]) {
        keys.translation_y = -up;
        keys.emit('notify::translation-y');
        assert.equal(P.keyboardTop(), 1080 - up);
    }
    assert.equal(steps, 3);
    l.keyboardIndex = 1;
    assert.equal(P.keyboardTop(), null, 'on another screen');
    l.keyboardIndex = 0;
    box.hide();
    assert.deepEqual([P.keyboardTop(), steps], [null, 4]);
});

test('a widget GNOME has never laid out has no frame, and is not asked for one', () => {
    fake = makeGreeter();
    const a = shown(new Actor({name: 'new', x: 10, y: 10, width: 100, height: 40}));
    assert.deepEqual(P.frameOf(a), [10, 10, 100, 40]);
    Object.defineProperty(a, 'allocation', {value: {x1: Infinity, y1: Infinity, x2: -Infinity, y2: -Infinity}});
    a.get_transformed_extents = () => assert.fail('newer GNOMEs write a warning');
    assert.equal(P.frameOf(a), null);
});

// ---- a question of GNOME's ----
/** What stands behind GNOME's questions, with every strength it was told of. before(fake): what was there already. */
function behind(part = null, before = null) {
    fake = makeGreeter();
    const told = [], listening = [];
    const p = part ?? shown(new Actor({name: 'part', opacity: 255}));
    const signals = {on: (o, s, fn) => listening.push([o, o.connect(s, fn)])};
    const aside = new P.Aside(p, {actor: p, signals, safe: fn => fn(), changed: () => told.push(aside.k)});
    before?.(fake);
    aside.start();
    const frame = (n = 1) => {
        for (let i = 0; i < n; i++) {
            fake.now = (fake.now ?? 0) + 16000;
            fake.timeouts.run(16);
        }
    };
    return {part: p, aside, told, frame, group: fake.layoutManager.modalDialogGroup, listening};
}

test('all that is behind a question of GNOME\'s makes way for it, and is back as it closes', () => {
    const {part, aside, told, frame, group} = behind();
    assert.ok(group.has_style_class_name('fedora-glass-alone'), 'the stylesheet makes the question a pane of glass');
    const q = new fake.ModalDialog();
    assert.deepEqual([aside.k, told.length], [1, 0], 'one that is not open');
    q.open();
    assert.equal(told.length, 0, 'nothing before the first frame');
    frame(4);
    assert.ok(told.every((k, i) => k < (told[i - 1] ?? 1)) && told.length === 4, 'less and less of it');
    frame(4);
    assert.deepEqual([aside.k, part.get_opacity_override(), part.opacity], [0, 0, 255], 'GNOME\'s own opacity stays');
    assert.equal(fake.timeouts.list.size, 0);
    // Answered with yes: GNOME fades the box and keeps the screen as it is until the PC is off.
    q.state = 4;
    frame(20);
    assert.equal(aside.k, 0, 'nothing comes back');
    q.close();
    frame(13);
    assert.deepEqual([aside.k, part.get_opacity_override()], [1, -1]);
    assert.ok(part.redraws > 0);
    assert.equal(fake.timeouts.list.size, 0);
});

test('a second question before the first is gone: it all stays away', () => {
    const {aside, frame} = behind();
    const [a, b] = [new fake.ModalDialog(), new fake.ModalDialog()];
    a.open();
    frame(8);
    b.open();
    a.close();
    frame(20);
    assert.equal(aside.k, 0);
    // Taken away without having been closed.
    b.destroy();
    frame(20);
    assert.equal(aside.k, 1);
    // Something else in GNOME's group is no question.
    fake.layoutManager.modalDialogGroup.add_child(new Actor());
    frame(20);
    assert.equal(aside.k, 1);
});

test('GNOME fades its part while a question is open: painted as strongly as both say', () => {
    const {part, aside, frame} = behind();
    new fake.ModalDialog().open();
    frame(3);
    const {k} = aside;
    part.opacity = 100;
    aside.paint();
    assert.equal(part.get_opacity_override(), Math.round(100 * k));
});

test('the screen locks behind an open question: the clock and the password field stay', () => {
    // GNOME hides an administrator's question until the unlock. It stays open meanwhile.
    let q = null;
    const lockBehind = seen => f => {
        q = new f.ModalDialog();
        q.open();
        q.visible = seen;
        f.grabbed = f.uiGroup;      // the lock screen has the keys now
    };
    const hidden = behind(null, lockBehind(false));
    hidden.frame(20);
    assert.deepEqual([hidden.aside.k, hidden.part.get_opacity_override()], [1, -1], 'nothing made way for it');
    assert.ok(hidden.group.has_style_class_name('fedora-glass-alone'));
    // One of the lock screen's own still has the screen alone.
    const own = new fake.ModalDialog();
    own.open();
    hidden.frame(20);
    assert.equal(hidden.aside.k, 0);
    own.close();
    hidden.frame(20);
    assert.equal(hidden.aside.k, 1);
    // Unlocked: it is seen again, over what slides away, and is no see-through pane.
    q.visible = true;
    hidden.frame(20);
    assert.deepEqual([hidden.aside.k, hidden.group.has_style_class_name('fedora-glass-alone')], [1, false]);

    // Any other question stays in front of the lock screen, which has the keys: nearly solid.
    const front = behind(null, lockBehind(true));
    front.frame(20);
    assert.deepEqual([front.aside.k, front.group.has_style_class_name('fedora-glass-alone')], [1, false]);
    q.close();
    assert.ok(front.group.has_style_class_name('fedora-glass-alone'));

    // A screen plugged in while a question of the lock screen's own is open: built again behind it.
    const again = behind(null, f => new f.ModalDialog().open());
    again.frame(20);
    assert.equal(again.aside.k, 0);
});

test('nothing happens to GNOME\'s part before the start, and the end undoes a start that failed', () => {
    fake = makeGreeter();
    fake.stSettings.enable_animations = false;
    const part = shown(new Actor({name: 'part', opacity: 255}));
    const aside = new P.Aside(part, {actor: part, signals: {on() {}}, safe: fn => fn(), changed: () => {
        throw new Error('on purpose');
    }});
    new fake.ModalDialog().open();
    assert.deepEqual([aside.k, part.get_opacity_override()], [1, -1]);
    assert.throws(() => aside.start(), /on purpose/);
    assert.equal(part.get_opacity_override(), 0);
    aside.end();
    assert.deepEqual([part.get_opacity_override(), fake.layoutManager.modalDialogGroup.has_style_class_name('fedora-glass-alone')], [-1, false]);
    fake.stSettings.enable_animations = true;
});

test('with animations off a question has the screen at once', () => {
    const {part, aside} = behind();
    fake.stSettings.enable_animations = false;
    const q = new fake.ModalDialog();
    q.open();
    assert.deepEqual([aside.k, part.get_opacity_override(), fake.timeouts.list.size], [0, 0, 0]);
    q.close();
    assert.deepEqual([aside.k, part.get_opacity_override(), fake.timeouts.list.size], [1, -1, 0]);
    fake.stSettings.enable_animations = true;
});

test('the end of it: GNOME\'s part and its group as they were, whatever is open', () => {
    const {part, aside, told, frame, group} = behind();
    new fake.ModalDialog().open();
    frame(2);
    aside.end();
    assert.deepEqual([aside.k, part.get_opacity_override(), group.has_style_class_name('fedora-glass-alone')], [1, -1, false]);
    assert.equal(fake.timeouts.list.size, 0);
    const n = told.length;
    new fake.ModalDialog().open();
    frame(20);
    assert.equal(told.length, n, 'it follows nothing any more');
    // GNOME has taken its part away: not touched again.
    const gone = behind();
    new fake.ModalDialog().open();
    gone.frame(8);
    gone.part.set_opacity_override = () => assert.fail('the part is destroyed');
    gone.aside.end(true);
});

test('a GNOME that cannot paint a part more faintly: all stays, and its questions stay nearly solid', () => {
    const {aside, frame, group, listening} = behind({opacity: 255});
    new fake.ModalDialog().open();
    frame(20);
    aside.paint();
    aside.end();
    assert.deepEqual([aside.k, listening.length, group.has_style_class_name('fedora-glass-alone')], [1, 0, false]);
});

test('whoever asks hears of each place the card takes, and that it has none any more', () => {
    fake = makeGreeter();
    const heard = [];
    const move = new P.CardMove({place() {}}, {local: (x, y) => [x, y], safe: fn => fn(),
        moved: (rect, onItsWay) => heard.push([rect?.join() ?? null, onItsWay])});
    move.set([0, 0, 396, 100]);
    move.go([0, 0, 396, 200]);
    for (let i = 0; i < 10; i++) {
        fake.now = (fake.now ?? 0) + 16000;
        fake.timeouts.run(16);
    }
    move.forget();
    assert.deepEqual(heard[0], ['0,0,396,100', false]);
    assert.ok(heard.length > 5 && heard.slice(1, -2).every(([, onItsWay]) => onItsWay));
    assert.deepEqual(heard.slice(-2), [['0,0,396,200', false], [null, false]]);
});

// ---- GNOME's menus ----
/** solidMenus over a clock in the middle. opens: the places of the menus that are there before. */
function menus(...opens) {
    fake = makeGreeter();
    const clock = shown(new Actor({name: 'clock', x: 760, y: 200, width: 400, height: 120}));
    const there = opens.map(at => new fake.PopupMenu(at));
    const left = [];
    const signals = {on: (o, s, fn) => left.push([o, o.connect(s, fn)])};
    const end = P.solidMenus({signals, safe: fn => fn(), middle: () => [null, P.boxOf(clock)]});
    return {there, clock, end, clear: () => left.forEach(([o, id]) => o.disconnect(id))};
}
const isSolid = m => m.box.has_style_class_name(SOLID);
const OVER = {x: 1100, y: 40, width: 400, height: 90}, BESIDE = {x: 1500, y: 40, width: 400, height: 300};

test('a menu that opens over the middle of the screen is solid in its first frame, one beside it is not', () => {
    const {there: [over, beside], end} = menus(OVER, BESIDE);
    over.open();
    beside.open();
    fake.laters.run();
    assert.deepEqual([isSolid(over), isSolid(beside)], [true, false], 'it is still above the clock, but it can grow');
    end();
    assert.deepEqual([over.box.style_class, beside.box.style_class], ['popup-menu-content', 'popup-menu-content']);
});

test('a menu that closes stays as it is while it fades, and is looked at again the next time', () => {
    const {there: [m], clock} = menus(OVER);
    m.open();
    fake.laters.run();
    m.close();
    clock.hide();
    fake.laters.run();
    assert.ok(isSolid(m));
    m.open();
    fake.laters.run();
    assert.equal(isSolid(m), false, 'nothing is under it now');
});

test('GNOME\'s on-screen keyboard comes and goes under an open menu', () => {
    const {there: [m]} = menus(BESIDE);
    const box = fake.layoutManager.keyboardBox, keys = new Actor({name: 'keyboard', height: 360});
    box.add_child(keys);
    m.open();
    fake.laters.run();
    assert.equal(isSolid(m), false);
    box.show();
    keys.translation_y = -100;
    keys.emit('notify::translation-y');
    fake.laters.run();
    assert.ok(isSolid(m), 'its keys would shine through');
    box.hide();
    fake.laters.run();
    assert.equal(isSolid(m), false);
});

test('menus GNOME makes later are looked at too (a new password field\'s, the keyboard\'s), other actors never', () => {
    const {end} = menus();
    fake.uiGroup.add_child(new Actor({name: 'no menu'}));
    const m = new fake.PopupMenu(OVER);
    m.open();
    fake.laters.run();
    assert.ok(isSolid(m));
    // It goes with its password field: not touched again, neither open nor at the end.
    m.box.destroy();
    m.box.remove_style_class_name = m.box.get_allocation_box = () => assert.fail('GNOME took it away');
    fake.layoutManager.keyboardBox.show();
    fake.laters.run();
    end();
});

test('the end of it: no menu is looked at any more, not even one that opened just now', () => {
    const {there: [m], end, clear} = menus(OVER);
    m.open();
    clear();
    end();
    fake.laters.run();
    assert.equal(isSolid(m), false);
    m.open();
    fake.laters.run();
    assert.equal(isSolid(m), false);
});
