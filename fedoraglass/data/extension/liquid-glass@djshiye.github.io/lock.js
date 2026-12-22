// Glass on the lock screen: the screen is one sheet of frosted glass over the
// wallpaper, the password sits on a glass card, and on unlock the sheet slides
// up into the desktop. The password view is the login screen's: the same clock, the
// same picture on the edge of the same card, in the same places (locklook.js and
// promptcard.js, which the login screen add-on has copies of).
//
// What may show through: the wallpaper only. Every pane here copies our own
// copy of the wallpaper (Wallpaper, in the Shell's UI group); nothing from the
// session behind the lock (windows, the panel, notifications) is ever copied.
// The panes take no input, no key focus and no grab. GNOME's own lock screen
// background stays where it is, under the glass, so if anything here fails the
// lock screen is simply GNOME's own. With High Contrast on it is GNOME's own too:
// no glass at all, as on the glass login screen, and plain black instead of the wallpaper.

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Graphene from 'gi://Graphene';
import Meta from 'gi://Meta';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {GlassPane} from './glass.js';
import {CARD_LOOKS, NOTES_GAP, Signals, cardStep, clockMiddle, notificationsTop} from './common.js';
import {CARD_FOOT, CLOCK_BOX, CLOCK_GAP, DETAILS, LADDER, aside, cardLook, clockStyle, clockTop, cornerRules, lockWay,
    promptSize, promptTop, sheetLook} from './locklook.js';
import {Aside, CardMove, boxOf, cardAround, frameOf, freeBack, keyboardTop, lightEye, placeBack, portraitOf, promptContent,
    solidMenus, still, watchKeyboard, watchPrompt} from './promptcard.js';
import {Wallpaper} from './wallpaper.js';

// The look of GNOME's password prompt and menus, loaded only while its lock screen is there.
const STYLESHEET = Gio.File.new_for_uri(import.meta.url).get_parent().get_child('lock.css');
// The same with other corners (stylesheetWith). In the user's private runtime folder: popupstyle.js says why.
const OWN_DIR = GLib.build_filenamev([GLib.get_user_runtime_dir(), 'fedora-glass']);
const OWN_SHEET = Gio.File.new_for_path(GLib.build_filenamev([OWN_DIR, 'lock.css']));

const SLIDE_MAX_MS = 1500;      // the longest slide the settings allow
const STALL_MS = 100;           // a frame later than this means the desktop was busy waking up
const HOLD_MAX_MS = 1200;       // never hold the slide back longer than this in all
const LATE_MS = 40;             // a step of the way to a new password view that was held up by building it,
const STEP_MS = 8;              // ... is made this long instead,
const SPARE_MS = 500;           // ... until the whole way has taken this much longer
const PANEL_GAP = 16;           // px between GNOME's panel and the highest place of the clock
const PLAIN = 'background-color: #000000;';     // what GNOME's own login screen is with High Contrast on
/** The one of `actors` (children of `parent`) that is drawn on top of the others. */
export function topmost(parent, actors) {
    const kids = parent.get_children();
    let best = null, at = -1;
    for (const a of actors) {
        const i = kids.indexOf(a);
        if (i > at)
            [best, at] = [a, i];
    }
    return best;
}

/**
 * The spring's curve: the glass gathers itself (dips a little) and lifts away.
 * Bounce 0 lifts straight off; 1 gives the deepest dip. Returns the two cubic
 * Bézier control points, as in CSS cubic-bezier().
 */
export function springCurve(bounce) {
    const b = Math.max(0, Math.min(1, bounce));
    return [[0.3, -0.5 * b], [0.2, 1]];
}

/** High Contrast is on: solid surfaces, so no glass on the lock screen. */
export function highContrast() {
    return Boolean(St.Settings.get()?.high_contrast);
}

/**
 * The stylesheet whose menus, questions and messages have these corners (LADDER's steps, px): ours
 * as it is for the usual ones, else a copy with the others at its end.
 */
