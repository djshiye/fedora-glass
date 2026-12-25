// GNOME's password prompt and the glass card under it: what the prompt shows, where the
// card goes and how it moves there. Shared by the lock screen (lock.js) and the login
// screen add-on, which copies this file next to its own, so both screens move alike.
//
// The user's picture stands half out of the card, so the card begins at its middle. GNOME's
// widgets stay GNOME's: they are read here, and only the Back button is shown somewhere else
// (a translation, which GNOME does not use on it).

import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as ModalDialog from 'resource:///org/gnome/shell/ui/modalDialog.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {ALONE, CARD_FOOT, CARD_FOOT_TEXT, CARD_RADIUS, CARD_SIDE, SOLID} from './locklook.js';

const EASE_MS = 160;    // the card growing or shrinking with what is in it
const MOVE_MS = 250;    // the card going somewhere else (GNOME fades its prompt in as long)
const ASIDE_MS = 120;   // all of it making way for a question (GNOME fades that in over 100)
const BACK_MS = 200;    // ... and coming back
const NUDGE = 8;        // px the goal may shift while the card moves, without starting the move again
const BACK_INSET = 18;  // px from the card's edges to the Back button: its disc and the card's corner share a middle

/**
 * Stage rectangle [x, y, w, h] of an actor that has a place on screen (seen or not), or null.
 * As GNOME laid it out last: while a layout is due, an actor's own width and height already
 * say what it would like to have, beside a place from before.
 */
