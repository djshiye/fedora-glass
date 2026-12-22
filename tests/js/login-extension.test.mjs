// The login screen add-on as a whole (extension.js with login.js and health.js) on a fake
// greeter: what it draws and where, what the health note says, and that every way out
// (disable, an error, high contrast, a broken look.json, GNOME taking the dialog away)
// leaves GNOME's own login screen exactly as it was.
import assert from 'node:assert/strict';
import {test} from 'node:test';

import {CARD_FOOT, CARD_PAD, PORTRAIT, SHADE_IN, UNDER_CHIPS, UNDER_DATE, promptSize} from '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/locklook.js';
import {BOOT, CSS_PATH, LOOK, LOOK_PATH, NOTE_PATH, PICTURE_PATH, RUN_PATH, TOKEN, makeGreeter, note, ours,
    registerStubs} from './login-fake.mjs';

makeGreeter();
registerStubs();
const {default: FedoraGlassLogin} =
    await import('../../fedoraglass/data/login-extension/fedora-glass-login@djshiye.github.io/extension.js');
// Loaded once here, so extension.js's own import('./login.js') only has to be answered.
const LOGIN_JS = '../../fedoraglass/data/login-extension/fedora-glass-login@djshiye.github.io/login.js';
const {LoginGlass} = await import(LOGIN_JS);

// The login screen's clock ticks on the minute, by the real time of day. The tests get a
// fixed time of day, well away from the minute's end: run in the last second of a minute,
// that tick was a 1000 ms timer, and "the wait is over" below took it for the card's wait.
const RealDate = Date;
const NOW = new RealDate(2026, 0, 9, 9, 41, 10).getTime();
let now = NOW;     // the time of day the PC's clock says (a test that lets time jump sets it back)
globalThis.Date = class extends RealDate {
    constructor(...a) { super(...(a.length ? a : [now])); }
    static now() { return now; }
};

const logged = [];
console.error = (...a) => logged.push(a.join(' '));
console.warn = (...a) => logged.push(a.join(' '));

// Lets extension.js's import('./login.js') land and the fakes' 0 ms callbacks run, however
// busy the machine is: a fixed 30 ms wait lost that race on a busy test machine. The loader
// answers on its own thread, in the order it is asked, so an import asked for after the
// add-on's comes back after it. Then a few turns of the timer queue: in each, whatever a
// fake asked for earlier runs before us.
const settle = async () => {
    await import(LOGIN_JS);
    for (let i = 0; i < 8; i++)
        await new Promise(r => setTimeout(r, 0));
};

/** A greeter with the add-on started on it. */
async function started(opts = {}) {
    const fake = makeGreeter(opts);
    logged.length = 0;
    const group = fake.screenShield._lockDialogGroup;
    const before = {kids: group.get_children(), handlers: group.handlerCount()};
    const ext = new FedoraGlassLogin({uuid: 'fedora-glass-login@djshiye.github.io'});
    ext.enable();
    await settle();
    return {fake, ext, group, before};
}

const layer = group => group.get_children().find(a => a.name === 'fedora-glass-login') ?? null;
const smallClock = fake => fake.panel.statusArea.dateMenu.container;

// On the 1920 x 1080 screen with GNOME 51.0: the user's picture begins 480 px down (where
// GNOME's prompt has it), and the card begins at the picture's middle. What GNOME shows is
// 247 px tall (promptSize): the card around the prompt ends CARD_FOOT under the field, as wide
// as GNOME's prompt (400 px).
const TOP = 480;
const PROMPT_CARD = [760, TOP + PORTRAIT / 2, 400, promptSize(1).content + CARD_FOOT - PORTRAIT / 2];
// With one user the row is dressed like the prompt: 203 px of picture and name, "Not
// listed?" (31 px) 4 px under it, and 18 px of card under that line of text.
const ONE_USER_CARD = [760, TOP + PORTRAIT / 2, 400, 203 + 4 + 31 + 18 - PORTRAIT / 2];

function assertPlain(fake, group, before) {
    // By their names: printing whole actors, each with the tree it is in, takes all of a machine's memory.
    assert.deepEqual(ours().map(a => a.name), [], 'nothing of ours is left');
    const kids = before.kids.filter(k => !k.destroyed);
    assert.ok(group.get_children().length === kids.length && group.get_children().every((k, i) => k === kids[i]),
        'what is GNOME\'s is still there, and nothing else');
    assert.deepEqual(fake.themeContext.theme.sheets, [], 'no stylesheet of ours');
    assert.ok(!fake.fs.has(CSS_PATH), 'the stylesheet file is gone');
    assert.equal(smallClock(fake).visible, true, 'the panel\'s small clock shows');
}

test('it draws at the very bottom of the lock dialog group, takes no input, and says ok 2 s later', async () => {
    const {fake, ext, group} = await started();
    const L = layer(group);
    assert.ok(L);
    assert.equal(group.get_children().indexOf(L), 0, 'under GNOME\'s login dialog');
    assert.equal(group.get_children()[1].name, 'LoginDialog');
    for (const a of ours())
        assert.ok(!a.reactive && !a.can_focus, `${a.name} takes no input`);
    assert.equal(ours().filter(a => a.name === 'fedora-glass-login-sheet').length, 1, 'one sheet per screen');
    assert.equal(fake.bgManagers.size, 1, 'the picture: one background per screen');
    assert.deepEqual(fake.themeContext.theme.sheets, [CSS_PATH]);
    assert.ok(fake.fs.get(CSS_PATH).text.includes('.login-dialog'));
    assert.equal(smallClock(fake).visible, false, 'the big clock replaces the small one');
    const msg = ours().find(a => a.name === 'fedora-glass-login-message');
    assert.equal(msg.text, 'Hello');
    assert.equal(msg.clutter_text.use_markup, false, 'the message is plain text');
    assert.equal(note().phase, 'starting');
    fake.timeouts.run(1999);
    assert.equal(note().phase, 'starting');
    fake.timeouts.run(2000);
    assert.deepEqual(note(), {v: 1, token: TOKEN, boot: BOOT, phase: 'ok', verified: ''});
    assert.deepEqual(logged, []);
    ext.disable();
});

test('one card: around the user list, then around the prompt, and it waits while GNOME brings the prompt', async () => {
    const {fake, ext} = await started();
    const d = fake.screenShield._dialog, prompt = d._authPrompt;
    const card = ours().find(a => a.name === 'fedora-glass-login-card');
    const placed = [];
    card.place = (...a) => placed.push(a[7] ?? a.slice(0, 4));   // moving: its shape in the pane
    const settleCard = () => {
        fake.laters.run();
        fake.now = (fake.now ?? 0) + 300000;
        fake.timeouts.run(16);
    };
    // The picture has loaded: the layer came up softly, with the card around the user list.
    const L = ours().find(a => a.name === 'fedora-glass-login');
    assert.deepEqual([L.opacity, L.eased.duration], [255, 400]);
    d._userList.emit('notify::allocation');
    fake.laters.run();
    assert.equal(card.visible, true, 'a card with the user list');
    assert.deepEqual(placed.at(-1), ONE_USER_CARD);
    assert.equal(card.opacity, 255);

    // A user is chosen: GNOME hides the list, asks GDM, and only then shows the prompt.
    d._userSelectionBox.hide();
    fake.laters.run();
    assert.equal(card.visible, true, 'the card waits where it is');
    assert.deepEqual(placed.at(-1), ONE_USER_CARD);
    prompt.opacity = 0;     // GNOME fades it in from nothing
    prompt.show();
    fake.laters.run();
    assert.deepEqual([card.visible, placed.at(-1)], [true, ONE_USER_CARD], 'nothing of the prompt is seen yet: still waiting');
    prompt.opacity = 40;
    prompt.emit('notify::opacity');
    fake.laters.run();
    assert.deepEqual([card.visible, card.opacity], [true, 255], 'it stood already: it only changes its shape');
    assert.ok([...fake.timeouts.list.values()].every(t => t.ms !== 1000), 'the wait is over');
    fake.now = (fake.now ?? 0) + 125000;
    fake.timeouts.run(16);
    const half = placed.at(-1)[3];
    assert.ok(half > ONE_USER_CARD[3] && half < PROMPT_CARD[3], `on its way: ${half}`);
    settleCard();
    assert.deepEqual(placed.at(-1), PROMPT_CARD);

    // Back to the list: to its shape again.
    prompt.hide();
    d._userSelectionBox.show();
    settleCard();
    assert.deepEqual([card.visible, placed.at(-1)], [true, ONE_USER_CARD]);

    // Nothing comes after the list went (a login by other means): the card goes after a second.
    d._userSelectionBox.hide();
    fake.laters.run();
    assert.equal(card.visible, true);
    fake.timeouts.run(999);
    fake.laters.run();
    assert.equal(card.visible, true);
    fake.timeouts.run(1000);
    fake.laters.run();
    assert.equal(card.visible, false);

    // A prompt coming from nothing: no card while nothing of it is seen, then the card
    // comes up with it.
    prompt.opacity = 0;
    prompt.show();
    fake.laters.run();
    assert.equal(card.visible, false);
    prompt.opacity = 128;
    prompt.emit('notify::opacity');
    fake.laters.run();
    assert.deepEqual([card.visible, card.opacity, placed.at(-1)], [true, 128, PROMPT_CARD]);
    prompt.opacity = 255;
    prompt.emit('notify::opacity');
    fake.laters.run();
    assert.equal(card.opacity, 255);

    // A prompt that stays in its place but is not seen any more: no empty card is left
    // standing, it goes after the same second.
    prompt.opacity = 0;
    prompt.emit('notify::opacity');
    fake.laters.run();
    assert.equal(card.visible, true);
    fake.timeouts.run(1000);
    fake.laters.run();
    assert.equal(card.visible, false, 'no card around nothing');
    ext.disable();
    assert.equal(fake.timeouts.list.size, 0, 'no timer left');
});

