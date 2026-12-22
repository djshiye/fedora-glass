// How the lock screen's glass looks: the sheet over the wallpaper, the card behind
// the password prompt, the big clock and the small glass chips. Shared by the lock
// screen (lock.js, lockwidgets.js) and the login screen add-on, which copies this
// file next to its own, so both screens look the same.
//
// Plain values and pure functions only: no imports, so it loads anywhere (the login
// screen runs a GNOME Shell without the desktop extension).

// ---- the clock ----
// The date and the user's name are the same size and weight, so the clock, the date and the
// name read as one voice. The digits' size comes from the screen (clockStyle).
const LINE = 'font-size: 18pt;';
export const CLOCK_STYLES = {
    bold: {time: 'font-weight: 800; letter-spacing: -3px;', date: `${LINE} font-weight: 600;`, size: 96},
    thin: {time: 'font-weight: 300; letter-spacing: -2px;', date: `${LINE} font-weight: 500;`, size: 104},
};
// GNOME keeps two lines of room between its clock's parts, and the date floated away from
// the time. The digits' own line height leaves enough.
export const CLOCK_BOX = 'spacing: 0; color: #ffffff;';

/**
 * The clock's labels as inline styles for a screen that many px tall, {time, date}, or null
 * for GNOME's own clock: the digits take the same part of the screen everywhere, within
 * what still reads as a clock on a small screen and does not shout on a big one.
 */
export function clockStyle(name, screen) {
    const s = CLOCK_STYLES[name];
    if (!s)
        return null;
    const share = Math.max(0.65, Math.min(1.25, (Number.isFinite(screen) ? screen : 1080) / 1152));
    return {time: `font-size: ${Math.round(s.size * share)}pt; ${s.time}`, date: s.date};
}

// ---- where things stand (px at a theme scale of 1; the same on both screens) ----
export const PORTRAIT = 144;           // the user's picture: half of it stands out of the card
export const PORTRAIT_GAP = 14;        // px between the picture and the name
export const NAME_GAP = 16;            // ... and between the name and the field
export const CARD_PAD = 16;            // px of glass around the list of users
export const CARD_FOOT = 36;           // px of card under the password field
export const CARD_FOOT_TEXT = 24;      // ... and under a line of text, which has air of its own
export const CARD_SIDE = 28;           // px of card beside the prompt, at least
export const CARD_RADIUS = 36;
export const PROMPT_AT = 0.56;         // how far down the screen the middle of the prompt stands
export const CLOCK_AT = 0.5;           // where the clock stands in the room above the picture
export const CLOCK_GAP = 24;           // px kept free between the clock's block and the picture
const GRID = 4;                        // places in steps of 4 px are whole pixels at 125, 150 and 175 % too

// What GNOME's prompt shows, as styled by promptRules, grows with the font: the name's line,
// the field, the caps lock line and a message of three lines (px at a text scaling factor of 1).
export const NAME_LINE = 29, FIELD_LINE = 44, CAPS_LINE = 17, MESSAGE_LINES = 60;
export const CAPS_GAP = 8;             // px between the field and the caps lock line
export const MESSAGE_GAP = 10;         // ... and above a message

/**
 * How tall the prompt is, in px at a theme scale of 1: header (the picture and the name, down
 * to the field), content (down to the field's bottom), room (what GNOME always keeps under the
 * field for a message) and foot (all that may come under the field, and the card's own edge).
 */
export function promptSize(textScale = 1) {
    const header = PORTRAIT + PORTRAIT_GAP + NAME_GAP + NAME_LINE * textScale;
    const room = MESSAGE_GAP + MESSAGE_LINES * textScale;
    return {header, room, content: Math.round(header + FIELD_LINE * textScale),
        foot: room + CAPS_GAP + CAPS_LINE * textScale + CARD_FOOT_TEXT};
}

/**
 * Where the prompt begins (stage px from the screen's top; the top of the user's picture).
 * Its middle stands PROMPT_AT down the screen, lower when the clock needs the room above
 * (above: px to keep free), and always high enough for what may still come under the field
 * (foot: px, GNOME's messages and the card's own edge), which goes first. end: where the room
 * for it ends (the screen's bottom, unless something stands there).
 */
export function promptTop({screen, content, foot = 0, above = 0, end = screen}) {
    const top = Math.max(above, screen * PROMPT_AT - content / 2);
    const lowest = end - content - foot;
    return Math.max(0, Math.min(Math.round(top / GRID), Math.floor(lowest / GRID)) * GRID);
}

/** Where the clock's block (h px tall) begins above a prompt that begins at limit, or null for no room. */
export function clockTop({limit, h, least}) {
    const y = Math.max(least, Math.round((limit - h) * CLOCK_AT / GRID) * GRID);
    return y + h + CLOCK_GAP <= limit ? y : null;
}

/**
 * How far to move a part of GNOME's lock screen for it to stand in the middle to the pixel, as
 * on the login screen. GNOME gives the clock and the prompt as much width as the widest of
 * both and the line under them has, and rounds twice: each could stand a px to the side.
 * width: the screen's; x: where the box around the part begins; part: its place in that box.
 */
