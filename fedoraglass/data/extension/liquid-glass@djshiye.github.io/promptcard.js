// GNOME's password prompt and the glass card under it: what the prompt shows, where the
// card goes and how it moves there. Shared by the lock screen (lock.js) and the login
// screen add-on, which copies this file next to its own, so both screens move alike.
//
// The user's picture stands half out of the card, so the card begins at its middle. GNOME's
// widgets stay GNOME's: they are read here, and only the Back button is shown somewhere else
// (a translation, which GNOME does not use on it).

import Clutter from 'gi://Clutter';
import St from 'gi://St';

import {CARD_FOOT, CARD_FOOT_TEXT, CARD_RADIUS, CARD_SIDE} from './locklook.js';

const EASE_MS = 160;    // the card growing or shrinking with what is in it
const MOVE_MS = 250;    // the card going somewhere else (GNOME fades its prompt in as long)
const NUDGE = 8;        // px the goal may shift while the card moves, without starting the move again
const BACK_INSET = 18;  // px from the card's edges to the Back button: its disc and the card's corner share a middle

/**
 * Stage rectangle [x, y, w, h] of an actor that has a place on screen (seen or not), or null.
 * As GNOME laid it out last: while a layout is due, an actor's own width and height already
 * say what it would like to have, beside a place from before.
 */
export function frameOf(a) {
    if (!a?.mapped)
        return null;
    const {origin, size} = a.get_transformed_extents();
    const r = [origin.x, origin.y, size.width, size.height];
    return r.every(Number.isFinite) && r[2] > 1 && r[3] > 1 ? r : null;
}

/** Stage rectangle [x, y, w, h] of a shown actor, or null. */
export function boxOf(a) {
    return a && a.opacity !== 0 ? frameOf(a) : null;
}

// GNOME keeps room under the field for more lines than a message has: only as tall as its
// words, then, and as wide. The words are asked, not their box, which gets a new size only
// after them.
function textBox(label) {
    const b = boxOf(label);
    if (!b)
        return null;
    try {
        const node = label.get_theme_node();
        const [top, right, bottom, left] = [St.Side.TOP, St.Side.RIGHT, St.Side.BOTTOM, St.Side.LEFT].map(s => node.get_padding(s));
        const words = label.clutter_text;
        const room = label.get_parent().allocation.get_width() - left - right;
        const wide = Math.min(room, words.get_preferred_width(-1)[1]);
        const text = words.get_preferred_height(wide)[1];
        if (text > 0)
            b[3] = Math.min(b[3], top + text + bottom);
        b[0] += left;
        b[2] -= left + right;
        // In the middle of a wider box, as a login name GNOME shows for a full name that has no room.
        if (wide > 0 && wide < b[2] && node.get_text_align() === St.TextAlign.CENTER) {
            b[0] += (b[2] - wide) / 2;
            b[2] = wide;
        }
    } catch {}   // its whole box, then
    return b;
}

function paints(a) {
    try {
        const n = a.get_theme_node();
        return n.get_background_color().alpha > 0 || Boolean(n.get_background_image());
    } catch {
        return false;
    }
}

/**
 * What GNOME's prompt shows: {rect: [x0, y0, x1, y1] on the stage, text: a line of text is
 * the lowest thing in it}, or null. That is the picture, the name, the field and its
 * buttons, a message only while it has words, and whatever else is visible in it. GNOME
 * keeps room under the field for messages that may come; the card does not cover that room
 * while it is empty. The Back button is not counted: it stands in the card's corner
 * (placeBack). parts: the boxes of the prompt to look into (all of them, unless given).
 */