test('a user is picked: the card sets off at once, in step with the screen, and does not wait for GDM', async () => {
    const {fake, ext} = await started();
    const d = fake.screenShield._dialog, prompt = d._authPrompt;
    const card = ours().find(a => a.name === 'fedora-glass-login-card');
    const placed = [];
    card.place = (...a) => placed.push({pane: a.slice(0, 4).join(), shape: a[7] ?? a.slice(0, 4)});
    const frame = ms => {
        fake.now = (fake.now ?? 0) + ms * 1000;
        fake.timeouts.run(16);
        fake.laters.run();
    };
    d._userList.emit('notify::allocation');
    fake.laters.run();
    const list = placed.at(-1).shape;
    placed.length = 0;
    fake.pickUser();
    fake.laters.run();
    for (let i = 0; i < 12; i++)
        frame(8);
    assert.equal(placed.length, 12, 'one step for each frame');
    assert.equal(new Set(placed.map(p => p.pane)).size, 1, 'one pane all the way: the backdrop is copied once');
    assert.ok(placed.every((p, i) => p.shape[3] > (placed[i - 1]?.shape ?? list)[3]), 'growing with every step');
    frame(300);
    const there = placed.at(-1).shape;
    assert.deepEqual(there, PROMPT_CARD, 'where the prompt will stand');

    // GNOME brings the avatar first, the field when GDM asks: the card does not shrink meanwhile.
    prompt._entry.hide?.();
    prompt.opacity = 40;
    prompt.show();
    fake.laters.run();
    frame(300);
    assert.deepEqual(placed.at(-1).shape, PROMPT_CARD, 'no shrinking');
    // No prompt after all: no empty card is left standing.
    prompt.hide();
    fake.timeouts.run(3000);
    fake.laters.run();
    if (card.visible) {
        fake.timeouts.run(1000);
        fake.laters.run();
    }
    assert.equal(card.visible, false);
    ext.disable();
    assert.equal(fake.timeouts.list.size, 0, 'no timer left');
});

test('a card that waits is let go of with everything else', async () => {
    const {fake, ext} = await started();
    fake.laters.run();
    fake.screenShield._dialog._userSelectionBox.hide();
    fake.laters.run();
    assert.ok([...fake.timeouts.list.values()].some(t => t.ms === 1000), 'it waits');
    ext.disable();
    assert.equal(fake.timeouts.list.size, 0);
    assert.deepEqual(ours(), []);
});

test('without the card: no card anywhere, and GNOME\'s prompt still stands in the middle', async () => {
    const {fake, ext} = await started({look: {...LOOK, card: false}});
    fake.laters.run();
    assert.equal(ours().find(a => a.name === 'fedora-glass-login-card'), undefined);
    // GNOME 51.0's fixed top is 275 px above the middle: 480 - 265.
    assert.match(fake.fs.get(CSS_PATH).text, /prompt-layout {[^}]*margin-top: 215px;/);
    ext.disable();
});

test('the room above the prompt is GNOME 51\'s or GNOME 50\'s, and follows scale and large text', async () => {
    const margin = fake => Number(/prompt-layout {[^}]*margin-top: (\d+)px;/.exec(fake.fs.get(CSS_PATH).text)[1]);
    const a = await started();
    assert.equal(margin(a.fake), TOP - (540 - 275), 'GNOME 51: a fixed top');
    // The screen is scaled by 2 from now on: everything is built again with it.
    a.fake.themeContext.scale_factor = 2;
    a.fake.layoutManager.emit('monitors-changed');
    a.fake.laters.run();
    // Everything twice as tall: GNOME's room under the field (119 px of CSS) would end below
    // the screen at 56 % down, so the picture begins at 1080 - 2 * (247 + 119) = 348.
    assert.equal(margin(a.fake), Math.round((348 - (540 - 275)) / 2));
    a.ext.disable();
    const b = await started({gnome50: true});
    assert.equal(margin(b.fake), 2 * (TOP - 540) + 247 + 70, 'GNOME 50: centred');
    b.ext.disable();
    const fake = makeGreeter();
    fake.gsettings['org.gnome.desktop.interface']['text-scaling-factor'] = 1.25;
    const ext = new FedoraGlassLogin({});
    ext.enable();
    await settle();
    // Large Text: what GNOME shows is 265 px tall, its middle 56 % down: 472.
    assert.equal(margin(fake), 472 - (540 - 275));
    ext.disable();
    // Large Text switched on at the login screen itself: everything is built again with
    // it. A change that changes nothing builds nothing.
    const live = makeGreeter();
    const e5 = new FedoraGlassLogin({});
    e5.enable();
    await settle();
    const said = () => [...live.settingsLive].forEach(g => g.emit('changed::text-scaling-factor'));
    const first = layer(live.screenShield._lockDialogGroup);
    said();
    live.laters.run();
    assert.equal(layer(live.screenShield._lockDialogGroup), first, 'the same size: nothing is built again');
    live.gsettings['org.gnome.desktop.interface']['text-scaling-factor'] = 1.25;
    said();
    live.laters.run();
    await settle();
    assert.notEqual(layer(live.screenShield._lockDialogGroup), first);
    assert.equal(margin(live), 472 - (540 - 275));
    e5.disable();
    assert.ok([...live.settingsLive].every(g => g.listeners === 0), 'nobody listens to the settings any more');
    // A short screen (600 px): the picture stands 212 px down (56 % of the screen). The clock
    // (100 px in this fake) fits above it, the owner's message as well does not.
    const low = makeGreeter();
    low.layoutManager.monitors = [{x: 0, y: 0, width: 1920, height: 600}];
    const e3 = new FedoraGlassLogin({});
    e3.enable();
    await settle();
    assert.equal(margin(low), 212 - (300 - 275));
    low.laters.run();
    const top = ours().find(a => a.name === 'fedora-glass-login-top');
    const [clock, , message] = top.get_children();
    assert.deepEqual([top.y, clock.visible, message.visible], [56, true, false], 'the clock stays, the message gives way');
    e3.disable();
    // A taller panel leaves the clock no room there: the prompt stands lower, under it (80 px
    // of panel, 16 px of air, the clock's 100 px, 24 px to the picture and 4 to spare). Without a
    // big clock there is nothing to make room for.
    for (const [name, want] of [['bold', 224], ['gnome', 212]]) {
        const tall = makeGreeter({look: {...LOOK, clock: name}});
        tall.layoutManager.monitors = [{x: 0, y: 0, width: 1920, height: 600}];
        tall.layoutManager.panelBox = {height: 80};
        const e4 = new FedoraGlassLogin({});
        e4.enable();
        await settle();
        assert.equal(margin(tall), want - (300 - 275), name);
        e4.disable();
    }
    // A greeter without that setting: the usual text size.
    const bare = makeGreeter();
    delete bare.gsettings['org.gnome.desktop.interface']['text-scaling-factor'];
    const e2 = new FedoraGlassLogin({});
    e2.enable();
    await settle();
    assert.equal(margin(bare), TOP - (540 - 275));
    e2.disable();
});

test('the clock stands in the middle of the room above the picture, and gives way to a long user list', async () => {
    // Rows placed by hand here: a list that reaches higher than GNOME's layout could be lowered.
    const {fake, ext} = await started({layout: false});
    const d = fake.screenShield._dialog;
    fake.users(2);
    const top = ours().find(a => a.name === 'fedora-glass-login-top');
    const [clock, , message] = top.get_children();   // the clock, the battery row (no battery here), the message
    fake.laters.run();
    // The picture begins 480 px down. The clock and the message (100 px each in this fake)
    // stand in the middle of those 480 px.
    assert.deepEqual([top.x, top.y], [760, 140]);
    assert.deepEqual([clock.visible, message.visible], [true, true]);
    assert.equal(top.eased, undefined, 'placed at once, not moved');
    // With the prompt up it stays exactly there.
    d._userSelectionBox.hide();
    d._authPrompt.show();
    fake.laters.run();
    assert.deepEqual([top.x, top.y], [760, 140]);
    d._authPrompt.hide();
    d._userSelectionBox.show();
    const [row] = d._userList._box.get_children();
    const listAt = y => {
        row.y = d._userList.y = y;
        d._userList.emit('notify::allocation');
        fake.laters.run();
    };
    // A longer list begins higher (its card at 300 - 16): the clock moves up softly...
    listAt(300);
    assert.deepEqual([top.y, top.eased], [48, {duration: 200, y: 48}], 'right under the panel');
    assert.deepEqual([clock.visible, message.visible], [true, true]);
    // ...a longer one still takes the message's place (the clock alone, in the middle)...
    listAt(280);
    assert.deepEqual([clock.visible, message.visible, top.y], [true, false, 84]);
    assert.equal(smallClock(fake).visible, false);
    // ...and then the clock's: the panel's small clock shows again.
    listAt(150);
    assert.deepEqual([clock.visible, message.visible], [false, false]);
    assert.equal(smallClock(fake).visible, true);
    // It stays away: looked at again and again, it does not come back by itself (the
    // empty block is 0 px wide, and a text asked for its height at no width says 0).
    for (let i = 0; i < 3; i++) {
        top.emit('notify::allocation');
        fake.laters.run();
        assert.deepEqual([clock.visible, message.visible, smallClock(fake).visible], [false, false, true]);
    }
    // Back to a short list: everything again, where it was.
    listAt(500);
    assert.deepEqual([clock.visible, message.visible, top.y], [true, true, 140]);
    assert.equal(smallClock(fake).visible, false);
    ext.disable();
});

