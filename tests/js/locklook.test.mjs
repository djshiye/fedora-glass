// locklook.js, the look the lock and the login screen share: where things stand, how the lock
// screen's clock and prompt change places, and the style rules for GNOME's prompt, menus and
// buttons. lock.css is made from those rules and has to stay as they are.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';

import {rulesOf} from './css-rules.mjs';

globalThis.fake = {Actor: class {}};
globalThis.global = {stage: {}};
const EXT = '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/';
const L = await import(`${EXT}locklook.js`);
const C = await import(`${EXT}config.js`);

const BLUE = '#3584e4';

test('the prompt\'s height: the picture and the name grow to the field, only the text grows with the font', () => {
    assert.equal(L.PORTRAIT, 144);
    assert.deepEqual(L.promptSize(), {header: 144 + 14 + 16 + 29, room: 70, content: 247, foot: 70 + 8 + 17 + 24});
    assert.deepEqual(L.promptSize(1.25), {header: 210.25, room: 85, content: 265, foot: 85 + 8 + 21.25 + 24});
});

test('the prompt\'s middle stands 56 % down the screen, at any height and text size, on whole pixels', () => {
    for (const [screen, textScale, top] of [[1080, 1, 480], [1152, 1, 520], [1440, 1, 684], [2160, 1, 1088], [720, 1, 280],
        [1080, 1.25, 472], [1152, 1.25, 512]]) {
        const {content, foot} = L.promptSize(textScale);
        const got = L.promptTop({screen, content, foot});
        assert.equal(got, top, `${screen} px, text ${textScale}`);
        assert.equal(got % 4, 0);
    }
});

test('the prompt stands lower for the clock, but never so low that it ends below the screen', () => {
    const {content, foot} = L.promptSize();
    assert.equal(L.promptTop({screen: 1080, content, foot, above: 600}), 600);
    assert.equal(L.promptTop({screen: 1080, content, foot, above: 900}), 1080 - 247 - 119 - 2, 'the last 4 px step that fits');
    // Something stands at the bottom (GNOME's notifications): the room ends there.
    assert.equal(L.promptTop({screen: 1080, content, foot, end: 702}), 336);
    // A screen too short for all of it: from the top, never above it.
    assert.equal(L.promptTop({screen: 300, content, foot, above: 200}), 0);
});

test('the clock stands in the middle of the room above the prompt, or nowhere', () => {
    assert.equal(L.clockTop({limit: 480, h: 200, least: 48}), 140);
    assert.equal(L.clockTop({limit: 284, h: 200, least: 48}), 48, 'never over the panel');
    assert.equal(L.clockTop({limit: 48 + 200 + L.CLOCK_GAP, h: 200, least: 48}), 48, 'just room');
    assert.equal(L.clockTop({limit: 48 + 200 + L.CLOCK_GAP - 1, h: 200, least: 48}), null);
});

test('the clock is thin from the start, and its digits take the same part of every screen', () => {
    assert.equal(C.parse('{}').lock.clockStyle, 'thin');
    const size = (name, screen) => Number(L.clockStyle(name, screen).time.match(/font-size: (\d+)pt/)[1]);
    assert.deepEqual([size('thin', 1152), size('bold', 1152)], [104, 96]);
    assert.deepEqual([size('thin', 1080), size('bold', 1080)], [98, 90]);
    // Within what still reads on a small screen and does not shout on a big one.
    assert.deepEqual([size('thin', 400), size('thin', 4000)], [68, 130]);
    assert.equal(size('thin', undefined), 98, 'no screen known: 1080 px');
    assert.match(L.clockStyle('thin', 1080).time, /font-weight: 300;/);
    assert.equal(L.clockStyle('gnome', 1080), null, 'GNOME\'s own clock');
});

test('the lock screen\'s way: the clock goes up and the prompt comes in once it has left', () => {
    const way = (p, o = {}) => L.lockWay(p, {rest: 400, room: 100, ...o});
    assert.deepEqual(way(0), {clock: {y: 400, opacity: 1}, prompt: {rise: 16, opacity: 0}, hint: 1});
    assert.deepEqual(way(1), {clock: {y: 100, opacity: 1}, prompt: {rise: 0, opacity: 1}, hint: 0});
    assert.equal(way(0.3).prompt.opacity, 0);
    assert.equal(way(0.5).clock.y, 250);
    assert.equal(way(0.4).hint, 0);
});