export function promptContent(prompt, parts = prompt.get_children()) {
    let r = null, text = false;
    const add = (b, isText = false) => {
        if (!b)
            return;
        const [x, y, w, h] = b;
        if (!r || y + h > r[3])
            text = isText;
        r = r ? [Math.min(r[0], x), Math.min(r[1], y), Math.max(r[2], x + w), Math.max(r[3], y + h)]
            : [x, y, x + w, y + h];
    };
    const walk = a => {
        if (!a.visible || a.opacity === 0 || a === prompt.cancelButton)
            return;
        if (a instanceof St.Label) {
            if (a.text)
                add(textBox(a), true);
            return;
        }
        // A whole control counts as one, with its own frame.
        if (a instanceof St.Entry || a instanceof St.Button || a instanceof St.Icon) {
            add(boxOf(a));
            return;
        }
        const kids = a.get_children();
        if (kids.length) {
            kids.forEach(walk);
            if (a instanceof St.Widget && paints(a))
                add(boxOf(a));
        } else if (a instanceof St.Widget && paints(a)) {
            add(boxOf(a));   // a picture drawn as a background (a user's avatar)
        }
    };
    parts.filter(a => a).forEach(walk);
    return r ? {rect: r, text} : null;
}

/**
 * Calls changed() whenever something in GNOME's prompt comes, goes or takes another size: a
 * message, a list of ways to log in, a button. signals: on(actor, signal, handler).
 */
export function watchPrompt(signals, prompt, changed) {
    const parts = [prompt._userWell, prompt._inputWell, prompt._mainBox, prompt._message, prompt._authList,
        prompt._timedLoginIndicator, prompt._capsLockWarningLabel, prompt._webLoginDialog, prompt.cancelButton,
        prompt._entryArea, prompt._defaultButtonWell].filter(a => a instanceof Clutter.Actor);
    for (const a of parts) {
        for (const s of ['notify::visible', 'notify::opacity', 'notify::allocation'])
            signals.on(a, s, changed);
        if (a instanceof St.Label)
            signals.on(a, 'notify::text', changed);
    }
}

/** The user's picture in GNOME's prompt while it shows (a login in the browser hides it), or null. */
export function portraitOf(prompt) {
    return boxOf(prompt._userWell?.get_child?.()?._avatar);
}

/**
 * The card around what is shown, [x, y, w, h] on the stage: content (promptContent), portrait
 * (its stage rectangle, or null: the card then goes around everything), across [x, w] (the
 * width GNOME gives it), scale (the theme's), usual (px from the picture's top to the
 * field's bottom, promptSize). GNOME brings the picture first and the field after it, and
 * takes the field away for a moment after a wrong password: the card stays as tall as with it.
 */
export function cardAround({content, portrait, across, scale = 1, usual = 0}) {
    const [x0, y0, x1, y1] = content.rect;
    const mid = across[0] + across[1] / 2;
    const half = Math.max(across[1] / 2, mid - x0 + CARD_SIDE * scale, x1 - mid + CARD_SIDE * scale);
    const top = portrait ? portrait[1] + portrait[3] / 2 : y0 - CARD_SIDE * scale;
    const bottom = y1 + (content.text ? CARD_FOOT_TEXT : CARD_FOOT) * scale;
    const least = portrait ? portrait[1] + (usual + CARD_FOOT) * scale : bottom;
    return [mid - half, top, 2 * half, Math.max(bottom, least) - top];
}

/** GNOME's Back button into the card's corner, where a line of text begins. card: its rectangle at rest. */
export function placeBack(prompt, card, scale = 1) {
    const b = prompt.cancelButton;
    const at = frameOf(b);
    if (!at || !card)
        return;
    const inset = BACK_INSET * scale;
    const rtl = b.get_text_direction() === Clutter.TextDirection.RTL;
    const x = rtl ? card[0] + card[2] - inset - at[2] : card[0] + inset;
    const [dx, dy] = [x - at[0], card[1] + inset - at[1]];
    if (Math.abs(dx) > 0.1)
        b.translation_x += dx;
    if (Math.abs(dy) > 0.1)
        b.translation_y += dy;
}