test('a long list of users grows downward: one margin above the list, and the clock stays where it is', async () => {
    const {fake, ext, group, before} = await started();
    const d = fake.screenShield._dialog, box = d._userSelectionBox, theme = fake.themeContext.theme;
    const top = ours().find(a => a.name === 'fedora-glass-login-top');
    const card = ours().find(a => a.name === 'fedora-glass-login-card');
    const placed = [];
    card.place = (...a) => placed.push(a[7] ?? a.slice(0, 4));   // moving: its shape in the pane
    const margin = () => fake.fs.get(CSS_PATH).text.match(/user-list-view {[^}]*}/)[0].match(/margin-top: (\d+)px/)?.[1] ?? null;
    const users = n => {
        fake.users(n);
        d._userList.emit('notify::allocation');
        fake.laters.run();
    };
    const [clock, , message] = top.get_children();
    // One user: the dressed row is lowered until its picture is exactly where the prompt's is.
    users(1);
    const picture = () => d._userList._box.get_children()[0]._userWidget._avatar.y;
    assert.equal(picture(), TOP);
    assert.equal(d._authPrompt._userWell.get_child()._avatar.y, TOP, 'the prompt has it there too');
    assert.deepEqual([top.y, placed.at(-1)], [140, ONE_USER_CARD]);
    // Four users: 84 px each, 4 between. In the middle they would begin far above the picture:
    // one margin lowers the list until its card begins where the picture begins.
    const loads = theme.loads;
    users(4);
    assert.equal(d._userList.y, TOP + CARD_PAD);
    assert.equal(margin(), '295');
    assert.deepEqual([theme.loads, theme.sheets.length], [loads + 1, 1], 'the stylesheet again, once, and only one of it');
    // Its card keeps CARD_PAD all round: the rows, "Not listed?" 4 px under them (31 px).
    assert.deepEqual(placed.at(-1), [760, TOP, 400, 4 * 84 + 3 * 4 + 4 + 31 + 2 * CARD_PAD]);
    assert.equal([...fake.timeouts.list.values()].filter(t => t.ms === 16).length, 0, 'in one step, not gliding after the list');
    // The clock and the message stand where they stood with one user.
    assert.deepEqual([top.y, clock.visible, message.visible], [140, true, true]);
    // With the prompt up and back again nothing is asked anew.
    box.hide();
    d._authPrompt.show();
    fake.laters.run();
    d._authPrompt.hide();
    box.show();
    fake.laters.run();
    assert.deepEqual([margin(), theme.loads], ['295', loads + 1]);
    // GNOME's logo under the list: the card keeps 8 px clear of it.
    d._logoBin = new fake.Actor({name: 'logo', x: 936, y: 870, width: 48, height: 48});
    d.add_child(d._logoBin);
    users(4);
    assert.equal(placed.at(-1)[1] + placed.at(-1)[3], 870 - 8);
    d._logoBin.hide();
    users(4);
    assert.equal(margin(), '295');
    // A banner: GNOME lays the list out together with it, so it is left alone.
    d._bannerView = new fake.Actor({name: 'banner'});
    d.add_child(d._bannerView);
    users(4);
    assert.equal(margin(), null);
    d._bannerView.hide();
    users(4);
    assert.equal(margin(), '295');
    // A list too long to begin there goes as far down as it still ends on the screen, above
    // GNOME's 4em of room under it.
    users(6);
    assert.equal(d._notListedButton.y + d._notListedButton.height, 1080 - 59);
    // Should the list ever keep asking for another place, that ends: 8 times, until a row
    // comes or goes. (GNOME's layout stands still here, the list asks for the test.)
    users(2);
    fake.relayout = null;
    const before2 = theme.loads;
    for (let i = 0; i < 12; i++) {
        box.prefH = 207 + 118 + (i % 2 ? 0 : 400) + d._userList.margin_top;
        d._userList.emit('notify::allocation');
        fake.laters.run();
    }
    assert.ok(theme.loads - before2 <= 8, `no more than 8 times: ${theme.loads - before2}`);
    assert.ok(theme.loads - before2 >= 7, `it did try: ${theme.loads - before2}`);
    assert.deepEqual(logged, []);
    ext.disable();
    assertPlain(fake, group, before);
});

test('the user list and its card have their place in the first frame they show in: one person or several', async () => {
    for (const n of [1, 5]) {
        const {fake, ext} = await started();
        const d = fake.screenShield._dialog, list = d._userList;
        const card = ours().find(a => a.name === 'fedora-glass-login-card');
        const placed = [];
        card.place = (...a) => placed.push(a[7] ?? a.slice(0, 4));
        const stands = () => ({list: list.y, picture: list._box.get_children()[0]._userWidget._avatar.y, card: placed.at(-1)});
        fake.laters.run();
        placed.length = 0;
        // GNOME brings the rows in one step, and has yet to lay them out as we look.
        fake.users(n, {due: true});
        const drawn = [];
        for (let i = 0; i < 6; i++) {
            fake.laters.frame();
            drawn.push(stands());
        }
        const [first] = drawn;
        assert.equal(n === 1 ? first.picture : first.list, n === 1 ? TOP : TOP + CARD_PAD);
        assert.equal(first.card[1] + first.card[3], list.y + list.height + 4 + 31 + (n === 1 ? 18 : CARD_PAD), 'the card goes around it');
        for (const later of drawn)
            assert.deepEqual(later, first, 'it stands from the first frame on');
        assert.deepEqual(logged, []);
        ext.disable();
    }
});

test('what GNOME shows under the field never ends below the screen: the prompt gets GNOME\'s own place back', async () => {
    const {fake, ext} = await started();
    const d = fake.screenShield._dialog, prompt = d._authPrompt;
    const css = () => fake.fs.get(CSS_PATH).text;
    const loads = () => fake.themeContext.theme.loads;
    d._userSelectionBox.hide();
    prompt.show();
    fake.laters.run();
    assert.match(css(), /prompt-layout {[^}]*margin-top: 215px;/, 'it fits: where we put it');
    const before = loads();
    // Before GNOME has laid the prompt out again it says how tall it would like to be,
    // the room above it included: that does not count.
    prompt.needsLayout = true;
    prompt.height = 1500;
    prompt.emit('notify::allocation');
    fake.laters.run();
    assert.match(css(), /prompt-layout {[^}]*margin-top: 215px;/, 'not laid out yet: nothing is decided');
    prompt.needsLayout = false;
    prompt.height = 300;
    prompt.emit('notify::allocation');
    fake.laters.run();
    assert.equal(loads(), before);
    // A long list of ways to log in: the prompt would now end 8 px or less above the
    // screen's bottom (1080 px), or below it.
    prompt.height = 1073 - prompt.y;
    prompt.emit('notify::allocation');
    fake.laters.run();
    const ourRoom = () => /prompt-layout {[^}]*margin-top/.test(css());
    assert.ok(!ourRoom(), 'no room of ours above the prompt any more: GNOME\'s own place');
    assert.deepEqual(fake.themeContext.theme.sheets, [CSS_PATH], 'the stylesheet is loaded once');
    assert.equal(loads(), before + 1);
    // It stays so, however the prompt changes afterwards: no going back and forth.
    prompt.height = 300;
    prompt.emit('notify::allocation');
    fake.laters.run();
    prompt.height = 2000;
    prompt.emit('notify::allocation');
    fake.laters.run();
    assert.ok(!ourRoom());
    // The sheet is also written for the place of the user list: only the prompt's room counts.
    assert.equal(loads(), before + 1, 'given back once');
    assert.equal(note().phase, 'starting', 'and no failure');
    // A new screen: everything again, in the middle again.
    prompt.height = 180;
    fake.layoutManager.emit('monitors-changed');
    fake.laters.run();
    await settle();
    assert.match(css(), /prompt-layout {[^}]*margin-top: 215px;/);
    ext.disable();
});

test('disable takes away every actor, signal, stylesheet and timer, and gives the small clock back', async () => {
    const {fake, ext, group, before} = await started();
    const dialog = fake.screenShield._dialog;
    const dialogHandlers = dialog.handlerCount();
    ext.disable();
    assertPlain(fake, group, before);
    assert.equal(group.handlerCount(), before.handlers);
    assert.ok(dialog.handlerCount() < dialogHandlers);
    assert.equal(dialog.handlerCount(), 0, 'nothing of ours listens to the dialog');
    assert.equal(fake.stSettings.handlerCount(), 0);
    assert.equal(fake.layoutManager.handlerCount(), 0);
    assert.equal(fake.themeContext.handlerCount(), 0);
    assert.equal(fake.bgManagers.size, 0);
    assert.equal(fake.timeouts.list.size, 0, 'no timer left');
    assert.equal(note().phase, 'ok', 'switched off on purpose before 2 s: no crash');
});

test('the last start with this look never finished: safe, nothing drawn, and safe again', async () => {
    const {fake, ext, group, before} = await started({note: {v: 1, token: TOKEN, boot: BOOT, phase: 'starting', verified: ''}});
    assertPlain(fake, group, before);
    assert.equal(note().phase, 'safe');
    ext.disable();
    ext.enable();
    await settle();
    assertPlain(fake, group, before);
    assert.equal(note().phase, 'safe', 'disable does not turn safe into ok');
    ext.disable();
    // A new look (another token) is tried again.
    const {fake: f2, ext: e2, group: g2} = await started({note: {v: 1, token: 'f'.repeat(32), boot: BOOT, phase: 'starting', verified: ''}});
    assert.ok(layer(g2));
    e2.disable();
    assert.ok(f2);
});

test('a broken look.json: error, nothing drawn, GNOME\'s login screen untouched', async () => {
    for (const look of [{...LOOK, blur: 500}, {...LOOK, accent: '#3584e4; } * { color: red'}, {...LOOK, extra: 1},
        'not json', {...LOOK, token: 'nope'}, {...LOOK, fit: 'tiled'}]) {
        const {fake, ext, group, before} = await started({look});
        assertPlain(fake, group, before);
        assert.equal(note().phase, 'error', JSON.stringify(look));
        assert.ok(logged.some(l => l.includes('no glass on the login screen')), 'the log says why');
        ext.disable();
        assert.equal(note().phase, 'error');
    }
});

test('GNOME makes its login dialog after the add-on starts: it waits, then draws', async () => {
    const {fake, ext, group} = await started({dialog: false});
    assert.equal(layer(group), null);
    assert.equal(note().phase, 'starting');
    fake.makeDialog();
    fake.laters.run();
    assert.ok(layer(group));
    assert.equal(group.get_children().indexOf(layer(group)), 0);
    await settle();     // the picture loads, the glass shows
    fake.timeouts.run(2000);
    assert.equal(note().phase, 'ok');
    fake.timeouts.run(30000);
    assert.equal(note().phase, 'ok', 'the wait for the dialog ended with it');
    ext.disable();
});

test('no login dialog within 30 s, or one not built as expected: error and nothing drawn', async () => {
    const a = await started({dialog: false});
    a.fake.timeouts.run(30000);
    assertPlain(a.fake, a.group, a.before);
    assert.equal(note().phase, 'error');
    a.ext.disable();

    const fake = makeGreeter({dialog: false});
    const d = fake.makeDialog();
    d._authPrompt = null;
    const group = fake.screenShield._lockDialogGroup;
    const before = {kids: group.get_children()};
    const ext = new FedoraGlassLogin({});
    ext.enable();
    await settle();
    assertPlain(fake, group, before);
    assert.equal(note().phase, 'error');
    ext.disable();
});

