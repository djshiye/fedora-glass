// The login screen's look as data: the values in look.json checked again, the glass
// values for the panes, and the stylesheet text.
//
// Pure functions, and no import but the look shared with the lock screen (locklook.js,
// pure too), so they run (and are tested) anywhere. Only checked values reach the
// stylesheet: colours as #rrggbb and plain numbers. The message is never part of it; it is
// set as a label's text.

import {CARD_PAD, CARD_SIDE, PROMPT_WIDTH, em, menuRules, promptRules, promptSize, promptTop} from './locklook.js';

export const LOOK_VERSION = 1;
export const MESSAGE_MAX = 120;
const HEX = /^#[0-9a-f]{6}$/;
const TOKEN = /^[0-9a-f]{32}$/;
// Control characters (C0, DEL, C1): the root helper removes them, so one here means the
// file was not written by it.
const CONTROL = /[\u0000-\u001f\u007f-\u009f]/u;
const CHOICES = {clock: ['gnome', 'bold', 'thin'], picture: ['wallpaper', 'system', 'glow'],
    fit: ['zoom', 'spanned', 'scaled', 'stretched', 'centered', 'wallpaper']};
const NUMBERS = {tint_amount: [0, 1], frost: [0, 1], dim: [0, 0.65]};
const KEYS = ['version', 'token', 'accent', 'tint', 'tint_amount', 'frost', 'blur', 'dim', 'card', 'clock',
    'picture', 'fit', 'battery', 'message'];
// Added to the contract later (how "My wallpaper" is placed): a look.json from a helper
// that does not write it yet means GNOME's default, zoom. Present, it is checked like the rest.
const OPTIONAL = {fit: 'zoom'};

/**
 * look.json checked field by field, with the bounds of the shared contract. Returns
 * {look, problem}: look is a clean copy, or null with a short reason in problem.
 * Nothing is mended: a file the root helper did not write exactly so is refused whole.
 */
export function checkLook(raw) {
    const bad = problem => ({look: null, problem});
    if (!raw || typeof raw !== 'object' || Array.isArray(raw))
        return bad('not an object');
    for (const k of Object.keys(raw)) {
        if (!KEYS.includes(k))
            return bad(`unknown key ${k.slice(0, 20)}`);
    }
    for (const k of KEYS) {
        if (!Object.hasOwn(raw, k) && !Object.hasOwn(OPTIONAL, k))
            return bad(`missing ${k}`);
    }
    raw = {...OPTIONAL, ...raw};
    if (raw.version !== LOOK_VERSION)
        return bad('version');
    if (typeof raw.token !== 'string' || !TOKEN.test(raw.token))
        return bad('token');
    for (const k of ['accent', 'tint']) {
        if (typeof raw[k] !== 'string' || !HEX.test(raw[k].toLowerCase()))
            return bad(k);
    }
    for (const [k, [lo, hi]] of Object.entries(NUMBERS)) {
        if (typeof raw[k] !== 'number' || !Number.isFinite(raw[k]) || raw[k] < lo || raw[k] > hi)
            return bad(k);
    }
    if (!Number.isInteger(raw.blur) || raw.blur < 10 || raw.blur > 100)
        return bad('blur');
    for (const k of ['card', 'battery']) {
        if (typeof raw[k] !== 'boolean')
            return bad(k);
    }
    for (const [k, list] of Object.entries(CHOICES)) {
        if (!list.includes(raw[k]))
            return bad(k);
    }
    const m = raw.message;
    if (typeof m !== 'string' || [...m].length > MESSAGE_MAX || CONTROL.test(m))
        return bad('message');
    return {look: {...raw, accent: raw.accent.toLowerCase(), tint: raw.tint.toLowerCase()}, problem: ''};
}

// ---- values only reach the stylesheet through these two ----
function hex(v) {
    if (typeof v !== 'string' || !HEX.test(v))
        throw new Error('not a colour');
    return v;
}

function unit(v, lo = 0, hi = 1) {
    if (typeof v !== 'number' || !Number.isFinite(v))
        throw new Error('not a number');
    return Math.max(lo, Math.min(hi, v));
}