export function stylesheetWith(corners = LADDER) {
    if (Object.entries(LADDER).every(([step, px]) => corners[step] === px))
        return STYLESHEET;
    try {
        const css = new TextDecoder().decode(STYLESHEET.load_contents(null)[1]);
        GLib.mkdir_with_parents(OWN_DIR, 0o700);
        OWN_SHEET.replace_contents(new TextEncoder().encode(`${css}\n${cornerRules(corners)}\n`), null, false,
            Gio.FileCreateFlags.PRIVATE | Gio.FileCreateFlags.REPLACE_DESTINATION, null);
        return OWN_SHEET;
    } catch (e) {
        console.error(`Fedora Glass: the lock screen keeps the usual corners: ${e}`);
        return STYLESHEET;
    }
}

export class LockGlass {
    constructor(cfg) {
        this.cfg = cfg.lock;
        this._sheetFile = null;     // the stylesheet in use (stylesheetWith)
        this._signals = new Signals();
        this._dialogSignals = new Signals();
        this._promptSignals = new Signals();
        this._dialog = null;
        this._sheets = [];
        this._card = null;
        this._cardMove = null;
        this._plain = null;         // what stands in for the wallpaper with High Contrast on
        this._prompt = null;
        this._aside = null;         // the clock and the prompt making way for a question of GNOME's
        this._clearMenus = null;    // GNOME's menus see-through again, all of them (solidMenus)
        this._first = null;         // the way to a new password view: {at: ms, spare: ms} (_evenWay)
        this._staged = false;       // the clock and the prompt stand where _stage puts them
        this._rise = 0;
        this._top = this._cardTop = null;   // where the prompt rests on the screen, and where it did for the card
        this._tall = 0;             // how tall what the prompt shows is (px): some of its ways to log in are taller
        this._later = 0;
        this._looks = 0;
        this._ended = false;
        this._styled = [];
        this._safe(() => {
            const group = Main.screenShield?._lockDialogGroup;
            if (group) {
                // GNOME makes the unlock dialog when the screen locks, and may make it again.
                // It is in the group before it is built: look once it is.
                this._signals.on(group, 'child-added', () => {
                    if (this._addLater)
                        return;
                    this._addLater = global.compositor.get_laters().add(Meta.LaterType.BEFORE_REDRAW, () => {
                        this._addLater = 0;
                        this._safe(() => this._attach());
                        return GLib.SOURCE_REMOVE;
                    });
                });
            }
            // High Contrast switched on or off while locked: the glass goes, or comes back.
            const st = St.Settings.get();
            if (st)
                this._signals.on(st, 'notify::high-contrast', () => this._safe(() => this._contrastChanged()));
            // GNOME swaps the Shell theme as the screen locks; keep the stylesheet in the one in use.
            this._signals.on(St.ThemeContext.get_for_stage(global.stage), 'changed', () => this._safe(() => this._loadStyle()));
            // A screen plugged in, taken away, woken up or rescaled while locked: one sheet
            // per screen again, in the new places (GNOME redoes its own backgrounds too).
            this._signals.on(Main.layoutManager, 'monitors-changed', () => {
                if (this._monitorsLater)
                    return;
                this._monitorsLater = global.compositor.get_laters().add(Meta.LaterType.BEFORE_REDRAW, () => {
                    this._monitorsLater = 0;
                    this._safe(() => this._rebuild());
                    return GLib.SOURCE_REMOVE;
                });
            });
            this._attach();
        });
    }

    _contrastChanged() {
        if (this._ended)
            return;
        this._detach();
        this._attach();
    }

    _rebuild() {
        if (this._ended || !this._dialog)
            return;
        this._detach();
        this._attach();
    }