export function aside(width, x, part) {
    if (!part || part.x2 <= part.x1)
        return 0;
    const off = Math.floor((width - part.x2 + part.x1) / 2) - x - part.x1;
    return Math.abs(off) <= 2 ? off : 0;
}

const RISE = 16;                       // px the prompt comes up from as it fades in

/**
 * The lock screen on its way from the clock (p = 0) to the password prompt (p = 1): {clock:
 * {y, opacity}, prompt: {rise, opacity}, hint}, opacities from 0 to 1. The clock goes from
 * where it rests to above the prompt, and the prompt comes in under it once the clock has left
 * that place. rest: where the clock rests; room: where it stands above the prompt, or null: no
 * room for both, so it makes way. still: less motion is asked for: both cross-fade in place.
 */
export function lockWay(p, {rest, room, still = false}) {
    const part = (a, b) => Math.max(0, Math.min(1, (p - a) / (b - a)));
    const come = part(0.3, 1);
    const prompt = {rise: still ? 0 : RISE * (1 - come), opacity: come};
    const hint = 1 - part(0, 0.4);
    if (room === null)
        return {clock: {y: rest, opacity: 1 - part(0, 0.6)}, prompt, hint};
    if (still)
        return {clock: {y: p < 0.5 ? rest : room, opacity: Math.abs(1 - 2 * p)}, prompt, hint};
    return {clock: {y: rest + (room - rest) * p, opacity: 1}, prompt, hint};
}

// ---- the glass ----
// The sheet is calm: no pointer light, no motion, no colour bleed. Its ceiling
// keeps the white clock readable on any wallpaper: at most linear Y 0.13, which
// is 5.8:1 against white.
export const SHEET_CEILING = 0.13;
// The card sits a little deeper than the sheet on bright wallpapers (6.6:1), so the
// name and the messages on it stay readable too.
export const CARD_CEILING = 0.11;

/**
 * c: {blur, dim (sheet brightness), tint: [r, g, b, a]}. The wallpaper, softly blurred, in
 * its own colours. Darkening and tint start gently (by their square) and reach their full
 * strength at the sliders' ends: straight, a little of each laid a grey film over a dark
 * sky, whose black corners went from rgb(5, 4, 15) to rgb(14, 16, 25).
 */
export function sheetLook(c) {
    const [r, g, b, a] = c.tint;
    const dark = 1 - c.dim;
    return {blur: c.blur, refraction: 34, bend: 40, depth: 0.2, dispersion: 0.25, saturation: 1.18,
        brightness: 1 - 0.94 * dark * dark, tint: [r, g, b, 2.5 * a * a], highlight: 0.5, bleed: 0,
        pointerLight: 0, motion: 0, adapt: 0, shadow: 0, ceiling: SHEET_CEILING, solid: 1, rim: 0,
        // The weather frost is for the desktop's glass: it comes back in the same moment as
        // the unlock, while this glass is still sliding away.
        frostless: 1};
}

/**
 * The card is a real lens: it looks at the wallpaper itself, not at the blurred sheet, so it
 * has something to bend along its edge, in brighter colours than the sheet around it. It is
 * nearly as soft as the sheet: a clearer one put the shapes of a busy picture behind the name.
 */
export function cardLook(c) {
    const s = sheetLook(c);
    const [r, g, b, a] = s.tint;
    return {...s, blur: Math.max(16, Math.min(40, Math.round(c.blur * 0.85))), refraction: 46, bend: 34,
        depth: 0.4, dispersion: 0.4, saturation: 1.5, brightness: Math.min(1, s.brightness + 0.15),
        tint: [r, g, b, a * 0.6], highlight: 1, ceiling: CARD_CEILING, shadow: 0.35, solid: 0, rim: 1};
}

// ---- GNOME's buttons ----
const w = a => `rgba(255, 255, 255, ${a})`;
// The buttons are the soft ones of the desktop's menus (its "Softer glass"), also when another
// style is picked there: white at the top, at the bottom and on the edge the light falls on.
// These two screens have few buttons and one calm look, and the login screen is not told the
// desktop's choice.
const GLASS = {rest: [0.15, 0.09, 0.197], hover: [0.23, 0.16, 0.275], press: [0.07, 0.11, 0.069], off: [0.06, 0.06, 0.098]};
// A button that is on: how much of its colour is left beside white at the top and black at
// the bottom (%), and the light on its edge.
const ON = {rest: ['#ffffff, 94%', '#000000, 90%', 0.283], hover: ['#ffffff, 93%', '#ffffff, 97%', 0.383],
    press: ['#000000, 88%', '#000000, 95%', 0.099]};

const ink = (a = 1) => `rgba(244, 245, 249, ${a})`;     // the words of the desktop's dark menus

// The keyboard's ring: round what is made of glass, and round what is filled with the accent, where
// one of its own blue would not show.
const ringColour = accent => `st-transparentize(st-mix(${accent}, #ffffff, 70%), 0.1)`;
const ring = accent => `inset 0 0 0 2px ${ringColour(accent)} !important`;
const WHITE_RING = `inset 0 0 0 2px ${w(0.92)} !important`;