test('a failure while building or later takes everything away and says error', async () => {
    const fake = makeGreeter();
    fake.glassFails = true;
    const group = fake.screenShield._lockDialogGroup;
    const before = {kids: group.get_children()};
    const ext = new FedoraGlassLogin({});
    ext.enable();
    await settle();
    assertPlain(fake, group, before);
    assert.equal(note().phase, 'error');
    ext.disable();

    // Later: a screen added while the glass cannot be made.
    const b = await started();
    b.fake.timeouts.run(2000);
    assert.equal(note().phase, 'ok');
    b.fake.glassFails = true;
    b.fake.layoutManager.emit('monitors-changed');
    b.fake.laters.run();
    assertPlain(b.fake, b.group, b.before);
    assert.equal(note().phase, 'error');
    assert.equal(b.fake.layoutManager.handlerCount(), 0);
    b.ext.disable();
});

test('a screen added: a sheet on each', async () => {
    const {fake, ext} = await started();
    fake.layoutManager.monitors.push({x: 1920, y: 0, width: 1920, height: 1080});
    fake.layoutManager.emit('monitors-changed');
    fake.laters.run();
    assert.equal(ours().filter(a => a.name === 'fedora-glass-login-sheet').length, 2);
    assert.equal(ours().filter(a => a.name === 'fedora-glass-login').length, 1, 'still one layer');
    assert.equal(fake.bgManagers.size, 2);
    ext.disable();
});

test('GNOME fading its login dialog (somebody logged in, or the login screen coming up): the card and the clock go with it, the glass stays', async () => {
    const {fake, ext, group} = await started();
    const d = fake.screenShield._dialog, prompt = d._authPrompt;
    fake.laters.run();
    const L = layer(group);
    const card = ours().find(a => a.name === 'fedora-glass-login-card');
    const top = ours().find(a => a.name === 'fedora-glass-login-top');
    assert.deepEqual([card.visible, card.opacity, top.opacity, L.opacity], [true, 255, 255, 255]);
    // Logged in: GNOME takes its dialog to nothing before it starts the session.
    for (const o of [128, 0]) {
        d.opacity = o;
        d.emit('notify::opacity');
        assert.deepEqual([card.opacity, top.opacity], [o, o], 'at once, in the same frame');
        fake.laters.run();
        assert.deepEqual([card.opacity, top.opacity], [o, o], 'and it stays so after the next layout');
    }
    assert.equal(L.opacity, 255, 'the frosted picture stays until the desktop comes');
    assert.ok(sheets().every(s => s.visible && s.opacity === 255));
    // The session did not start: GNOME brings its dialog back, and ours comes with it.
    d.opacity = 255;
    d.emit('notify::opacity');
    assert.deepEqual([card.opacity, top.opacity], [255, 255]);
    // A prompt GNOME is still fading in, inside a dialog at half: both count.
    d._userSelectionBox.hide();
    prompt.opacity = 0;
    prompt.show();
    fake.laters.run();
    fake.timeouts.run(1000);
    fake.laters.run();
    assert.equal(card.visible, false);
    prompt.opacity = 128;
    prompt.emit('notify::opacity');
    d.opacity = 128;
    d.emit('notify::opacity');
    fake.laters.run();
    assert.deepEqual([card.visible, card.opacity], [true, 64]);
    ext.disable();
    assert.deepEqual([d.opacity, d.handlerCount()], [128, 0], 'GNOME\'s dialog is only watched, never changed');
});

test('a successful password check is written down; the phase stays', async () => {
    const {fake, ext} = await started();
    fake.timeouts.run(2000);
    fake.screenShield._dialog._authPrompt._userVerifier.emit('verification-complete');
    assert.deepEqual(note(), {v: 1, token: TOKEN, boot: BOOT, phase: 'ok', verified: TOKEN});
    ext.disable();
    assert.equal(note().verified, TOKEN);
});

test('high contrast: nothing of ours, followed live both ways', async () => {
    const {fake, ext, group, before} = await started();
    fake.stSettings.high_contrast = true;
    fake.stSettings.emit('notify::high-contrast');
    fake.laters.run();
    assertPlain(fake, group, before);
    fake.stSettings.high_contrast = false;
    fake.stSettings.emit('notify::high-contrast');
    fake.laters.run();
    assert.ok(layer(group));
    assert.deepEqual(fake.themeContext.theme.sheets, [CSS_PATH]);
    ext.disable();
    const hc = await started({highContrast: true});
    assertPlain(hc.fake, hc.group, hc.before);
    hc.fake.timeouts.run(2000);
    assert.equal(note().phase, 'ok', 'drawing nothing on purpose is no failure');
    // A login on GNOME's own login screen says nothing about the glass: the trial goes on.
    hc.fake.screenShield._dialog._authPrompt._userVerifier.emit('verification-complete');
    assert.equal(note().verified, '', 'no glass was shown: not a login through the glass');
    hc.ext.disable();
});

test('high contrast switched on before the glass first shows: the start still finishes', async () => {
    const fake = makeGreeter();
    fake.bgNeverLoads = true;
    const ext = new FedoraGlassLogin({});
    ext.enable();
    await settle();
    assert.equal(note().phase, 'starting');
    fake.stSettings.high_contrast = true;
    fake.stSettings.emit('notify::high-contrast');
    fake.laters.run();
    assert.equal(layer(fake.screenShield._lockDialogGroup), null);
    fake.timeouts.advance(1999);
    assert.equal(note().phase, 'starting');
    fake.timeouts.advance(1);
    assert.equal(note().phase, 'ok', 'drawing nothing on purpose is no failure, whenever it began');
    ext.disable();
});

test('a login before the glass is up does not count as a login through the glass', async () => {
    const fake = makeGreeter();
    fake.bgNeverLoads = true;
    const ext = new FedoraGlassLogin({});
    ext.enable();
    await settle();
    const verifier = fake.screenShield._dialog._authPrompt._userVerifier;
    verifier.emit('verification-complete');
    assert.equal(note().verified, '', 'nothing of the glass was seen yet');
    for (const m of fake.bgManagers)
        m.emit('loaded');
    verifier.emit('verification-complete');
    assert.equal(note().verified, TOKEN, 'with the glass up it counts');
    ext.disable();
});

test('a theme reload gets our stylesheet once, never twice', async () => {
    const {fake, ext} = await started();
    const theme = {...fake.themeContext.theme, sheets: [CSS_PATH]};
    fake.themeContext.theme = theme;
    fake.themeContext.emit('changed');
    assert.deepEqual(theme.sheets, [CSS_PATH]);
    const fresh = {...fake.themeContext.theme, sheets: []};
    fake.themeContext.theme = fresh;
    fake.themeContext.emit('changed');
    assert.deepEqual(fresh.sheets, [CSS_PATH]);
    ext.disable();
    assert.deepEqual(fresh.sheets, []);
});

test('GNOME taking its login dialog or the whole group away leaves nothing behind and no error', async () => {
    const a = await started();
    a.fake.screenShield._dialog.destroy();
    assert.deepEqual(ours(), []);
    assert.deepEqual(a.fake.themeContext.theme.sheets, []);
    assert.notEqual(note().phase, 'error');
    a.ext.disable();

    // GNOME Shell shutting down: the stage goes, our layer first (it is the bottom child).
    const b = await started();
    b.fake.timeouts.run(2000);
    globalThis.global.emitShell('shutdown');
    b.group.get_parent().destroy();
    assert.deepEqual(ours(), []);
    assert.equal(b.fake.bgManagers.size, 0);
    assert.equal(note().phase, 'ok', 'a clean stop is no crash');
    assert.deepEqual(logged, []);
    b.ext.disable();
});

test('a slow start that lands after disable draws nothing', async () => {
    const fake = makeGreeter();
    const ext = new FedoraGlassLogin({});
    ext.enable();
    ext.disable();
    await settle();
    assert.deepEqual(ours(), []);
    assert.equal(fake.themeContext.theme.sheets.length, 0);
    assert.ok(fake.fs.has(LOOK_PATH));
});

test('no look.json at all (switched off): nothing drawn, nothing written, nothing logged as a problem', async () => {
    const {fake, ext, group, before} = await started({look: null, note: {v: 1, token: TOKEN, boot: BOOT, phase: 'ok', verified: ''}});
    assertPlain(fake, group, before);
    assert.deepEqual(note(), {v: 1, token: TOKEN, boot: BOOT, phase: 'ok', verified: ''}, 'the old note is left as it was');
    assert.ok(!fake.fs.has(RUN_PATH));
    assert.deepEqual(fake.writes, []);
    assert.deepEqual(logged, []);
    globalThis.global.emitShell('shutdown');
    ext.disable();
    assert.deepEqual(fake.writes, []);
});

const sheets = () => ours().filter(a => a.name === 'fedora-glass-login-sheet');

test('no glass before the picture has loaded; not loaded in time: the glow instead, and still ok', async () => {
    const fake = makeGreeter();
    fake.bgNeverLoads = true;
    logged.length = 0;
    const ext = new FedoraGlassLogin({});
    ext.enable();
    await settle();
    assert.equal(sheets().length, 1);
    assert.ok(sheets().every(s => !s.visible), 'the sheet waits for the picture');
    // Nothing of ours is seen yet, the big clock neither: the panel's small one stays.
    fake.laters.run();
    assert.equal(layer(fake.screenShield._lockDialogGroup).opacity, 0);
    assert.equal(smallClock(fake).visible, true, 'a clock at every moment');
    fake.screenShield._dialog._userSelectionBox.hide();
    fake.screenShield._dialog._authPrompt.show();
    fake.laters.run();
    assert.equal(ours().find(a => a.name === 'fedora-glass-login-card').visible, false, 'no card on no glass');
    // Built, but nothing of it has been painted yet: the start has not finished. Going
    // down now, or as the glass first shows, leaves "starting" (no glass the next time).
    fake.timeouts.advance(3999);
    assert.equal(note().phase, 'starting', 'not ok before any glass was shown');
    fake.timeouts.advance(1);
    fake.laters.run();
    await settle();
    assert.equal(fake.bgManagers.size, 0, 'the glow needs no picture');
    assert.ok(sheets().length === 1 && sheets().every(s => s.visible), 'the glow shows');
    assert.equal(layer(fake.screenShield._lockDialogGroup).opacity, 255);
    assert.equal(smallClock(fake).visible, false, 'the big clock is up: the small one goes');
    assert.ok(logged.some(l => l.includes('did not load within')));
    fake.timeouts.advance(1999);
    assert.equal(note().phase, 'starting', 'the 2 s count from when the glass showed');
    fake.timeouts.advance(1);
    assert.equal(note().phase, 'ok', 'a picture that will not load is no failure of the add-on');
    ext.disable();
});