export function frameOf(a) {
    // Never laid out: no place yet, and newer GNOMEs write a warning for whoever asks.
    if (!a?.mapped)
        return null;
    const {x1, x2} = a.allocation;
    if (!(x2 > x1))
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

/** Stage px v where a pixel of the primary screen begins: at 125 % every fourth stage px does. */
export function whole(v) {
    let k = 1;
    try {
        k = global.display.get_monitor_scale(Main.layoutManager.primaryIndex) || 1;
    } catch {}   // as with a scale of 1
    return Math.round(v * k) / k;
}

/**
 * GNOME's Back button into the card's corner, where a line of text begins. card: its rectangle
 * at rest. On whole pixels: half a pixel off, its round edge was cut flat below.
 */
export function placeBack(prompt, card, scale = 1) {
    const b = prompt.cancelButton;
    const at = frameOf(b);
    if (!at || !card)
        return;
    const inset = BACK_INSET * scale;
    const rtl = b.get_text_direction() === Clutter.TextDirection.RTL;
    const x = rtl ? card[0] + card[2] - inset - at[2] : card[0] + inset;
    const [dx, dy] = [whole(x) - at[0], whole(card[1] + inset) - at[1]];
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
 * GNOME's eye in the password field lights up under the pointer, as the arrow beside it does.
 * lit false: as GNOME has it again.
 */
export function lightEye(prompt, lit = true) {
    for (const entry of [prompt?._passwordEntry, prompt?._entry]) {
        const eye = entry?.secondary_icon;
        if (eye instanceof St.Widget && eye.track_hover !== lit)
            eye.track_hover = lit;
    }
}

/**
 * Where GNOME's on-screen keyboard begins now, px from the top of the primary screen, or null
 * while it is not there. GNOME moves neither of its password views for it: with its own place
 * the field stays clear of it, with ours it was behind it on a screen of a tablet's size.
 */
export function keyboardTop() {
    const l = Main.layoutManager, box = l.keyboardBox;
    const keys = box?.visible && l.keyboardIndex === l.primaryIndex ? box.get_first_child() : null;
    // The box stands right under the screen, and the keyboard is moved up out of it.
    return keys && keys.translation_y < 0 ? box.y + keys.translation_y - l.primaryMonitor.y : null;
}

/** Calls changed() with each step of that keyboard as it comes and goes. signals: on(actor, signal, handler). */
export function watchKeyboard(signals, changed) {
    const box = Main.layoutManager.keyboardBox;
    if (!(box instanceof Clutter.Actor))
        return;
    const watch = keys => signals.on(keys, 'notify::translation-y', changed);
    box.get_children().forEach(watch);
    signals.on(box, 'child-added', (_box, keys) => watch(keys));
    signals.on(box, 'notify::visible', changed);
}

/**
 * GNOME's menus are see-through on these screens, as only our soft sky is behind them. One that
 * is open over something else is solid (SOLID, for the stylesheet), or that would shine through
 * it sharp: the clock, a message or the card in the middle of a small screen, the card under the
 * password field's own menu, the keys of GNOME's on-screen keyboard.
 *
 * signals: on(object, signal, handler), its owner's to let go of; safe(fn): runs a handler;
 * middle(): the stage rectangles of what stands in the middle, null among them. Returns what ends it.
 */
export function solidMenus({signals, safe, middle}) {
    const open = new Set(), solid = new Set();     // the boxes of open menus, and those that are solid
    let later = 0;
    const over = box => {
        if (keyboardTop() !== null)
            return true;
        box.get_allocation_box();       // it opened just now: GNOME lays it out here, before its first frame
        const menu = frameOf(box);
        // Beside each other is enough, whatever their heights: a menu can grow while it is open.
        return Boolean(menu) && middle().some(b => b && b[0] < menu[0] + menu[2] && menu[0] < b[0] + b[2]);
    };
    const look = () => {
        for (const box of open) {
            if (!over(box)) {
                if (solid.delete(box))
                    box.remove_style_class_name(SOLID);
            } else if (!solid.has(box)) {
                solid.add(box);
                box.add_style_class_name(SOLID);
            }
        }
    };
    // GNOME says that a menu opens before it gives it a place, so it is looked at in the frame to come.
    const soon = () => {
        if (later || !open.size)
            return;
        later = global.compositor.get_laters().add(Meta.LaterType.BEFORE_REDRAW, () => {
            later = 0;
            safe(look);
            return GLib.SOURCE_REMOVE;
        });
    };
    const watch = actor => {
        const menu = actor?._delegate, box = menu?.box;
        if (!(menu instanceof PopupMenu.PopupMenu) || !(box instanceof St.Widget))
            return;
        signals.on(menu, 'open-state-changed', (_menu, isOpen) => {
            // One that closes stays as it is: it is still seen while it fades.
            if (isOpen)
                open.add(box);
            else
                open.delete(box);
            soon();
        });
        // GNOME makes a new password field for each way to it, and its menu goes with the old one.
        signals.on(box, 'destroy', () => {
            open.delete(box);
            solid.delete(box);
        });
    };
    const ui = Main.layoutManager.uiGroup;
    ui.get_children().forEach(watch);
    signals.on(ui, 'child-added', (_ui, actor) => watch(actor));
    watchKeyboard(signals, soon);
    return () => {
        if (later)
            global.compositor.get_laters().remove(later);
        later = 0;
        for (const box of solid)
            box.remove_style_class_name(SOLID);
        solid.clear();
        open.clear();
    };
}

/**
 * Something on its way for ms: step(k), k from 0 to 1 and slower towards the end, and done()
 * after the last one. A Clutter timeline gives one step for each frame, whatever the screen's
 * rate (a timer gave 60 a second, which shook on a 120 Hz screen beside GNOME's own fades).
 * actor: one that is on the screen; safe(fn): runs a handler. Returns what ends it, there and then.
 */
function glide(actor, ms, safe, step, done) {
    const t = new Clutter.Timeline({actor,
        duration: Math.max(1, Math.round(ms * (St.Settings.get().slow_down_factor || 1)))});
    let on = true;
    t.connect('new-frame', () => safe(() => {
        if (on)
            step(1 - (1 - t.get_progress()) ** 3);
    }));
    t.connect('completed', () => safe(() => {
        if (!on)
            return;
        on = false;
        t.stop();
        done();
    }));
    t.start();
    return () => {
        if (!on)
            return;
        on = false;
        t.stop();
    };
}

const {CLOSING, CLOSED} = ModalDialog.State;
const isOpen = d => d.state !== CLOSED && d.state !== CLOSING;

/**
 * While one of GNOME's questions is open (power off, the password of a Wi-Fi network), what
 * stands behind it makes way: the clock, the card and all that is on it fade, the question
 * stands on the sky alone, as glass (menuRules in locklook.js), and nothing shines through it.
 * All of it is back as the question closes. GNOME keeps its questions in one group.
 *
 * Only a question somebody sees and answers here counts. The screen can lock behind an open
 * one: an administrator's password GNOME hides until the unlock, any other stands in front of
 * a lock screen that has the keyboard. The clock and the password field stay for both.
 *
 * part: the widget of GNOME's that all of this is in. Only how strongly it is painted changes
 * (Clutter's opacity override): its opacity stays GNOME's, which reads it and fades it for
 * reasons of its own. k: how much of it is there, from 1 to 0 (away); changed(): ours goes with
 * it. actor: one of ours that is on the screen. signals: on(object, signal, handler).
 * Nothing happens before start(), so end() undoes one that failed half way too.
 */
export class Aside {
    constructor(part, {actor, signals, changed, safe}) {
        this.k = 1;
        this._stop = null;
        this._open = false;
        this._alone = false;
        this._before = new Set();
        // A GNOME without it: everything stays, and a question is nearly solid.
        if (typeof part?.set_opacity_override !== 'function')
            return;
        this._part = part;
        this._actor = actor;
        this._changed = changed;
        this._safe = safe;
        this._signals = signals;
        this._group = Main.layoutManager.modalDialogGroup;
    }

    start() {
        if (!this._part)
            return;
        const has = global.stage.get_grab_actor?.();     // whoever gets the keys now
        this._before = new Set(this._questions().filter(d => isOpen(d) && has !== undefined && has !== d));
        const watch = d => {
            if (!(d instanceof ModalDialog.ModalDialog))
                return;
            for (const s of ['notify::state', 'notify::visible'])
                this._signals.on(d, s, () => this._look());
        };
        this._group.get_children().forEach(watch);
        this._signals.on(this._group, 'child-added', (_g, d) => watch(d));
        this._signals.on(this._group, 'child-removed', () => this._look());
        this._look();
    }

    _questions() {
        return this._group.get_children().filter(d => d instanceof ModalDialog.ModalDialog);
    }

    _look() {
        if (!this._part)
            return;
        const seen = this._questions().filter(d => d.visible && isOpen(d));
        // One in front of the clock stays nearly solid (the stylesheet goes by this class).
        this._markAlone(!seen.some(d => this._before.has(d)));
        const open = seen.some(d => !this._before.has(d));
        if (open === this._open)
            return;
        this._open = open;
        this._stop?.();
        this._stop = null;
        const [from, to] = [this.k, open ? 0 : 1];
        if (!St.Settings.get().enable_animations) {
            this._set(to);
            return;
        }
        this._stop = glide(this._actor, open ? ASIDE_MS : BACK_MS, this._safe,
            k => this._set(from + (to - from) * k), () => {
                this._stop = null;
                this._set(to);
            });
    }

    _markAlone(alone) {
        if (alone === this._alone)
            return;
        this._alone = alone;
        if (alone)
            this._group.add_style_class_name(ALONE);
        else
            this._group.remove_style_class_name(ALONE);
    }

    _set(k) {
        this.k = k;
        this.paint();
        this._changed();
    }

    /** GNOME's part as strong as it is now: to be called again when GNOME fades it itself. */
    paint() {
        if (!this._part)
            return;
        this._part.set_opacity_override(this.k === 1 ? -1 : Math.round(this._part.opacity * this.k));
        this._part.queue_redraw();
    }

    /**
     * All of it there again, whatever is open, and no more of this. The signals are their
     * owner's to let go of. gone: GNOME's part is destroyed.
     */
    end(gone = false) {
        this._stop?.();
        this._stop = null;
        this.k = 1;
        if (!gone)
            this.paint();
        this._part = null;
        this._markAlone(false);
    }
}

/**
 * The card on its way, one step for each frame (glide). While it moves the pane covers all of
 * the way and only the shape in it changes, so the backdrop is not copied and blurred for each
 * step.
 *
 * local(x, y): a stage place in the pane's parent, or null. safe(fn): runs a handler.
 * moved(rect, onItsWay): told of each place it takes, with null once it has none.
 */
export class CardMove {
    constructor(pane, {local, safe, moved = () => {}}) {
        this._pane = pane;
        this._local = local;
        this._safe = safe;
        this._moved = moved;
        this._ease = null;
        this._to = null;
        this._long = false;
        this.rect = null;       // where the card is now, or null: nowhere yet
    }

    /** Where it is going, or where it is. */
    get goal() {
        return this._to ?? this.rect;
    }

    /** It is on its way. */
    get moving() {
        return Boolean(this._ease);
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
        this._long = Boolean(long);
        this._to = target;
        const way = [Math.min(from[0], target[0]) - NUDGE, Math.min(from[1], target[1]) - NUDGE,
            Math.max(from[0] + from[2], target[0] + target[2]) + NUDGE,
            Math.max(from[1] + from[3], target[1] + target[3]) + NUDGE];
        const room = [way[0], way[1], way[2] - way[0], way[3] - way[1]];
        this._ease = glide(this._pane, long ? MOVE_MS : EASE_MS, this._safe,
            k => this.set(from.map((v, i) => v + (this._to[i] - v) * k), room), () => {
                const to = this._to;
                this.stop();
                this.set(to);
            });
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
        this._moved(rect, room !== null);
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
        ease?.();
    }

    /** Nowhere: the next place is taken at once. */
    forget() {
        this.stop();
        this.rect = null;
        this._moved(null, false);
    }
}
