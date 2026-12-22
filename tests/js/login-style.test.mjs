// The login screen add-on's look (style.js): look.json is checked again field by field,
// and only checked colours and numbers ever reach the stylesheet.
import assert from 'node:assert/strict';
import {test} from 'node:test';

import {menuRules} from '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/locklook.js';
import {rulesOf} from './css-rules.mjs';
import {registerStubs} from './login-fake.mjs';

registerStubs();    // style.js takes its shared look from the add-on's folder, where the package puts it
const S = await import('../../fedoraglass/data/login-extension/fedora-glass-login@djshiye.github.io/style.js');

const GOOD = Object.freeze({version: 1, token: '0123456789abcdef0123456789abcdef', accent: '#3584e4', tint: '#1e1e2a',
    tint_amount: 0.2, frost: 0.35, blur: 60, dim: 0.28, card: true, clock: 'bold', picture: 'wallpaper',
    fit: 'zoom', battery: true, message: ''});
const with_ = o => ({...GOOD, ...o});
const refused = raw => S.checkLook(raw).look === null;

// Strings a hostile or broken file could carry, aimed at CSS, markup and the shell.
const HOSTILE = ['}', '{', ';', '#3584e4;}', '#3584e4 }* {color:red', 'red', 'url(x)', '#12345', '#1234567',
    '#12345g', ' #3584e4', '#3584e4 ', '#3584e4\n', '/*', '*/', '<b>', '"', "'", '\\', '\u0000', '‮',
    'expression(alert(1))', '@import "x";', '-st-accent-color', 'rgba(0,0,0,1)', '', '0x3584e4'];

test('the defaults of the contract pass, and come back clean', () => {
    const {look, problem} = S.checkLook({...GOOD});
    assert.equal(problem, '');
    assert.deepEqual(look, {...GOOD});
    assert.equal(S.checkLook(with_({accent: '#3584E4'})).look.accent, '#3584e4');
});

test('every bound of the contract holds, edges included', () => {
    for (const ok of [{tint_amount: 0}, {tint_amount: 1}, {frost: 0}, {frost: 1}, {dim: 0}, {dim: 0.65},
        {blur: 10}, {blur: 100}, {clock: 'gnome'}, {clock: 'thin'}, {picture: 'system'}, {picture: 'glow'},
        {card: false}, {battery: false}, {fit: 'spanned'}, {fit: 'scaled'}, {fit: 'stretched'}, {fit: 'centered'},
        {fit: 'wallpaper'}, {message: 'x'.repeat(120)}, {message: 'é'.repeat(120)},
        {message: 'Ünïcödé 🙂 ok'}])
        assert.ok(!refused(with_(ok)), JSON.stringify(ok));
    for (const bad of [{tint_amount: -0.01}, {tint_amount: 1.01}, {frost: 2}, {dim: 0.66}, {dim: -1},
        {blur: 9}, {blur: 101}, {blur: 60.5}, {blur: '60'}, {dim: '0.2'}, {dim: NaN}, {dim: Infinity},
        {dim: null}, {card: 'true'}, {card: 1}, {battery: null}, {clock: 'middle'}, {clock: 'Bold'},
        {picture: 'file:///etc/shadow'}, {fit: 'none'}, {fit: 'Spanned'}, {fit: ''}, {fit: null}, {fit: 1}, {message: 'x'.repeat(121)}, {message: 'a\nb'}, {message: 'tab\there'},
        {message: '\u007f'}, {message: '\u0085'}, {message: 5}, {message: null}, {version: 2}, {version: '1'},
        {token: 'ABCDEF0123456789abcdef0123456789'}, {token: '0123'}, {token: `${'0'.repeat(32)}\n`}])
        assert.ok(refused(with_(bad)), JSON.stringify(bad));
});

test('a missing key, an extra key or not an object is refused whole', () => {
    for (const k of Object.keys(GOOD).filter(k => k !== 'fit')) {
        const raw = {...GOOD};
        delete raw[k];
        assert.ok(refused(raw), k);
    }
    // fit came later: a look.json without it is GNOME's default placing, zoom.
    const raw = {...GOOD};
    delete raw.fit;
    assert.equal(S.checkLook(raw).look.fit, 'zoom');
    assert.ok(refused(with_({style: 'x'})));
    assert.ok(refused(with_({__proto__: {x: 1}, css: '}'})));
    for (const raw of [null, undefined, 1, 'x', [], [GOOD]])
        assert.ok(refused(raw));
});