const states = (list, ...ends) => ends.flatMap(end => list.map(s => s + end)).join(',\n');
const face = (top, bottom, light) => `  background-gradient-direction: vertical;
  background-gradient-start: ${top};
  background-gradient-end: ${bottom};
  box-shadow: inset 1px 1px 1px 0 ${w(light)};`;
const glassFace = ([top, bottom, light]) => face(w(top), w(bottom), light);

/**
 * GNOME's buttons in list (selectors) as glass buttons, in every state GNOME styles: one it
 * is not told about would keep the look at rest. accent: a CSS colour. words: the colour of what
 * is on them.
 */
export function buttonRules(list, accent, words = '#ffffff') {
    return `${states(list, '')} {
  color: ${words};
  border: 1px solid ${w(0.085)};
${glassFace(GLASS.rest)} }
${states(list, ':hover')} {
  color: ${words};
${glassFace(GLASS.hover)} }
${states(list, ':active', ':active:hover')} {
  color: ${words};
${glassFace(GLASS.press)} }
${states(list, ':insensitive')} {
  color: ${w(0.45)};
${glassFace(GLASS.off)} }
${states(list, ':focus', ':focus:hover')} {
  color: ${words};
  box-shadow: ${ring(accent)}; }`;
}

// What the accent is where it fills something: a little deeper than picked, so white words on it
// read well (GNOME's blue: 5.3 to 1).
const deep = accent => `st-darken(${accent}, 10%)`;

// The same buttons filled with the accent: while they are on (:checked), or the one that Enter
// presses (:default).
function onRules(list, accent, on = ':checked') {
    const onFace = ([top, bottom, light]) => face(`st-mix(${deep(accent)}, ${top})`, `st-mix(${deep(accent)}, ${bottom})`, light);
    return `${states(list, on)} {
  color: #ffffff;
  border-color: ${w(0.12)};
${onFace(ON.rest)} }
${states(list, `${on}:hover`)} {
  color: #ffffff;
${onFace(ON.hover)} }
${states(list, `${on}:active`, `${on}:active:hover`)} {
  color: #ffffff;
${onFace(ON.press)} }
${states(list, `${on}:insensitive`)} {
  color: ${ink(0.7)};
  border-color: transparent;
  background-color: st-transparentize(${deep(accent)}, 0.62);
  background-gradient-direction: none;
  box-shadow: none; }
${states(list, `${on}:focus`, `${on}:focus:hover`)} {
  color: #ffffff;
  box-shadow: ${WHITE_RING}; }`;
}

// ---- GNOME's password prompt on the card ----
/**
 * The width GNOME gives its prompt, and so the card's (px, said in em: it grows with the font):
 * the field, and a disc's room on each side. A multiple of 8, as the picture's is: in the middle
 * of a 2560 px wide screen at 125 % both begin on a whole pixel then, and the field with them.
 * Half a pixel off, St cuts the round ends flat.
 */
export const PROMPT_WIDTH = 400;
// Not see-through: two pictures over each other, while one takes over from the other on the
// login screen, had a brighter edge than one.
const PORTRAIT_EDGE = '#e6e3ec';
const PORTRAIT_SHADOW = '0 10px 30px rgba(0, 0, 0, 0.40)';
// The same shadow from a disc of our own under the picture, for the login screen (login.js,
// _placeShade): smaller than the picture, so that it never shows beside it, and all but clear
// (St gives a box without any colour no shadow, and one with the least of it a whole one).
export const SHADE_IN = 2;
export const PORTRAIT_SHADE = `width: ${PORTRAIT - 2 * SHADE_IN}px; height: ${PORTRAIT - 2 * SHADE_IN}px; ` +
    `border-radius: ${PORTRAIT / 2}px; background-color: rgba(0, 0, 0, 0.01); ` +
    `box-shadow: 0 10px 30px ${SHADE_IN}px rgba(0, 0, 0, 0.40);`;
// The only user's picture has the keyboard, or is pointed at (login.js, _lightPortrait): its edge
// is twice as wide, with a soft light around it. The light alone was 1.9 to 1 on the sky, the edge
// has 4.5 and more. It begins under the picture's own edge, so that no sky shows between the two.
export const GLOW_OUT = 2;             // px it stands out beyond the picture (_placeShade gives it its size)
export const PORTRAIT_GLOW = `border: ${GLOW_OUT + 1}px solid ${PORTRAIT_EDGE}; border-radius: 999px; ` +
    'background-color: rgba(255, 255, 255, 0.01); box-shadow: 0 0 30px 4px rgba(240, 236, 250, 0.40);';
// The round buttons in the screen's lower corner, and the wide ones: a list of ways to log in,
// a login in the browser, and parental controls.
const CORNERS = ['a11y-button', 'switch-user-button', 'login-dialog-auth-menu-button', 'login-dialog-session-list-button'];
const WIDE = ['login-dialog-auth-list-item', 'login-button', 'web-login-prompt-button', 'parental-controls-shield-button'];

