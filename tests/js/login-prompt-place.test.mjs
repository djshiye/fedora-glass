// Where the glass login card stands on each GNOME's own layout of the password prompt
// (50, 51.0, 51.1 and 51.2, as the fake greeter lays it out), with GNOME's theme and with a theme
// of someone else's on top: the user's picture a little under the middle of the screen with
// the card from its middle down, and the big clock staying where it is when a user is picked.
//
// What GNOME shows is 247 px tall at the usual text size (the 144 px picture, 14 px, the
// name's 29 px line, 16 px and the 44 px field). Its middle belongs 56 % down the screen, in
// steps of 4 px: the picture's top at 480 of 1080 px, at 520 of 1152.
import assert from 'node:assert/strict';
import {test} from 'node:test';

import {CARD_FOOT, CLOCK_GAP, PORTRAIT} from '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/locklook.js';
import {CSS_PATH, makeGreeter, ours, registerStubs} from './login-fake.mjs';

makeGreeter();
registerStubs();
const {default: FedoraGlassLogin} =
    await import('../../fedoraglass/data/login-extension/fedora-glass-login@djshiye.github.io/extension.js');
const LOGIN_JS = '../../fedoraglass/data/login-extension/fedora-glass-login@djshiye.github.io/login.js';
await import(LOGIN_JS);

// A fixed time of day, well away from the minute's end (see login-extension.test.mjs).
const RealDate = Date;
const NOW = new RealDate(2026, 0, 9, 9, 41, 10).getTime();
globalThis.Date = class extends RealDate {
    constructor(...a) { super(...(a.length ? a : [NOW])); }
    static now() { return NOW; }
};

const logged = [];
console.error = (...a) => logged.push(a.join(' '));
console.warn = (...a) => logged.push(a.join(' '));
// What the add-on says once it has looked at the prompt's place (one line for each build).
const said = [];
console.log = (...a) => said.push(a.join(' '));
const SAID = /^Fedora Glass login: the prompt stands (-?\d+) px down the screen, wanted (-?\d+)(, and does not follow the margin)? \((\d+) px tall, margin (\d+), set again: (\d+), at first: (-?\d+) px off, way: (\w+), screen: (\d+) px, scale: ([\d.]+), text: ([\d.]+)\)$/;
// ...and what it says when it gives the place back to GNOME, with what it had tried (the
// real-boot check reads both).
const OWN_PLACE = /^Fedora Glass login: the prompt has GNOME's own place: with ours it would end below the screen \(margin (\d+), set again: (\d+), at first: (-?\d+ px off|not looked at), screen: (\d+) px\)$/;
/** The one line said about the prompt's place, as numbers. */
const place = () => {
    assert.equal(said.length, 1, `one line about the prompt's place: ${JSON.stringify(said)}`);
    const m = SAID.exec(said[0]);
    assert.ok(m, said[0]);
    return {top: +m[1], wanted: +m[2], follows: !m[3], tall: +m[4], margin: +m[5], again: +m[6], first: +m[7], way: m[8],
        screen: +m[9], scale: +m[10], text: +m[11]};
};

const settle = async () => {
    await import(LOGIN_JS);
    for (let i = 0; i < 8; i++)
        await new Promise(r => setTimeout(r, 0));
};

const margin = fake => /prompt-layout {[^}]*margin-top: (\d+)px;/.exec(fake.fs.get(CSS_PATH).text)?.[1] ?? null;

/**
 * The picture's top is where it belongs, to the pixel (an only user's must not move as the
 * prompt takes over from the list), and the card begins at its middle and ends CARD_FOOT under
 * the field.
 */
function assertStands(seen, top, tall, what) {
    assert.equal(seen.picture, top, `${what}: the picture`);
    assert.equal(seen.card[0], seen.picture + seen.size / 2, `${what}: the card begins at the picture's middle`);
    assert.ok(Math.abs(seen.card[1] - (seen.picture + tall + CARD_FOOT)) <= 1, `${what}: the card ends at ${seen.card[1]}`);
}