test('hostile strings in any field are refused before any CSS is made', () => {
    for (const k of Object.keys(GOOD).filter(k => k !== 'message')) {
        for (const h of HOSTILE)
            assert.ok(refused(with_({[k]: h})), `${k} = ${JSON.stringify(h)}`);
    }
});

test('the message never reaches the stylesheet; hostile ones without control characters are plain text', () => {
    for (const h of HOSTILE) {
        const {look} = S.checkLook(with_({message: h}));
        if (!look) {
            assert.match(h, /[\u0000-\u001f]/u);
            continue;
        }
        // The same stylesheet as with no message at all.
        assert.equal(S.stylesheet(look), S.stylesheet({...GOOD}), JSON.stringify(h));
    }
    const look = S.checkLook(with_({message: 'MESSAGE-MARK'})).look;
    assert.ok(!S.stylesheet(look).includes('MESSAGE-MARK'));
    assert.ok(!JSON.stringify(S.glowStyles(look)).includes('MESSAGE-MARK'));
});

test('stylesheet() itself refuses unchecked colours and numbers (a second wall)', () => {
    for (const h of HOSTILE)
        assert.throws(() => S.stylesheet(with_({accent: h})), JSON.stringify(h));
    for (const f of [NaN, Infinity, '0.3', null, undefined, {}])
        assert.throws(() => S.stylesheet(with_({frost: f})), String(f));
    assert.throws(() => S.glowStyles(with_({tint: 'red'})));
    assert.throws(() => S.glassValues(with_({tint: '#12345'})));
    // The room above the prompt: a plain number of px or nothing, never text.
    for (const m of [NaN, Infinity, '155', '155px; } * { color: red', {}, [155], true])
        assert.throws(() => S.stylesheet({...GOOD}, {margin: m}), String(m));
    for (const [m, px] of [[155, 155], [154.6, 155], [0, 0], [-20, 0], [9999, S.MARGIN_MAX]])
        assert.match(S.stylesheet({...GOOD}, {margin: m}), new RegExp(`prompt-layout {[^}]*margin-top: ${px}px;`));
    assert.ok(!S.stylesheet({...GOOD}).includes('margin-top'), 'no place given: GNOME\'s own');
    // GNOME 50 gives the box inside its prompt the prompt's class: the room is not for that one.
    assert.match(S.stylesheet({...GOOD}, {margin: 155}),
        /\.login-dialog \.login-dialog-prompt-layout \.login-dialog-prompt-layout {\s*margin-top: 0px; }/);
});

test('only #rrggbb colours and plain numbers are put into the stylesheet', () => {
    const fuzz = [];
    for (let i = 0; i < 300; i++) {
        const hex = () => `#${Math.floor(Math.random() * 0x1000000).toString(16).padStart(6, '0')}`;
        fuzz.push(with_({accent: hex(), tint: hex(), frost: Math.random(), tint_amount: Math.random(),
            dim: Math.random() * 0.65, blur: 10 + Math.floor(Math.random() * 91)}));
    }
    for (const raw of [GOOD, with_({frost: 0}), with_({frost: 1}), with_({card: false}), ...fuzz]) {
        const {look} = S.checkLook(raw);
        assert.ok(look);
        const css = S.stylesheet(look, {margin: Math.random() < 0.5 ? null : Math.random() * 400});
        // Every value: colours (#rrggbb, rgba() of numbers, St's mixing of those), plain
        // numbers with a unit, and a few fixed words.
        const colour = '(?:#[0-9a-f]{6}|rgba\\(\\d{1,3}, \\d{1,3}, \\d{1,3}, [01](?:\\.\\d+)?\\))';
        const mixed = new RegExp(`st-(?:mix|darken|transparentize)\\((?:${colour}|[\\d.]+%?)(?:, (?:${colour}|[\\d.]+%?))+\\)`);
        const word = `(?:${colour}|-?[\\d.]+(?:px|em|pt)?|transparent|none|vertical|radial|center|solid|inset|auto)`;
        const whole = new RegExp(`^${word}(?: ${word})*$`);
        for (const {decls} of rulesOf(css)) {
            for (const value of Object.values(decls)) {
                let v = value.replace('!important', '').trim();
                while (mixed.test(v))
                    v = v.replace(mixed, '#000000');
                assert.match(v, whole, `${value} in ${JSON.stringify(raw)}`);
            }
        }
        // Braces balance: nothing closed a rule early.
        assert.equal((css.match(/{/g) ?? []).length, (css.match(/}/g) ?? []).length);
        for (const v of Object.values(S.glowStyles(look)))
            assert.ok(!/[{}]/.test(v));
    }
});