// The eye and the arrow in the field, in em (they grow with the font, as the field does): discs of
// 36 px as the Back button's, 4 px apart and 4 px inside the field, where the last one shares its
// middle with the round end. Multiples of 4: whole pixels at 125 % too, or their edge was cut flat
// below. The field's own line is 1 px.
export const em = px => `${Math.round(px / 14.667 * 1000) / 1000}em`;
const DISC = 36, DISC_GAP = 4, DISC_IN = 4;

/**
 * The style rules for GNOME's prompt, the same on the lock screen (lock.css, checked by a
 * test) and the login screen (style.js). root: the dialog's class; accent: a CSS colour.
 * GNOME's own ring around a field that has the keyboard is !important, so ours is too. The
 * label without a class is an empty one that GNOME keeps where the caps lock line may come:
 * it gets no room, so a message always stands the same way under the field. A message has room
 * for three lines: GNOME's lock screen counts its lines for more width than it then gives it,
 * and a line more than the room was cut off. The font size is
 * GNOME's own, said again: as the screen unlocks, the user's theme is back before GNOME's lock
 * screen is gone, and with another size (Orchis has 10pt) the prompt shrank on its way out.
 *
 * The heights in here are what promptSize counts with: change them together.
 */
export function promptRules(root, accent) {
    return `${root} {
  font-size: 11pt; }
${root} .login-dialog-prompt-layout {
  width: ${em(PROMPT_WIDTH)};
  min-width: ${em(PROMPT_WIDTH)};
  spacing: 0px; }
${root} .user-widget.vertical {
  spacing: ${PORTRAIT_GAP}px;
  padding-left: ${CARD_SIDE}px;
  padding-right: ${CARD_SIDE}px; }
${root} .user-widget.vertical .user-icon {
  icon-size: ${PORTRAIT}px;
  border: 2px solid ${PORTRAIT_EDGE};
  box-shadow: ${PORTRAIT_SHADOW}; }
${root} .user-widget.vertical .user-icon StIcon {
  padding: 30px; }
${root} .user-widget.vertical .user-widget-label {
  font-size: 18pt;
  font-weight: 500;
  margin-bottom: ${NAME_GAP}px;
  color: #ffffff;
  text-shadow: 0 1px 3px rgba(0, 0, 0, 0.35); }
${root} .login-dialog-input-well {
  margin: 0px;
  spacing: 0px; }
${root} .login-dialog-button-box {
  height: auto;
  min-height: 3em;
  spacing: 12px; }
${root} .login-dialog-prompt-entry-area {
  margin: 0px; }
${root} .login-dialog-prompt-entry,
${root} .login-dialog-prompt-entry:hover,
${root} .login-dialog-prompt-entry:focus,
${root} .login-dialog-prompt-entry:insensitive {
  background-color: rgba(0, 0, 0, 0.30);
  background-gradient-direction: vertical;
  background-gradient-start: rgba(0, 0, 0, 0.38);
  background-gradient-end: rgba(0, 0, 0, 0.24);
  border: 1px solid ${w(0.30)};
  border-radius: 999px;
  padding: 0px 16px;
  min-width: 14em;
  color: #ffffff;
  caret-color: #ffffff;
  selection-background-color: ${accent};
  selected-color: #ffffff;
  box-shadow: none !important; }
${root} .login-dialog-prompt-entry:hover {
  border-color: ${w(0.44)}; }
${root} .login-dialog-prompt-entry:focus {
  border-color: ${w(0.70)}; }
${root} .login-dialog-prompt-entry StLabel.hint-text {
  color: ${w(0.72)}; }
${root} .login-dialog-prompt-entry StLabel.hint-text:ltr {
  margin: 0px 0px 0px 8px; }
${root} .login-dialog-prompt-entry StLabel.hint-text:rtl {
  margin: 0px 8px 0px 0px; }
${root} StPasswordEntry.login-dialog-prompt-entry:ltr {
  padding: 0px ${em(DISC_IN - 1)} 0px 16px; }
${root} StPasswordEntry.login-dialog-prompt-entry:rtl {
  padding: 0px 16px 0px ${em(DISC_IN - 1)}; }
${root} .login-dialog-prompt-entry-area .login-dialog-prompt-entry:ltr {
  padding: 0px ${em(DISC_IN + DISC + DISC_GAP - 1)} 0px 16px; }
${root} .login-dialog-prompt-entry-area .login-dialog-prompt-entry:rtl {
  padding: 0px 16px 0px ${em(DISC_IN + DISC + DISC_GAP - 1)}; }
${root} .login-dialog-prompt-entry StIcon.peek-password,
${root} .login-dialog-button.next-button {
  color: ${w(0.86)};
  background-color: transparent !important;
  background-gradient-direction: none;
  border: 0px;
  border-radius: 999px;
  box-shadow: none; }
${root} .login-dialog-prompt-entry StIcon.peek-password {
  padding: ${em((DISC - 16) / 2)}; }
${root} .login-dialog-button.next-button {
  width: ${em(DISC)};
  height: ${em(DISC)};
  padding: 0px; }
${root} .login-dialog-default-button-well :ltr {
  margin: 0px ${em(DISC_IN)} 0px 0px; }
${root} .login-dialog-default-button-well :rtl {
  margin: 0px 0px 0px ${em(DISC_IN)}; }
${root} .login-dialog-default-button-well StIcon:ltr,
${root} .login-dialog-default-button-well StIcon:rtl {
  margin: 0px; }
${root} .login-dialog-prompt-entry StIcon.peek-password:hover,
${root} .login-dialog-button.next-button:hover {
  color: #ffffff;
  background-color: ${w(0.16)} !important; }
${root} .login-dialog-button.next-button:active,
${root} .login-dialog-button.next-button:active:hover {
  color: #ffffff;
  background-color: ${w(0.24)} !important; }
${root} .login-dialog-button.next-button:insensitive {
  color: ${w(0.45)}; }
${buttonRules(['cancel-button', ...CORNERS].map(c => `${root} .login-dialog-button.${c}`)
        .concat(WIDE.map(c => `${root} .${c}`)), accent)}
${root} .login-dialog-button.cancel-button {
  width: 34px;
  height: 34px;
  margin: 0px;
  padding: 0px;
  border-radius: 999px; }
${root} .login-dialog-auth-list-item {
  margin: 0px 0px 6px 0px;
  border-radius: 20px; }
${root} .login-dialog-auth-list-item-subtitle {
  color: ${w(0.72)}; }
${root} .login-dialog-auth-list {
  margin: 0px; }
${root} .login-dialog-auth-list-title {
  margin: 0px 0px 6px 0px;
  padding: 0px;
  min-height: 0px;
  text-align: center;
  color: #ffffff !important;
  background-color: transparent !important; }
${root} .login-dialog-auth-list-title-label {
  padding: 0px; }
${root} .login-dialog-input-well > StLabel,
${root} .login-dialog-prompt-layout .login-dialog-prompt-layout > StLabel {
  font-size: 1px;
  height: 0px;
  padding: 0px; }
${root} .login-dialog-input-well > .caps-lock-warning-label,
${root} .login-dialog-prompt-layout .login-dialog-prompt-layout > .caps-lock-warning-label {
  height: auto;
  font-size: 10pt;
  font-weight: 500;
  padding: ${CAPS_GAP}px 0px 0px 0px;
  color: ${w(0.90)}; }
${root} .login-dialog-input-well > .login-dialog-message,
${root} .login-dialog-prompt-layout .login-dialog-prompt-layout > .login-dialog-message {
  height: auto;
  font-size: 11pt;
  margin: 0px;
  padding: ${MESSAGE_GAP}px ${CARD_SIDE}px 0px ${CARD_SIDE}px;
  min-height: 4.1em;
  color: ${w(0.92)}; }
${root} .login-dialog-input-well > .login-dialog-message-warning,
${root} .login-dialog-prompt-layout .login-dialog-prompt-layout > .login-dialog-message-warning {
  color: #ffd9a0; }`;
}