    _loadStyle() {
        // Loading a stylesheet itself makes the theme context say it changed: only act
        // when the theme really is another one, or this would call itself forever.
        if (this._loading)
            return;
        const theme = St.ThemeContext.get_for_stage(global.stage).get_theme();
        // For as long as GNOME's lock screen is there, also while it slides away: as it
        // unlocks, GNOME puts the user's theme back, and without these rules the prompt
        // changed its shape on its way out. They go with it (_detach): the user's theme must
        // never keep them. They only name what is on the lock screen and what opens on it: a
        // menu opened within that half second of sliding has them too.
        const want = this._dialog && this.cfg.enabled && theme && !highContrast();
        if (want && theme === this._theme)
            return;
        // A theme reload copies the sheets of the old theme into the new one, ours too (GNOME
        // reloads the theme while locked, and again as it unlocks). That copy stays: loading it
        // a second time leaves an empty entry in the theme's list, and from then on every theme
        // reload fails (User Themes breaks, and dark/light stops switching the Shell theme), and
        // taking it out first dressed the whole Shell twice more, right as the unlock begins.
        const ours = this._sheetFile;
        if (want && ours && theme.get_custom_stylesheets().some(f => f?.equal(ours))) {
            this._theme = theme;
            return;
        }
        this._unloadStyle();
        if (!want)
            return;
        this._loading = true;
        try {
            this._sheetFile = stylesheetWith(this.cfg.corners);
            if (theme.load_stylesheet(this._sheetFile))
                this._theme = theme;
        } finally {
            this._loading = false;
        }
    }

    _unloadStyle() {
        const was = this._loading;
        this._loading = true;       // the theme context says it changed: that is us
        try {
            // From the theme in use too: GNOME copies such stylesheets into each new theme.
            for (const theme of new Set([this._theme, St.ThemeContext.get_for_stage(global.stage).get_theme()])) {
                try {
                    for (const sheet of [STYLESHEET, OWN_SHEET]) {
                        if (theme?.get_custom_stylesheets().some(f => f?.equal(sheet)))
                            theme.unload_stylesheet(sheet);
                    }
                } catch {}   // that theme is gone
            }
        } finally {
            this._loading = was;
        }
        this._theme = null;
        if (this._sheetFile === OWN_SHEET) {
            try {
                OWN_SHEET.delete(null);
            } catch {}   // already gone
        }
        this._sheetFile = null;
    }

    // Anything that goes wrong takes the glass away and leaves GNOME's own lock screen.
    _safe(fn) {
        try {
            fn();
        } catch (e) {
            console.error(`Fedora Glass: lock screen glass turned off: ${e}`);
            this._detach();
        }
    }