test('the stylesheet keeps to the login screen and makes every text white on the glass', () => {
    const css = S.stylesheet(S.checkLook({...GOOD}).look);
    // Besides the login dialog and its panel only GNOME's menus and dialogs, whose rules are
    // the lock screen's (menuRules).
    const menus = new Set(rulesOf(menuRules('#3584e4')).flatMap(r => r.selectors));
    for (const sel of rulesOf(css).flatMap(r => r.selectors))
        assert.ok(menus.has(sel) || /^(\.login-dialog\b|#panel\.login-screen\b)/.test(sel), sel);
    assert.match(css, /\.login-dialog {[^}]*color: #ffffff;/);
    const field = state => Object.fromEntries(rulesOf(css).filter(r => r.selectors.includes(`.login-dialog .login-dialog-prompt-entry${state}`))
        .flatMap(r => Object.entries(r.decls)));
    assert.deepEqual([field('')['border-radius'], field('')['min-width']], ['999px', '14em']);
    // The field with the keyboard has a clearly brighter edge than at rest, and no ring of GNOME's.
    assert.deepEqual([field('')['border'], field(':focus')['border-color'], field(':focus')['box-shadow']],
        ['1px solid rgba(255, 255, 255, 0.3)', 'rgba(255, 255, 255, 0.7)', 'none !important']);
    assert.ok(!css.includes('#lockDialogGroup'), 'the backdrop is the glass, not a painted colour');
});

test('on the card a user is a quiet row that lights up; without the card each user is a pane', () => {
    const ROW = '.login-dialog .login-dialog-user-list-view .login-dialog-user-list .login-dialog-user-list-item';
    const rule = (css, sel) => {
        const at = css.indexOf(`${sel} {`);
        assert.ok(at >= 0 && (at === 0 || css[at - 1] === '\n'), sel);
        return css.slice(at, css.indexOf('}', at));
    };
    const card = S.stylesheet({...GOOD});
    assert.match(rule(card, ROW), /background-color: transparent;[^}]*border: 1px solid transparent;[^}]*box-shadow: none;/);
    // Chosen (GNOME gives the first user the focus): a white light and a clear white
    // rim, and GNOME's accent ring is taken off. No accent colour on a row at all.
    // The picked one too, while GNOME's picture of the list fades.
    assert.ok(card.includes(`${ROW}:selected,\n${ROW}:focus,\n${ROW}.fedora-glass-picked {`));
    const chosen = rule(card, `${ROW}.fedora-glass-picked`);
    assert.match(chosen, /background-color: rgba\(255, 255, 255, 0\.120\);/);
    assert.match(chosen, /box-shadow: none !important;/);
    // The row that has the keyboard is never mistaken for one that is only pointed at:
    // that one has no rim at all and less light; this one has a rim anyone can see.
    const alpha = (text, prop) => Number(text.match(new RegExp(`${prop}: rgba\\(255, 255, 255, ([0-9.]+)\\)`))?.[1]);
    const pointed = rule(card, `${ROW}:hover`);
    assert.ok(!pointed.includes('border'), 'no rim under the pointer alone');
    assert.ok(alpha(chosen, 'border-color') >= 0.35);
    assert.ok(alpha(chosen, 'background-color') >= alpha(pointed, 'background-color') + 0.04);
    const link = rule(card, '.login-dialog .login-dialog-not-listed-button:focus:hover');
    assert.ok(card.includes('.login-dialog .login-dialog-not-listed-button:focus,\n.login-dialog .login-dialog-not-listed-button:focus:hover {'));
    assert.ok(Number(link.match(/inset 0 0 0 1px rgba\(255, 255, 255, ([0-9.]+)\) !important/)?.[1]) >= 0.4, link);
    const plain = S.stylesheet(with_({card: false}));
    for (const css of [card, plain]) {
        for (const [, selectors, body] of css.matchAll(/([^{}]+){([^}]*)}/g)) {
            if (selectors.includes('login-dialog-user-list-item') || selectors.includes('not-listed'))
                assert.ok(!body.includes('#3584e4'), selectors);
        }
    }
    // A pane of its own is one plain colour: St draws a gradient's shadow as a hard slab.
    assert.match(rule(plain, ROW), /background-gradient-direction: none;[^}]*border-radius: 18px;[^}]*box-shadow: 0 6px 24px/);
    assert.match(rule(plain, `${ROW}:focus`), /border-color: rgba\(255, 255, 255, 0\.540\);[^}]*box-shadow: 0 6px 24px rgba\(0, 0, 0, 0\.26\) !important;/);
    assert.ok(!rule(plain, `${ROW}:focus`).includes('#3584e4'));
    // "Not listed?" is a line of text as wide as the rows, in both; the list and the
    // prompt are as wide as each other, and the list stands in the middle of its box.
    for (const css of [card, plain]) {
        assert.match(rule(css, '.login-dialog .login-dialog-not-listed-button'),
            /width: 25\.09em;[^}]*background-color: transparent;[^}]*border-width: 0;/);
        assert.match(css, /\.login-dialog \.login-dialog-not-listed-label {[^}]*text-align: center;/);
        assert.match(css, /\.login-dialog \.login-dialog-prompt-layout {[^}]*width: 27\.272em;[^}]*min-width: 27\.272em;/);
        assert.match(css, /\.login-dialog \.login-dialog-user-selection-box {\s*padding-top: 4em;\s*padding-bottom: 4em; }/);
    }
    // The keyboard's place stays plain to see on the field and the buttons: the accent.
    assert.ok(card.includes('.login-dialog .login-dialog-button.cancel-button:focus,'));
    assert.match(card, /cancel-button:focus,[^{]*{[^}]*box-shadow: inset 0 0 0 2px st-transparentize\(st-mix\(#3584e4, #ffffff, 70%\), 0\.1\) !important;/);
});

// What GNOME shows is 247 px tall at the usual text size (promptSize), 265 with Large Text,
// and its middle belongs 56 % down the screen in steps of 4 px: it begins at 480 of 1080 px,
// 520 of 1152 and 684 of 1440. Under the field 119 px stay free for GNOME's messages.
test('the room above GNOME\'s prompt brings the picture to its place', () => {
    // GNOME 51.0: the prompt's top is 275 px above the middle; the margin is the rest.
    assert.deepEqual(S.promptPlace({fixedTop: true}), {margin: 215, content: 247, top: 480});
    assert.deepEqual(S.promptPlace(), {margin: 215, content: 247, top: 480});
    assert.deepEqual(S.promptPlace({screen: 1440}), {margin: 239, content: 247, top: 684});
    // A scale factor of 2: GNOME's 275 are stage px, a stylesheet's px are doubled.
    assert.deepEqual(S.promptPlace({fixedTop: true, scale: 2, screen: 2160}), {margin: 80, content: 247, top: 965});
    // Large text: the name and the field grow, the picture does not.
    assert.deepEqual(S.promptPlace({fixedTop: true, textScale: 1.25}), {margin: 207, content: 265, top: 472});
    // GNOME 50 centres the prompt with the room under its field (70 px): every 2 px of margin
    // lower it by 1.
    assert.deepEqual(S.promptPlace({fixedTop: false}), {margin: 197, content: 247, top: 480});
    assert.equal(S.promptPlace({fixedTop: false, scale: 2, screen: 2160}).margin, 201);
    // Never a value that is not a sane number of px.
    for (const bad of [{scale: NaN}, {textScale: '1'}, {scale: null}, {screen: '1080'}, {above: NaN}])
        assert.throws(() => S.promptPlace(bad), JSON.stringify(bad));
    assert.equal(S.promptPlace({fixedTop: true, scale: 0.01}).margin, 215, 'a scale under 1 counts as 1');
    assert.equal(S.promptPlace({fixedTop: true, textScale: 3, scale: 4}).margin, 0, 'never under 0');
});

test('GNOME 51.1 centres a prompt of the fixed height its theme gives, 50 px lower: the margin brings it to its place', () => {
    // As GNOME 51.1 lays it out: the 550 px box and the margin centred (rounded down), 50 px lower.
    const gnome511 = (screen, margin, scale = 1) => Math.floor(screen / 2 - (550 + margin) * scale / 2) + 50 + margin * scale;
    for (const [screen, margin, top] of [[1080, 330, 480], [1152, 338, 520], [1440, 378, 684]]) {
        const p = S.promptPlace({fixedTop: false, height: 550, screen});
        assert.deepEqual(p, {margin, content: 247, top}, `${screen}`);
        assert.equal(p.top, gnome511(screen, p.margin));
    }
    // Large text: the name and the field grow, the box does not.
    const large = S.promptPlace({fixedTop: false, height: 550, textScale: 1.25});
    assert.deepEqual(large, {margin: 314, content: 265, top: 472});
    assert.equal(large.top, gnome511(1080, large.margin));
    // A scale factor of 2: the 50 px are stage px, a stylesheet's px are doubled.
    const two = S.promptPlace({fixedTop: false, height: 550, scale: 2, screen: 2160});
    assert.equal(two.top, gnome511(2160, two.margin, 2));
    assert.equal(two.top, 964);
    // GNOME's own place there: the box alone, centred and 50 px lower.
    assert.deepEqual(S.promptPlace({fixedTop: false, height: 550, own: true}), {margin: null, content: 247, top: 315});
    // GNOME 51.0 (a fixed top) and 50 (no fixed height) take no notice of it.
    assert.deepEqual(S.promptPlace({height: 550}), {margin: 215, content: 247, top: 480});
    assert.deepEqual(S.promptPlace({fixedTop: false, height: 0}), {margin: 197, content: 247, top: 480});
    assert.throws(() => S.promptPlace({fixedTop: false, height: '550'}));
});

test('what the prompt was seen to show sets where it goes, instead of the usual sizes', () => {
    // 200 px seen instead of 247: its middle where it was, so it begins 24 px lower.
    assert.deepEqual(S.promptPlace({content: 200}), {margin: 239, content: 200, top: 504});
    assert.deepEqual(S.promptPlace({fixedTop: false, content: 260}), {margin: 202, content: 260, top: 476});
    // GNOME 51.1's box keeps its height: 32 px more to show begin 16 px higher, with 32 px less margin.
    assert.deepEqual(S.promptPlace({fixedTop: false, height: 550, content: 279}), {margin: 298, content: 279, top: 464});
    assert.throws(() => S.promptPlace({content: NaN}));
});

test('on a short screen the prompt stands under the big clock, while GNOME\'s messages still fit', () => {
    // 400 px for the clock: more than the usual place leaves on 864 and 768 px.
    for (const fixedTop of [true, false]) {
        const tall = S.promptPlace({fixedTop, screen: 1080, above: 400});
        assert.equal(tall.top, 480, 'room enough: where it always is');
        for (const screen of [864, 768]) {
            const p = S.promptPlace({fixedTop, screen, above: 400});
            assert.equal(p.top, 400, `${screen}, fixedTop ${fixedTop}`);
            // As GNOME then places it: 51 from its fixed top, 50 centred with its room.
            const got = fixedTop ? screen / 2 - 275 + p.margin
                : screen / 2 - (p.margin + p.content + 70) / 2 + p.margin;
            assert.equal(got, 400);
        }
        // Too short for all of it: the messages go first, and the clock makes way. 598 - 247 - 119.
        const short = S.promptPlace({fixedTop, screen: 598, above: 400});
        assert.equal(short.top, 232);
    }
    assert.deepEqual(S.promptPlace({screen: 864, above: 400}), {margin: 243, content: 247, top: 400});
    assert.deepEqual(S.promptPlace({fixedTop: false, screen: 864, above: 400}), {margin: 253, content: 247, top: 400});
});

test('GNOME 51.1 on a short screen: under the big clock when GNOME\'s messages fit, not its theme\'s empty box', () => {
    // 864 px: what it shows and its room for messages fit under the clock, its 550 px box does not.
    assert.deepEqual(S.promptPlace({fixedTop: false, height: 550, screen: 864, above: 400}), {margin: 350, content: 247, top: 400});
    assert.equal(S.promptPlace({fixedTop: false, height: 550, screen: 1080, above: 400}).top, 480, 'room enough');
});

test('GNOME 51.1 cuts its prompt\'s box to the screen\'s height, the margin included: then it begins OFFSET under the top', () => {
    // 768 px under the clock: 482 px of margin and the 550 px box would be 1032 px; cut, 350 do it.
    assert.deepEqual(S.promptPlace({fixedTop: false, height: 550, screen: 768, above: 400}), {margin: 350, content: 247, top: 400});
    // 720 px, no clock to clear: 290 px would be cut; 230.
    assert.deepEqual(S.promptPlace({fixedTop: false, height: 550, screen: 720}), {margin: 230, content: 247, top: 280});
    // 864 px: the box and 306 px of margin still fit.
    assert.deepEqual(S.promptPlace({fixedTop: false, height: 550, screen: 864}), {margin: 306, content: 247, top: 360});
    // A scale factor of 2 and 1600 px: cut too.
    const two = S.promptPlace({fixedTop: false, height: 550, scale: 2, screen: 1600});
    assert.deepEqual(two, {margin: 299, content: 247, top: 648});
    // GNOME's own place on a screen shorter than the box.
    assert.deepEqual(S.promptPlace({fixedTop: false, height: 550, screen: 500, own: true}), {margin: null, content: 247, top: 50});
});

test('GNOME 51.2 puts the bottom of the prompt\'s header at the middle: every px of margin lowers it by 1', () => {
    // As GNOME 51.2 lays it out (_getAuthPromptAllocation): the prompt and the margin centred
    // (rounded down), then moved up so that its header ends at that centre (rounded down, never
    // above the screen's top); what it shows begins under the margin. Its header: the picture,
    // the gaps and the name, 174 px and 29 per unit of text scale.
    const gnome512 = (screen, margin, {scale = 1, text = 1, box = 247 + 70, header = 174 + 29 * text} = {}) => {
        const given = Math.min((box + margin) * scale, screen);
        const centre = Math.floor(screen / 2 - given / 2) + given / 2;
        return Math.max(0, Math.floor(centre - header * scale)) + margin * scale;
    };
    const aligned = {fixedTop: false, aligned: true};
    for (const [screen, margin, top] of [[1080, 143, 480], [1152, 147, 520], [1440, 167, 684]]) {
        const p = S.promptPlace({...aligned, screen});
        assert.deepEqual(p, {margin, content: 247, top}, `${screen}`);
        assert.equal(p.top, gnome512(screen, p.margin));
    }
    // The model against real GNOME 51.2 login screens, 800 px tall, with the sizes the prompt
    // had there (a header of 188 px, a px more content than counted): what was seen.
    for (const [m, seen] of [[169, 380], [122, 334], [120, 332], [116, 328], [114, 326]])
        assert.equal(gnome512(800, m, {box: 249 + 75, header: 188}), seen, `margin ${m}`);
    // Under a clock that needs 333 px there, at the first look.
    const real = S.promptPlace({...aligned, screen: 800, above: 333});
    assert.deepEqual(real, {margin: 135, content: 247, top: 332});
    assert.equal(real.top, gnome512(800, real.margin));
    // Large text: the name and the field grow, and the header with the name.
    const large = S.promptPlace({...aligned, textScale: 1.25});
    assert.equal(large.top, 472);
    assert.equal(large.top, gnome512(1080, large.margin, {text: 1.25, box: 265 + 85}));
    // A scale factor of 2: GNOME's px are stage px, a stylesheet's are doubled.
    const two = S.promptPlace({...aligned, scale: 2, screen: 2160});
    assert.equal(two.top, gnome512(2160, two.margin, {scale: 2}));
    assert.equal(two.top, 964);
    // A fixed height from a theme on top moves nothing but GNOME's rounding.
    const tall = S.promptPlace({...aligned, height: 550});
    assert.equal(tall.top, gnome512(1080, tall.margin, {box: 550}));
    assert.ok(Math.abs(tall.top - 480) <= 1, JSON.stringify(tall));
    // What was seen to show sets it as before.
    assert.deepEqual(S.promptPlace({...aligned, content: 279}), {margin: 127, content: 279, top: 464});
    // GNOME's own place: no margin, the header ending at the middle.
    assert.deepEqual(S.promptPlace({...aligned, own: true}), {margin: null, content: 247, top: gnome512(1080, 0)});
    // A fixed top (GNOME 51.0) still goes first.
    assert.deepEqual(S.promptPlace({fixedTop: true, aligned: true}), S.promptPlace({fixedTop: true}));
});

test('GNOME\'s own place for the prompt: no margin of ours, and a guess of where it then begins', () => {
    // GNOME 51.0: its fixed top (275 px above the middle) and its theme's 80 px.
    assert.deepEqual(S.promptPlace({own: true}), {margin: null, content: 247, top: 345});
    assert.deepEqual(S.promptPlace({own: true, screen: 720, above: 330}), {margin: null, content: 247, top: 165});
    assert.deepEqual(S.promptPlace({own: true, scale: 2, screen: 2160}), {margin: null, content: 247, top: 965});
    // GNOME 50: what it shows and the room under it, centred.
    assert.deepEqual(S.promptPlace({own: true, fixedTop: false}), {margin: null, content: 247, top: 382});
    // It is always higher than ours, so more of what GNOME shows under the field fits.
    for (const fixedTop of [true, false]) {
        for (const screen of [600, 720, 768, 864, 1080, 1440])
            assert.ok(S.promptPlace({own: true, fixedTop, screen}).top < S.promptPlace({fixedTop, screen, above: 330}).top, `${fixedTop} ${screen}`);
    }
    // And the stylesheet then says nothing about the prompt's place.
    assert.ok(!S.stylesheet({...GOOD}, {margin: S.promptPlace({own: true}).margin}).includes('margin-top'));
});

test('a long list of users gets a margin that lets it grow downward; a short one stays in the middle', () => {
    // A 1080 px dialog: its middle at 540; here the list may begin at 408 and must end by 1021.
    const at = height => S.listMargin({middle: 540, height, top: 408, bottom: 1021});
    // One or two users (121 and 209 px with "Not listed?") begin lower than that anyway.
    assert.equal(at(121), 0);
    assert.equal(at(209), 0);
    // Three and more would begin higher: 2 px of margin lower the centred list by 1.
    assert.equal(at(297), 33, 'three users: from 391.5 down to 408');
    assert.equal(at(561), 297, 'six users: from 259.5 down to 408, ending at 969');
    // Seven do not fit under 408 any more: as low as still ends at 1021, and no lower.
    assert.equal(at(649), 313, 'seven users: 156.5 px lower, begins at 372');
    assert.equal(at(737), 225, 'eight users: 112.5 px lower');
    assert.equal(at(913), 49);
    // Taller than the room there is: left to GNOME, which scrolls it.
    assert.equal(at(962), 0, 'ends at 1021 by itself');
    assert.equal(at(1200), 0);
    // A stylesheet's px are scaled: half the margin at a scale factor of 2.
    assert.equal(S.listMargin({scale: 2, middle: 1080, height: 1122, top: 816, bottom: 2042}), 297);
    // Something of GNOME's in the way further up (its logo) ends it sooner.
    assert.equal(S.listMargin({middle: 540, height: 561, top: 408, bottom: 954}), 267);
    // Nothing that is not a sane number ever becomes a margin.
    for (const bad of [{}, {middle: NaN, height: 561, top: 408, bottom: 1021}, {middle: 540, height: '561', top: 408, bottom: 1021},
        {middle: 540, height: 0, top: 408, bottom: 1021}, {middle: 540, height: 561, top: null, bottom: 1021},
        {scale: Infinity, middle: 540, height: 561, top: 408, bottom: 1021}])
        assert.equal(S.listMargin(bad), 0, JSON.stringify(bad));
    assert.equal(S.listMargin(), 0);
    assert.equal(S.listMargin({scale: 0.01, middle: 540, height: 561, top: 408, bottom: 1021}), 297, 'a scale under 1 counts as 1');

    // In the stylesheet it is one line in the list's own rule, and only when there is one.
    const box = css => css.match(/\.login-dialog \.login-dialog-user-list-view {[^}]*}/)[0];
    assert.match(box(S.stylesheet({...GOOD}, {list: 297})), /width: 27\.272em;\s*margin-top: 297px; }/);
    for (const none of [{}, {list: 0}, {list: 0.4}, {margin: 155}])
        assert.ok(!box(S.stylesheet({...GOOD}, none)).includes('margin'), JSON.stringify(none));
    assert.match(box(S.stylesheet({...GOOD}, {list: 99999})), /margin-top: 4000px;/, 'never more than a sane number');
    for (const bad of [NaN, '297', null, '1px; } * { color: red'])
        assert.throws(() => S.stylesheet({...GOOD}, {list: bad}), String(bad));
});