// ---- GNOME's menus, dialogs and messages over the sky ----
// Our own style classes on GNOME's widgets: on the group of its questions while what is behind one
// makes way for it, on a message that shows what is in it, and on a menu that opens over
// something (solidMenus in promptcard.js).
export const ALONE = 'fedora-glass-alone';
export const DETAILS = 'fedora-glass-details';
export const SOLID = 'fedora-glass-solid';
// Menus and questions are what people also meet on the desktop, so all in them looks as it does
// there (glass.css.tpl, dark; test_one_product.py compares the two): words, lines, lit rows,
// switches, corners.
// The desktop's corners (radius.py), in px: small things in a box, buttons, menus and messages,
// questions. The lock screen gets those of the "Corner roundness" slider (lock.js). The login
// screen keeps these, the usual ones: it isn't told about the slider, as what an administrator's
// rights write there stays small.
export const LADDER = {xs: 8, s: 12, m: 16, l: 24};
const TILES = ['.quick-toggle', '.quick-toggle-has-menu .quick-toggle-menu-button'];
const LEVEL = '.keyboard-brightness-level .icon-button';        // how bright a laptop's keyboard is: off, low, high
const PLAIN = '.quick-settings .icon-button.flat';              // beside a slider: the speaker, an arrow
const ROWS = '.popup-menu-item';
const ANSWER = '.modal-dialog .modal-dialog-button-box .modal-dialog-button';
const SHOT = '.screenshot-ui-type-button', POINTER = '.screenshot-ui-show-pointer-button';
const NOTES = ['.message', '.unlock-dialog-notification-source'].map(c => `.unlock-dialog-notifications-container ${c}`);
// One plain colour and not a gradient: St gives a box with a gradient a hard black slab for a
// shadow. A clear outline as wide as the shadow reaches (1.5 times its blur, and the 12 px it is
// lower): St asks for new pixels only as far as the blur, and cut the rest off in a straight line,
// which showed round a menu on a bright sky. And one colour for the whole edge: St paints every
// straight side in the top's colour and only the round corners in their own, so a brighter top
// breaks at the lower corners.
const PANE = (color) => `  color: ${ink()};
  background-color: ${color};
  background-gradient-direction: none;
  border: 1px solid ${w(0.24)};
  box-shadow: 0 12px 48px 0 rgba(0, 0, 0, 0.30);
  outline: 84px solid transparent;`;