test('a start that goes down as the glass first shows never finished: no glass the next time', async () => {
    // The picture takes 3 s. GNOME Shell goes down the moment the glass is first painted.
    const fake = makeGreeter();
    fake.bgNeverLoads = true;
    const ext = new FedoraGlassLogin({});
    ext.enable();
    await settle();
    fake.timeouts.advance(3000);
    for (const m of fake.bgManagers)
        m.emit('loaded');
    assert.ok(sheets().every(s => s.visible), 'the glass shows');
    fake.timeouts.advance(500);
    assert.equal(note().phase, 'starting');
    // Killed here: no shutdown, no disable. The next start with the same note draws nothing.
    const fs = new Map(fake.fs);
    const next = makeGreeter();
    next.fs.clear();
    for (const [k, v] of fs) next.fs.set(k, v);
    const again = new FedoraGlassLogin({});
    again.enable();
    await settle();
    assert.deepEqual(ours(), [], 'nothing is drawn after a start that never finished');
    assert.equal(note().phase, 'safe');
    again.disable();
});

test('a picture that does not decode: the glow at once', async () => {
    const fake = makeGreeter();
    fake.fs.set(PICTURE_PATH, {text: '\xff\xd8\xff garbage'});
    logged.length = 0;
    const ext = new FedoraGlassLogin({});
    ext.enable();
    await settle();
    fake.laters.run();
    await settle();
    assert.equal(fake.bgManagers.size, 0);
    assert.ok(sheets().every(s => s.visible));
    assert.ok(logged.some(l => l.includes('does not decode')));
    ext.disable();
    // The greeter's own picture is not judged by us (GNOME may read formats we cannot).
    const sys = makeGreeter({look: {...LOOK, picture: 'system'}});
    sys.fs.set(PICTURE_PATH, {text: 'a format only GNOME reads'});
    const es = new FedoraGlassLogin({});
    es.enable();
    await settle();
    assert.equal(sys.bgManagers.size, 1);
    assert.ok(sheets().every(s => s.visible));
    es.disable();
    // A picture that loads shows the sheet as soon as it has.
    const ok = await started();
    assert.ok(sheets().every(s => s.visible));
    assert.equal(ok.fake.bgManagers.size, 1);
    ok.ext.disable();
});

test('two screens: each sheet sees its own picture mirrored over the seam, unless it is spanned', async () => {
    const fake = makeGreeter();
    fake.layoutManager.monitors = [{x: 0, y: 0, width: 960, height: 1080}, {x: 960, y: 0, width: 960, height: 1080}];
    const ext = new FedoraGlassLogin({});
    ext.enable();
    await settle();
    const sources = ours().filter(a => a.name === 'fedora-glass-login-source');
    assert.equal(sources.length, 2);
    const [left, right] = sources.map(s => s.get_children()).sort((a, b) => a[0].get_clip()[0] - b[0].get_clip()[0]);
    // The left screen: itself, and its right edge mirrored over x = 960.
    assert.deepEqual(left.map(c => [c.x, c.scale_x ?? 1, c.get_clip()]),
        [[0, 1, [0, 0, 960, 1080]], [1920, -1, [832, 0, 128, 1080]]]);
    assert.deepEqual(right.map(c => [c.x, c.scale_x ?? 1, c.get_clip()]),
        [[0, 1, [960, 0, 960, 1080]], [1920, -1, [960, 0, 128, 1080]]]);
    ext.disable();

    const f2 = makeGreeter();
    f2.layoutManager.monitors = [{x: 0, y: 0, width: 960, height: 1080}, {x: 960, y: 0, width: 960, height: 1080}];
    f2.gsettings['org.gnome.desktop.background']['picture-options'] = 'spanned';
    const e2 = new FedoraGlassLogin({});
    e2.enable();
    await settle();
    assert.equal(ours().filter(a => a.name === 'fedora-glass-login-source').length, 0, 'spanned: the picture as it is');
    assert.equal(sheets().length, 2);
    e2.disable();
});

test('the card hugs what the prompt shows, and grows smoothly with a message', async () => {
    const {fake, ext} = await started();
    const d = fake.screenShield._dialog, prompt = d._authPrompt;
    const card = ours().find(a => a.name === 'fedora-glass-login-card');
    const placed = [];
    card.place = (...a) => placed.push(a[7] ?? a.slice(0, 4));   // moving: its shape in the pane
    fake.laters.run();
    d._userSelectionBox.hide();
    prompt.show();
    fake.laters.run();
    fake.now = 300000;      // from the user list's shape to the prompt's
    fake.timeouts.run(16);
    assert.deepEqual(placed.at(-1), PROMPT_CARD);
    // The message begins at the field's bottom (480 + 247) with 10 px of air; its words are
    // 20 px tall here, and a line of text has CARD_FOOT_TEXT (24 px) of card under it.
    const withMessage = [760, PROMPT_CARD[1], 400, TOP + 247 + 10 + 20 + 24 - PROMPT_CARD[1]];
    prompt._message.text = 'Sorry, that didn’t work. Please try again.';
    fake.laters.run();
    assert.ok(fake.timeouts.list.size > 0, 'it eases');
    fake.now = 380000;
    fake.timeouts.run(16);
    const mid = placed.at(-1)[3];
    assert.ok(mid > PROMPT_CARD[3] && mid < withMessage[3], `half way: ${mid}`);
    fake.now = 500000;
    fake.timeouts.run(16);
    assert.deepEqual(placed.at(-1), withMessage);
    prompt._message.text = '';
    fake.laters.run();
    fake.now = 700000;
    fake.timeouts.run(16);
    assert.deepEqual(placed.at(-1), PROMPT_CARD);
    // Animations off (GNOME's own setting): there in one step, no timer.
    fake.stSettings.enable_animations = false;
    prompt._message.text = 'Caps Lock is on.';
    const before = fake.timeouts.list.size;
    fake.laters.run();
    assert.deepEqual(placed.at(-1), withMessage);
    assert.equal(fake.timeouts.list.size, before);
    ext.disable();
});

test('the message stands under the date as on the lock screen: closer when the battery is between them', async () => {
    const {ext} = await started();
    const glass = ext._glass;
    const margin = a => Number(a.style.match(/margin-top: (\d+)px/)[1]);
    const charge = present => {
        const p = {IsPresent: present, Percentage: 80, Type: 2, State: 2};
        glass._battery = {get_cached_property: n => ({unpack: () => p[n]})};
        glass._syncBattery();
    };
    assert.deepEqual([margin(glass._batteryRow), margin(glass._message)], [UNDER_DATE, UNDER_DATE]);
    charge(true);
    assert.equal(margin(glass._message), UNDER_CHIPS);
    charge(false);
    assert.equal(margin(glass._message), UNDER_DATE);
    ext.disable();
    assert.deepEqual(logged, []);
});

test('after the PC wakes from sleep the big clock shows the new time at once, as GNOME\'s own clocks do', async () => {
    const {fake, ext, group, before} = await started();
    const time = ext._glass._time, date = ext._glass._date;
    assert.equal(time.text, '09:41');
    const [wall] = fake.wallClocks;
    assert.equal(fake.wallClocks.length, 1, 'GNOME\'s wall clock, one');
    assert.equal(wall.listeners, 1);
    const ticks = () => [...fake.timeouts.list.values()].filter(t => t.ms > 2000).length;
    assert.equal(ticks(), 1, 'its own timer to the next minute too');
    // Asleep for 8 hours: GLib's timers stand still meanwhile, so none is due on waking;
    // GNOME's wall clock says the time has changed.
    now = NOW + 8 * 3600 * 1000;
    let dates = 0;
    date.connect('notify::text', () => dates++);
    wall.emit('notify::clock');
    assert.equal(time.text, '17:41', 'the new time at once');
    assert.equal(dates, 1, 'and the date again');
    assert.equal(ticks(), 1, 'one timer to the next minute, never two');
    wall.emit('notify::clock');
    assert.equal(ticks(), 1);
    // Built again (a screen added): the old wall clock is let go of, the new build has its own.
    fake.layoutManager.emit('monitors-changed');
    fake.laters.run();
    await settle();
    assert.deepEqual([wall.disposed, wall.listeners], [true, 0]);
    assert.equal(fake.wallClocks.length, 2);
    assert.equal(fake.wallClocks[1].listeners, 1);
    assert.equal(ticks(), 1);
    ext.disable();
    now = NOW;
    assert.ok(fake.wallClocks.every(w => w.disposed && w.listeners === 0), 'nothing listens to it any more');
    assert.equal(fake.timeouts.list.size, 0, 'no timer left');
    assertPlain(fake, group, before);
});

test('crash loops later than 2 s: two unclean ends in a row in one boot give safe; a clean end resets', async () => {
    let fs = null;
    // One run of the login screen: killed (no shutdown, no disable) or ended cleanly.
    const run = async (end, opts = {}) => {
        const fake = makeGreeter(opts);
        if (fs) {
            fake.fs.clear();
            for (const [k, v] of fs) fake.fs.set(k, v);
        }
        const ext = new FedoraGlassLogin({});
        ext.enable();
        await settle();
        fake.timeouts.run(2000);
        const drawn = ours().length > 0;
        const phase = note().phase;
        if (end === 'verified')
            fake.screenShield._dialog._authPrompt._userVerifier.emit('verification-complete');
        if (end === 'clean' || end === 'verified')
            globalThis.global.emitShell('shutdown');
        fs = new Map(fake.fs);
        if (end === 'clean')
            ext.disable();   // what a clean stop also does
        return {drawn, phase};
    };
    assert.deepEqual(await run('kill'), {drawn: true, phase: 'ok'});
    assert.deepEqual(await run('kill'), {drawn: true, phase: 'ok'}, 'one bad end is not a loop');
    assert.deepEqual(await run('clean'), {drawn: false, phase: 'safe'}, 'two in a row: safe');
    assert.deepEqual(await run('clean'), {drawn: false, phase: 'safe'}, 'safe sticks for this boot');
    const run_ = JSON.parse(fs.get(RUN_PATH).text);
    assert.equal(fs.get(RUN_PATH).mode, 0o600, 'private to the greeter');
    assert.deepEqual(Object.keys(run_).sort(), ['boot', 'clean', 'token', 'unclean', 'v', 'verified']);
    assert.deepEqual(Object.keys(JSON.parse(fs.get(NOTE_PATH).text)).sort(), ['boot', 'phase', 'token', 'v', 'verified'],
        'health.json keeps its five keys');

    // A clean end between two kills: never a loop. A login that worked: never counts.
    fs = null;
    for (const end of ['kill', 'clean', 'kill', 'verified', 'kill', 'clean'])
        assert.equal((await run(end)).drawn, true, end);
    // A new boot starts the count again.
    fs = null;
    await run('kill');
    await run('kill');
    fs.set('/proc/sys/kernel/random/boot_id', {text: '99999999-8888-7777-6666-555555555555\n'});
    const next = await run('clean');
    assert.equal(next.drawn, true);
});