test('the lock screen\'s way without room for both, and with less motion asked for', () => {
    const gone = p => L.lockWay(p, {rest: 400, room: null});
    assert.deepEqual([gone(0).clock, gone(0.3).clock, gone(0.6).clock], [{y: 400, opacity: 1}, {y: 400, opacity: 0.5}, {y: 400, opacity: 0}]);
    const still = p => L.lockWay(p, {rest: 400, room: 100, still: true});
    for (const p of [0, 0.25, 0.75, 1]) {
        assert.equal(still(p).clock.y, p < 0.5 ? 400 : 100, 'there or here, never on the way');
        assert.equal(still(p).clock.opacity, Math.abs(1 - 2 * p));
        assert.equal(still(p).prompt.rise, 0);
    }
});

test('a part of GNOME\'s lock screen is moved to the middle by a px or two, and by no more', () => {
    // 401 px wide in a 1920 px screen belongs at 759.
    const part = {x1: 10, x2: 411};
    assert.equal(L.aside(1920, 750, part), -1);
    assert.equal(L.aside(1920, 747, part), 2);
    assert.equal(L.aside(1920, 746, part), 0, '3 px off: GNOME means it');
    assert.equal(L.aside(1920, 752, part), 0);
    assert.equal(L.aside(1920, 750, {x1: 10, x2: 10}), 0, 'no width: not seen');
    assert.equal(L.aside(1920, 750, undefined), 0);
});

// ---- the style rules ----
const RULES = {
    'the prompt': L.promptRules('.unlock-dialog', BLUE),
    'the menus': L.menuRules(BLUE),
    'the screenshot tool': L.shotRules(BLUE),
    'the buttons': L.buttonRules(['.a', '.b'], BLUE),
};
const gradient = r => ['vertical', 'horizontal', 'radial'].includes(r.decls['background-gradient-direction']);
const widgetOf = s => s.replace(/:[a-z-]+/g, '');

test('no widget with a gradient has a shadow outward: St draws it as a hard slab', () => {
    for (const [name, css] of Object.entries(RULES)) {
        const rules = rulesOf(css);
        const filled = new Set(rules.filter(gradient).flatMap(r => r.selectors.map(widgetOf)));
        assert.ok(filled.size, name);
        for (const {selectors, decls} of rules) {
            const shadow = decls['box-shadow'];
            if (shadow && !/^(none|inset )/.test(shadow))
                assert.ok(!selectors.some(s => filled.has(widgetOf(s))), `${name}: ${selectors}`);
        }
    }
});

test('no edge has a colour of its own at the top, and no user picture gets a gradient', () => {
    for (const [name, css] of Object.entries(RULES)) {
        for (const r of rulesOf(css)) {
            assert.ok(!('border-top-color' in r.decls), name);
            if (r.selectors.some(s => s.includes('.user-icon')))
                assert.ok(!gradient(r), `${name}: ${r.selectors}`);
        }
    }
});

test('every one of GNOME\'s buttons has a look for every state', () => {
    const states = ['', ':hover', ':active', ':active:hover', ':insensitive', ':focus', ':focus:hover'];
    const named = css => new Set(rulesOf(css).flatMap(r => r.selectors));
    const own = named(L.buttonRules(['.a', '.b'], BLUE));
    assert.deepEqual([...own].sort(), ['.a', '.b'].flatMap(b => states.map(s => b + s)).sort());
    // The quick settings tiles are on or off too, and so is what a screenshot is taken of.
    const all = named(L.menuRules(BLUE) + L.shotRules(BLUE));
    for (const button of ['.quick-toggle', '.quick-toggle-has-menu .quick-toggle-menu-button', '.screenshot-ui-type-button', '.screenshot-ui-show-pointer-button']) {
        for (const s of [...states, ':checked', ':checked:hover', ':checked:active', ':checked:active:hover', ':checked:focus', ':checked:focus:hover'])
            assert.ok(all.has(button + s), button + s);
    }
});