    _attach() {
        const dialog = Main.screenShield?._dialog;
        if (this._ended || !dialog || dialog === this._dialog || !dialog._backgroundGroup)
            return;
        if (highContrast()) {
            // The app turns `enabled` off for as long as High Contrast is on.
            if (this.cfg.wanted)
                this._coverWallpaper(dialog);
            return;
        }
        if (!this.cfg.enabled)
            return;
        this._detach();
        this._dialog = dialog;
        this._dialogSignals.on(dialog, 'destroy', () => {
            this._dialog = null;     // our panes went with it
            this._sheets = [];
            this._card = null;
            this._cardMove?.stop();
            this._detach();
            if (this._ended)
                this.destroy();
        });
        this._wall = new Wallpaper();
        const above = dialog._backgroundGroup;
        for (const m of Main.layoutManager.monitors) {
            const sheet = new GlassPane('full');
            sheet.name = 'fedora-glass-lock-sheet';
            sheet.setLook(sheetLook(this.cfg));
            dialog.insert_child_above(sheet, above);
            sheet.setSources([this._wall.actor]);
            // The sheet fills its screen: no rim while it rests there.
            sheet.setEdges([true, true, true, true]);
            // Stage position as if the lock screen were in place, so the wallpaper in it
            // lines up with the real one however far the sheet has slid.
            sheet.place(m.x, m.y, m.width, m.height, [0, 0, 0, 0], m.x, m.y);
            sheet.show();
            this._sheets.push(sheet);
        }
        if (this.cfg.card) {
            this._card = new GlassPane('full');
            this._card.setLook(cardLook(this.cfg));
            this._card.setOnPad(() => this._cardMove?.again());
            this._card.setSources([this._wall.actor]);
            // Each sheet went in right above the wallpaper, so the first screen's sheet is
            // the top one. Above the last sheet the card sat under the first screen's sheet
            // whenever there were two screens, and could not be seen.
            dialog.insert_child_above(this._card, topmost(dialog, this._sheets));
            this._card.hide();
            this._cardMove = new CardMove(this._card, {
                // Places are those of a lock screen that has not slid away (see the sheet).
                local: (x, y) => {
                    const [ok, lx, ly] = dialog.transform_stage_point(x, y + this._slid());
                    return ok ? [lx, ly] : null;
                },
                safe: fn => this._safe(fn),
            });
        }
        const box = dialog._promptBox;
        if (box) {
            for (const s of ['notify::visible', 'notify::allocation', 'child-added', 'child-removed'])
                this._dialogSignals.on(box, s, () => this._queue());
        }
        this._interface = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._dialogSignals.on(this._interface, 'changed::text-scaling-factor', () => this._queue());
        this._styleClock();
        this._loadStyle();
        this._takeStage();
        // All of GNOME's lock screen but its background is in one box.
        this._aside = new Aside(dialog._stack?.get_parent(), {actor: this._sheets[0], signals: this._dialogSignals,
            safe: fn => this._safe(fn), changed: () => this._showCard()});
        this._aside.start();
        this._clearMenus = solidMenus({signals: this._dialogSignals, safe: fn => this._safe(fn),
            middle: () => [...dialog._clock?.get_children() ?? [], dialog._notificationsBox, dialog._promptBox].map(boxOf)});
        this._queue();
    }

    /**
     * High Contrast: GNOME's own lock screen, on the plain black that its login screen has then.
     * GNOME's words are white, and over a bright wallpaper nobody could read them: its own shade
     * on the wallpaper is too weak for that, and Blur my Shell takes even that one away.
     */
    _coverWallpaper(dialog) {
        if (this._plain?.get_parent() === dialog)
            return;
        this._plain?.destroy();
        const plain = this._plain = new St.Widget({name: 'fedora-glass-lock-plain', style: PLAIN});
        plain.add_constraint(new Clutter.BindConstraint({source: global.stage, coordinate: Clutter.BindCoordinate.SIZE}));
        plain.connect('destroy', () => {
            if (this._plain === plain)
                this._plain = null;     // it goes with GNOME's lock screen
        });
        dialog.insert_child_above(plain, dialog._backgroundGroup);
    }

    /** The card is there as far as the prompt on it is, and nothing stands in front of the two. */
    _showCard() {
        const box = this._dialog?._promptBox;
        if (!this._card || !box)
            return;
        const opacity = Math.round(box.opacity * (this._aside?.k ?? 1));
        if (this._card.opacity !== opacity)
            this._card.opacity = opacity;
    }

    /** How far the lock screen has slid away on unlock (px, up: negative). */
    _slid() {
        return Main.screenShield._lockDialogGroup?.translation_y ?? 0;
    }

    _scale() {
        return Math.min(4, Math.max(1, St.ThemeContext.get_for_stage(global.stage).scale_factor || 1));
    }

    // A change asks for a look and starts the count again. A look that has to wait for
    // GNOME's layout asks for the next one itself (again), CARD_LOOKS times at most.
    _queue(again = false) {
        if (!again)
            this._looks = 0;
        if (this._later || !this._dialog)
            return;
        this._later = global.compositor.get_laters().add(Meta.LaterType.BEFORE_REDRAW, () => {
            this._later = 0;
            this._safe(() => this._sync());
            return GLib.SOURCE_REMOVE;
        });
    }