/** The add-on on a greeter whose screen is `screen` px tall, laid out as GNOME `gnome` does. */
async function started({screen = 1080, textScale = 1, ...opts} = {}) {
    const fake = makeGreeter({layout: true, ...opts});
    logged.length = 0;
    said.length = 0;
    fake.layoutManager.monitors = [{x: 0, y: 0, width: 2048, height: screen}];
    fake.gsettings['org.gnome.desktop.interface']['text-scaling-factor'] = textScale;
    const d = fake.screenShield._dialog;
    const ext = new FedoraGlassLogin({uuid: 'fedora-glass-login@djshiye.github.io'});
    ext.enable();
    await settle();
    fake.laters.run();
    const card = ours().find(a => a.name === 'fedora-glass-login-card');
    const placed = [];
    card.place = (...a) => placed.push(a[7] ?? a.slice(0, 4));   // moving: its shape in the pane
    const top = ours().find(a => a.name === 'fedora-glass-login-top');
    const settleCard = () => {
        fake.laters.run();
        fake.now = (fake.now ?? 0) + 300000;
        fake.timeouts.run(16);
    };
    // The prompt's picture and the card around the prompt.
    const seen = () => {
        const [, y, , h] = placed.at(-1);
        const avatar = d._authPrompt._userWell.get_child()._avatar;
        return {picture: avatar.get_transformed_position()[1], size: avatar.height, card: [y, y + h], clock: top.y};
    };
    // A user picked: GNOME hides its list and shows the prompt; and back again. ask: false =
    // as on a real login screen, where the prompt shows first, with the back button alone in
    // the field's row, and the field comes when GDM asks its question (ask()).
    const field = d._authPrompt._entryArea ?? d._authPrompt._entry;
    const pick = ({ask = true} = {}) => {
        field.visible = ask;
        d._userSelectionBox.hide();
        d._authPrompt.show();
        settleCard();
        return seen();
    };
    // GNOME 51's row keeps its height, so nothing but the field's own box tells of it.
    // GNOME 50 has its field there from the start in a password login; there this stands
    // for the field coming back after a list of ways to log in, and its prompt is laid out again.
    const ask = () => {
        field.show();
        if (opts.gnome === '50')
            fake.relayout();
        settleCard();
        return seen();
    };
    const back = () => {
        d._authPrompt.hide();
        d._userSelectionBox.show();
        settleCard();
        return top.y;
    };
    // 1 for the prompt's margin as built, and one more each time it is set again. (The sheet
    // is also loaded again for the place of the user list, which follows the prompt's.)
    const margins = [margin(fake)];
    const theme = fake.themeContext.theme, load = theme.load_stylesheet;
    theme.load_stylesheet = function (f) {
        if (margin(fake) !== margins.at(-1))
            margins.push(margin(fake));
        return load.call(this, f);
    };
    return {fake, ext, d, top, pick, ask, back, loads: () => margins.length};
}

test('GNOME 51.1: the picture stands a little under the middle of the screen, and the clock stays when a user is picked', async () => {
    for (const [screen, textScale, at, tall] of [[1080, 1, 480, 247], [1152, 1, 520, 247], [1440, 1, 684, 247], [1152, 1.25, 512, 265]]) {
        const what = `${screen} px, text ${textScale}`;
        const g = await started({gnome: '51.1', screen, textScale});
        const listClock = g.top.y;
        const seen = g.pick();
        assertStands(seen, at, tall, what);
        assert.equal(seen.clock, listClock, `${what}: the clock stays`);
        assert.equal(g.back(), listClock, `${what}: and stays going back`);
        assert.equal(g.loads(), 1, `${what}: GNOME's own theme: nothing to set again`);
        assert.deepEqual(logged, []);
        // Said once, for the journal: where it stands, and that nothing had to be set again.
        const p = place();
        assert.deepEqual([p.top - p.wanted, p.follows, p.again, p.first, p.way, p.screen, p.scale, p.text],
            [0, true, 0, 0, 'offset', screen, 1, textScale], `${what}: ${said[0]}`);
        assert.equal(String(p.margin), margin(g.fake), `${what}: the margin said is the one in the stylesheet`);
        assert.deepEqual([p.wanted, p.tall], [at, tall], `${what}: ${said[0]}`);
        g.ext.disable();
    }
    // The line itself, as the real-boot check reads it (tests/test_login_boot_lane.py has the same one).
    const g = await started({gnome: '51.1'});
    g.pick();
    // The margin: GNOME 51.1 centres its 550 px box and the margin, and moves it 50 px down.
    // 2 * (480 - 540 - 50) + 550 = 330.
    assert.equal(said[0], 'Fedora Glass login: the prompt stands 480 px down the screen, wanted 480 ' +
        '(247 px tall, margin 330, set again: 0, at first: 0 px off, way: offset, screen: 1080 px, scale: 1, text: 1)');
    g.ext.disable();
});