test('frost makes the panes of a login screen without the card more solid', () => {
    const row = f => S.stylesheet(S.checkLook(with_({card: false, frost: f})).look)
        .match(/\.login-dialog-user-list-item {[^}]*}/)[0];
    assert.match(row(0), /background-color: rgba\(255, 255, 255, 0\.100\);[^}]*border: 1px solid rgba\(255, 255, 255, 0\.240\);/);
    assert.match(row(1), /background-color: rgba\(255, 255, 255, 0\.170\);[^}]*border: 1px solid rgba\(255, 255, 255, 0\.320\);/);
});

test('the glass values follow the lock screen\'s maths', () => {
    const v = S.glassValues(S.checkLook(with_({dim: 0.28, tint_amount: 0.2, tint: '#ff8000', blur: 60})).look);
    assert.deepEqual(v, {blur: 60, dim: 0.72, tint: [1, 0.502, 0, 0.08000000000000002]});
    // Never darker than the lock screen allows, never more tint than 0.6 (1 * 0.4 here).
    const edge = S.glassValues(S.checkLook(with_({dim: 0.65, tint_amount: 1})).look);
    assert.equal(edge.dim, 0.35);
    assert.equal(edge.tint[3], 0.4);
});

test('the glow picture is made from the tint and the accent only', () => {
    const g = S.glowStyles(S.checkLook(with_({tint: '#000000', accent: '#ffffff'})).look);
    assert.match(g.base, /background-gradient-direction: vertical;/);
    assert.match(g.glow, /background-gradient-direction: radial;/);
    assert.match(g.glow, /rgba\(255, 255, 255, 0\.550\)/);
    assert.equal(S.mix('#000000', '#ffffff', 0.5), '#808080');
});