    _sync() {
        const dialog = this._dialog;
        if (!dialog)
            return;
        const box = dialog._promptBox;
        const prompt = box?.get_first_child() ?? null;
        this._followPrompt(prompt);
        this._markDetails();
        this._stage();
        const card = this._card, move = this._cardMove;
        if (!card)
            return;
        const step = cardStep(box, prompt);
        if (step === 'wait') {
            // No place from GNOME yet: the card stays as it is and looks again next frame.
            if (this._looks++ < CARD_LOOKS)
                this._queue(true);
            return;
        }
        const frame = step === 'place' ? frameOf(prompt) : null;
        let content = frame ? promptContent(prompt) : null;
        // A list of ways to log in, a login in the browser: more room for it, if it needs that.
        const tall = content ? content.rect[3] - content.rect[1] : 0;
        if (content && Math.abs(tall - this._tall) > 0.5) {
            this._tall = tall;
            this._stage();
            content = promptContent(prompt);
        }
        if (!content) {
            move.forget();
            card.hide();
            return;
        }
        const scale = this._scale();
        const rect = cardAround({content, portrait: portraitOf(prompt), across: [frame[0], frame[2]], scale,
            usual: promptSize(this._textScale()).content});
        placeBack(prompt, rect, scale);
        // Where it rests: without the way the prompt still has to come up, and with the lock
        // screen in place.
        rect[1] -= this._rise + this._slid();
        card.translation_y = this._rise;
        this._showCard();
        // Softly to another size. Where the prompt itself went somewhere else (it makes way for
        // GNOME's keyboard or a message), the card goes along in the same step.
        if (card.visible && (move.moving || this._cardTop === this._top)) {
            move.go(rect);
        } else {
            move.stop();
            move.set(rect);
            card.show();
        }
        this._cardTop = this._top;
    }

    // The card hugs what the prompt shows, so it listens to the prompt itself: GNOME can give
    // it another size inside a box that stays as it is, and it makes a new prompt each time
    // the password screen comes back.
    _followPrompt(prompt) {
        if (prompt === this._prompt)
            return;
        this._promptSignals.clear();
        this._prompt = prompt;
        this._tall = 0;
        if (!prompt)
            return;
        this._promptSignals.on(prompt, 'notify::allocation', () => {
            this._safe(() => this._stage());
            this._queue();
        });
        watchPrompt(this._promptSignals, prompt, () => this._queue());
        lightEye(prompt);
        // A prompt GNOME takes away is disposed: never touch it again.
        this._promptSignals.on(prompt, 'destroy', () => {
            this._promptSignals.forget(prompt);
            if (this._prompt === prompt)
                this._prompt = null;
        });
    }

    // Clock look: only how GNOME's own clock is drawn.
    _styleClock() {
        const clock = this._dialog?._clock;
        const style = clockStyle(this.cfg.clockStyle, Main.layoutManager.primaryMonitor?.height);
        if (!clock || !style)
            return;
        for (const [a, css] of [[clock, CLOCK_BOX], [clock._time, style.time], [clock._date, style.date]]) {
            if (!a)
                continue;
            this._styled.push([a, a.get_style()]);
            a.set_style(css);
        }
    }

    _textScale() {
        try {
            return this._interface.get_double('text-scaling-factor');
        } catch {
            return 1;
        }
    }

    // ---- where the clock and the password prompt stand ----
    /**
     * GNOME swaps its clock for its prompt: one shrinks away while the other grows in its
     * place. Here both belong to one picture, the login screen's: the clock goes up to where
     * it stands there, and the prompt comes in under it (lockWay). GNOME still makes the swap
     * and times it; its clock and its prompt are only drawn elsewhere (a translation), each
     * time GNOME moves them or lays them out. A GNOME that swaps them another way keeps its own.
     */
    _takeStage() {
        const d = this._dialog;
        const parts = [d._stack, d._clock, d._promptBox];
        this._staged = Boolean(d._adjustment) && parts.every(a => a) && typeof d._setTransitionProgress === 'function';
        if (!this._staged)
            return;
        this._rest = null;
        this._align = d._promptBox.y_align;
        // As tall as what is in it, also beside a taller clock: GNOME spreads the prompt's
        // parts over more room.
        d._promptBox.y_align = Clutter.ActorAlign.START;
        this._dialogSignals.on(d._promptBox, 'child-added', () => {
            this._first = {at: 0, spare: SPARE_MS};
        });
        this._dialogSignals.on(d._adjustment, 'notify::value', () => this._safe(() => {
            this._evenWay();
            this._stage(true);
        }));
        for (const a of [...parts, d._notificationsBox].filter(x => x))
            this._dialogSignals.on(a, 'notify::allocation', () => this._safe(() => this._stage()));
        if (d._notificationsBox) {
            for (const s of ['notify::visible', 'notify::allocation'])
                this._dialogSignals.on(d._notificationsBox, s, () => this._queue());
        }
        watchKeyboard(this._dialogSignals, () => {
            this._safe(() => this._stage());
            this._queue();
        });
        this._stage(true);
    }