test('GNOME 51.2, which puts the bottom of the name at the middle: the picture still stands where it belongs, and the clock stays when a user is picked', async () => {
    for (const [screen, textScale, at, tall] of [[1080, 1, 480, 247], [1152, 1, 520, 247], [1440, 1, 684, 247], [1152, 1.25, 512, 265],
        [1080, 1.5, 464, 284]]) {
        const what = `${screen} px, text ${textScale}`;
        const g = await started({gnome: '51.2', screen, textScale});
        const listClock = g.top.y;
        const seen = g.pick();
        assertStands(seen, at, tall, what);
        assert.equal(seen.clock, listClock, `${what}: the clock stays`);
        assert.equal(g.back(), listClock, `${what}: and stays going back`);
        assert.equal(g.loads(), 1, `${what}: GNOME's own theme: nothing to set again`);
        assert.deepEqual(logged, []);
        const p = place();
        assert.ok(Math.abs(p.top - at) <= 1, `${what}: ${said[0]}`);
        assert.deepEqual([p.top - p.wanted, p.follows, p.again, p.first, p.way, p.screen, p.scale, p.text],
            [0, true, 0, 0, 'aligned', screen, 1, textScale], `${what}: ${said[0]}`);
        assert.equal(String(p.margin), margin(g.fake), `${what}: the margin said is the one in the stylesheet`);
        g.ext.disable();
    }
    // As short as the screen of the real-boot check (800 px), where GNOME 50's way (all this
    // add-on knew) put the prompt 47 px too low and set it again 4 times in vain: right at the
    // first look, and clear of the clock.
    const g = await started({gnome: '51.2', screen: 800});
    const listClock = g.top.y;
    assert.equal(g.pick().clock, listClock, 'the clock stays');
    assert.equal(g.loads(), 1, 'nothing to set again');
    const p = place();
    assert.deepEqual([p.top - p.wanted, p.follows, p.again, p.first, p.way], [0, true, 0, 0, 'aligned'], said[0]);
    const clockH = g.top.get_preferred_height(-1)[1];
    assert.ok(p.top >= g.top.y + clockH + CLOCK_GAP, `under the clock: ${said[0]}`);
    g.ext.disable();
});

test('a theme of someone else\'s: what is seen sets the place, and the clock stays from then on', async () => {
    for (const gnome of ['51.2', '51.1', '51.0', '50']) {
        // What that theme shows is 16 px taller: its picture begins higher.
        for (const [screen, textScale, at, tall] of [[1080, 1, 472, 263], [1152, 1, 512, 263], [1152, 1.25, 504, 281]]) {
            const what = `GNOME ${gnome}, ${screen} px, text ${textScale}`;
            const g = await started({gnome, screen, textScale, foreign: true});
            const seen = g.pick();
            assertStands(seen, at, tall, what);
            assert.equal(g.loads(), 2, `${what}: set again once`);
            const loads = g.loads();
            assert.equal(g.back(), seen.clock, `${what}: the clock stays going back to the list`);
            assert.equal(g.pick().clock, seen.clock, `${what}: and picking a user again`);
            assert.equal(g.loads(), loads, `${what}: looked at once`);
            assert.deepEqual(logged, []);
            // Said once, after it was set again: where it stands now is where it is wanted.
            const p = place();
            assert.deepEqual([p.follows, p.again, p.way],
                [true, 1, {'51.2': 'aligned', '51.1': 'offset', '51.0': 'fixedTop', '50': 'centred'}[gnome]],
                `${what}: ${said[0]}`);
            assert.ok(Math.abs(p.top - p.wanted) <= 1, `${what}: ${said[0]}`);
            // ...and how far off it stood at the first look: that tells a theme's own sizes (a
            // few px) from a GNOME that places the prompt in a new way (far more).
            assert.ok(Math.abs(p.first) >= 2, `${what}: ${said[0]}`);
            assert.equal(String(p.margin), margin(g.fake), `${what}: the margin said is the one in the stylesheet`);
            g.ext.disable();
        }
    }
});

