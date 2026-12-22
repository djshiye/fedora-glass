// Glass on the GDM login screen: the same frosted sheet as the lock screen over a
// picture, one glass card in the middle behind the user list and the password prompt,
// a big clock above it, the owner's message and the battery.
//
// Safety:
// - Everything drawn here lives in ONE container, the bottom child of the lock dialog
//   group, under GNOME's own login dialog. It takes no input, no key focus and no
//   grab, so nothing here can cover the prompt or change how a login works.
// - The glass copies only our own copy of the picture (in that same container).
// - GNOME's own login dialog is only restyled (a stylesheet built from checked values,
//   which also sets how much room it keeps above its prompt) and its small panel clock
//   hidden while the big clock shows; nothing else of it is changed. The password
//   check is only watched, to tell the root helper that a login worked with the glass on.
// - Any error takes everything away (the plain login screen) and says so (onError).
// - High contrast on: no glass at all, followed live.

import Clutter from 'gi://Clutter';
import GdkPixbuf from 'gi://GdkPixbuf';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Graphene from 'gi://Graphene';
import Meta from 'gi://Meta';
import St from 'gi://St';
import * as Gettext from 'gettext';

import * as Background from 'resource:///org/gnome/shell/ui/background.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as UserWidget from 'resource:///org/gnome/shell/ui/userWidget.js';
import {formatDateWithCFormatString, formatTime} from 'resource:///org/gnome/shell/misc/dateUtils.js';

import {GlassPane} from './glass.js';
import {CARD_FOOT, CARD_FOOT_TEXT, CARD_PAD, CHIP, CHIP_TEXT, CLOCK_BOX, CLOCK_GAP, GLOW_OUT, PORTRAIT,
    PORTRAIT_GLOW, PORTRAIT_SHADE, SHADE_IN, UNDER_CHIPS, UNDER_DATE, batteryIcon, cardLook, clockStyle,
    clockTop, messagePane, promptSize, sheetLook} from './locklook.js';
import {Aside, CardMove, boxOf, cardAround, frameOf, freeBack, keyboardTop, lightEye, placeBack, portraitOf,
    promptContent, solidMenus, watchKeyboard, watchPrompt, whole} from './promptcard.js';
import {MARGIN_MAX, checkLook, glassValues, glowStyles, listMargin, promptPlace, stylesheet} from './style.js';

const STYLE_DIR = GLib.build_filenamev([GLib.get_user_runtime_dir(), 'fedora-glass-login']);
const STYLE_FILE = Gio.File.new_for_path(GLib.build_filenamev([STYLE_DIR, 'login.css']));
const WAIT_DIALOG_S = 30;     // GNOME makes its login dialog within moments of starting
const TOP_MOVE_MS = 200;     // the clock making room, or taking it back
const LIST_FADE_MS = 160;    // the user list coming back
const LIST_WAIT_MS = 90;     // before that: the prompt is all but gone, and the card nearly there
const PROMPT_FADE_MS = 120;  // the prompt going, on the way back to the list
const STAND_FADE_MS = 150;   // the only user's stand-in going, once GNOME's own picture is there
const LIT_MS = 120;          // the light around the only user's picture coming on
const UNLIT_MS = 200;        // ... and going
const STAND_READY = 1;       // the opacity (of 255) it waits with: too faint to see, but drawn, and so ready
const PICTURE_WAIT_S = 4;     // the picture not loaded by then: the glow instead, for this start
const MIRROR = 128;          // px of a screen's own picture mirrored over its seams (> any pane's padding)
const FADE_MS = 400;         // the glass coming up once its picture is there
const PROMPT_SPARE = 8;      // px GNOME's prompt must stay clear of the screen's bottom, or it gets GNOME's own place back
const CARD_HOLD_MS = 1000;   // the card staying where it is while GNOME asks GDM and brings the prompt
const CARD_EXPECT_MS = 3000; // a user was picked: how long the card stands ready for the prompt GDM still has to ask for
const CARD_JUMP_MS = 250;    // after the user list was given its place: the card goes with it in one step
const LIST_GAP = 8;          // px kept free between the user list's card and GNOME's logo
const LIST_TRIES = 8;        // times the user list is given a new place before a new row comes or goes
const EARLY_TRIES = 5;       // frames in a row to look again while GNOME has yet to lay its dialog out
const SETTLE_TRIES = 4;      // times in one frame the user list is laid out and looked at again, until it stands
const PLACE_SLACK = 2;       // px GNOME's prompt may stand off where it should before its margin is set from what is seen
const PLACE_TRIES = 4;       // times the prompt's margin is set from what is seen, for each build
// GNOME's own clocks follow GnomeDesktop's wall clock, which also speaks up as soon as the
// PC wakes from sleep (GLib's timers stand still meanwhile). Without it, the minute timer alone.
const WallClock = import('gi://GnomeDesktop').then(m => m.default?.WallClock ?? null).catch(() => null);
const UPOWER = 'org.freedesktop.UPower';
const DISPLAY_DEVICE = '/org/freedesktop/UPower/devices/DisplayDevice';
// The owner's message, under the date or under the battery.
const messageStyle = battery => `${CHIP_TEXT} font-size: 11.5pt; font-weight: 500; ${messagePane()} ` +
    `margin-top: ${battery ? UNDER_CHIPS : UNDER_DATE}px; max-width: 520px; text-align: center;`;

/**
 * Connections that run their handler through owner._safe and can all be let go at once.
 * An actor destroyed by someone else (GNOME Shell shutting down takes the whole stage
 * away) is let go of by itself and noted in owner._gone, so nothing touches it again.
 */
class Signals {
    constructor(owner) {
        this._owner = owner;
        this._ids = [];
    }

    on(obj, signal, fn) {
        if (obj instanceof Clutter.Actor)
            this.watch(obj);
        this._ids.push([obj, obj.connect(signal, (...args) => this._owner._safe(() => fn(...args)))]);
    }

    /** Notes in owner._gone when someone else destroys this actor. */
    watch(actor) {
        if (this._ids.some(([o]) => o === actor))
            return;
        this._ids.push([actor, actor.connect('destroy', () => {
            this._owner._gone.add(actor);
            this._ids = this._ids.filter(([o]) => o !== actor);
        })]);
    }

    clear() {
        for (const [obj, id] of this._ids) {
            try {
                obj.disconnect(id);
            } catch {}   // gone already
        }
        this._ids = [];
    }
}

/**
 * A copy of (part of) the picture. Its paint volume is its clip, so a mirrored copy is
 * never left out of a frame for lying mostly off the stage.
 */
const PictureCopy = GObject.registerClass(
class FedoraGlassLoginPictureCopy extends Clutter.Clone {
    vfunc_get_paint_volume(volume) {
        if (!this.has_clip)
            return super.vfunc_get_paint_volume(volume);
        const [x, y, w, h] = this.get_clip();
        volume.set_origin(new Graphene.Point3D({x, y, z: 0}));
        volume.set_width(Math.max(0, w));
        volume.set_height(Math.max(0, h));
        return true;
    }
});

/** The ways GNOME's login dialog is put together that we rely on, or a reason it is not so. */
export function dialogProblem(shield) {
    const group = shield?._lockDialogGroup;
    const dialog = shield?._dialog;
    if (!group || !dialog)
        return 'no login dialog';
    if (dialog.get_parent?.() !== group)
        return 'the login dialog is somewhere else';
    for (const part of ['_authPrompt', '_userSelectionBox', '_userList'])
        if (!dialog[part])
            return `no ${part}`;
    return '';
}

// Our own style class on the row that was picked, while GNOME's picture of the list fades.
const PICKED = 'fedora-glass-picked';

// The name GNOME shows for a user: the full one or, where that has no room, the login name.
const nameOn = userWidget => userWidget._label?._currentLabel?.text ?? '';