    /**
     * After the screen locks, GNOME builds its password view in the frame that starts the way
     * to it, and the first time it is drawn, with its card, takes long as well: most of the way
     * was over in one jump of the clock. The way goes on from where it was instead.
     */
    _evenWay() {
        const f = this._first, a = this._dialog._adjustment;
        const t = f ? a.get_transition?.('value') : null;
        if (!t)
            return;
        const now = t.get_elapsed_time();
        const late = now - f.at > LATE_MS && St.Settings.get().slow_down_factor === 1
            ? Math.min(f.spare, now - f.at - STEP_MS) : 0;
        f.at = now - late;
        f.spare -= late;
        if (!late)
            return;
        this._first = null;     // not again from the change below
        t.advance(f.at);
        const [from, to] = [t.get_interval().peek_initial_value(), t.get_interval().peek_final_value()];
        a.value = from + (to - from) * t.get_progress();
        this._first = f;
    }

    /**
     * A message that shows what is in it has a line for each part, and GNOME gives each of them
     * the pill it has for a number. Marked, so the stylesheet can tell the two apart (noteRules).
     * on false: none of them any more.
     */
    _markDetails(on = true) {
        for (const m of this._dialog?._notificationsBox?._notificationBox?.get_children() ?? []) {
            const text = on && m instanceof St.BoxLayout ? m.get_child_at_index(1) : null;
            const details = text instanceof St.BoxLayout && text.orientation === Clutter.Orientation.VERTICAL;
            if (details !== (m.has_style_class_name?.(DETAILS) ?? false)) {
                if (details)
                    m.add_style_class_name(DETAILS);
                else
                    m.remove_style_class_name(DETAILS);
            }
        }
    }