const OPAQUE = '#272532';       // such a pane that nothing shines through
const HINT = 'rgb(32, 33, 39)';         // the solid grey of the desktop's small things: hints, a round X
const WELL = 'rgba(32, 33, 39, 0.62)';  // what something lies in: a password field, the halves of a switch

/**
 * GNOME's menus on these two screens (quick settings, power, accessibility, sessions,
 * keyboard layouts), its dialogs and its volume display, in plain rules. What is behind a menu
 * here is our soft sky, so a see-through box shows it as glass would, without a pane of its own.
 * A question (GNOME's modal dialogs) stands where the clock and the card are: they make way for
 * it (Aside in promptcard.js), and then it is a pane of glass on the sky like the messages
 * (noteRules). Without that it is solid, as is all that comes over the clock, the messages or the
 * card (a menu: SOLID): they would shine through it sharp, not blurred as through glass. The
 * question about "power off" is wider than GNOME's: its sentence had the last word on a line
 * alone, and in German and French too.
 */
export function menuRules(accent) {
    return `.popup-menu {
  color: ${ink()}; }
.popup-menu-content {
${PANE('rgba(44, 42, 56, 0.42)')} }
.popup-menu-content.${SOLID} {
  background-color: ${OPAQUE}; }
${ROWS} {
  color: ${ink()}; }
${states([ROWS], ':hover', ':focus', ':selected', ':checked')} {
  color: ${ink()};
  background-color: ${w(0.08)}; }
${states([ROWS], ':active', ':active:hover')} {
  color: ${ink()};
  background-color: ${w(0.14)}; }
${states([ROWS], ':insensitive')} {
  color: ${ink(0.46)};
  background-color: transparent; }
.popup-sub-menu {
  background-color: ${w(0.07)};
  border: 1px solid ${w(0.122)}; }
.popup-separator-menu-item .popup-separator-menu-item-separator,
.popup-sub-menu .popup-separator-menu-item .popup-separator-menu-item-separator {
  background-color: ${w(0.09)}; }
.device-subtitle {
  color: ${ink(0.7)}; }
${buttonRules(['.quick-settings .icon-button', LEVEL, ...TILES], accent, ink())}
${onRules([LEVEL, ...TILES], accent)}
${PLAIN} {
  background-color: transparent;
  background-gradient-direction: none;
  border-color: transparent;
  box-shadow: none; }
${states([PLAIN], ':hover')} {
  background-color: ${w(0.08)};
  box-shadow: none; }
${states([PLAIN], ':active', ':active:hover')} {
  background-color: ${w(0.14)};
  background-gradient-direction: none;
  box-shadow: none; }
.quick-toggle-has-menu .quick-toggle-separator,
.quick-toggle-has-menu:checked .quick-toggle-separator {
  background-color: ${w(0.09)}; }
.quick-settings-system-item .power-item:insensitive {
  color: ${ink()};
  background-color: transparent;
  background-gradient-direction: none;
  border-color: transparent;
  box-shadow: none; }
.quick-toggle-menu,
.quick-toggle-menu:insensitive {
  color: ${ink()};
  background-color: ${w(0.07)};
  border: 1px solid ${w(0.122)};
  box-shadow: none; }
.quick-toggle-menu .header .icon {
  background-color: ${w(0.08)}; }
.quick-toggle-menu .header .icon.active {
  background-color: ${deep(accent)};
  color: #ffffff; }
.quick-toggle-menu .header .subtitle {
  color: ${ink(0.7)}; }
.quick-slider .slider-bin:focus {
  background-color: ${w(0.08)};
  box-shadow: ${ring(accent)}; }
.slider,
.osd-window .level {
  color: ${ink()};
  -barlevel-height: 6px;
  -barlevel-background-color: ${w(0.16)};
  -barlevel-active-background-color: ${ink()};
  -barlevel-overdrive-color: #ff6b6b; }
.slider {
  -barlevel-active-background-color: ${deep(accent)};
  -slider-handle-radius: 0.6em; }
.toggle-switch {
  border: 1px solid ${w(0.17)};
  background-color: ${w(0.20)}; }
.toggle-switch:hover {
  background-color: ${w(0.28)}; }
.toggle-switch:checked {
  border-color: ${w(0.12)};
  background-color: ${deep(accent)}; }
.toggle-switch:checked:hover {
  background-color: st-mix(${deep(accent)}, ${ON.hover[0]}); }
.toggle-switch .handle {
  background-color: #ffffff;
  box-shadow: 0 2px 5px 0 rgba(0, 0, 0, 0.36); }
.modal-dialog,
.switcher-list,
.osd-window {
${PANE(OPAQUE)} }
.switcher-list .item-box {
  border: 1px solid transparent; }
.switcher-list .item-box:selected,
.switcher-list .item-box:highlighted {
  color: ${ink()};
  background-color: ${w(0.08)};
  border-color: ${w(0.085)};
  box-shadow: inset 1px 1px 1px 0 ${w(0.197)}; }
.${ALONE} .modal-dialog {
  background-color: transparent;
${slabLines()} }
.message-dialog-content .message-dialog-description,
.dialog-list .dialog-list-box .dialog-list-item .dialog-list-item-description {
  color: ${ink(0.7)}; }
.end-session-dialog {
  width: 34em; }
.end-session-dialog .end-session-dialog-battery-warning,
.end-session-dialog .dialog-list-title {
  color: #f5c04f;
  background-color: rgba(245, 192, 79, 0.14); }
${buttonRules([ANSWER], accent, ink())}
${onRules([ANSWER], accent, ':default')}
.check-box StIcon {
  border-color: ${ink(0.55)}; }
.check-box:hover StIcon {
  border-color: ${ink(0.75)}; }
.check-box:active StIcon {
  border-color: ${ink()}; }
.check-box:checked StIcon {
  color: #ffffff;
  background-color: ${deep(accent)};
  border-color: transparent; }
.check-box:checked:hover StIcon {
  background-color: st-mix(${deep(accent)}, ${ON.hover[0]}); }
.check-box:checked:active StIcon {
  background-color: st-mix(${deep(accent)}, ${ON.press[0]}); }
.check-box:focus StBin {
  box-shadow: ${ring(accent)}; }
.prompt-dialog .prompt-dialog-password-entry {
  color: ${ink(0.7)};
  background-color: ${WELL};
  border: 1px solid ${w(0.17)};
  box-shadow: inset 0 1px 2px 0 rgba(0, 0, 0, 0.35); }
.prompt-dialog .prompt-dialog-password-entry:hover,
.prompt-dialog .prompt-dialog-password-entry:focus {
  color: ${ink()};
  background-color: rgba(32, 33, 39, 0.72); }
.prompt-dialog .prompt-dialog-password-entry:focus {
  border-color: st-transparentize(st-mix(${accent}, #ffffff, 65%), 0.3);
  box-shadow: ${ring(accent)}; }
${cornerRules()}`;
}