export class LoginGlass {
    /**
     * raw: look.json as read. Throws when it is refused or the login screen is not as
     * expected (nothing is drawn then). onReady(): everything is built and on screen.
     * onError(e): it failed later and took everything away. onVerified(): a password or
     * fingerprint check succeeded.
     */
    constructor(raw, {onReady = () => {}, onError = () => {}, onVerified = () => {}} = {}) {
        const {look, problem} = checkLook(raw);
        if (!look)
            throw new Error(`look.json refused (${problem})`);
        this.look = look;
        this._values = glassValues(look);
        this._css = stylesheet(look);          // throws on a value that must not reach a stylesheet
        this._glowStyles = glowStyles(look);
        this._fallback = false;      // the picture would not load: the glow for this start
        this._pictureWait = 0;
        this._onReady = onReady;
        this._onError = onError;
        this._onVerified = onVerified;
        this._ended = false;
        this._gone = new WeakSet();              // actors destroyed by someone else
        this._signals = new Signals(this);       // for as long as this runs
        this._drawn = new Signals(this);         // for what is on screen now
        this._verifierSignals = new Signals(this);
        this._waitSignals = new Signals(this);
        this._layer = null;
        this._dialog = null;
        this._later = 0;
        this._rebuildLater = 0;
        this._waitLater = 0;
        this._waitId = 0;
        this._tickId = 0;
        this._wallClock = null;
        this._theme = null;
        this._loading = false;
        this._group = Main.screenShield?._lockDialogGroup;
        if (!this._group)
            throw new Error('the login screen is not as expected: no lock dialog group');
        try {
            if (Main.screenShield._dialog) {
                this._start();
                return;
            }
            // GNOME Shell starts the extensions a moment before it makes its login dialog:
            // wait for it (it is in the group before it is built, so look once it is).
            this._waitSignals.on(this._group, 'child-added', () => {
                if (this._waitLater)
                    return;
                this._waitLater = global.compositor.get_laters().add(Meta.LaterType.BEFORE_REDRAW, () => {
                    this._waitLater = 0;
                    this._safe(() => {
                        if (!this._dialog && Main.screenShield._dialog)
                            this._start();
                    });
                    return GLib.SOURCE_REMOVE;
                });
            });
            // Never a login screen at all is not one we know.
            this._waitId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, WAIT_DIALOG_S, () => {
                this._waitId = 0;
                this._safe(() => {
                    throw new Error('the login screen is not as expected: no login dialog');
                });
                return GLib.SOURCE_REMOVE;
            });
        } catch (e) {
            this.destroy();
            throw e;
        }
    }

    _stopWaiting() {
        this._waitSignals.clear();
        if (this._waitLater)
            global.compositor.get_laters().remove(this._waitLater);
        this._waitLater = 0;
        if (this._waitId)
            GLib.source_remove(this._waitId);
        this._waitId = 0;
    }

    _start() {
        this._stopWaiting();
        const why = dialogProblem(Main.screenShield);
        if (why)
            throw new Error(`the login screen is not as expected: ${why}`);
        this._dialog = Main.screenShield._dialog;
        this._settings = St.Settings.get();
        this._context = St.ThemeContext.get_for_stage(global.stage);
        this._signals.on(this._settings, 'notify::high-contrast', () => this._queueRebuild());
        // A screen plugged in, taken away or rescaled: everything again, in the new places.
        this._signals.on(Main.layoutManager, 'monitors-changed', () => this._queueRebuild());
        // A theme reload (high contrast, light and dark) builds a new theme; GNOME copies
        // our sheet into it, but make sure it is there.
        this._signals.on(this._context, 'changed', () => this._loadStyle());
        // Large Text switched on or off at the login screen: the clock's size and the
        // prompt's place follow (everything again, as for a new screen).
        this._interface = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._signals.on(this._interface, 'changed::text-scaling-factor', () => {
            if (this._textScaling() !== this._textScale)
                this._queueRebuild();
        });
        // GNOME's login dialog going away takes our layer with it: let go of the rest.
        this._signals.on(this._dialog, 'destroy', () => this.destroy());
        this._watchVerifier();
        this._build();
        this.ready = true;
        // With nothing to draw (high contrast) the start is over here. With glass it is
        // over once the glass shows (_showGlass): a start that only built it, and then
        // went down as the picture arrived and the glass was first painted, never finished.
        if (!this._layer)
            this._startDone();
    }

    _startDone() {
        if (this._startSaid)
            return;
        this._startSaid = true;
        this._onReady();
    }

    // Every handler and timer runs in here: one failure takes everything away.
    _safe(fn) {
        if (this._ended)
            return undefined;
        try {
            return fn();
        } catch (e) {
            this._fail(e);
            return undefined;
        }
    }

    _fail(e) {
        if (this._ended)
            return;
        console.error(`Fedora Glass login: the glass is off: ${e}${e?.stack ? `\n${e.stack}` : ''}`);
        this.destroy();
        try {
            this._onError(e);
        } catch {}
    }

    // ---- the password check: only watched ----
    _watchVerifier() {
        const prompt = this._dialog._authPrompt;
        const attach = () => {
            const v = prompt._userVerifier;
            if (!v || v === this._verifier)
                return;
            this._verifierSignals.clear();
            this._verifier = v;
            // Only a login on a login screen that showed the glass says the glass works:
            // not one while nothing is drawn (high contrast) or before the glass came up.
            this._verifierSignals.on(v, 'verification-complete', () => {
                if (this._layer && this._pictureReady)
                    this._onVerified();
            });
        };
        attach();
        // GNOME makes the verifier once with the prompt; should a later GNOME make a new
        // one, the prompt is reset with it: look again then.
        this._signals.on(prompt, 'reset', () => attach());
        if (!this._verifier)
            console.warn('Fedora Glass login: the password check cannot be watched; the boot guard will judge the trial');
    }

    get verifier() {
        return this._verifier ?? null;
    }

    // ---- building ----
    _queueRebuild() {
        if (this._rebuildLater || this._ended)
            return;
        this._rebuildLater = global.compositor.get_laters().add(Meta.LaterType.BEFORE_REDRAW, () => {
            this._rebuildLater = 0;
            this._safe(() => {
                this._takeDown();
                this._build();
                // High contrast came on before the glass first showed: nothing is drawn
                // now, so this start is over too (see _start).
                if (!this._layer)
                    this._startDone();
            });
            return GLib.SOURCE_REMOVE;
        });
    }

    _build() {
        // High contrast: no glass at all, GNOME's own login screen.
        if (this._ended || this._settings.high_contrast)
            return;
        const [W, H] = global.stage.get_size();
        // Nothing of it is seen before its picture is there; then it all comes up together.
        const layer = new St.Widget({
            name: 'fedora-glass-login', reactive: false, can_focus: false, track_hover: false,
            x: 0, y: 0, width: W, height: H, opacity: 0,
        });
        this._layer = layer;
        // Destroyed with the group (GNOME Shell shutting down): let go of everything while
        // what is in it still stands (the handlers run before the children go).
        layer.connect('destroy', () => {
            if (this._layer !== layer)
                return;   // our own taking down
            this._layer = null;
            this.destroy();
        });
        // The very bottom: under GNOME's login dialog and anything else in the group.
        this._group.insert_child_at_index(layer, 0);
        this._picture = this._makePicture(layer);
        // Each screen's sheet blurs what lies around it too. With a picture of its own on
        // each screen (zoom, scaled...) the next screen's picture does not go on from this
        // one, and its blur drew a dark or light stripe along the seam: there each sheet
        // sees its own picture mirrored over the seam instead. A spanned picture does go on
        // across the seam, so there the sheets see it as it is.
        const monitors = Main.layoutManager.monitors;
        const own = monitors.length > 1 && !this._spanned();
        this._sheets = [];
        for (const m of monitors) {
            const sheet = new GlassPane('full');
            sheet.name = 'fedora-glass-login-sheet';
            sheet.setLook(sheetLook(this._values));
            layer.add_child(sheet);
            sheet.setSources([own ? this._ownPicture(layer, m) : this._picture]);
            // The sheet fills its screen: no rim.
            sheet.setEdges([true, true, true, true]);
            sheet.place(m.x, m.y, m.width, m.height, [0, 0, 0, 0], m.x, m.y);
            sheet.hide();   // until its picture is there (_showGlass)
            this._sheets.push(sheet);
        }
        if (this.look.card) {
            this._card = new GlassPane('full');
            this._card.name = 'fedora-glass-login-card';
            this._card.setLook(cardLook(this._values));
            layer.add_child(this._card);
            this._card.setSources([this._picture]);
            this._cardMove = new CardMove(this._card, {
                local: (x, y) => {
                    const [ok, lx, ly] = layer.transform_stage_point(x, y);
                    return ok ? [lx, ly] : null;
                },
                safe: fn => this._safe(fn),
                moved: (rect, onItsWay) => this._clipList(rect, onItsWay),
            });
            this._shade = new St.Widget({name: 'fedora-glass-login-shade', reactive: false, opacity: 0, style: PORTRAIT_SHADE});
            layer.add_child(this._shade);
            // In the shadow, so that it is where the picture is and fades with it.
            this._glow = new St.Widget({name: 'fedora-glass-login-glow', reactive: false, opacity: 0, style: PORTRAIT_GLOW});
            this._shade.add_child(this._glow);
            this._glowOut = null;
            this._lit = false;
        }
        this._makeTop(layer);
        this._place = this._promptPlace();
        this._placeTries = 0;      // until GNOME has laid its prompt out with this style (_checkPromptPlace)
        this._placeBest = null;
        this._placeFirst = null;   // how far off the prompt stood at the first look, px
        this._placeChecked = false;
        this._nudge = 0;           // px the prompt is moved to stand exactly there (_shiftPrompt)
        this._lift = 0;            // ... and up for GNOME's on-screen keyboard (_liftPrompt)
        this._lifted = false;
        this._listMargin = 0;      // until GNOME has laid its user list out with this style (_giveListPlace)
        this._listTries = 0;
        this._listRows = -1;
        this._cardJumpUntil = 0;
        this._css = stylesheet(this.look, {margin: this._place.margin});
        this._writeStyle();
        this._loadStyle();
        this._followDialog();
        this._aside = new Aside(this._dialog, {actor: layer, signals: this._drawn, safe: fn => this._safe(fn),
            changed: () => this._fadeWithDialog()});
        this._aside.start();
        this._clearMenus = solidMenus({signals: this._drawn, safe: fn => this._safe(fn),
            middle: () => [this._cardMove?.goal, ...[this._top, this._dialog._authPrompt, this._dialog._userSelectionBox,
                this._dialog._bannerView].map(boxOf)]});
        // No glass before its picture is there: GNOME's plain background shows meanwhile.
        this._whenPictureReady(() => this._showGlass());
        this._queue();
    }

    _showGlass() {
        this._pictureReady = true;
        for (const sheet of this._sheets) {
            sheet.show();
            sheet.queueFull?.();
        }
        // Up softly, as GNOME brings its own dialog (at once where animations are off).
        this._layer.ease({opacity: 255, duration: FADE_MS, mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            onComplete: () => this._queue()});
        this._syncSmallClock();
        this._fadeWithDialog();
        this._queue();
        this._startDone();
    }

    /**
     * How much room to keep above GNOME's prompt so that what it shows stands a little
     * under the middle of the screen, or under the big clock where the screen is too short
     * for both (see promptPlace in style.js). content: how tall what it shows was seen to be
     * (px), when it was.
     */
    _promptPlace(own = false, content = null) {
        const textScale = this._textScale = this._textScaling();
        const m = Main.layoutManager.primaryMonitor;
        // What the clock needs from the screen's top to where the prompt begins (a few
        // px to spare: the prompt is placed by a rounded margin).
        const clockH = this._clockBox ? this._clockBox.get_preferred_height(-1)[1] : 0;
        const above = clockH ? this._topLeast() + clockH + CLOCK_GAP + 4 : 0;
        const fixedTop = this._fixedTop = typeof this._dialog._getFixedTopActorAllocation === 'function';
        // GNOME 51.2 puts the bottom of the prompt's header (the avatar and the name) at the
        // middle, whatever height its theme gives the prompt.
        const aligned = this._aligned = !fixedTop && typeof this._dialog._getAuthPromptAllocation === 'function';
        const height = this._boxHeight = fixedTop ? 0 : this._promptHeight();
        return promptPlace({
            fixedTop, aligned, height,
            scale: this._context.scale_factor, textScale, screen: m?.height ?? global.stage.height, above, own, content,
        });
    }

    /** The fixed height (px) GNOME's theme gives its prompt (GNOME 51.1), or 0 for none. */
    _promptHeight() {
        try {
            const h = this._dialog._authPrompt.get_theme_node().get_height() / Math.max(1, this._context.scale_factor || 1);
            return Number.isFinite(h) && h > 0 ? h : 0;
        } catch {
            return 0;
        }
    }

    /** The text scaling factor (Large Text is 1.25), 1 where it cannot be read. */
    _textScaling() {
        try {
            return this._interface.get_double('text-scaling-factor');
        } catch {
            return 1;
        }
    }

    /** The clock never stands higher than this (px from the screen's top): clear of the panel. */
    _topLeast() {
        return (Main.layoutManager.panelBox?.height ?? 0) + 16;
    }

    /** Whether GNOME spans the picture over all screens (the greeter's own setting). */
    _spanned() {
        if (this._usesGlow())
            return false;
        try {
            return new Gio.Settings({schema_id: 'org.gnome.desktop.background'}).get_string('picture-options') === 'spanned';
        } catch {
            return false;
        }
    }

    _usesGlow() {
        return this.look.picture === 'glow' || this._fallback;
    }

    /** What one screen's sheet sees: that screen's picture, mirrored over each seam. */
    _ownPicture(layer, m) {
        const [W, H] = global.stage.get_size();
        const src = new Clutter.Actor({name: 'fedora-glass-login-source', opacity: 0, reactive: false,
            x: 0, y: 0, width: W, height: H});
        layer.insert_child_above(src, this._picture);
        const copy = (clip, x, y, sx, sy) => {
            const c = new PictureCopy({source: this._picture, x, y, scale_x: sx, scale_y: sy});
            c.set_clip(...clip);
            src.add_child(c);
        };
        const [l, t, r, b] = [m.x, m.y, m.x + m.width, m.y + m.height];
        const P = Math.min(MIRROR, m.width, m.height);
        copy([l, t, m.width, m.height], 0, 0, 1, 1);
        // Mirrored at x = l: what lies at l + d shows at l - d (and so on for each side).
        if (l > 0)
            copy([l, t, P, m.height], 2 * l, 0, -1, 1);
        if (r < W)
            copy([r - P, t, P, m.height], 2 * r, 0, -1, 1);
        if (t > 0)
            copy([l, t, m.width, P], 0, 2 * t, 1, -1);
        if (b < H)
            copy([l, b - P, m.width, P], 0, 2 * b, 1, -1);
        return src;
    }

    // ---- the picture: loaded, or the glow ----
    /**
     * Calls ready() once GNOME has loaded the picture for every screen and the picture
     * really is one (it decodes). A picture that does not decode, or is not there within
     * PICTURE_WAIT_S, gives the glow for this start instead: never a black login screen.
     */
    _whenPictureReady(ready) {
        this._pictureReady = false;
        if (!this._managers.length) {
            ready();
            return;
        }
        let pending = this._managers.length;
        let decoded = null;
        const check = () => {
            if (pending > 0 || decoded === null || this._pictureReady)
                return;
            if (decoded) {
                this._stopPictureWait();
                ready();
            } else {
                this._pictureFailed('it does not decode');
            }
        };
        for (const m of this._managers) {
            let seen = false;
            this._drawn.on(m, 'loaded', () => {
                if (seen)
                    return;
                seen = true;
                pending--;
                check();
            });
        }
        this._decodePicture(ok => {
            decoded = ok;
            check();
        });
        this._pictureWait = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, PICTURE_WAIT_S, () => {
            this._pictureWait = 0;
            this._safe(() => {
                if (!this._pictureReady)
                    this._pictureFailed(`it did not load within ${PICTURE_WAIT_S} s`);
            });
            return GLib.SOURCE_REMOVE;
        });
    }

    _stopPictureWait() {
        if (this._pictureWait)
            GLib.source_remove(this._pictureWait);
        this._pictureWait = 0;
        this._decodeCancel?.cancel();
        this._decodeCancel = null;
    }

    _pictureFailed(why) {
        this._stopPictureWait();
        if (this._fallback || this._ended)
            return;
        console.warn(`Fedora Glass login: the login screen picture is not used (${why}): the glow instead`);
        this._fallback = true;
        this._queueRebuild();
    }

    /**
     * Our own picture (the root helper's JPEG or PNG), decoded small to see that it is one;
     * ok(true|false). The greeter's own ("system") picture is GNOME's business: it may be
     * in a format only GNOME's own loader reads, and GNOME shows its colour without it.
     */
    _decodePicture(ok) {
        if (this.look.picture !== 'wallpaper') {
            ok(true);
            return;
        }
        let file = null;
        try {
            const bg = new Gio.Settings({schema_id: 'org.gnome.desktop.background'});
            const scheme = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'}).get_string('color-scheme');
            const uri = bg.get_string(scheme === 'prefer-dark' ? 'picture-uri-dark' : 'picture-uri');
            const options = bg.get_string('picture-options');
            if (uri && options !== 'none')
                file = Gio.File.new_for_uri(uri);
        } catch {}
        if (!file) {
            ok(true);    // no picture: GNOME's colour, which is fine
            return;
        }
        if (file.get_basename()?.endsWith('.xml')) {
            ok(true);    // a timed slide show: GNOME's own business
            return;
        }
        const cancel = new Gio.Cancellable();
        this._decodeCancel = cancel;
        const failed = () => this._safe(() => {
            if (!cancel.is_cancelled())
                ok(false);
        });
        file.read_async(GLib.PRIORITY_DEFAULT, cancel, (_f, res) => {
            let stream;
            try {
                stream = file.read_finish(res);
            } catch {
                failed();
                return;
            }
            GdkPixbuf.Pixbuf.new_from_stream_at_scale_async(stream, 64, 64, true, cancel, (_s, r) => {
                let pixbuf = null;
                try {
                    pixbuf = GdkPixbuf.Pixbuf.new_from_stream_finish(r);
                } catch {}
                try {
                    stream.close(null);
                } catch {}
                if (!pixbuf) {
                    failed();
                    return;
                }
                this._safe(() => {
                    if (!cancel.is_cancelled())
                        ok(true);
                });
            });
        });
    }

    /** Our own copy of the picture the glass shows: never seen itself (opacity 0). */
    _makePicture(layer) {
        const pic = new Clutter.Actor({name: 'fedora-glass-login-picture', opacity: 0, reactive: false,
            x: 0, y: 0, width: layer.width, height: layer.height});
        layer.add_child(pic);
        this._managers = [];
        Main.layoutManager.monitors.forEach((m, i) => {
            if (this._usesGlow()) {
                // The glow: a gradient of the tint, and a round light of the accent low in the middle.
                const g = this._glowStyles;
                pic.add_child(new St.Widget({style: g.base, x: m.x, y: m.y, width: m.width, height: m.height}));
                pic.add_child(new St.Widget({style: g.glow, x: m.x - m.width * 0.15,
                    y: m.y + m.height * 0.3, width: m.width * 1.3, height: m.height * 1.1}));
            } else {
                // The greeter's own background settings: the root helper points them at
                // the picture for "wallpaper"; "system" is whatever they say.
                this._managers.push(new Background.BackgroundManager({
                    container: pic, monitorIndex: i, vignette: false, controlPosition: true,
                }));
            }
        });
        return pic;
    }

    // ---- the clock, the message and the battery at the top ----
    _makeTop(layer) {
        const look = this.look;
        const style = clockStyle(look.clock, Main.layoutManager.primaryMonitor?.height);
        const box = new St.BoxLayout({name: 'fedora-glass-login-top', orientation: Clutter.Orientation.VERTICAL,
            reactive: false, x_align: Clutter.ActorAlign.CENTER});
        this._top = box;
        this._time = this._date = this._message = this._batteryChip = this._batteryRow = this._clockBox = null;
        this._batteryPresent = false;
        this._topY = null;
        if (style) {
            // GNOME's own lock screen clock classes, so it is the same clock as there.
            const clock = new St.BoxLayout({style_class: 'unlock-dialog-clock', orientation: Clutter.Orientation.VERTICAL,
                style: `margin-top: 0; ${CLOCK_BOX}`, x_align: Clutter.ActorAlign.CENTER});
            this._time = new St.Label({style_class: 'unlock-dialog-clock-time', style: style.time,
                x_align: Clutter.ActorAlign.CENTER});
            this._date = new St.Label({style_class: 'unlock-dialog-clock-date', style: style.date,
                x_align: Clutter.ActorAlign.CENTER});
            clock.add_child(this._time);
            clock.add_child(this._date);
            box.add_child(clock);
            this._clockBox = clock;
        }
        if (look.battery) {
            const row = new St.BoxLayout({style: `spacing: 10px; margin-top: ${UNDER_DATE}px;`, x_align: Clutter.ActorAlign.CENTER});
            const chip = new St.BoxLayout({style: CHIP});
            chip.icon = new St.Icon({icon_size: 16, style: 'color: #ffffff;', y_align: Clutter.ActorAlign.CENTER});
            chip.label = new St.Label({style: `${CHIP_TEXT} font-size: 11.5pt;`, y_align: Clutter.ActorAlign.CENTER});
            chip.add_child(chip.icon);
            chip.add_child(chip.label);
            row.add_child(chip);
            row.visible = false;
            box.add_child(row);
            this._batteryRow = row;
            this._batteryChip = chip;
            this._watchBattery();
        }
        if (look.message) {
            const msg = new St.Label({
                name: 'fedora-glass-login-message',
                style: messageStyle(false),
                x_align: Clutter.ActorAlign.CENTER,
            });
            // Plain text only: the owner's words are never read as markup.
            msg.clutter_text.use_markup = false;
            msg.clutter_text.line_wrap = true;
            msg.text = look.message;
            box.add_child(msg);
            this._message = msg;
        }
        if (!box.get_n_children()) {
            box.destroy();
            this._top = null;
            return;
        }
        layer.add_child(box);
        this._drawn.on(box, 'notify::allocation', () => this._queue());
        if (this._time) {
            this._tick();
            this._followWallClock();
        }
    }

    // The time again whenever GNOME's wall clock says it changed, besides the minute timer.
    _followWallClock() {
        const time = this._time;
        WallClock.then(Type => this._safe(() => {
            if (!Type || this._time !== time || this._wallClock)
                return;   // none, or built again meanwhile
            try {
                this._wallClock = new Type({time_only: true});
            } catch {
                return;   // the minute timer alone
            }
            this._drawn.on(this._wallClock, 'notify::clock', () => this._tick());
        }));
    }

    _tick() {
        if (!this._time)
            return;
        // Called by the wall clock too: one timer to the next minute, never two.
        if (this._tickId)
            GLib.source_remove(this._tickId);
        this._tickId = 0;
        const now = new Date();
        this._time.text = formatTime(now, {timeOnly: true});
        // The lock screen's date format, in GNOME's own words for this language.
        this._date.text = formatDateWithCFormatString(now, Gettext.dgettext('gnome-shell', '%A %B %-d'));
        // Next on the minute: no timer runs more often than that.
        const ms = (60 - now.getSeconds()) * 1000 - now.getMilliseconds() + 50;
        this._tickId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, Math.max(1000, ms), () => {
            this._tickId = 0;
            this._safe(() => this._tick());
            return GLib.SOURCE_REMOVE;
        });
    }

    // The panel's small clock is hidden only while the big one is seen: not before the
    // glass is up (so there is a clock at every moment), and it comes back with ours gone.
    _syncSmallClock() {
        const big = Boolean(this._pictureReady && this._clockBox?.visible);
        if (big === Boolean(this._smallClock))
            return;
        if (big)
            this._hideSmallClock();
        else
            this._showSmallClock();
    }

    _hideSmallClock() {
        const c = Main.panel?.statusArea?.dateMenu?.container;
        if (!c)
            return;
        if (this._smallClock !== c)
            this._smallClockWas = c.visible;
        this._smallClock = c;
        c.hide();
        // GNOME shows its panel's parts again when the session mode updates.
        if (!this._smallClockWatched) {
            this._smallClockWatched = true;
            this._drawn.on(c, 'notify::visible', () => {
                if (c.visible && this._smallClock === c)
                    c.hide();
            });
        }
    }

    _showSmallClock() {
        const c = this._smallClock;
        this._smallClock = null;
        if (c && this._smallClockWas && !this._gone.has(c))
            c.show();
    }

    _watchBattery() {
        this._cancel = new Gio.Cancellable();
        // The system's combined battery. A PC without one shows no chip.
        Gio.DBusProxy.new_for_bus(Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, null, UPOWER, DISPLAY_DEVICE,
            'org.freedesktop.UPower.Device', this._cancel, (_o, res) => this._safe(() => {
                let proxy;
                try {
                    proxy = Gio.DBusProxy.new_for_bus_finish(res);
                } catch {
                    return;    // no UPower, or cancelled: no chip
                }
                if (this._ended || !this._batteryChip)
                    return;
                this._battery = proxy;
                this._batterySignals = new Signals(this);
                this._batterySignals.on(proxy, 'g-properties-changed', () => this._syncBattery());
                this._syncBattery();
            }));
    }

    _syncBattery() {
        const p = this._battery, chip = this._batteryChip;
        if (!p || !chip)
            return;
        const get = n => p.get_cached_property(n)?.unpack() ?? null;
        const pct = get('Percentage');
        // Type 2 is a battery; a UPS (3) counts too. Nothing else is worth a chip.
        const present = get('IsPresent') === true && Number.isFinite(pct) && [2, 3].includes(get('Type'));
        this._batteryPresent = present;
        if (this._message)
            this._message.style = messageStyle(present);
        this._queue();
        if (!present)
            return;
        chip.icon.icon_name = batteryIcon(pct, get('State'));
        chip.label.text = `${Math.round(pct)}%`;
    }

    // ---- following GNOME's login dialog ----
    _followDialog() {
        const d = this._dialog, prompt = d._authPrompt;
        this._drawn.on(d, 'notify::opacity', () => {
            this._aside?.paint();
            this._fadeWithDialog();
        });
        for (const s of ['notify::visible', 'notify::opacity', 'notify::allocation'])
            this._drawn.on(prompt, s, () => this._queue());
        // The user list too: its rows come a moment after the dialog (the card goes around
        // them), and GNOME's logo under it, which a long list keeps clear of.
        for (const a of [d, d._userSelectionBox, d._userList, d._notListedButton, d._bannerView, d._logoBin]
            .filter(x => x instanceof Clutter.Actor))
            for (const s of ['notify::visible', 'notify::opacity', 'notify::allocation'])
                this._drawn.on(a, s, () => this._queue());
        // A row comes: it gets its place before it is drawn for the first time.
        if (d._userList?._box)
            this._drawn.on(d._userList._box, 'child-added', () => this._queue());
        // A user is picked: the card sets off at once, while GDM still starts the password check.
        this._drawn.on(d._userList, 'activate', (_list, item) => {
            this._markPicked(item);
            this._expectPrompt();
            this._standIn();
        });
        watchPrompt(this._drawn, prompt, () => this._queue());
        watchKeyboard(this._drawn, () => this._queue());
        lightEye(prompt);
    }

    // GNOME fades its whole login dialog: in as the login screen comes up, out once
    // somebody has logged in (and in again should the session not start). The card and
    // the clock go with it, or an empty card and a clock would stand there alone. The
    // frosted picture stays: the desktop's own picture comes next. They make way for one of
    // GNOME's questions with it too (Aside).
    _dialogOpacity() {
        const o = this._dialog?.opacity;
        return (Number.isFinite(o) ? Math.min(255, Math.max(0, o)) : 255) * (this._aside?.k ?? 1);
    }

    _cardOpacity() {
        const own = this._cardSolid ? 255 : this._dialog._authPrompt.opacity;
        return Math.round(own * this._dialogOpacity() / 255);
    }

    _fadeWithDialog() {
        if (!this._layer)
            return;
        if (this._top)
            this._top.opacity = Math.round(this._dialogOpacity());
        if (this._card)
            this._card.opacity = this._cardOpacity();
        // Logged in without a question: no prompt came to take the picture's place.
        if (this._standing)
            this._stand.opacity = Math.round(this._dialogOpacity());
        this._placeShade();
    }

    /**
     * The big picture's soft shadow on the card. It is our own and lies under all of GNOME's:
     * as a part of GNOME's pictures it darkened the one that stands still below them, for as
     * long as they fade (_standIn).
     */
    _placeShade() {
        const d = this._dialog, prompt = d._authPrompt, shade = this._shade;
        if (!shade)
            return;
        const list = Boolean(d._userSelectionBox?.visible);
        const going = list && !this._only ? this._stand : null;
        const at = going ? this._promptWas?.portrait : list ? boxOf(this._only?.w._avatar)
            : this._standing ? this._only?.at : portraitOf(prompt);
        if (at) {
            const [ok, x, y] = this._layer.transform_stage_point(at[0], at[1]);
            const inset = SHADE_IN * this._scale();
            if (ok)
                shade.set_position(x + inset, y + inset);
            // Out by whole pixels of the screen: with half a one its round edge was cut flat.
            const out = whole(GLOW_OUT * this._scale());
            if (this._glowOut !== out) {
                this._glowOut = out;
                this._glow.set_position(-inset - out, -inset - out);
                const size = PORTRAIT * this._scale() + 2 * out;
                this._glow.set_size(size, size);
            }
        }
        const own = !at || !this._card.visible ? 0 : going ? going.opacity : list || this._standing ? 255 : prompt.opacity;
        shade.opacity = Math.round(own * this._dialogOpacity() / 255);
        this._lightPortrait();
    }

    /**
     * The only user's picture has a wider edge and a soft light around it while it has the keyboard
     * or the pointer: GNOME's own mark is a row's, and there is no row around them. The wider edge
     * is ours, under theirs: St cuts the whole picture round again when that changes, a good part
     * of a frame.
     */
    _lightPortrait() {
        const item = this._only?.item;
        const lit = Boolean(item && this._dialog._userSelectionBox?.visible && (item.hover || item.has_key_focus()));
        if (!this._glow || lit === this._lit)
            return;
        this._lit = lit;
        this._glow.ease({opacity: lit ? 255 : 0, duration: lit ? LIT_MS : UNLIT_MS, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
    }

    /**
     * The list stays on its card while that changes its shape: what of it would stand beside the
     * card is not drawn. GNOME's picture of the list, fading out (_hurryFades), and the list itself
     * on its way back. An only user's picture stands half out of the card anyway.
     */
    _clipList(rect, onItsWay) {
        for (const a of [this._leaving, this._dialog?._userSelectionBox]) {
            if (!a || this._gone.has(a))
                continue;
            const [ok, x, y] = rect && onItsWay && a.visible ? a.transform_stage_point(rect[0], rect[1]) : [false];
            const up = this._only ? PORTRAIT * this._scale() : 0;
            if (ok)
                a.set_clip(x, y - up, rect[2], rect[3] + up);
            else if (a.has_clip)
                a.remove_clip();
        }
    }

    // The picked row stays lit while the list goes: GNOME takes its mark off in the same moment.
    _markPicked(item) {
        if (this._picked && !this._gone.has(this._picked))
            this._picked.remove_style_class_name(PICKED);
        this._picked = this._card && item instanceof St.Widget && !this._only ? item : null;
        if (!this._picked)
            return;
        // GNOME takes the row away with its user, also while the prompt shows.
        this._drawn.watch(this._picked);
        this._picked.add_style_class_name(PICKED);
    }

    _queue() {
        if (this._later || !this._layer)
            return;
        this._later = global.compositor.get_laters().add(Meta.LaterType.BEFORE_REDRAW, () => {
            this._later = 0;
            // GNOME lays out after this: what changed for this frame has its place only in the
            // next one. Where everything then stands as it did before, no signal says so: look
            // once more (a few times, while something in the dialog keeps growing).
            this._safe(() => {
                const d = this._dialog;
                this._early = d.mapped && !d.has_allocation() ? (this._early ?? 0) + 1 : 0;
                // The user list does not wait for that: it stood where GNOME puts it, and a frame or
                // two later where we do, each time the login screen came up. A layout that is due is
                // done here and now (asking for the box does that), and once more after a change of
                // ours that moves something, until the list stands.
                const list = d._userSelectionBox;
                this._again = this._early > 0;
                for (let i = 0; i < SETTLE_TRIES && this._layer; i++) {
                    if (this._again && list?.visible)
                        d.get_allocation_box();
                    this._again = false;
                    this._sync();
                    if (!this._again || !list?.visible)
                        break;
                }
            });
            if (this._early > 0 && this._early <= EARLY_TRIES)
                this._queue();
            return GLib.SOURCE_REMOVE;
        });
    }

    /** Where GNOME's login dialog starts showing something on screen (its top), or null. */
    _contentTop() {
        const d = this._dialog;
        const parts = [...(d._userList?._box?.get_children() ?? []), d._notListedButton, d._bannerView,
            ...(d._authPrompt?.get_children() ?? [])];
        const tops = parts.map(a => boxOf(a)).filter(b => b).map(b => b[1]);
        return tops.length ? Math.min(...tops) : null;
    }

    /**
     * One person uses this PC: at rest they are shown as the password view shows them, the
     * big picture on the card's edge over the name, in the same place. Picking them then only brings the field,
     * and the picture never moves. GNOME's row stays GNOME's row (it takes the click and the
     * keyboard); only the way its picture and name stand is turned, and turned back with
     * everything else (_undressOnlyUser).
     */
    _dressOnlyUser() {
        const d = this._dialog;
        const items = [...(d._userList?._items?.values?.() ?? [])];
        const item = this._card && items.length === 1 ? items[0] : null;
        if (item === (this._only?.item ?? null))
            return;
        this._undressOnlyUser();
        const w = item?._userWidget;
        if (!(w instanceof St.BoxLayout) || !w.has_style_class_name('horizontal'))
            return;    // not as we know it: GNOME's row, as with several people
        this._again = true;
        this._only = {item, w, orientation: w.orientation, align: w.x_align};
        this._drawn.on(item, 'destroy', () => {
            this._only = null;
            this._dropStandIn();
        });
        for (const s of ['notify::hover', 'key-focus-in', 'key-focus-out'])
            this._drawn.on(item, s, () => this._lightPortrait());
        w.orientation = Clutter.Orientation.VERTICAL;
        w.x_align = Clutter.ActorAlign.CENTER;
        w.remove_style_class_name('horizontal');
        w.add_style_class_name('vertical');
        item.add_style_class_name('fedora-glass-only');
    }

    _undressOnlyUser() {
        const o = this._only;
        this._only = null;
        this._dropStandIn();
        if (!o || this._gone.has(o.item))
            return;
        this._again = true;
        o.w.orientation = o.orientation;
        o.w.x_align = o.align;
        o.w.remove_style_class_name('vertical');
        o.w.add_style_class_name('horizontal');
        o.item.remove_style_class_name('fedora-glass-only');
    }

    /**
     * The only user is picked: GNOME fades its row out and brings the prompt, with the same
     * picture in the same place, once GDM has answered. Until that one is fully there, a
     * picture and a name of our own stand under both, so theirs never dim or blink.
     *
     * Cutting a picture round takes a good part of a frame, and the first frame after the key
     * should be a light one: they are made while the login screen rests, and wait there too
     * faint to see. With several people it is the other way round: made while the prompt shows,
     * for the way back to the list (_letPromptGo).
     */
    _standIn() {
        if (!this._only?.at || !this._layer)      // seen before: GNOME has hidden its list by now
            return;
        this._makeStandIn(this._only.item.user, this._only);
        this._stand.remove_all_transitions();
        this._stand.opacity = 255;
        this._standing = true;
    }

    // at: where the picture is (stage px); name: the one GNOME shows under it, the full name or,
    // where that has no room, the login name.
    _makeStandIn(user, {at, name}) {
        if (this._stand?.user !== user)
            this._dropStandIn();
        if (!this._stand) {
            const box = new St.Widget({style_class: 'login-dialog fedora-glass-stand-in', reactive: false,
                name: 'fedora-glass-login-stand-in', opacity: STAND_READY});
            box.user = user;
            box.add_child(new UserWidget.UserWidget(user, Clutter.Orientation.VERTICAL));
            this._layer.add_child(box);
            this._stand = box;
        }
        const w = this._stand.get_first_child();
        for (const label of [w._label?._realNameLabel, w._label?._userNameLabel]) {
            if (name && label && label.text !== name)
                label.text = name;
        }
        const [, natW] = w.get_preferred_width(-1);
        const [ok, x, y] = this._layer.transform_stage_point(at[0] + at[2] / 2 - natW / 2, at[1]);
        if (ok)
            this._stand.set_position(Math.round(x), Math.round(y));
    }

    // Made and kept in its place while the only user's row shows; and its end: the prompt is
    // fully there, the list is back, or no prompt came.
    _watchStandIn() {
        const d = this._dialog, prompt = d._authPrompt;
        const list = Boolean(d._userSelectionBox?.visible);
        if (!this._only) {
            const w = prompt._userWell?.get_child?.();
            const at = this._card && w?._user && !list && prompt.opacity === 255 ? portraitOf(prompt) : null;
            if (at)
                this._makeStandIn(w._user, {at, name: nameOn(w)});
            return;
        }
        if (this._standing && (list || (prompt.visible ? prompt.opacity === 255 : !this._cardExpect))) {
            this._standing = false;
            // Out of sight while GNOME's own stands over it, softly: two edges over each
            // other are a little heavier than one, and that would be seen going.
            this._stand.ease({opacity: 0, duration: list ? 0 : STAND_FADE_MS, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
        }
        if (!list)
            return;
        this._only.at = frameOf(this._only.w._avatar) ?? this._only.at;
        this._only.name = nameOn(this._only.w);
        // Not while the login screen is still coming up.
        if (!this._only.at || !this._pictureReady || this._layer.opacity !== 255)
            return;
        this._makeStandIn(this._only.item.user, this._only);
        if (this._stand.opacity !== STAND_READY) {
            this._stand.remove_all_transitions();
            this._stand.opacity = STAND_READY;
        }
    }

    _dropStandIn() {
        this._standing = false;
        this._stand?.destroy();
        this._stand = null;
    }

    _sync() {
        if (!this._layer)
            return;
        this._dressOnlyUser();
        this._liftPrompt();
        this._watchStandIn();
        this._givePromptRoom();
        this._checkPromptPlace();
        this._giveListPlace();
        this._placeTop();
        this._placeCard();
        this._hurryFades();
        this._bringList();
        this._placeShade();
        this._rememberPrompt();
    }

    /** What stands in GNOME's prompt and where, for the moment GNOME has taken it away (_letPromptGo). */
    _rememberPrompt() {
        const prompt = this._dialog._authPrompt;
        if (!prompt.visible) {
            // Neither of the two shows: the next prompt may never have a field.
            if (!this._dialog._userSelectionBox.visible)
                this._promptWas = null;
            return;
        }
        const {_entry: entry, _nextButton: next, cancelButton: back} = prompt;
        this._promptWas = {opacity: prompt.opacity, portrait: portraitOf(prompt), field: boxOf(entry),
            rowOpacity: prompt._mainBox?.opacity ?? 255,
            fieldOpacity: prompt._entryArea?.opacity ?? 255,
            hint: {at: boxOf(entry?.hint_actor), text: entry?.hint_text},
            icons: [back, next, entry?.secondary_icon].map(a => ({at: boxOf(a), name: a?.icon_name})),
        };
    }

    /**
     * Two of GNOME's fades take longer than the card takes to its place: the password field
     * comes in within half a second, and the picked list (GNOME fades a picture of it out)
     * would hang under the card that has left it. Both stay GNOME's own fades, started and
     * ended by GNOME, and only run in half the time.
     */
    _hurryFades() {
        const d = this._dialog, prompt = d._authPrompt, box = d._userSelectionBox;
        // Near the top of everything: only GNOME's veils for a sleeping screen stay above it.
        const list = box.visible ? null
            : Main.uiGroup.get_children().findLast(a => a instanceof Clutter.Clone && a.source === box) ?? null;
        if (list && list !== this._leaving) {
            this._leaving = list;
            this._drawn.on(list, 'destroy', () => {
                if (this._leaving === list)
                    this._leaving = null;
            });
        }
        const fades = [prompt._entryArea ?? prompt._entry, list].map(a => a?.get_transition?.('opacity') ?? null);
        for (const fade of fades) {
            if (fade && !this._hurried?.includes(fade))
                fade.set_duration(Math.max(1, Math.round(fade.get_duration() / 2)));
        }
        this._hurried = fades;
    }

    /**
     * Back from the prompt GNOME swaps it for its list in one step. The list comes in once its
     * card has made room for it instead (of an only user, whose picture stands where it stood,
     * just "Not listed?" does), and the prompt goes softly meanwhile (_letPromptGo). Clutter
     * runs these fades to their end by itself, and _takeDown ends them at once.
     */
    _bringList() {
        const d = this._dialog, box = d._userSelectionBox;
        const shown = Boolean(box.visible);
        if (shown)
            this._markPicked(null);
        const back = shown && this._listShown === false && this._pictureReady;
        this._listShown = shown;
        const part = this._only ? d._notListedButton : box;
        if (!back || !this._card || !(part instanceof Clutter.Actor))
            return;
        this._letPromptGo();
        this._coming = part;
        part.opacity = 0;
        part.ease({opacity: 255, delay: LIST_WAIT_MS, duration: LIST_FADE_MS, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
    }

    /**
     * GNOME has hidden its prompt by now, and emptied it. What stood there goes softly: the
     * picture and the name (several people; an only user's stay), and in shapes of our own the
     * field with its hint, the eye and the arrow, and the Back button. What was typed is gone at
     * once: a password is never read or drawn here.
     */
    _letPromptGo() {
        const {opacity, portrait, field, fieldOpacity, rowOpacity, hint, icons} = this._promptWas ?? {};
        // Never more of it than was seen: GNOME comes back to its list with all of its dialog faded out too.
        const seen = this._dialogOpacity() / 255;
        const away = {opacity: 0, duration: PROMPT_FADE_MS, mode: Clutter.AnimationMode.EASE_OUT_QUAD};
        if (!this._only && this._stand) {
            if (portrait) {
                this._drawn.on(this._stand, 'notify::opacity', () => this._placeShade());
                this._stand.opacity = Math.round(opacity * seen);
                this._stand.ease({...away, onComplete: () => this._dropStandIn()});
            } else {
                this._dropStandIn();
            }
        }
        const [ok, x, y] = field ? this._layer.transform_stage_point(field[0], field[1]) : [false];
        if (!ok)
            return;
        const box = new St.Widget({name: 'fedora-glass-login-field', style_class: 'login-dialog fedora-glass-stand-in',
            reactive: false, x, y, opacity: Math.round(opacity * seen * rowOpacity / 255)});
        const entry = new St.Widget({style_class: 'login-dialog-prompt-entry', pseudo_class: 'focus',
            width: field[2], height: field[3], opacity: fieldOpacity});
        box.add_child(entry);
        const put = (parent, at, a) => {
            a.set({x: at[0] - field[0], y: at[1] - field[1], width: at[2], height: at[3], reactive: false});
            a.remove_style_pseudo_class('insensitive');     // St's word for what takes no input
            parent.add_child(a);
        };
        if (hint.at && hint.text)
            put(entry, hint.at, new St.Label({style_class: 'hint-text', text: hint.text}));
        const [back, next, eye] = icons;
        if (eye.at && eye.name)
            put(entry, eye.at, new St.Icon({style_class: 'peek-password', icon_name: eye.name}));
        // Beside the field, not in it, as GNOME has it: what is in its field gets room at the end.
        if (next.at && next.name) {
            put(box, next.at, new St.Button({style_class: 'login-dialog-button next-button', icon_name: next.name,
                opacity: fieldOpacity}));
        }
        if (back.at && back.name)
            put(box, back.at, new St.Button({style_class: 'login-dialog-button cancel-button', icon_name: back.name}));
        this._layer.add_child(box);
        box.ease({...away, onComplete: () => box.destroy()});
    }

    _endBringList() {
        const part = this._coming;
        this._coming = null;
        this._listShown = undefined;
        if (!part || this._gone.has(part))
            return;
        part.remove_transition('opacity');
        part.opacity = 255;
    }

    // The stylesheet again, with the places as they are now.
    _restyle() {
        this._again = true;
        this._css = stylesheet(this.look, {margin: this._place.margin, list: this._listMargin});
        this._unloadStyle();
        this._writeStyle();
        this._loadStyle();
    }

    /**
     * The room we put above GNOME's prompt must never push what GNOME shows under the
     * field (a long message, a list of ways to log in) below the screen. When it would,
     * the prompt gets GNOME's own, higher place back for as long as this is drawn, and
     * the clock makes room by itself (_placeTop).
     */
    _givePromptRoom() {
        if (this._place.margin === null)
            return;
        const m = Main.layoutManager.primaryMonitor;
        const prompt = this._dialog._authPrompt;
        // Only where GNOME has laid it out: until then it says how tall it would like to
        // be, the room above it included, and this is decided once.
        const f = prompt.has_allocation() ? frameOf(prompt) : null;
        if (!m || !f || this._shownBottom(prompt, f) + this._lift <= m.y + m.height - PROMPT_SPARE)
            return;
        const margin = this._place.margin;
        this._place = this._promptPlace(true);
        this._restyle();
        // For the journal, next to the line on the prompt's place (_notePlace): from here on
        // that line no longer holds. With what was tried, for a report from a PC nobody can
        // look at (the real-boot check reads this one too).
        const first = this._placeFirst === null ? 'not looked at' : `${this._placeFirst} px off`;
        console.log('Fedora Glass login: the prompt has GNOME\'s own place: with ours it would end below the screen ' +
            `(margin ${margin}, set again: ${this._placeTries}, at first: ${first}, screen: ${m.height} px)`);
    }

    /**
     * Where what GNOME's prompt shows ends (stage px), its frame f. Where its theme gives it
     * a fixed height (GNOME 51.1), the box is mostly empty under the field: then where the
     * last of what is in it ends (the message and the list of ways to log in are).
     */
    _shownBottom(prompt, f) {
        if (!this._boxHeight)
            return f[1] + f[3];
        const ends = prompt.get_children().map(a => frameOf(a)).filter(b => b).map(b => b[1] + b[3]);
        return ends.length ? Math.max(...ends) : f[1] + f[3];
    }

    /**
     * GNOME's on-screen keyboard takes the lowest third of the screen, and GNOME leaves its prompt
     * where it is. Where ours would be behind it, it goes up with the keyboard, as far as the field
     * and the lines under it need (never under the panel), and down again.
     */
    _liftPrompt() {
        const keys = this._dialog._authPrompt.visible ? keyboardTop() : null;
        const {content, foot} = promptSize(this._textScale);
        const need = keys === null ? 0 : this._place.top + (content + foot) * this._scale() - keys;
        const most = Math.max(0, this._place.top - this._topLeast());
        const lift = Math.max(0, Math.min(Math.ceil(need / 4) * 4, most));     // whole pixels at 125 % too
        this._lifted = lift !== this._lift;
        if (!this._lifted)
            return;
        this._lift = lift;
        this._shiftPrompt();
    }

    // Moved, not laid out anew: GNOME does not use this on its prompt.
    _shiftPrompt() {
        this._dialog._authPrompt.translation_y = this._nudge - this._lift;
    }

    /**
     * Where GNOME really put its prompt, looked at once it has laid it out with our margin.
     * A theme nobody knows sizes the prompt otherwise than promptPlace thinks, and a GNOME
     * may place it otherwise: off by PLACE_SLACK px or more, the margin is set again from
     * what is seen, at most PLACE_TRIES times (the place that came closest stays if that
     * does not get it right), and from then on the clock and the user list go by where
     * the prompt really begins. Within PLACE_SLACK px nothing changes. Once for each build.
     */
    _checkPromptPlace() {
        if (this._place.margin === null || this._placeChecked)
            return;
        const m = Main.layoutManager.primaryMonitor;
        const prompt = this._dialog._authPrompt;
        const scale = Math.min(4, Math.max(1, this._context.scale_factor || 1));
        // Only where GNOME has laid it out with the margin asked for (St puts a style's
        // margin on the actor): until then it stands where an older style put it.
        if (!m || !prompt.has_allocation() || !(Math.abs(prompt.margin_top - this._place.margin * scale) < 1))
            return;
        // A user's prompt, with the avatar and the field: what promptPlace means, and what
        // the card goes around (promptContent), not GNOME's own boxes. And only once the
        // field is there: GNOME shows its prompt first and the field when GDM asks its question.
        const box = frameOf(prompt);
        const user = promptContent(prompt, [prompt._userWell])?.rect;
        const field = frameOf(prompt._entry);
        if (!box || !user || !field)
            return;
        // The field counts while GNOME still fades it in; whatever else shows in its row too.
        const row = promptContent(prompt, [prompt._mainBox])?.rect;
        const begin = Math.min(user[1], field[1]);
        const end = Math.max(user[3], field[1] + field[3], row ? row[3] : begin);
        const top = Math.round(begin - m.y) + this._lift;
        const want = this._promptPlace(false, (end - begin) / scale);
        const off = top - want.top;
        const tall = Math.round((end - begin) / scale);
        if (this._placeFirst === null)
            this._placeFirst = off;
        if (!this._placeBest || Math.abs(off) < Math.abs(this._placeBest.off))
            this._placeBest = {margin: this._place.margin, top, off, tall};
        if (Math.abs(off) < PLACE_SLACK) {
            this._placeChecked = true;
            // The last px (its texts are a little taller here than we count): an only user's picture
            // must not move as the prompt takes over from the list.
            this._nudge = -off;
            this._shiftPrompt();
            this._place = {...this._place, top: want.top};
            this._notePlace(top, want.top, tall, true);
            return;
        }
        // Every px of margin lowers it by one (a fixed top, a header at the middle, or a fixed
        // height GNOME cut to the screen's) or by half (centred).
        const cut = this._boxHeight && box[3] < this._boxHeight * scale - 1;
        const gain = this._fixedTop || this._aligned || cut ? scale : scale / 2;
        const margin = Math.round(Math.max(0, Math.min(MARGIN_MAX, this._place.margin - off / gain)));
        if (this._placeTries >= PLACE_TRIES || margin === this._place.margin) {
            // It does not follow: the closest place seen, and no more tries.
            const best = this._placeBest;
            this._placeChecked = true;
            const again = best.margin !== this._place.margin;
            this._place = {...this._place, margin: best.margin, top: best.top};
            if (again)
                this._restyle();
            this._notePlace(best.top, best.top - best.off, best.tall, false);
            return;
        }
        this._placeTries++;
        this._place = {margin, content: want.content, top: Math.round(top + (margin - this._place.margin) * gain)};
        this._restyle();
    }

    /**
     * One line for the journal once the prompt's place was looked at: where what it shows
     * begins (px down the screen), where it was wanted, how tall it is, how often the margin
     * was set again, how far off the prompt stood at the first look and how GNOME places it
     * here. "set again: 0" means GNOME and its login theme place the prompt as this add-on
     * expects. Set again from a few px off is a font or a theme that sizes the prompt
     * otherwise; from far off it is a GNOME or a theme that places it in a way nobody tried
     * this on. The real-boot check reads the line (prompt_places in qa/vm/login_boot.py:
     * keep the two alike).
     */
    _notePlace(top, wanted, tall, follows) {
        const way = this._fixedTop ? 'fixedTop' : this._aligned ? 'aligned' : this._boxHeight ? 'offset' : 'centred';
        const screen = Main.layoutManager.primaryMonitor?.height ?? 0;
        console.log(`Fedora Glass login: the prompt stands ${top} px down the screen, wanted ${wanted}` +
            `${follows ? '' : ', and does not follow the margin'} (${tall} px tall, margin ${this._place.margin}, ` +
            `set again: ${this._placeTries}, at first: ${this._placeFirst} px off, way: ${way}, screen: ${screen} px, ` +
            `scale: ${this._context.scale_factor}, text: ${this._textScale})`);
    }

    /**
     * A long list of users grows downward. GNOME keeps its list in the middle of the
     * screen, so one taller than the prompt reached higher than the prompt's card, and
     * the clock had to make room for as long as it showed. A margin above the list (a
     * style again: nothing is moved by hand) lowers it until its card begins where the
     * prompt begins, as far as it then still ends on the screen and above GNOME's
     * logo. The only user's picture goes to exactly where the prompt shows it. A short list stays in the middle, and so does a list beside a banner, which
     * GNOME lays out together with it.
     */
    _giveListPlace() {
        const d = this._dialog, box = d._userSelectionBox;
        if (!(box instanceof St.Widget) || !box.visible || !box.mapped)
            return;
        const want = this._listMarginWanted(box);
        if (want === null)
            return;
        // Our own margin does not change what is asked for (the list's height and the
        // dialog's place), so this settles in one step. The count is for what nobody
        // thought of: it starts again when a row comes or goes.
        const rows = d._userList?._box?.get_n_children?.() ?? 0;
        if (rows !== this._listRows) {
            this._listRows = rows;
            this._listTries = 0;
        }
        if (Math.abs(want - this._listMargin) < 2 || this._listTries >= LIST_TRIES)
            return;
        this._listTries++;
        this._listMargin = want;
        this._cardJumpUntil = GLib.get_monotonic_time() + CARD_JUMP_MS * 1000;
        this._restyle();
    }

    /** The margin the user list should have now (listMargin in style.js), or null while that cannot be said. */
    _listMarginWanted(box) {
        const d = this._dialog, m = Main.layoutManager.primaryMonitor;
        const frame = m && d.has_allocation() ? frameOf(d) : null;
        if (!frame)
            return null;
        if (d._bannerView?.visible)
            return 0;
        const edge = (node, side) => node.get_padding(side) + node.get_border_width(side);
        const dn = d.get_theme_node(), bn = box.get_theme_node();
        const top = frame[1] + edge(dn, St.Side.TOP);
        const bottom = frame[1] + frame[3] - edge(dn, St.Side.BOTTOM);
        // How tall the rows and "Not listed?" are: what the box asks for, without the room
        // around them (our margin is part of what an actor asks for).
        const around = edge(bn, St.Side.TOP) + edge(bn, St.Side.BOTTOM) + box.margin_top + box.margin_bottom +
            d._userList.margin_top;
        const height = box.get_preferred_height(-1)[1] - around;
        const pad = this._card && !this._only ? CARD_PAD : 0;
        let end = bottom - edge(bn, St.Side.BOTTOM);
        const logo = boxOf(d._logoBin);
        if (logo)
            end = Math.min(end, logo[1] - pad - LIST_GAP);
        return listMargin({
            scale: this._context.scale_factor, middle: (top + bottom) / 2, height,
            top: m.y + this._place.top + pad, bottom: end,
        });
    }

    _placeTop() {
        const top = this._top;
        if (!top)
            return;
        const m = Main.layoutManager.primaryMonitor;
        if (!m)
            return;
        // Each part is asked itself. The block leaves out what is hidden, and a text asked
        // how tall it is at no width says 0: asked through the block, a clock that had
        // given way would seem to fit again, and come and go without end.
        const height = a => (a ? a.get_preferred_height(a.get_preferred_width(-1)[1])[1] : 0);
        const clockH = height(this._clockBox);
        const extras = [this._batteryRow, this._message].filter(a => a);
        const extrasH = extras.reduce((h, a) => h + (this._wantShown(a) ? height(a) : 0), 0);
        // It stands in the middle of the room above the picture. That room ends where the
        // prompt begins, also while the user list shows, so the clock stays where it is when
        // one gives way to the other. Only a list that comes too close to it ends it sooner.
        const d = this._dialog;
        const rest = this._place.top - this._lift;
        const content = this._contentTop();
        const pad = this._card && d._userSelectionBox?.visible && !this._only ? CARD_PAD : 0;
        const limit = Math.min(rest, content === null ? Infinity : content - pad - m.y);
        const least = this._topLeast();
        // Where a block h px tall goes, or null when there is no room for it.
        const fit = h => {
            let y = clockTop({limit: rest, h, least});
            if (y !== null && y + h + CLOCK_GAP > limit)
                y = clockTop({limit, h, least});
            return y === null ? null : m.y + y;
        };
        // On a smaller screen, or over a long user list, the message and the battery give
        // way first, and then the clock (the panel's small clock shows again), never the
        // other way round.
        const all = fit(clockH + extrasH);
        const clockOnly = all === null && this._clockBox ? fit(clockH) : null;
        const showExtras = all !== null;
        const showClock = Boolean(this._clockBox) && (all !== null || clockOnly !== null);
        this._extrasShown = showExtras;
        for (const a of extras) {
            const want = showExtras && this._wantShown(a);
            if (a.visible !== want)
                a.visible = want;
        }
        if (this._clockBox && this._clockBox.visible !== showClock)
            this._clockBox.visible = showClock;
        this._syncSmallClock();
        const [, natW] = top.get_preferred_width(-1);     // of what shows now
        this._moveTop(m.x + Math.floor((m.width - natW) / 2), all ?? clockOnly ?? m.y + least);
    }

    // To its place at once while nothing of it is seen yet, softly once it is.
    _moveTop(x, y) {
        const top = this._top;
        if (this._topY === null || !this._pictureReady) {
            top.set_position(x, y);
        } else {
            top.x = x;
            if (y !== this._topY)
                top.ease({y, duration: TOP_MOVE_MS, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
        }
        this._topY = y;
    }

    // The battery row only with a battery to show.
    _wantShown(a) {
        return a !== this._batteryRow || Boolean(this._batteryPresent);
    }

    /**
     * Where the card belongs now: {rect: [x, y, w, h] on the stage, list: around the user
     * list}. The list is the rows that show with "Not listed?" under them, a prompt is what
     * it shows (cardAround). Null while neither is there.
     */
    _cardPlace() {
        const d = this._dialog, prompt = d._authPrompt, scale = this._scale();
        if (d._userSelectionBox?.visible) {
            const list = boxOf(d._userList);
            if (!list)
                return null;
            const link = frameOf(d._notListedButton);     // also while it fades in (_bringList)
            const portrait = this._only ? boxOf(this._only.w._avatar) : null;
            const bottom = Math.max(list[1] + list[3], link ? link[1] + link[3] : 0);
            const top = portrait ? portrait[1] + portrait[3] / 2 : list[1] - CARD_PAD * scale;
            // The only user stands on the prompt's own card, less the field.
            const foot = !portrait ? CARD_PAD : link ? CARD_FOOT_TEXT - 6 : CARD_FOOT_TEXT;
            return {rect: [list[0], top, list[2], bottom + foot * scale - top], list: true};
        }
        // Only a prompt that is seen: one GNOME keeps at no opacity has no card (it waits
        // where it is for a moment, then goes: _placeCard).
        const box = boxOf(prompt);
        const content = box ? promptContent(prompt) : null;
        if (!content)
            return null;
        return {rect: cardAround({content, portrait: portraitOf(prompt), across: [box[0], box[2]], scale,
            usual: this._place.content}), list: false};
    }

    _scale() {
        return Math.min(4, Math.max(1, this._context.scale_factor || 1));
    }

    /**
     * A user was picked in the list. GNOME shows its prompt only once GDM's password check
     * has started and asked its question, and the field a moment after that. The card does not
     * wait for either: it goes to where the prompt will stand (promptPlace), so the key press
     * is answered in the next frame. Should no prompt come, it goes (_placeCard).
     */
    _expectPrompt() {
        const from = this._cardMove?.rect;
        if (!from || !this._card.visible || !this._pictureReady || this._place.margin === null)
            return;
        this._stopCardExpect();
        const half = PORTRAIT / 2;
        const y = Main.layoutManager.primaryMonitor.y + this._place.top + half * this._scale();
        this._cardExpect = [from[0], y, from[2], (this._place.content - half + CARD_FOOT) * this._scale()];
        this._cardExpectId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, CARD_EXPECT_MS, () => {
            this._cardExpectId = 0;
            this._cardExpect = null;
            this._cardHeld = true;      // it has waited long enough: gone, unless there is a prompt by now
            this._safe(() => this._queue());
            return GLib.SOURCE_REMOVE;
        });
        this._queue();
    }

    _stopCardExpect() {
        if (this._cardExpectId)
            GLib.source_remove(this._cardExpectId);
        this._cardExpectId = 0;
        this._cardExpect = null;
    }

    _placeCard() {
        const card = this._card, move = this._cardMove;
        if (!card)
            return;
        const now = this._pictureReady ? this._cardPlace() : null;
        // Picked, and the list is gone: on its way to where the prompt will be.
        if (!now && this._cardExpect && card.visible && this._pictureReady) {
            this._cardList = false;
            move.go(this._cardExpect, true);
            return;
        }
        if (!now) {
            // Between the user list and the prompt GNOME shows neither for a moment (it
            // asks GDM first): the card stays where it is meanwhile, and goes when
            // nothing comes.
            if (card.visible && this._pictureReady && !this._cardHeld) {
                this._cardHold ||= GLib.timeout_add(GLib.PRIORITY_DEFAULT, CARD_HOLD_MS, () => {
                    this._cardHold = 0;
                    this._cardHeld = true;
                    this._safe(() => this._queue());
                    return GLib.SOURCE_REMOVE;
                });
                return;
            }
            this._stopCardHold();
            this._stopCardExpect();
            move.forget();
            this._cardSolid = false;
            card.hide();
            return;
        }
        this._stopCardHold();
        this._stopCardExpect();
        const target = now.rect;
        const prompt = this._dialog._authPrompt;
        if (!now.list)
            placeBack(prompt, target, this._scale());
        // With the user list it is simply there. Around a prompt it comes up as GNOME
        // fades the prompt in, unless it stood already: then it only changes its shape.
        if (now.list || prompt.opacity === 255)
            this._cardSolid = true;
        card.opacity = this._cardOpacity();
        const moved = this._cardList !== undefined && now.list !== this._cardList;
        this._cardList = now.list;
        // The user list was just given its place (_giveListPlace): GNOME puts it there in
        // one step, and so does its card.
        const jump = now.list && GLib.get_monotonic_time() < this._cardJumpUntil;
        // The prompt goes up with GNOME's keyboard, and its card with it.
        const along = this._lifted && !move.moving;
        if (!card.visible || jump || along) {
            move.stop();
            move.set(target);
            card.show();
            return;
        }
        // From the user list to the prompt and back, a message appearing or going: to
        // its new shape, not in one jump.
        move.go(target, moved);
    }

    _stopCardHold() {
        if (this._cardHold)
            GLib.source_remove(this._cardHold);
        this._cardHold = 0;
        this._cardHeld = false;
    }

    // ---- the stylesheet ----
    _writeStyle() {
        // Private to the greeter: the folder is 0700 and the file 0600.
        GLib.mkdir_with_parents(STYLE_DIR, 0o700);
        STYLE_FILE.replace_contents(new TextEncoder().encode(this._css), null, false,
            Gio.FileCreateFlags.PRIVATE | Gio.FileCreateFlags.REPLACE_DESTINATION, null);
        this._styleOn = true;
    }

    _loadStyle() {
        // Loading a stylesheet makes the theme context say it changed: only act when the
        // theme really is another one, or this would call itself forever.
        const theme = this._context.get_theme();
        if (this._loading || !this._styleOn || !theme || theme === this._theme)
            return;
        this._loading = true;
        try {
            // A theme reload copies our sheet into the new theme already; loading it twice
            // would leave an empty entry and break every later reload.
            if (!theme.get_custom_stylesheets().some(f => f?.equal(STYLE_FILE)))
                theme.load_stylesheet(STYLE_FILE);
            this._theme = theme;
        } finally {
            this._loading = false;
        }
    }

    _unloadStyle() {
        this._styleOn = false;
        // From the theme in use too: GNOME copies custom stylesheets into each new theme.
        for (const theme of new Set([this._theme, this._context?.get_theme()])) {
            try {
                theme?.unload_stylesheet(STYLE_FILE);
            } catch {}   // that theme is gone
        }
        this._theme = null;
        try {
            STYLE_FILE.delete(null);
        } catch {}   // already gone
    }

    // ---- taking it all away ----
    /** Everything of ours goes and GNOME's login dialog is as GNOME made it, whatever fails on the way. */
    _takeDown() {
        const step = fn => {
            try {
                fn();
            } catch (e) {
                console.warn(`Fedora Glass login: while taking the glass away: ${e}`);
            }
        };
        const laters = global.compositor.get_laters();
        if (this._later)
            laters.remove(this._later);
        this._later = 0;
        if (this._tickId)
            GLib.source_remove(this._tickId);
        this._tickId = 0;
        this._cancel?.cancel();
        this._cancel = null;
        this._stopPictureWait();
        this._pictureReady = false;
        this._stopCardHold();
        this._stopCardExpect();
        step(() => this._cardMove?.forget());
        this._cardMove = null;
        this._hurried = this._promptWas = null;
        step(() => this._markPicked(null));
        step(() => this._aside?.end(this._gone.has(this._dialog)));
        this._aside = null;
        step(() => this._clearMenus?.());
        this._clearMenus = null;
        step(() => this._endBringList());
        step(() => this._undressOnlyUser());
        const prompt = this._dialog?._authPrompt;
        if (prompt && !this._gone.has(prompt)) {
            step(() => {
                freeBack(prompt);
                prompt.translation_y = 0;
                lightEye(prompt, false);
            });
        }
        this._nudge = this._lift = 0;
        this._cardSolid = false;
        this._cardList = undefined;
        this._batterySignals?.clear();
        this._batterySignals = null;
        this._battery = null;
        this._drawn.clear();
        step(() => this._wallClock?.run_dispose());
        this._wallClock = null;
        this._smallClockWatched = false;
        step(() => this._showSmallClock());
        step(() => this._unloadStyle());
        for (const m of this._managers ?? [])
            step(() => m.destroy());
        this._managers = [];
        const layer = this._layer;
        this._layer = null;
        step(() => layer?.destroy());
        this._layer = this._picture = this._card = this._shade = this._glow = this._leaving = this._top = null;
        this._time = this._date = this._message = this._batteryChip = this._batteryRow = this._clockBox = null;
        this._sheets = [];
    }

    /** True while something of ours is on screen. */
    get drawn() {
        return Boolean(this._layer);
    }

    destroy() {
        if (this._ended)
            return;
        this._ended = true;
        this._stopWaiting();
        if (this._rebuildLater)
            global.compositor.get_laters().remove(this._rebuildLater);
        this._rebuildLater = 0;
        this._signals.clear();
        this._interface = null;
        this._verifierSignals.clear();
        this._verifier = null;
        this._takeDown();
    }
}