test('GNOME 50 and 51.0 with their own theme: the margin is right at once, and nothing is set again', async () => {
    // GNOME 51.0 puts its prompt 275 px above the middle: the margin is what is left to the
    // picture's place. GNOME 50 centres the prompt, the margin and the room for a message
    // (70 px, 85 with Large Text): every 2 px of margin lower it by 1.
    for (const [gnome, screen, textScale, at, tall, want] of [
        ['51.0', 1080, 1, 480, 247, 480 - (540 - 275)],
        ['51.0', 1440, 1, 684, 247, 684 - (720 - 275)],
        ['51.0', 1080, 1.25, 472, 265, 472 - (540 - 275)],
        ['50', 1080, 1, 480, 247, 2 * (480 - 540) + 247 + 70],
        ['50', 1152, 1.25, 512, 265, 2 * (512 - 576) + 265 + 85],
    ]) {
        const what = `GNOME ${gnome}, ${screen} px, text ${textScale}`;
        const g = await started({gnome, screen, textScale});
        const listClock = g.top.y;
        assert.equal(margin(g.fake), String(want), what);
        const seen = g.pick();
        assert.equal(margin(g.fake), String(want), `${what}: the same once laid out`);
        assert.equal(g.loads(), 1, `${what}: the stylesheet loaded once`);
        assertStands(seen, at, tall, what);
        assert.equal(seen.clock, listClock, `${what}: the clock stays`);
        g.ext.disable();
        assert.equal(g.d._authPrompt.translation_y, 0, `${what}: as GNOME had it`);
    }
});

test('a prompt one px off (a line of text is a px taller than counted): moved by that px, no new margin', async () => {
    for (const [gnome, screen, textScale, off] of [['50', 1080, 1.15, -1], ['51.2', 1441, 1.25, 1], ['51.0', 1441, 1, -1]]) {
        const what = `GNOME ${gnome}, ${screen} px, text ${textScale}`;
        const g = await started({gnome, screen, textScale});
        const listClock = g.top.y;
        const seen = g.pick();
        const {first, again, wanted} = place();
        assert.deepEqual([first, again], [off, 0], what);
        assert.equal(seen.picture, wanted, `${what}: the picture is where the only user's stood`);
        assert.equal(g.loads(), 1, `${what}: the stylesheet loaded once`);
        assert.equal(seen.clock, listClock, `${what}: the clock stays`);
        g.ext.disable();
        assert.equal(g.d._authPrompt.translation_y, 0, `${what}: as GNOME had it`);
    }
});

test('the field comes a moment after the prompt, when GDM asks its question: looked at only then, and nothing set again', async () => {
    // On a real login screen the back button stands alone in the field's row at first, and it
    // is shorter than the field; GNOME 51's row is taller than both. Neither sets the place.
    for (const gnome of ['51.2', '51.1', '51.0', '50']) {
        for (const [textScale, at, tall] of [[1, 480, 247], [1.25, 472, 265]]) {
            const what = `GNOME ${gnome}, text ${textScale}`;
            const g = await started({gnome, textScale});
            const first = margin(g.fake), listClock = g.top.y;
            g.pick({ask: false});
            assert.equal(g.loads(), 1, `${what}: nothing set while the back button stands alone`);
            assert.deepEqual(said, [], `${what}: and nothing said yet`);
            const seen = g.ask();
            assert.equal(margin(g.fake), first, `${what}: the same margin with the field there`);
            assert.equal(g.loads(), 1, `${what}: the stylesheet loaded once`);
            assertStands(seen, at, tall, what);
            // 1 px: where GNOME 50 rounds down and promptPlace rounds, as before.
            assert.ok(Math.abs(seen.clock - listClock) <= 1, `${what}: the clock stays`);
            assert.ok(Math.abs(g.back() - listClock) <= 1, `${what}: and stays going back`);
            assert.deepEqual(logged, []);
            assert.deepEqual([place().again, Math.abs(place().first) <= 1], [0, true], `${what}: ${said[0]}`);
            g.ext.disable();
        }
    }
});