test('a user\'s picture has no gradient on it: St draws the gradient instead of the picture', () => {
    for (const card of [true, false]) {
        const css = S.stylesheet({...GOOD, card});
        const own = css.match(/\n(\.login-dialog \.user-widget \.user-icon\.user-avatar) \{([^}]*)\}/);
        assert.ok(own, 'a rule for a user with a picture');
        assert.match(own[2], /background-gradient-direction: none;/);
        // Nothing with a gradient names the picture's disc more closely than that rule.
        for (const [, selectors, body] of css.matchAll(/\n([^{}]+)\{([^}]*)\}/g)) {
            if (/background-gradient-direction: (vertical|horizontal|radial)/.test(body))
                assert.ok(!selectors.split(',').some(x => x.includes('.user-avatar') || /user-icon.*:|user-list-item.*user-icon/.test(x)), selectors);
        }
    }
});

test('no widget with a gradient throws a shadow outward, and no edge has a colour of its own at the top', () => {
    // St draws the outer shadow of a box with a gradient as a hard black slab, and it paints
    // every straight side of a border in the top's colour.
    for (const card of [true, false]) {
        const rules = rulesOf(S.stylesheet({...GOOD, card}));
        const gradient = new Set(rules.filter(r => /vertical|horizontal|radial/.test(r.decls['background-gradient-direction'] ?? ''))
            .flatMap(r => r.selectors));
        assert.ok(gradient.size > 10, 'there are gradients to look at');
        for (const {selectors, decls} of rules) {
            assert.ok(!('border-top-color' in decls), selectors.join());
            const shadow = decls['box-shadow'];
            if (!shadow || /^(none|inset )/.test(shadow))
                continue;
            for (const sel of selectors) {
                // The same widget, whatever state it is in.
                const widget = sel.replace(/:[a-z-]+/g, '');
                // The picture's disc: see the test before (a picture is never a gradient).
                if (!/user-icon/.test(widget))
                    assert.ok(![...gradient].some(g => g.replace(/:[a-z-]+/g, '') === widget), sel);
            }
        }
    }
});

test('the only user\'s row is bare, and no rule names it twice in one list of selectors', () => {
    // St gives a rule that names the same thing twice the weight of the last name, and a rule
    // for the focused row then lost against GNOME's.
    const rules = rulesOf(S.stylesheet({...GOOD}));
    const only = rules.filter(r => r.selectors.some(s => s.includes('.fedora-glass-only')));
    assert.ok(only.length >= 3);
    for (const {selectors} of only)
        assert.equal(new Set(selectors).size, selectors.length, selectors.join());
    const bare = only.find(r => r.selectors.some(s => s.endsWith('.fedora-glass-only:focus')));
    assert.deepEqual([bare.decls['background-color'], bare.decls['border-color'], bare.decls.padding], ['transparent', 'transparent', '0']);
    // Without the card there is no dressed row to style.
    assert.ok(!S.stylesheet({...GOOD, card: false}).includes('fedora-glass-only'));
});