// ---- the only user's row, the stand-in, the fades, the shadow and the Back button ----

const named = name => ours().find(a => a.name === name) ?? null;
const standIn = () => named('fedora-glass-login-stand-in');
const rows = fake => fake.screenShield._dialog._userList._box.get_children();
const dressed = row => [row.has_style_class_name('fedora-glass-only'), row._userWidget.orientation,
    row._userWidget.has_style_class_name('vertical'), row._userWidget.has_style_class_name('horizontal'), row._userWidget.x_align];
const DRESSED = [true, 1, true, false, 2];     // upright and centred, as in the prompt
const PLAIN = [false, 0, false, true, 1];      // as GNOME made it

/** A greeter with the glass up and everything looked at. */
async function rested(opts) {
    const g = await started(opts);
    g.fake.laters.run();
    const d = g.fake.screenShield._dialog;
    const prompt = d._authPrompt;
    const show = (opacity = 255) => {
        prompt.opacity = opacity;
        prompt.show();
        prompt.emit('notify::opacity');
        g.fake.laters.run();
    };
    const backToList = () => {
        prompt.hide();
        d._userSelectionBox.show();
        g.fake.laters.run();
    };
    return {...g, d, prompt, show, backToList};
}

test('the only user is shown as the password view shows them, and as GNOME made the row once the add-on goes', async () => {
    const {fake, ext, d, prompt} = await rested();
    const [row] = rows(fake);
    assert.deepEqual(dressed(row), DRESSED);
    const at = a => [a.x, a.y, a.width, a.height];
    assert.deepEqual(at(row._userWidget._avatar), at(prompt._userWell.get_child()._avatar), 'the picture where the prompt has it');
    assert.equal(row._userWidget._avatar.height, PORTRAIT);
    ext.disable();
    assert.deepEqual(dressed(row), PLAIN);
    assert.equal(d._userList._box.get_children()[0], row, 'GNOME\'s own row, never another');
});

test('a second user, high contrast or a failure turns the only user\'s row back', async () => {
    const a = await rested();
    const [first] = rows(a.fake);
    a.fake.addUser('ada');
    a.fake.laters.run();
    assert.deepEqual(rows(a.fake).map(dressed), [PLAIN, PLAIN]);
    assert.equal(standIn(), null, 'no stand-in for one of several before their prompt shows');
    rows(a.fake)[1].destroy();
    a.fake.screenShield._dialog._userList._items.delete('ada');
    a.fake.screenShield._dialog._userList.emit('notify::allocation');
    a.fake.laters.run();
    assert.deepEqual(dressed(first), DRESSED, 'alone again');
    a.fake.stSettings.high_contrast = true;
    a.fake.stSettings.emit('notify::high-contrast');
    a.fake.laters.run();
    assert.deepEqual(dressed(first), PLAIN);
    a.ext.disable();

    const b = await rested();
    b.fake.glassFails = true;
    b.fake.layoutManager.emit('monitors-changed');
    b.fake.laters.run();
    assert.deepEqual(dressed(rows(b.fake)[0]), PLAIN);
    assertPlain(b.fake, b.group, b.before);
    b.ext.disable();
});

test('without the card the only user keeps GNOME\'s row', async () => {
    const {fake, ext} = await rested({look: {...LOOK, card: false}});
    assert.deepEqual(dressed(rows(fake)[0]), PLAIN);
    assert.equal(standIn(), null);
    ext.disable();
});

test('a picture of the only user waits ready while the login screen rests, too faint to see', async () => {
    const {fake, ext, group, d} = await rested();
    const stand = standIn(), [row] = rows(fake);
    assert.ok(stand, 'made before anyone picks');
    assert.equal(stand.opacity, 1);
    assert.equal(stand.get_parent(), layer(group), 'ours, under all of GNOME\'s');
    assert.ok(!stand.reactive);
    const w = stand.get_first_child(), avatar = row._userWidget._avatar;
    assert.equal(w._user, row.user);
    assert.equal(w.orientation, 1);
    // Centred on the row's picture, its top at the picture's.
    assert.deepEqual([stand.x + w.get_preferred_width(-1)[1] / 2, stand.y], [avatar.x + avatar.width / 2, avatar.y]);
    d._userList.emit('notify::allocation');
    fake.laters.run();
    assert.equal(standIn(), stand, 'made once');
    ext.disable();
});

test('picking the only user: their picture stands in until GNOME\'s own is fully there, then fades', async () => {
    const {fake, ext, show} = await rested();
    const stand = standIn();
    fake.animate = true;
    fake.pickUser();
    fake.laters.run();
    assert.equal(stand.opacity, 255, 'at once');
    for (const opacity of [0, 120]) {
        show(opacity);
        assert.deepEqual([stand.opacity, stand.get_transition('opacity')], [255, null], `prompt at ${opacity}: it stays`);
    }
    show(255);
    assert.equal(stand.get_transition('opacity').get_duration(), 150);
    stand.finishEases();
    assert.equal(stand.opacity, 0);
    ext.disable();
});

test('the stand-in goes when no prompt comes, and waits ready again when the list is back', async () => {
    const {fake, ext, d} = await rested();
    const stand = standIn();
    fake.pickUser();
    fake.laters.run();
    fake.timeouts.run(2999);
    fake.laters.run();
    assert.equal(stand.opacity, 255, 'GDM may still be asking');
    fake.timeouts.run(3000);
    fake.laters.run();
    assert.equal(stand.opacity, 0);
    d._userSelectionBox.show();
    fake.laters.run();
    assert.equal(stand.opacity, 1);
    ext.disable();
});

test('the same name at rest, in the stand-in and in the prompt: the one GNOME shows, also the login name', async () => {
    const {fake, ext, d} = await rested();
    const names = () => ['_realNameLabel', '_userNameLabel'].map(k => standIn().get_first_child()._label[k].text);
    assert.deepEqual(names(), ['Dino', 'Dino']);
    // A full name that has no room: GNOME shows the login name, and so does the stand-in.
    const label = rows(fake)[0]._userWidget._label;
    label._currentLabel = label._userNameLabel;
    d._userList.emit('notify::allocation');
    fake.laters.run();
    assert.deepEqual(names(), ['dino', 'dino']);
    ext.disable();
});

test('with several users the stand-in is made while the prompt shows, for the way back', async () => {
    const {fake, ext, d, prompt, show} = await rested();
    fake.users(2);
    fake.laters.run();
    assert.equal(standIn(), null);
    fake.pickUser();
    show(128);
    assert.equal(standIn(), null, 'not while GNOME still fades its picture in');
    show(255);
    const w = standIn().get_first_child(), shown = prompt._userWell.get_child();
    assert.deepEqual([standIn().opacity, w._user, w._label._realNameLabel.text], [1, shown._user, shown._label._currentLabel.text]);
    assert.deepEqual([standIn().x + w.get_preferred_width(-1)[1] / 2, standIn().y],
        [shown._avatar.x + shown._avatar.width / 2, shown._avatar.y]);
    assert.ok(d._userSelectionBox.visible === false);
    ext.disable();
});

test('back to the list: the picture and the name of the prompt GNOME took away fade out, and the field\'s shape', async () => {
    const {fake, ext, prompt, show, backToList} = await rested();
    fake.users(2);
    fake.laters.run();
    fake.pickUser();
    show();
    const stand = standIn(), entry = prompt._entry;
    fake.animate = true;
    backToList();
    assert.equal(stand.opacity, 255, 'what stood there a moment ago');
    assert.equal(stand.get_transition('opacity').get_duration(), 120);
    const field = named('fedora-glass-login-field');
    assert.deepEqual([field.x, field.y, field.get_first_child().width, field.get_first_child().height],
        [entry.x, entry.y, entry.width, entry.height]);
    assert.equal(field.get_transition('opacity').get_duration(), 120);
    assert.ok(!field.reactive && !field.get_first_child().reactive);
    stand.finishEases();
    field.finishEases();
    assert.ok(stand.destroyed && field.destroyed, 'nothing of it is left');
    ext.disable();
});

test('back to the only user: only the field\'s shape fades; their picture stands where it stood', async () => {
    const {fake, ext, show, backToList} = await rested();
    fake.pickUser();
    show();
    const stand = standIn();
    fake.animate = true;
    backToList();
    assert.equal(stand.opacity, 1);
    assert.ok(named('fedora-glass-login-field'));
    ext.disable();
    assert.deepEqual(ours(), []);
});

test('back to the list: it comes in after a short wait, once the card has made room for it', async () => {
    const {fake, ext, d, show, backToList} = await rested();
    fake.users(2);
    fake.laters.run();
    assert.equal(d._userSelectionBox.eased, undefined, 'not when the login screen comes up');
    fake.pickUser();
    show();
    fake.animate = true;
    backToList();
    const coming = d._userSelectionBox.get_transition('opacity');
    assert.deepEqual([d._userSelectionBox.opacity, coming.delay, coming.get_duration()], [0, 90, 160]);
    d._userSelectionBox.finishEases();
    assert.equal(d._userSelectionBox.opacity, 255);
    ext.disable();

    // Of an only user just "Not listed?" comes in: their picture does not move.
    const one = await rested();
    one.fake.pickUser();
    one.show();
    one.fake.animate = true;
    one.backToList();
    assert.equal(one.d._userSelectionBox.opacity, 255);
    assert.deepEqual([one.d._notListedButton.opacity, one.d._notListedButton.get_transition('opacity').delay], [0, 90]);
    one.ext.disable();
});

test('taken down while the list comes in: everything of GNOME\'s is fully there', async () => {
    for (const users of [1, 2]) {
        const {fake, ext, d, group, before, show, backToList} = await rested();
        fake.users(users);
        fake.laters.run();
        fake.pickUser();
        show();
        fake.animate = true;
        backToList();
        ext.disable();
        for (const a of [d._userSelectionBox, d._notListedButton])
            assert.deepEqual([a.opacity, a.get_transition('opacity')], [255, null], `${users}: ${a.name}`);
        assertPlain(fake, group, before);
    }
});