    /**
     * Both where they belong for how far GNOME's swap has come. From the places as last laid
     * out (asking for them would have GNOME lay the screen out for each step); a layout that
     * changes them calls this again before it is drawn. swapped: GNOME has just shown and
     * hidden its two parts, never during a layout.
     */
    _stage(swapped = false) {
        const d = this._dialog;
        if (!d || !this._staged)
            return;
        const {_stack: stack, _clock: clock, _promptBox: box} = d;
        const [all, at, c, b] = [stack.get_parent(), stack, clock, box].map(a => a.allocation);
        const H = all.y2 - all.y1;
        // Down to its last line, with the hint under it (whole) and without (h). What has no
        // width is not seen: the row for a battery, on a PC without one.
        let h = 0, whole = 0;
        for (const a of clock.get_children().filter(x => x.visible && x.allocation.x2 > x.allocation.x1)) {
            whole = Math.max(whole, a.allocation.y2);
            if (a !== clock._hint)
                h = Math.max(h, a.allocation.y2);
        }
        if (!H || at.y2 <= at.y1 || !h)
            return;     // nothing laid out yet
        const p = Math.max(0, Math.min(1, d._adjustment.value));
        const scale = this._scale();
        const notes = notificationsTop(d._notificationsBox);
        if (p === 0)
            this._rest = at.y1 + c.y1;      // GNOME's own place for its clock
        const middle = clockMiddle(H, whole, notes);
        const rest = {top: Math.round(H * 0.07), middle}[this.cfg.clockPosition] ?? this._rest ?? middle;
        const size = promptSize(this._textScale());
        const panel = Main.layoutManager.panelBox?.allocation;
        const least = (panel ? panel.y2 - panel.y1 : 0) + PANEL_GAP;
        const [content, foot] = [size.content * scale, size.foot * scale];
        const top = promptTop({screen: H, content, foot: Math.max(foot, this._tall - content + CARD_FOOT * scale),
            above: least + h + CLOCK_GAP + 4,
            end: Math.min(notes === null ? H : notes - NOTES_GAP, keyboardTop() ?? H)});
        this._top = top;
        const way = lockWay(p, {rest, room: clockTop({limit: top, h, least}), still: still()});
        this._rise = way.prompt.rise * scale;
        const put = (a, props) => {
            for (const [k, v] of Object.entries(props)) {
                if (Math.abs(a[k] - v) > 0.001)
                    a[k] = v;
            }
        };
        const W = all.x2 - all.x1;
        put(clock, {translation_x: aside(W, at.x1 + c.x1, clock._time?.allocation), translation_y: way.clock.y - at.y1 - c.y1,
            scale_x: 1, scale_y: 1, opacity: Math.round(255 * way.clock.opacity)});
        const text = clock._hint?.clutter_text;
        if (text)
            put(text, {opacity: Math.round(255 * way.hint)});
        if (swapped && clock.visible !== way.clock.opacity > 0)
            clock.visible = way.clock.opacity > 0;
        put(box, {opacity: Math.round(255 * way.prompt.opacity), scale_x: 1, scale_y: 1});
        // GNOME's box, and what is in it, have no place (an endless one) before they are first shown.
        const y = top - at.y1 - b.y1 - this._pictureTop(box) + this._rise;
        if (Number.isFinite(y))
            put(box, {translation_x: aside(W, at.x1 + b.x1, box.get_first_child()?.allocation), translation_y: y});
        if (this._card)
            put(this._card, {translation_y: this._rise});
        this._showCard();
    }

    /** How far down in GNOME's box the prompt begins to show something: the picture's top. */
    _pictureTop(box) {
        const prompt = box.get_first_child();
        let a = prompt?._userWell?.get_child?.()?._avatar;
        if (!a?.mapped)
            a = prompt?.get_children().find(x => x.visible) ?? prompt;
        let y = 0;
        for (; a && a !== box; a = a.get_parent())
            y += a.allocation.y1;
        return y;
    }

    /** Both as GNOME has them again. */
    _leaveStage() {
        const d = this._dialog;
        if (!this._staged || !d)
            return;
        this._staged = false;
        this._rise = 0;
        this._top = this._cardTop = null;
        const {_clock: clock, _promptBox: box} = d;
        box.y_align = this._align;
        for (const a of [clock, box]) {
            a.translation_x = a.translation_y = 0;
            a.set_scale(1, 1);
            a.opacity = 255;
        }
        if (clock._hint?.clutter_text)
            clock._hint.clutter_text.opacity = 255;
        const prompt = box.get_first_child();
        if (prompt)
            freeBack(prompt);
        d._setTransitionProgress(d._adjustment.value);
    }