/** The Back button where GNOME put it. */
export function freeBack(prompt) {
    try {
        prompt.cancelButton.translation_x = 0;
        prompt.cancelButton.translation_y = 0;
    } catch {}   // gone already
}

/** Nothing may move: animations are off, or the person asked for less motion (GNOME 51 and later). */
export function still() {
    const s = St.Settings.get();
    return s.enable_animations === false ||
        (St.ReducedMotion !== undefined && s.reduced_motion === St.ReducedMotion.REDUCE);
}

/**
 * The card on its way. A Clutter timeline gives one step for each frame, whatever the
 * screen's rate (a timer gave 60 a second, which shook on a 120 Hz screen beside GNOME's own
 * fades). While it moves the pane covers all of the way and only the shape in it changes, so
 * the backdrop is not copied and blurred for each step.
 *
 * local(x, y): a stage place in the pane's parent, or null. safe(fn): runs a handler.
 */
export class CardMove {
    constructor(pane, {local, safe}) {
        this._pane = pane;
        this._local = local;
        this._safe = safe;
        this._ease = null;
        this._to = null;
        this._long = false;
        this.rect = null;       // where the card is now, or null: nowhere yet
    }

    /** Where it is going, or where it is. */
    get goal() {
        return this._to ?? this.rect;
    }

    /** Softly to target; long: to somewhere else, not only another size. */
    go(target, long = false) {
        const from = this.rect;
        if (!from) {
            this.set(target);
            return;
        }
        const shift = Math.max(...target.map((v, i) => Math.abs(v - this.goal[i])));
        if (shift < 0.5)
            return;
        // The goal moved by a few px (the prompt is there, a little taller than expected):
        // the same move goes on to the new one.
        if (this._ease && shift <= NUDGE) {
            this._to = target;
            return;
        }
        long ||= this._long;
        this.stop();
        if (still()) {
            this.set(target);
            return;
        }
        const ms = (long ? MOVE_MS : EASE_MS) * (St.Settings.get().slow_down_factor || 1);
        this._long = Boolean(long);
        this._to = target;
        const way = [Math.min(from[0], target[0]) - NUDGE, Math.min(from[1], target[1]) - NUDGE,
            Math.max(from[0] + from[2], target[0] + target[2]) + NUDGE,
            Math.max(from[1] + from[3], target[1] + target[3]) + NUDGE];
        const room = [way[0], way[1], way[2] - way[0], way[3] - way[1]];
        const ease = new Clutter.Timeline({actor: this._pane, duration: Math.max(1, Math.round(ms))});
        this._ease = ease;
        ease.connect('new-frame', () => this._safe(() => {
            if (this._ease !== ease)
                return;
            const k = 1 - (1 - ease.get_progress()) ** 3;
            this.set(from.map((v, i) => v + (this._to[i] - v) * k), room);
        }));
        ease.connect('completed', () => this._safe(() => {
            if (this._ease !== ease)
                return;
            const to = this._to;
            this.stop();
            this.set(to);
        }));
        ease.start();
    }

    /** There at once. room: the part of the screen it moves in, while it does. */
    set(rect, room = null) {
        const [x, y, w, h] = room ?? rect;
        const at = this._local(x, y);
        if (!at)
            return;
        this.rect = rect;
        const r = Math.min(CARD_RADIUS, rect[3] / 2);
        this._pane.place(at[0], at[1], w, h, [r, r, r, r], x, y, room ? rect : null);
    }

    /** The pane needs another margin around the glass (its look changed): at the same place again. */
    again() {
        if (this.rect && !this._ease)
            this.set(this.rect);
    }

    /** Where it is, and no further. */
    stop() {
        const ease = this._ease;
        this._ease = null;
        this._to = null;
        this._long = false;
        ease?.stop();
    }

    /** Nowhere: the next place is taken at once. */
    forget() {
        this.stop();
        this.rect = null;
    }
}