test('GNOME\'s fades of the password field and of its picture of the list run in half their time, once', async () => {
    const {fake, ext, d, prompt, show} = await rested();
    fake.animate = true;
    const picture = fake.pickUser();
    const above = fake.uiGroup.get_children();
    assert.notEqual(above.at(-1), picture, 'GNOME\'s veils stay above it');
    prompt._entryArea.opacity = 0;
    prompt._entryArea.ease({opacity: 255, duration: 500});
    show(0);
    const times = () => [prompt._entryArea, picture].map(a => a.get_transition('opacity').get_duration());
    assert.deepEqual(times(), [250, 125]);
    d._userList.emit('notify::allocation');
    prompt.emit('notify::allocation');
    fake.laters.run();
    assert.deepEqual(times(), [250, 125], 'never halved again');
    ext.disable();
});

test('the picture\'s shadow is our own, between the card and GNOME\'s dialog', async () => {
    const {fake, ext, group, d, prompt, show} = await rested();
    const shade = named('fedora-glass-login-shade'), card = named('fedora-glass-login-card');
    const kids = layer(group).get_children();
    assert.ok(kids.indexOf(shade) > kids.indexOf(card), 'above the card');
    assert.ok(group.get_children().indexOf(layer(group)) < group.get_children().indexOf(d), 'under GNOME\'s dialog');
    const avatar = rows(fake)[0]._userWidget._avatar;
    assert.deepEqual([shade.opacity, shade.x, shade.y], [255, avatar.x + SHADE_IN, avatar.y + SHADE_IN]);
    // Standing in, it stays whole while GNOME's prompt fades in.
    fake.animate = true;
    fake.pickUser();
    show(40);
    assert.equal(shade.opacity, 255);
    d.opacity = 128;
    d.emit('notify::opacity');
    assert.equal(shade.opacity, 128);
    ext.disable();
});

test('the shadow goes with the prompt\'s picture, fades with the dialog, and is gone without a picture', async () => {
    const {fake, ext, d, prompt, show} = await rested();
    fake.users(2);
    fake.laters.run();
    const shade = named('fedora-glass-login-shade');
    assert.equal(shade.opacity, 0, 'no big picture over a list of small ones');
    fake.pickUser();
    show(100);
    assert.equal(shade.opacity, 100);
    d.opacity = 128;
    d.emit('notify::opacity');
    assert.equal(shade.opacity, Math.round(100 * 128 / 255));
    d.opacity = 255;
    // A login in the browser hides the picture.
    prompt._userWell.get_child()._avatar.hide();
    prompt.emit('notify::allocation');
    fake.laters.run();
    assert.equal(shade.opacity, 0);
    ext.disable();
});

test('no answer from GDM to the user picked: the card stands ready for 3 s, then goes', async () => {
    const {fake, ext} = await rested();
    const card = named('fedora-glass-login-card');
    fake.users(2);
    fake.laters.run();
    fake.pickUser();
    fake.laters.run();
    fake.timeouts.run(2999);
    fake.laters.run();
    assert.equal(card.visible, true);
    fake.timeouts.run(3000);
    fake.laters.run();
    assert.equal(card.visible, false);
    ext.disable();
    assert.equal(fake.timeouts.list.size, 0);
});

test('GNOME\'s Back button stands in the card\'s corner, and where GNOME put it once the add-on goes', async () => {
    const {fake, ext, prompt, show} = await rested();
    const back = prompt.cancelButton;
    fake.pickUser();
    show();
    const [x, y] = back.get_transformed_position();
    // 18 px from the card's edges: its disc and the card's corner share a middle.
    assert.deepEqual([x, y], [PROMPT_CARD[0] + 18, PROMPT_CARD[1] + 18]);
    prompt.emit('notify::allocation');
    fake.laters.run();
    assert.deepEqual(back.get_transformed_position(), [x, y], 'moved once, not again and again');
    ext.disable();
    assert.deepEqual([back.translation_x, back.translation_y], [0, 0]);
});

test('around a list of several people the card keeps its room on all sides', async () => {
    const {fake, ext, d} = await rested();
    const card = named('fedora-glass-login-card');
    const placed = [];
    card.place = (...a) => placed.push(a[7] ?? a.slice(0, 4));
    fake.users(3);
    fake.laters.run();
    fake.now = (fake.now ?? 0) + 300000;
    fake.timeouts.run(16);
    const list = d._userList, link = d._notListedButton;
    assert.deepEqual(placed.at(-1), [list.x, list.y - CARD_PAD, list.width, link.y + link.height + CARD_PAD - list.y + CARD_PAD]);
    ext.disable();
});

// ---- questions, the list on its card, the marks for the keyboard ----

/** n frames of 16 ms go by, for what moves with the screen. */
function frames(fake, n) {
    for (let i = 0; i < n; i++) {
        fake.now = (fake.now ?? 0) + 16000;
        fake.timeouts.run(16);
    }
}

test('GNOME\'s power off question stands on the sky alone: the clock, the card and GNOME\'s dialog make way', async () => {
    const {fake, ext, group, d, before} = await rested();
    const parts = ['fedora-glass-login-top', 'fedora-glass-login-card', 'fedora-glass-login-shade'].map(named);
    const strengths = () => parts.map(a => a.opacity);
    assert.deepEqual(strengths(), [255, 255, 255]);
    const q = new fake.ModalDialog();
    q.open();
    frames(fake, 3);
    assert.ok(strengths().every(o => o > 0 && o < 255), 'on their way');
    frames(fake, 8);
    assert.deepEqual([...strengths(), d.get_opacity_override(), d.opacity], [0, 0, 0, 0, 255],
        'the dialog\'s own opacity is GNOME\'s: it reads it');
    // GNOME fades its dialog meanwhile: that stays away too.
    d.opacity = 100;
    d.emit('notify::opacity');
    assert.deepEqual([...strengths(), d.get_opacity_override()], [0, 0, 0, 0]);
    d.opacity = 255;
    d.emit('notify::opacity');
    q.close();
    frames(fake, 14);
    assert.deepEqual([...strengths(), d.get_opacity_override()], [255, 255, 255, -1]);
    // Switched off while one is open.
    q.open();
    frames(fake, 9);
    ext.disable();
    assert.deepEqual([d.get_opacity_override(), d.opacity], [-1, 255]);
    assert.equal(fake.layoutManager.modalDialogGroup.has_style_class_name('fedora-glass-alone'), false);
    assertPlain(fake, group, before);
});

test('a list of several people stays on its card while that changes its shape, both ways', async () => {
    const {fake, ext, d, show, backToList} = await rested();
    fake.users(3);
    fake.laters.run();
    frames(fake, 20);
    fake.animate = true;
    const picture = fake.pickUser();
    show();
    const card = named('fedora-glass-login-card');
    let shape = null;
    card.place = (...a) => { shape = a[7]; };
    frames(fake, 4);
    assert.deepEqual(picture.get_clip(), shape.slice(0, 4), 'what stands beside the card is not drawn');
    frames(fake, 20);
    assert.equal(picture.has_clip, false, 'the card is there: whole again');
    picture.destroy();
    backToList();
    frames(fake, 4);
    assert.deepEqual(d._userSelectionBox.get_clip(), shape.slice(0, 4));
    frames(fake, 20);
    assert.equal(d._userSelectionBox.has_clip, false);
    // Switched off on the way: GNOME's list is whole.
    fake.pickUser();
    show();
    frames(fake, 20);
    backToList();
    frames(fake, 3);
    assert.ok(d._userSelectionBox.has_clip);
    ext.disable();
    assert.equal(d._userSelectionBox.has_clip, false);
});

test('the only user\'s picture is never cut: it stands half out of the card', async () => {
    const {fake, ext, d, show, backToList} = await rested();
    fake.pickUser();
    show();
    fake.animate = true;
    frames(fake, 20);
    const card = named('fedora-glass-login-card');
    let shape = null;
    card.place = (...a) => { shape = a[7]; };
    backToList();
    frames(fake, 3);
    const [x, y, w, h] = d._userSelectionBox.get_clip();
    assert.deepEqual([x, y, w, h], [shape[0], shape[1] - PORTRAIT, shape[2], shape[3] + PORTRAIT]);
    ext.disable();
});

test('the row that was picked stays lit while the list fades, and only then', async () => {
    const {fake, ext, show, backToList} = await rested();
    fake.users(2);
    fake.laters.run();
    fake.pickUser();
    const lit = () => rows(fake).map(r => r.has_style_class_name('fedora-glass-picked'));
    assert.deepEqual(lit(), [true, false]);
    show();
    backToList();
    assert.deepEqual(lit(), [false, false]);
    fake.pickUser();
    ext.disable();
    assert.deepEqual(lit(), [false, false]);
    // An only user has no row to light up.
    const one = await rested();
    one.fake.pickUser();
    assert.deepEqual(rows(one.fake).map(r => r.has_style_class_name('fedora-glass-picked')), [false]);
    one.ext.disable();
});

test('the edge around the only user\'s picture is whole screen pixels at every scale, or it is cut flat', async () => {
    for (const k of [1, 1.25, 4 / 3, 1.5, 5 / 3, 1.75, 2]) {
        const {ext} = await rested({monitorScale: k});
        const glow = named('fedora-glass-login-glow'), out = -glow.x - SHADE_IN;
        const px = v => Math.abs(v * k - Math.round(v * k));
        assert.ok(px(out) < 1e-6 && px(glow.width - PORTRAIT) < 1e-6, `${k}: ${out * k} px out`);
        assert.ok(out > 1.5 && out < 2.5 && Math.abs(glow.width - PORTRAIT - 2 * out) < 1e-6, `${k}: about 2 px, on every side`);
        ext.disable();
    }
});