test('a theme of someone else\'s with the field coming later: the place is set once the field is there', async () => {
    for (const gnome of ['51.2', '51.1', '51.0', '50']) {
        const what = `GNOME ${gnome}`;
        const g = await started({gnome, foreign: true});
        g.pick({ask: false});
        assert.equal(g.loads(), 1, `${what}: nothing set before the field shows`);
        const seen = g.ask();
        assert.equal(g.loads(), 2, `${what}: set again once`);
        assertStands(seen, 472, 263, what);
        const loads = g.loads();
        assert.equal(g.back(), seen.clock, `${what}: the clock stays going back to the list`);
        assert.equal(g.pick().clock, seen.clock, `${what}: and picking a user again`);
        assert.equal(g.loads(), loads, `${what}: looked at once`);
        assert.deepEqual(logged, []);
        g.ext.disable();
    }
});

test('a layout that takes no notice of the margin: a few tries, the first place again, and then nothing', async () => {
    const g = await started({gnome: '51.1', ignoreMargin: true});
    const first = margin(g.fake);
    g.pick();
    const loads = g.loads();
    assert.ok(loads <= 1 + 4 + 1, `set again ${loads - 1} times`);
    assert.equal(margin(g.fake), first, 'the place that came closest');
    for (let i = 0; i < 10; i++) {
        g.fake.relayout();
        g.fake.laters.run();
    }
    g.back();
    g.pick();
    assert.equal(g.loads(), loads, 'no more tries, however often GNOME lays it out');
    assert.deepEqual(logged, []);
    // Said once, and plainly: it stands elsewhere than wanted and takes no notice of the margin.
    const p = place();
    assert.equal(p.follows, false, said[0]);
    assert.ok(Math.abs(p.top - p.wanted) >= 2, said[0]);
    assert.equal(String(p.margin), first, said[0]);
    // The line itself, as the real-boot check reads it. Without the margin GNOME 51.1's box
    // begins 540 - 550/2 + 50 = 315 px down; all four tries are used.
    assert.equal(said[0], 'Fedora Glass login: the prompt stands 315 px down the screen, wanted 480, and does not follow the margin ' +
        '(247 px tall, margin 330, set again: 4, at first: -165 px off, way: offset, screen: 1080 px, scale: 1, text: 1)');
    g.ext.disable();
});

test('GNOME 51.1 on a screen shorter than its theme\'s box and our margin: GNOME cuts the box, the card still where it belongs', async () => {
    // The same 56 % down as on a tall screen, with the clock above and room for GNOME's
    // messages under the field.
    for (const [screen, textScale, at, tall] of [[600, 1, 212, 247], [720, 1, 280, 247], [720, 1.25, 272, 265]]) {
        const what = `${screen} px, text ${textScale}`;
        const g = await started({gnome: '51.1', screen, textScale});
        const listClock = g.top.y;
        const seen = g.pick();
        assert.notEqual(margin(g.fake), null, `${what}: our place is kept`);
        assert.ok(g.d._authPrompt.height < 550, `${what}: cut`);
        assertStands(seen, at, tall, what);
        const clockH = g.top.get_preferred_height(-1)[1];
        assert.ok(g.top.y + clockH + CLOCK_GAP <= seen.picture, `${what}: the clock above the prompt`);
        assert.equal(seen.clock, listClock, `${what}: the clock stays`);
        assert.equal(g.loads(), 1, `${what}: nothing to set again`);
        assert.deepEqual(logged, []);
        g.ext.disable();
    }
});