    /** The screen is unlocked: the sheet slides up into the desktop. */
    unlocking() {
        this._ended = true;
        if (!this._dialog) {
            // Plain black stays under GNOME's words while they slide away, and goes with them.
            this._plain = null;
            this.destroy();
            return;
        }
        // An administrator's question GNOME kept from the lock screen is the desktop's again.
        this._safe(() => this._aside?.end());
        // Whatever happens, never hold on past the slide.
        this._endId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, SLIDE_MAX_MS + HOLD_MAX_MS + 1500, () => {
            this._endId = 0;
            this.destroy();
            return GLib.SOURCE_REMOVE;
        });
        // GNOME starts its own slide right after this; shape that one, never replace
        // it, so it always finishes what GNOME does when it ends. Shape it before its
        // first frame, so none of it is missed.
        this._slideIdle = GLib.idle_add(GLib.PRIORITY_HIGH, () => {
            this._slideIdle = 0;
            this._safe(() => this._shapeSlide());
            return GLib.SOURCE_REMOVE;
        });
    }

    _shapeSlide() {
        // The sheet's bottom edge is glass now that it moves.
        this._sheets.forEach(s => s.setEdges([true, true, true, false]));
        const t = Main.screenShield?._lockDialogGroup?.get_transition('translation-y');
        if (!t || !St.Settings.get().enable_animations)
            return;
        if (this.cfg.slide !== 'gnome') {
            t.set_duration(Math.max(150, Math.min(SLIDE_MAX_MS, this.cfg.slideMs)));
            if (this.cfg.slide === 'spring') {
                const [[x1, y1], [x2, y2]] = springCurve(this.cfg.bounce);
                t.set_cubic_bezier_progress(new Graphene.Point({x: x1, y: y1}), new Graphene.Point({x: x2, y: y2}));
            } else {
                t.set_progress_mode(Clutter.AnimationMode.EASE_OUT_CUBIC);
            }
        }
        // The desktop comes back to life while the glass slides, and that can hold up a
        // frame or two. Pick up the slide where it was rather than jump to its end, so it
        // is seen; never by more than HOLD_MAX_MS in all.
        let last = 0, held = 0;
        this._slide = t;
        this._slideFrame = t.connect('new-frame', (_t, elapsed) => {
            const gap = elapsed - last;
            if (gap > STALL_MS && held < HOLD_MAX_MS) {
                const back = Math.min(gap - 16, HOLD_MAX_MS - held);
                held += back;
                elapsed -= back;
                t.advance(elapsed);
            }
            last = elapsed;
        });
    }

    update(cfg) {
        this.cfg = cfg.lock;
        if (this._ended)
            return;
        this._safe(() => {
            // Simplest and safest: take it all away and put it back with the new look.
            const dialog = Main.screenShield?._dialog;
            this._detach();
            if (dialog)
                this._attach();
        });
    }

    _detach() {
        if (this._later)
            global.compositor.get_laters().remove(this._later);
        this._later = 0;
        this._dialogSignals.clear();
        this._promptSignals.clear();
        try {
            lightEye(this._prompt, false);
            this._markDetails(false);
        } catch {}   // gone with the dialog
        this._prompt = null;
        this._interface = null;
        this._cardMove?.forget();
        this._cardMove = null;
        try {
            this._aside?.end(!this._dialog);
        } catch {}   // gone with the dialog
        this._aside = null;
        this._clearMenus?.();
        this._clearMenus = null;
        this._first = null;
        for (const [label, css] of this._styled) {
            try {
                label.set_style(css);
            } catch {}   // gone with the dialog
        }
        this._styled = [];
        try {
            this._leaveStage();
        } catch {}   // gone with the dialog
        this._staged = false;
        for (const p of [...this._sheets, this._card, this._plain]) {
            try {
                p?.destroy();
            } catch {}
        }
        this._sheets = [];
        this._card = null;
        this._plain = null;
        this._dialog = null;
        this._wall?.destroy();
        this._wall = null;
        this._unloadStyle();
    }

    destroy() {
        if (this._endId)
            GLib.source_remove(this._endId);
        this._endId = 0;
        if (this._slideIdle)
            GLib.source_remove(this._slideIdle);
        this._slideIdle = 0;
        if (this._slideFrame)
            this._slide.disconnect(this._slideFrame);
        this._slideFrame = 0;
        this._slide = null;
        if (this._addLater)
            global.compositor.get_laters().remove(this._addLater);
        this._addLater = 0;
        if (this._monitorsLater)
            global.compositor.get_laters().remove(this._monitorsLater);
        this._monitorsLater = 0;
        this._signals.clear();
        this._detach();
        this._ended = true;
    }
}