function rgb(h) {
    h = hex(h);
    return [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
}

/** a and b (#rrggbb) mixed, t of the way from a to b, as #rrggbb. */
export function mix(a, b, t) {
    const [x, y] = [rgb(a), rgb(b)];
    t = unit(t);
    return `#${x.map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, '0')).join('')}`;
}

function rgba(h, a) {
    return `rgba(${rgb(h).join(', ')}, ${unit(a).toFixed(3)})`;
}

const white = a => `rgba(255, 255, 255, ${unit(a).toFixed(3)})`;

/**
 * What the glass panes need, with the lock screen's maths: the sheet's brightness is
 * 1 - dim (never under 0.35), the tint is the tint colour at tint_amount * 0.4 (never
 * over 0.6).
 */
export function glassValues(look) {
    const [r, g, b] = rgb(look.tint).map(v => Math.round(v / 255 * 10000) / 10000);
    return {
        blur: Math.round(unit(look.blur, 10, 100)),
        dim: Math.max(0.35, Math.min(1, 1 - unit(look.dim, 0, 0.65))),
        tint: [r, g, b, Math.min(0.6, unit(look.tint_amount) * 0.4)],
    };
}

/**
 * The "glow" picture: a soft light of the accent rising into the tint colour. Two
 * inline styles, for a full-screen gradient and a round glow over it. The glass blurs
 * and dims both, as it does a wallpaper.
 */
export function glowStyles(look) {
    const black = '#000000';
    const top = mix(look.tint, black, 0.55);
    const bottom = mix(mix(look.tint, look.accent, 0.35), black, 0.25);
    return {
        base: `background-gradient-direction: vertical; background-color: ${top}; ` +
            `background-gradient-start: ${top}; background-gradient-end: ${bottom};`,
        glow: `background-gradient-direction: radial; background-color: transparent; ` +
            `background-gradient-start: ${rgba(look.accent, 0.55)}; background-gradient-end: ${rgba(look.accent, 0)};`,
    };
}

// Every login screen element we style, under .login-dialog (the panel has its own).
const ROW = '.login-dialog .login-dialog-user-list-view .login-dialog-user-list .login-dialog-user-list-item';
const LINK = '.login-dialog .login-dialog-not-listed-button';
// The only user, shown as the password view shows them (login.js, _dressOnlyUser).
const ONLY = '.login-dialog .login-dialog-user-list-view .login-dialog-user-list .login-dialog-user-list-item.fedora-glass-only';
// A user with a picture. GNOME sets it as the background of the same disc, and St draws
// either a gradient or a picture, never both: with our gradient on it the picture was gone.
const AVATAR = '.login-dialog .user-widget .user-icon.user-avatar';

// ---- where the password prompt stands ----
// It belongs a little under the middle of the screen (promptTop in locklook.js), as on the
// lock screen. GNOME puts its prompt higher: on GNOME 51.0 its top is fixed FIXED_TOP stage
// px above the middle, on GNOME 50 it is centred with the room it keeps under the field for
// messages, on GNOME 51.1 its theme makes it a fixed height that is centred, OFFSET stage px
// lower, and on GNOME 51.2 the bottom of its header (the avatar and the name) stands at the
// middle. A margin above it (a style, nothing is moved by hand) sets it right in all four.
export const MARGIN_MAX = 2000;
export const FIXED_TOP = 275;
export const OFFSET = 50;
// The room GNOME 51.0's own theme keeps above its prompt, in px (GNOME 50, 51.1 and 51.2: none).
const OWN_MARGIN = 80;

/**
 * The margin above GNOME's prompt that brings what it shows to its place (promptTop):
 * {margin (px as in a stylesheet), content (how tall that is, the same px), top (where it
 * then begins, stage px from the screen's top)}.
 *
 * fixedTop: GNOME places the prompt's top at a fixed height (GNOME 51.0). aligned:
 * otherwise, GNOME puts the bottom of the prompt's header at the screen's middle (GNOME
 * 51.2). height: otherwise, the fixed height (px) GNOME's theme gives the prompt, which it
 * then centres OFFSET stage px lower (GNOME 51.1); 0 for none (GNOME 50). scale: the theme's
 * scale factor. textScale: the text scaling factor. screen: the screen's height in stage px.
 * above: stage px to keep free above it (the big clock on a short screen): then it
 * stands lower, as long as GNOME's messages under the field still fit on the screen.
 *
 * content: how tall what the prompt shows really is (px), as measured on the screen
 * (login.js), instead of the usual: a theme nobody knows sizes it otherwise.
 *
 * own: leave the prompt where GNOME puts it (margin null: no margin of ours). GNOME's
 * place is higher, so more fits under the field; login.js asks for it when what GNOME
 * shows there would end below the screen. top is then only a guess (for the clock).
 */
export function promptPlace({fixedTop = true, aligned = false, height = 0, scale = 1, textScale = 1, screen = 1080,
    above = 0, own = false, content: seen = null} = {}) {
    scale = unit(scale, 1, 4);
    textScale = unit(textScale, 0.5, 3);
    screen = unit(screen, 200, 20000);
    above = unit(above, 0, 20000);
    height = unit(height, 0, 20000);
    const way = fixedTop ? 'fixedTop' : aligned ? 'aligned' : height > 0 ? 'offset' : 'centred';
    const {header, room, foot, content: usual} = promptSize(textScale);
    const content = Math.round(seen === null ? usual : unit(seen, 1, 20000));
    // GNOME 51.1: the prompt is as tall as its theme says, or as tall as what is in it (and
    // GNOME's room for a message under the field; the rest of the box is empty).
    const box = Math.max(height, content + room);
    const middle = screen / 2;
    // Where what the prompt shows begins with a margin of m px above it (stage px), as
    // GNOME lays it out. GNOME 51.0: its fixed top and the margin. GNOME 50: the prompt
    // (margin, content and room) is centred, so every 2 px of margin lower it by 1.
    // GNOME 51.1: the same with its fixed height, and OFFSET lower (rounded down, as there);
    // but it gives the prompt no more than the screen's height, the margin included: cut
    // so, the box begins OFFSET under the screen's top, and every px of margin lowers it by 1.
    // GNOME 51.2: the prompt and its margin centred as on GNOME 50 (rounded down) and then
    // moved so that its header ends at that centre: every px of margin lowers it by 1.
    const cut = m => (box + m) * scale > screen;
    const given = m => Math.min((box + m) * scale, screen);
    const headerTop = m => Math.max(0, Math.floor(Math.floor(middle - given(m) / 2) + given(m) / 2 - header * scale));
    const at = {
        fixedTop: m => middle - FIXED_TOP + m * scale,
        centred: m => middle + (m - content - room) * scale / 2,
        offset: m => Math.floor(middle - given(m) / 2) + OFFSET + m * scale,
        aligned: m => headerTop(m) + m * scale,
    }[way];
    // ...and the margin that makes it begin at top.
    const centredBox = top => 2 * (top - middle - OFFSET) / scale + box;
    const marginFor = {
        fixedTop: top => (top - (middle - FIXED_TOP)) / scale,
        centred: top => 2 * (top - middle) / scale + content + room,
        offset: top => cut(centredBox(top)) ? (top - OFFSET - Math.floor(middle - screen / 2)) / scale
            : centredBox(top),
        aligned: top => (top - Math.max(0, Math.floor(middle - header * scale))) / scale,
    }[way];
    if (own)
        return {margin: null, content, top: Math.round(fixedTop ? middle - FIXED_TOP + OWN_MARGIN * scale : at(0))};
    const top = promptTop({screen, content: content * scale, foot: foot * scale, above});
    const margin = Math.round(unit(marginFor(top), 0, MARGIN_MAX));
    return {margin, content, top: Math.round(at(margin))};
}

// ---- where the list of users stands ----
/**
 * The margin above GNOME's list of users (px as in a stylesheet) that lets a long list
 * grow downward. GNOME keeps the list in the middle of its dialog, so a long one reaches
 * as far up as down. The margin lowers it until it begins at `top`, as far as it then
 * still ends by `bottom`; a list that begins lower than `top` anyway (a short one) gets
 * none and stays in the middle. GNOME centres the list with its margin, so every 2 px of
 * margin lower it by 1.
 *
 * middle: the middle of GNOME's dialog; height: how tall the list is with "Not listed?";
 * top: where the list should begin; bottom: where it must end (all stage px down the
 * screen). scale: the theme's scale factor.
 */
export function listMargin({scale = 1, middle, height, top, bottom} = {}) {
    if (![scale, middle, height, top, bottom].every(Number.isFinite) || height <= 0)
        return 0;
    const lower = Math.min(top - (middle - height / 2), bottom - (middle + height / 2));
    return lower >= 1 ? Math.round(unit(2 * lower / unit(scale, 1, 4), 0, 4000)) : 0;
}

/**
 * The stylesheet for the login screen, from checked values. The user list and the
 * password prompt each sit on one card of real glass (drawn under them by login.js), so
 * what is on the card is quiet: a user is a plain row that lights up softly under the
 * pointer and when chosen, and "Not listed?" is a line of text under the rows. The password
 * field, the buttons and GNOME's menus in the corners are the lock screen's (locklook.js).
 * Without the card (look.card off) each user is a small pane of glass of its own. The glass
 * is always dark (its ceiling keeps white text at 5.8:1 or more), so every text is set white,
 * in dark and in light style alike: the light style's dark text would not read on it.
 *
 * margin: px above GNOME's prompt (promptPlace), or null to leave it where GNOME puts it.
 * list: px above GNOME's list of users (listMargin), 0 to leave it in the middle.
 */
export function stylesheet(look, {margin = null, list = 0} = {}) {
    const accent = hex(look.accent);
    const frost = unit(look.frost);
    const pane = 0.10 + 0.07 * frost;         // white in a pane of its own: clear glass to frost
    const edge = 0.24 + 0.08 * frost;         // a bright rim, as on the desktop's glass
    // Without the card. Plain colours: St gives a box with a gradient a hard slab for a shadow.
    const shade = '0 6px 24px rgba(0, 0, 0, 0.26)';
    // A row on the card: nothing until it is pointed at or chosen. Pointed at, it gets a
    // little light; the row that has the keyboard is lit more and has a clear white rim,
    // so the two are never mistaken for each other. GNOME's accent ring around it is
    // taken off (!important, as GNOME sets it so): the lit rim says the same on glass.
    const rows = look.card ? `${ROW} {
  background-color: transparent;
  background-gradient-direction: none;
  border: 1px solid transparent;
  border-radius: 20px;
  box-shadow: none;
  color: #ffffff; }
${ROW}:hover {
  background-color: ${white(0.07)}; }
${ROW}:selected,
${ROW}:focus,
${ROW}.fedora-glass-picked {
  background-color: ${white(0.12)};
  border-color: ${white(0.46)};
  box-shadow: none !important; }
${ROW}:selected:hover,
${ROW}:focus:hover {
  background-color: ${white(0.16)}; }
${ROW}:active,
${ROW}:active:hover,
${ROW}:active:focus {
  background-color: ${white(0.21)}; }` : `${ROW} {
  background-color: ${white(pane)};
  background-gradient-direction: none;
  border: 1px solid ${white(edge)};
  color: #ffffff;
  border-radius: 18px;
  box-shadow: ${shade}; }
${ROW}:hover {
  background-color: ${white(pane + 0.05)}; }
${ROW}:selected,
${ROW}:focus {
  background-color: ${white(pane + 0.05)};
  border-color: ${white(0.54)};
  box-shadow: ${shade} !important; }
${ROW}:active,
${ROW}:active:hover,
${ROW}:active:focus {
  background-color: ${white(pane + 0.11)}; }`;
    // GNOME 50 gives the box inside its prompt the prompt's own style class: the room is
    // for the prompt only.
    const place = margin === null ? ['', ''] : [`
  margin-top: ${Math.round(unit(margin, 0, MARGIN_MAX))}px;`, `
.login-dialog .login-dialog-prompt-layout .login-dialog-prompt-layout {
  margin-top: 0px; }`];
    // The only user: no row around them, but a light around their picture (login.js,
    // _lightPortrait) while they have the keyboard or the pointer. Their
    // name has as much room as in the prompt, so the same one shows (GNOME takes the login name
    // for a full name that has no room).
    // The big picture's shadow on the card is one of our own (login.js, _placeShade). Two rules
    // for it: St gives a rule that names the same thing twice the weight of the last name.
    const bare = `  background-color: transparent;
  background-gradient-direction: none;
  border-color: transparent;
  box-shadow: none !important;`;
    const only = look.card ? `${['', ':hover', ':selected', ':focus', ':selected:hover', ':focus:hover', ':active', ':active:hover',
        ':active:focus'].map(x => ONLY + x).join(',\n')} {
  padding: 0;
  border-width: 0;
${bare} }
${ONLY} .user-widget.vertical {
  padding: 0px ${CARD_SIDE - CARD_PAD}px; }
${ONLY} .user-widget .user-icon {
  box-shadow: none; }
.login-dialog .user-widget.vertical .user-icon {
  box-shadow: none; }` : '';
    const listPlace = Math.round(unit(list, 0, 4000));
    return `/* Fedora Glass login screen (made by the add-on from look.json). */
.login-dialog {
  background-color: transparent;
  background-gradient-direction: none;
  color: #ffffff; }
${promptRules('.login-dialog', accent)}
.login-dialog .login-dialog-prompt-layout {
  padding: 0;${place[0]}
  background-color: transparent;
  border-width: 0;
  box-shadow: none; }${place[1]}
.login-dialog .login-dialog-user-selection-box {
  padding-top: 4em;
  padding-bottom: 4em; }
.login-dialog .login-dialog-user-list-view {
  width: ${em(PROMPT_WIDTH)};${listPlace ? `
  margin-top: ${listPlace}px;` : ''} }
.login-dialog .login-dialog-user-list-view .login-dialog-user-list {
  margin: 0 ${look.card ? CARD_PAD : 0}px;
  spacing: ${look.card ? 4 : 12}px; }
${rows}
${LINK} {
  width: ${em(PROMPT_WIDTH - 2 * CARD_PAD)};
  margin: 4px ${em(CARD_PAD)} 0px ${em(CARD_PAD)};
  padding: 0;
  background-color: transparent;
  border-width: 0;
  border-radius: 12px;
  box-shadow: none; }
${LINK}:hover {
  background-color: ${white(0.08)}; }
${LINK}:focus,
${LINK}:focus:hover {
  background-color: ${white(0.12)};
  box-shadow: inset 0 0 0 1px ${white(0.46)} !important; }
${LINK}:active,
${LINK}:active:hover,
${LINK}:active:focus {
  background-color: ${white(0.21)}; }
.login-dialog .login-dialog-not-listed-label {
  min-height: ${em(20)};
  padding: 6px;
  font-weight: 500;
  text-align: center;
  color: ${white(0.86)}; }
${LINK}:focus .login-dialog-not-listed-label,
${LINK}:hover .login-dialog-not-listed-label {
  color: #ffffff; }
.login-dialog .user-widget .user-icon {
  background-color: ${white(pane)};
  background-gradient-direction: vertical;
  background-gradient-start: ${mix(accent, '#ffffff', 0.18)};
  background-gradient-end: ${mix(accent, '#000000', 0.32)};
  border: 1px solid ${white(0.42)}; }
${AVATAR} {
  background-color: transparent;
  background-gradient-direction: none; }
${only}
.login-dialog .login-dialog-user-list-item .user-widget .user-icon {
  box-shadow: 0 3px 10px rgba(0, 0, 0, 0.22); }
.login-dialog .user-widget .user-icon StIcon {
  color: #ffffff; }
.login-dialog .login-dialog-user-list-item .user-widget-label {
  font-weight: 500; }
.login-dialog .user-widget-label,
.login-dialog .login-dialog-user-list-item .user-widget-label,
.login-dialog .login-dialog-banner,
.login-dialog .login-dialog-auth-list-label {
  color: #ffffff; }
#panel.login-screen {
  background-color: transparent; }
#panel.login-screen .panel-button,
#panel.login-screen .panel-button .system-status-icon,
#panel.login-screen .panel-button .clock {
  color: #ffffff; }
${menuRules(accent)}
`;
}