/**
 * The screenshot tool: GNOME lets people open it on the lock screen too, but not on the login
 * screen. As on the desktop: what is picked is blue, picture or video is a switch with a raised
 * half, and the shutter is the brightest thing in it. Solid, as all that comes over the clock.
 */
export function shotRules(accent) {
    const half = '.screenshot-ui-shot-cast-button', shutter = '.screenshot-ui-capture-button', close = '.screenshot-ui-close-button';
    const disc = (state, colour) => `${shutter}${state} ${shutter}-circle {
  background-color: ${colour}; }`;
    return `.screenshot-ui-panel {
${PANE(OPAQUE)} }
${buttonRules([SHOT, POINTER], accent, ink())}
${onRules([SHOT, POINTER], accent)}
.screenshot-ui-shot-cast-container {
  background-color: ${WELL};
  border: 1px solid ${w(0.085)}; }
${half} {
  color: ${ink(0.7)};
  border: 1px solid transparent; }
${states([half], ':hover', ':focus')} {
  color: ${ink()};
  background-color: ${w(0.08)}; }
${half}:active {
  color: ${ink()};
  background-color: ${w(0.14)}; }
${half}:checked {
  color: ${ink()};
  background-color: ${w(0.20)};
  border-color: ${w(0.085)};
  box-shadow: inset 1px 1px 1px 0 ${w(0.197)}; }
${half}:focus {
  box-shadow: ${ring(accent)}; }
${half}:insensitive {
  color: ${ink(0.46)}; }
${shutter} {
  border-color: ${ink()}; }
${shutter}:focus {
  border-color: ${ringColour(accent)}; }
${disc('', ink())}
${disc(':hover', '#cecfd3')}
${disc(':focus', '#cecfd3')}
${disc(':active', '#9d9ea3')}
${disc(':cast', '#d8273b')}
${disc(':cast:hover', '#d92a3d')}
${disc(':cast:focus', '#d92a3d')}
${disc(':cast:active', '#bc1629')}
${close},
.screenshot-ui-tooltip {
  color: ${ink()};
  background-color: ${HINT};
  border: 1px solid ${w(0.17)}; }
${states([close], ':hover', ':focus')} {
  background-color: #313338; }
${close}:active {
  background-color: #43454a; }`;
}

/** The corners of all those, and of the messages (noteRules). GNOME's own differ from box to box. */
export function cornerRules({xs, s, m, l} = LADDER) {
    return `.popup-menu-content,
.popup-sub-menu,
.quick-toggle-menu,
.osd-window,
.switcher-list,
${SHOT},
${NOTES.join(',\n')} {
  border-radius: ${m}px; }
${ROWS},
.screenshot-ui-tooltip {
  border-radius: ${xs}px; }
${ROWS}:checked {
  border-radius: ${xs}px !important; }
.switcher-list .item-box,
.prompt-dialog .prompt-dialog-password-entry,
${ANSWER} {
  border-radius: ${s}px; }
.modal-dialog,
.screenshot-ui-panel {
  border-radius: ${l}px; }`;
}