test('the prompt\'s rules keep to the dialog they are for, at the sizes promptSize counts with', () => {
    const rules = rulesOf(L.promptRules('.unlock-dialog', BLUE));
    for (const s of rules.flatMap(r => r.selectors))
        assert.ok(s === '.unlock-dialog' || s.startsWith('.unlock-dialog '), s);
    const get = (sel, p) => rules.find(r => r.selectors.includes(`.unlock-dialog ${sel}`)).decls[p];
    assert.equal(get('.user-widget.vertical .user-icon', 'icon-size'), `${L.PORTRAIT}px`);
    assert.equal(get('.user-widget.vertical', 'spacing'), `${L.PORTRAIT_GAP}px`);
    assert.equal(get('.user-widget.vertical .user-widget-label', 'margin-bottom'), `${L.NAME_GAP}px`);
    assert.equal(get('.login-dialog-prompt-layout', 'width'), L.em(L.PROMPT_WIDTH));
    assert.equal(Math.round(parseFloat(L.em(L.PROMPT_WIDTH)) * 44 / 3), 400, 'at GNOME\'s 11pt');
});

test('lock.css says what promptRules, menuRules, shotRules and noteRules say today', () => {
    const css = readFileSync(new URL(`${EXT}lock.css`, import.meta.url), 'utf8');
    const written = (from, to) => css.slice(css.indexOf(from) + from.length, to ? css.indexOf(to) : css.length).trim();
    assert.equal(written('(a test compares the two). */\n', '/* The prompt stands where lock.js'),
        L.promptRules('.unlock-dialog', '-st-accent-color'));
    assert.equal(written('menuRules in locklook.js. */\n', '/* The screenshot tool'), L.menuRules('-st-accent-color'));
    assert.equal(written('shotRules in locklook.js. */\n', '/* Messages and the music'), L.shotRules('-st-accent-color'));
    assert.equal(written('noteRules in locklook.js. */\n'), L.noteRules('-st-accent-color'));
});

test('messages and chips: small text is readable under a white wallpaper, and a dark sky still shows a light pane', () => {
    const num = c => c.match(/rgba?\(([^)]*)\)/)[1].split(',').map(Number);
    const over = ([r, , , a], sky) => sky * (1 - a) + r * a;
    const light = v => (v / 255 <= 0.03928 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4);
    const ratio = (text, back) => (light(text) + 0.05) / (light(back) + 0.05);
    const rules = rulesOf(L.noteRules(BLUE));
    const get = (sel, p) => rules.find(r => r.selectors.includes(sel)).decls[p];
    const card = '.unlock-dialog-notifications-container .message';
    const name = num(get(`.${L.DETAILS} .unlock-dialog-notification-label`, 'color'));
    const pill = num(get('.unlock-dialog-notification-count-text', 'background-color'));
    // 101 of 255: the sheet's own brightness on the test desktop when the wallpaper is all white.
    for (const [sel, sky] of [[card, 101], [`${card}.critical`, 101]]) {
        const top = over(num(get(sel, 'background-gradient-start')), sky), bottom = over(num(get(sel, 'background-gradient-end')), sky);
        assert.ok(top > bottom, 'lighter at the top');
        assert.ok(ratio(255, top) >= 4.5, `${sel}: white text ${ratio(255, top).toFixed(2)} to 1`);
        if (sel === card) {
            assert.ok(top < sky - 8, 'a pane with a body on a bright sky');
            assert.ok(ratio(over(name, top), top) >= 4.5, `the sender's name ${ratio(over(name, top), top).toFixed(2)} to 1`);
            assert.ok(ratio(255, over(pill, top)) >= 4.5, 'the number in its pill');
        }
    }
    const dark = over(num(get(card, 'background-gradient-start')), 12);
    assert.ok(dark > 36 && dark < 48, `on a dark sky: ${dark.toFixed(0)}`);
    assert.ok(L.CHIP.includes(get(card, 'background-gradient-start')) && L.messagePane().includes(get(card, 'background-gradient-end')), 'the chips are the same glass');
});

test('the light around the picture: an edge beyond the picture\'s own, with no gap between the two', () => {
    const [, wide, edge] = L.PORTRAIT_GLOW.match(/border: (\d+)px solid (#\w{6});/);
    // Up to half a px of the screen farther out where the screen's scale asks for it (whole).
    assert.ok(Number(wide) > L.GLOW_OUT + 0.5, 'it begins under the picture\'s own edge');
    assert.ok(L.promptRules('.x', BLUE).includes(`border: 2px solid ${edge};`), 'one colour, one line');
});