test('GNOME 51.1 on a screen too short for what it shows: the prompt still gets GNOME\'s own place back, once', async () => {
    // Even without any margin, GNOME 51.1 begins its prompt 50 px down: what it shows ends
    // 367 px down, under a screen 360 px tall.
    const g = await started({gnome: '51.1', screen: 360});
    assert.notEqual(margin(g.fake), null);
    g.pick();
    assert.equal(margin(g.fake), null, 'no room of ours above the prompt');
    assert.equal(g.loads(), 2);
    g.back();
    g.pick();
    assert.equal(g.loads(), 2, 'given back once');
    assert.deepEqual(logged, []);
    // Said once, and nothing about a place of ours: the prompt was never looked at with it.
    assert.equal(said.length, 1, JSON.stringify(said));
    assert.match(said[0], OWN_PLACE);
    assert.equal(said[0], 'Fedora Glass login: the prompt has GNOME\'s own place: with ours it would end below the screen ' +
        '(margin 0, set again: 0, at first: not looked at, screen: 360 px)');
    g.ext.disable();
});

test('GNOME 51.1 on a screen 768 to 864 px tall: the prompt keeps our place, the card in the middle and the clock staying', async () => {
    // Its theme's 550 px box reaches near the screen's bottom there, but under the field it
    // is empty: what GNOME shows ends far higher.
    for (const [screen, textScale, at, tall] of [[768, 1, 308, 247], [800, 1, 324, 247], [864, 1, 360, 247], [800, 1.25, 316, 265],
        [864, 1.5, 340, 284]]) {
        const what = `${screen} px, text ${textScale}`;
        const g = await started({gnome: '51.1', screen, textScale});
        const listClock = g.top.y;
        const seen = g.pick();
        assert.notEqual(margin(g.fake), null, `${what}: our place is kept`);
        assertStands(seen, at, tall, what);
        assert.equal(seen.clock, listClock, `${what}: the clock stays`);
        assert.equal(g.loads(), 1, `${what}: nothing to set again`);
        assert.deepEqual(logged, []);
        g.ext.disable();
    }
});

test('GNOME 51.1 at 864 px: a long message under the field still gives the prompt GNOME\'s own place back, once', async () => {
    const g = await started({gnome: '51.1', screen: 864});
    g.pick();
    assert.notEqual(margin(g.fake), null);
    const well = g.d._authPrompt._inputWell;
    well.height = 864 - 4 - well.y;
    well.emit('notify::allocation');
    g.fake.laters.run();
    assert.equal(margin(g.fake), null, 'no room of ours above the prompt');
    assert.equal(g.loads(), 2);
    g.back();
    g.pick();
    assert.equal(g.loads(), 2, 'given back once');
    assert.deepEqual(logged, []);
    // The place of ours was said first; that it was given back is the last word, said once.
    assert.equal(said.length, 2, JSON.stringify(said));
    assert.match(said[0], SAID);
    // The line itself, as the real-boot check reads it (tests/test_login_boot_lane.py has the same one).
    // The margin: 2 * (360 - 432 - 50) + 550.
    assert.equal(said[1], 'Fedora Glass login: the prompt has GNOME\'s own place: with ours it would end below the screen ' +
        '(margin 306, set again: 0, at first: 0 px off, screen: 864 px)');
    g.ext.disable();
});

test('the login screen built again (Large Text switched on at the prompt): looked at again, and the line says what this build\'s first look saw', async () => {
    // GNOME 50 with a theme of someone else's: at the first look its prompt stands 15 px off.
    // The theme is gone by the time of the second build: nothing is off then.
    const g = await started({gnome: '50', foreign: true});
    g.pick();
    assert.deepEqual([place().again, place().first, place().text], [1, -15, 1], said[0]);
    said.length = 0;
    g.fake.foreign = false;
    g.fake.gsettings['org.gnome.desktop.interface']['text-scaling-factor'] = 1.25;
    [...g.fake.settingsLive].forEach(s => s.emit('changed::text-scaling-factor'));
    g.fake.laters.run();
    await settle();
    g.pick();
    // One line for the new build, with its own numbers: not the first build's.
    assert.deepEqual([place().again, place().first, place().text], [0, 0, 1.25], said[0]);
    assert.ok(Math.abs(place().top - place().wanted) <= 1, said[0]);
    assert.deepEqual(logged, []);
    g.ext.disable();
});