/**
 * The messages and the music card at the bottom of the lock screen: small panes of the same glass.
 * One that is urgent is a little brighter, as with GNOME. The music's buttons are discs, as those
 * in the password field are: as tall as the picture beside them (48 px), and no wider together
 * than GNOME's, so a song's title is not cut sooner. The column is as wide as GNOME 51 has it:
 * GNOME 50's (25em) had no room for "Midnight City" beside the buttons.
 */
export function noteRules(accent) {
    return `.unlock-dialog-notifications-container {
  spacing: 8px;
  width: 29em; }
${states(NOTES, '', ':hover', ':active', ':active:hover')} {
  color: #ffffff;
${slabLines()} }
${states(NOTES, '.critical')} {
${slabLines(0.24, 0.17, 0.34, 0.26)} }
${states(NOTES, ':focus', ':focus:hover')} {
  color: #ffffff;
  box-shadow: ${ring(accent)}; }
.unlock-dialog-notifications-container .message .message-media-control {
  color: ${w(0.86)};
  background-color: transparent;
  border-color: transparent;
  border-radius: 999px;
  margin: 0px 3px;
  padding: 0px ${em(15)}; }
.unlock-dialog-notifications-container .message .message-media-control:hover {
  color: #ffffff;
  background-color: ${w(0.14)}; }
.unlock-dialog-notifications-container .message .message-media-control:active,
.unlock-dialog-notifications-container .message .message-media-control:active:hover {
  color: #ffffff;
  background-color: ${w(0.22)}; }
.unlock-dialog-notifications-container .message .message-media-control:insensitive {
  color: ${w(0.45)}; }
.unlock-dialog-notification-count-text {
  color: #ffffff;
  background-color: ${w(0.14)}; }
.${DETAILS} .unlock-dialog-notification-label {
  color: ${w(0.76)}; }
.${DETAILS} .unlock-dialog-notification-count-text {
  font-weight: 400;
  background-color: transparent; }
#unlockDialogNotifications StScrollBar > .vhandle {
  background-color: ${w(0.22)}; }
#unlockDialogNotifications StScrollBar > .vhandle:hover,
#unlockDialogNotifications StScrollBar > .vhandle:active {
  background-color: ${w(0.38)}; }`;
}

// px between the date and what stands under it (the chips, or the owner's message), and
// between the chips and the message under them.
export const UNDER_DATE = 22, UNDER_CHIPS = 12;

// The small panes of glass on the sky: the messages and the music, the chips under the clock (the
// battery) and the owner's message. Lighter than the sky, with a fine line all round and the light
// on the edge that faces it, as the desktop's cards and buttons have.
// top, bottom: how white it is there; line, light: its edge all round, and the one that faces the light.
const slab = (top = 0.14, bottom = 0.08, line = 0.20, light = 0.20) => [
    `border: 1px solid ${w(line)};`, 'background-gradient-direction: vertical;',
    `background-gradient-start: ${smoked(top)};`, `background-gradient-end: ${smoked(bottom)};`,
    `box-shadow: inset 1px 1px 1px 0 ${w(light)};`];
// Each pane first takes some of the sky away, then adds its white. On a dark sky that can't be seen.
// On a bright one it makes the pane a darker glass with a body, and its small text stays readable
// (4.5 to 1 and more under a white wallpaper; without it a message's title had 4.2).
const SMOKE = 0.4;
const smoked = white => {
    const all = 1 - (1 - SMOKE) * (1 - white), grey = Math.round(255 * white / all);
    return `rgba(${grey}, ${grey}, ${grey}, ${all.toFixed(3)})`;
};
const slabLines = (...a) => slab(...a).map(x => `  ${x}`).join('\n');
export const CHIP_TEXT = 'color: #ffffff; font-weight: 600; text-shadow: 0 1px 3px rgba(0,0,0,0.35);';
export const CHIP = `${slab().join(' ')} border-radius: 999px; padding: 7px 16px 7px 13px; spacing: 8px;`;
/** The owner's message, a pane with the messages' corners (px). */
export const messagePane = (corner = LADDER.m) => `${slab().join(' ')} border-radius: ${corner}px; padding: 9px 16px;`;

// UPower's device states (UPowerGlib.DeviceState), as numbers so no extra library is
// needed: if one were missing, the whole extension would fail to load.
export const CHARGING = 1, FULLY_CHARGED = 4;

/** The name of GNOME's battery icon for a charge (percent) and UPower state. */
export function batteryIcon(percent, state) {
    const level = 10 * Math.floor(Math.max(0, Math.min(100, percent)) / 10);
    if (state === FULLY_CHARGED || (state === CHARGING && level === 100))
        return 'battery-level-100-charged-symbolic';
    return `battery-level-${level}${state === CHARGING ? '-charging' : ''}-symbolic`;
}