test('the only user\'s picture has a wider edge and a light around it while it has the keyboard or the pointer', async () => {
    const {fake, ext, d, show} = await rested();
    const glow = named('fedora-glass-login-glow'), [row] = rows(fake);
    assert.equal(glow.get_parent(), named('fedora-glass-login-shade'), 'where the picture is, and as strong as it is');
    assert.deepEqual([glow.x, glow.y], [-4, -4], '2 px beyond the picture on every side: the shade is 2 px smaller than it');
    assert.deepEqual([glow.width, glow.height], [PORTRAIT + 4, PORTRAIT + 4]);
    assert.equal(glow.opacity, 0);
    row.grab_key_focus();
    assert.deepEqual([glow.opacity, glow.eased.duration], [255, 120]);
    d._notListedButton.grab_key_focus();
    assert.deepEqual([glow.opacity, glow.eased.duration], [0, 200]);
    row.hover = true;
    row.emit('notify::hover');
    assert.equal(glow.opacity, 255);
    fake.pickUser();
    show();
    assert.equal(glow.opacity, 0, 'the password field has the keyboard now');
    ext.disable();
    assert.equal(row.handlerCount(), 0);

    // Several people: GNOME's own mark on the row, no light.
    const two = await rested();
    two.fake.users(2);
    two.fake.laters.run();
    rows(two.fake)[0].grab_key_focus();
    two.fake.laters.run();
    assert.equal(named('fedora-glass-login-glow').opacity, 0);
    two.ext.disable();
});

test('back to the list: the hint, the eye, the arrow and Back go with the field, and a password is never read', async () => {
    const {fake, ext, prompt, show, backToList} = await rested();
    const put = (parent, p) => {
        const a = new fake.Actor(p);
        parent.add_child(a);
        return a;
    };
    const {x, y} = prompt._entry;
    prompt._entry.hint_text = 'Password';
    prompt._entry.hint_actor = put(prompt._entry, {x: x + 20, y: y + 12, width: 100, height: 20});
    prompt._entry.secondary_icon = put(prompt._entry, {x: x + 220, y: y + 4, width: 36, height: 36, icon_name: 'view-reveal-symbolic'});
    prompt._nextButton = put(prompt._entryArea, {x: x + 260, y: y + 4, width: 36, height: 36, icon_name: 'go-next-symbolic'});
    prompt.cancelButton.icon_name = 'go-previous-symbolic';
    for (const k of ['text', 'clutter_text'])
        Object.defineProperty(prompt._entry, k, {get: () => assert.fail('what was typed is nobody\'s business')});
    fake.pickUser();
    show();
    const at = [prompt._entry.hint_actor, prompt._entry.secondary_icon, prompt._nextButton, prompt.cancelButton]
        .map(a => a.get_transformed_position());
    fake.animate = true;
    backToList();
    const field = named('fedora-glass-login-field');
    const [entry, arrow, back] = field.get_children(), [hint, eye] = entry.get_children();
    assert.deepEqual([hint, eye, arrow, back].map(a => [field.x + a.x, field.y + a.y]), at, 'each where it stood');
    assert.deepEqual([hint.text, eye.icon_name, arrow.icon_name, back.icon_name],
        ['Password', 'view-reveal-symbolic', 'go-next-symbolic', 'go-previous-symbolic']);
    assert.ok(!field.all().some(a => a.reactive || a.can_focus), 'shapes only: nothing to click');
    // Something typed: GNOME hides its hint, and nothing stands in for it.
    field.finishEases();
    prompt._entry.hint_actor.hide();
    fake.pickUser();
    show();
    backToList();
    assert.deepEqual(named('fedora-glass-login-field').get_first_child().get_children().map(a => a.style_class), ['peek-password']);
    ext.disable();
    assert.deepEqual(ours(), []);
});

// ---- found by the review of December 2026 ----

test('an error while the glass makes way for a question: GNOME\'s dialog is there again, at full strength', async () => {
    const {fake, ext, group, d, before} = await rested();
    fake.stSettings.enable_animations = false;
    new fake.ModalDialog().open();
    assert.equal(d.get_opacity_override(), 0);
    // A screen comes while the question is open, and building everything again fails half way.
    const fade = LoginGlass.prototype._fadeWithDialog;
    LoginGlass.prototype._fadeWithDialog = () => {
        throw new Error('on purpose');
    };
    fake.layoutManager.emit('monitors-changed');
    fake.laters.run();
    LoginGlass.prototype._fadeWithDialog = fade;
    assert.equal(d.get_opacity_override(), -1, 'or nobody could see where to log in');
    assert.equal(fake.layoutManager.modalDialogGroup.has_style_class_name('fedora-glass-alone'), false);
    assertPlain(fake, group, before);
    assert.equal(note().phase, 'error');
    fake.stSettings.enable_animations = true;
    ext.disable();
});

test('one part that cannot be taken away keeps nothing else', async () => {
    const {fake, ext, group, d, prompt, before} = await rested();
    prompt._entry.secondary_icon = new fake.Icon();
    const [row] = rows(fake);
    row._userWidget.remove_style_class_name = () => {
        throw new Error('on purpose');
    };
    ext.disable();
    assertPlain(fake, group, before);
    assert.deepEqual([prompt.translation_y, prompt.cancelButton.translation_x, d.get_opacity_override()], [0, 0, -1]);
    assert.ok(logged.some(l => l.includes('while taking the glass away')));
    logged.length = 0;
});

test('logged in without a question: the only user\'s picture goes with GNOME\'s dialog', async () => {
    const {fake, ext, d} = await rested();
    fake.pickUser();
    fake.laters.run();
    const stand = standIn();
    assert.equal(stand.opacity, 255);
    for (const o of [128, 0]) {
        d.opacity = o;
        d.emit('notify::opacity');
        assert.equal(stand.opacity, o, 'not alone on an empty sky');
    }
    ext.disable();
});

test('back to the list after GNOME faded all of it out: nothing flashes up', async () => {
    const {fake, ext, d, show, backToList} = await rested();
    fake.users(2);
    fake.laters.run();
    fake.pickUser();
    show();
    fake.animate = true;
    // Logged in, but the session did not start: the same login screen comes back.
    d.opacity = 0;
    d.emit('notify::opacity');
    backToList();
    assert.deepEqual([standIn().opacity, named('fedora-glass-login-field').opacity], [0, 0]);
    ext.disable();

    // GNOME 51 fades the field's row out once the password was right.
    const b = await rested();
    b.fake.users(2);
    b.fake.laters.run();
    b.fake.pickUser();
    b.show();
    b.prompt._mainBox.opacity = 0;
    b.prompt._mainBox.emit('notify::opacity');
    b.fake.laters.run();
    b.fake.animate = true;
    b.backToList();
    assert.equal(named('fedora-glass-login-field').opacity, 0);
    assert.equal(standIn().opacity, 255, 'the picture was there');
    b.ext.disable();
});

test('picked again and Escape before GDM asks: no field that was never there', async () => {
    const {fake, ext, d, prompt, show, backToList} = await rested();
    fake.pickUser();
    show();
    backToList();
    fake.pickUser();
    fake.laters.run();
    assert.deepEqual([prompt.visible, d._userSelectionBox.visible], [false, false], 'GDM has yet to answer');
    fake.animate = true;
    backToList();
    assert.equal(named('fedora-glass-login-field'), null);
    ext.disable();
});

test('a picked row GNOME takes away with its user is not touched again', async () => {
    const {fake, ext, d, show, backToList} = await rested();
    fake.users(3);
    fake.laters.run();
    fake.pickUser();
    show();
    const [row] = rows(fake);
    assert.ok(row.has_style_class_name('fedora-glass-picked'));
    row.destroy();
    row.remove_style_class_name = () => assert.fail('it is destroyed');
    backToList();
    assert.equal(d._userSelectionBox.visible, true);
    ext.disable();
    assert.deepEqual(logged, []);
});

test('GNOME\'s eye in the field is as GNOME made it once the add-on goes', async () => {
    const fake = makeGreeter();
    const eye = new fake.Icon({track_hover: false});
    fake.screenShield._dialog._authPrompt._entry.secondary_icon = eye;
    const ext = new FedoraGlassLogin({uuid: 'fedora-glass-login@djshiye.github.io'});
    ext.enable();
    await settle();
    fake.laters.run();
    assert.equal(eye.track_hover, true);
    ext.disable();
    assert.equal(eye.track_hover, false);
});

test('GNOME\'s menus over the clock, the list or the card are solid, for as long as the glass is there', async () => {
    const {fake, ext} = await rested();
    const [over, beside] = [new fake.PopupMenu({x: 1000, y: 40, width: 400, height: 300}), new fake.PopupMenu({x: 1500, y: 40, width: 400, height: 300})];
    over.open();
    beside.open();
    fake.laters.run();
    const solid = () => [over, beside].map(m => m.box.has_style_class_name('fedora-glass-solid'));
    assert.deepEqual(solid(), [true, false]);
    ext.disable();
    assert.deepEqual(solid(), [false, false]);
    assert.deepEqual(logged, []);
});

test('the password field goes up with GNOME\'s on-screen keyboard and down again, its card and the clock with it', async () => {
    const {fake, ext, prompt, show, backToList} = await rested();
    const box = fake.layoutManager.keyboardBox;
    const keys = new fake.Actor({name: 'keyboard', height: 360});
    box.add_child(keys);
    fake.pickUser();
    show();
    frames(fake, 30);
    fake.laters.run();
    const card = named('fedora-glass-login-card'), top = named('fedora-glass-login-top');
    const placed = [];
    card.place = (...a) => placed.push(a[7] ?? a.slice(0, 4));
    const clockAt = top.y;
    const rise = up => {
        keys.translation_y = -up;
        keys.emit('notify::translation-y');
        fake.laters.run();
    };
    box.show();
    rise(100);
    const moved = () => prompt.translation_y + 0;      // -0 is 0
    assert.deepEqual([moved(), placed.length], [0, 0], 'still clear of it');
    for (const up of [240, 300, 360]) {
        rise(up);
        const [, y, , h] = placed.at(-1);
        assert.equal(y, PROMPT_CARD[1] + prompt.translation_y, 'the card in the same step');
        assert.ok(y + h <= 1080 - up, `${y} + ${h} above ${1080 - up}`);
    }
    assert.ok(prompt.translation_y < -100 && top.y < clockAt);
    assert.equal(Math.abs(prompt.translation_y) % 4, 0, 'whole pixels at 125 % too');
    rise(0);
    box.hide();
    fake.laters.run();
    assert.deepEqual([moved(), placed.at(-1), top.y], [0, PROMPT_CARD, clockAt]);
    // With it up and gone back to the list, and with the add-on switched off: GNOME's own place.
    box.show();
    rise(360);
    backToList();
    assert.equal(moved(), 0);
    show();
    assert.ok(moved() < 0);
    ext.disable();
    assert.equal(moved(), 0);
});
