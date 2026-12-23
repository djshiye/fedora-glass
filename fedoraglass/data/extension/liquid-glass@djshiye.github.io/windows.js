// Glass behind translucent app windows.

import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {SwitcherPopup} from 'resource:///org/gnome/shell/ui/switcherPopup.js';
import * as AltTab from 'resource:///org/gnome/shell/ui/altTab.js';

import {GlassPane, copying, enterPaint, getQuality, hasRedrawArea, paintCount, pictureRect, wholePx} from './glass.js';
import {screenEdges, windowWatch, wallpaper, Signals} from './common.js';
import {ownWindowGlass} from './ownwindow.js';
import {RoundCorners, isGtk3} from './corners.js';
import {appSwitcherHidesPreviews} from './alttab.js';
import {askedRect, anyAsks, holdNative, releaseNative} from './askedblur.js';
import {findBody, isX11Popup, withGtk4} from './x11menus.js';

// ---- app windows -------------------------------------------------------------------
// Behind each translucent app window: the same glass as the menus, a lens along
// its edge and a rim that mirrors what really lies around it, under the window's
// own background, so its content is never covered. No colour bleed.
const WINDOW_TYPES = new Set([Meta.WindowType.NORMAL, Meta.WindowType.DIALOG, Meta.WindowType.MODAL_DIALOG,
    Meta.WindowType.UTILITY]);
// An app's own menus and tooltips: glass only where they ask GNOME for blur (see askedblur.js),
// and see _addMenu.
const MENU_TYPES = new Set([Meta.WindowType.DROPDOWN_MENU, Meta.WindowType.POPUP_MENU, Meta.WindowType.COMBO,
    Meta.WindowType.TOOLTIP]);
// Games and video players: they paint their whole window, and every frame they
// show would re-render glass nobody sees.
const NO_GLASS = /^(steam_app_\d+|steam_proton|gamescope|mpv|vlc|celluloid|io\.github\.celluloid_player\.celluloid|totem|org\.gnome\.totem|org\.gnome\.showtime|com\.github\.rafostar\.clapper|io\.mpv\.mpv|org\.videolan\.vlc|retroarch|org\.libretro\.retroarch)$/i;
// Built-in apps without glass that have no title bar of their own to show: a dock, a
// desktop widget, and Steam (its games come and go with it). The other built-in ones
// (Electron and Chromium apps, Firefox, LibreOffice) paint their own solid window body,
// but many draw their title bar from the GTK theme, which Fedora Glass makes see-through
// for the glass behind it: with no glass there, the bar showed the desktop sharp
// (Slack's, 1.5.23 to 1.5.27). They get glass behind their top band only (see 'title').
const NO_TITLE = /^(plank|conky|steam)$/i;
// How tall that band is, in logical px: the tallest title bar Fedora Glass sets (64) and
// a browser's tab strip, with room to spare. Below the bar the app's own body covers it.
const TITLE_BAND = 88;
// Its edge line runs out over the lower half of that: the title bar has it in full.
const RIM_END = 44;
// Such an app may draw its own frame instead (an Electron app without a system title bar,
// like Discord): its page fills the window, corners and all, so glass behind it never
// showed, and the line along the glass's edge ran across the page's corners. A title bar
// drawn from the GTK theme comes with the theme's shadow, at least this wide on both sides;
// an app's own is thinner (Electron: 16 px), or it has none.
const THEME_SHADOW = 24;
// A window that moved or changed size this long ago counts as still moving (see _moved).
const SETTLE_MS = 250;
// A menu that has not asked for blur yet is asked again this often, this many times (see _askedArea).
const ASK_AGAIN_MS = 16;
const ASK_TRIES = 6;
// A window you are not using sees the windows behind it too, but follows them at most this often
// (2 new pictures a second), and not at all under a video (GlassPane.setSlow).
const OTHERS_EVERY_US = 500e3;
// Fedora Glass's own window. It gets glass like the other frameless apps below, and is told
// whether it has it (ownwindow.js). On the user's list, or while the glass is off, it gets
// nothing at all: it paints itself solid then.
const OWN_APP = /^(io\.github\.djshiye\.LiquidGlass|fedora-glass|Fedora Glass)$/;
// The brightest that dark glass gets behind it (linear), whatever other windows allow. Its sidebar
// lies on the glass with hardly more over it than a menu has, so the glass stays as dark as a
// menu's (render/glass.py CLEAR_CEILING): over a white window the sidebar was a pale grey slab.
const OWN_CEILING = 0.15;
// Frameless Qt apps that draw their own window: a rounded card inside a clear margin
// for their own shadow (RGBeast, Wheelguard, Fedora Glass). Mutter counts that margin as
// part of the window (a Qt window can't say where its frame really is), so glass on the
// window's rectangle drew a second, larger frame around the card, plain to see over
// anything bright. Their glass
// goes on the card itself: the window's rectangle less the margin, with the card's
// corners. Maximized, they drop the margin and the corners.
const CLIENT_CARDS = [
    {app: /^(io\.github\.djshiye\.RGBeast|rgbeast|RGBeast)$/, margin: 14, radius: 15},
    {app: /^(io\.github\.djshiye\.Wheelguard|wheelguard-settings|Wheelguard)$/, margin: 14, radius: 18},
    // The numbers of gui/qml/Main.qml (margin, cornerRadius).
    {app: OWN_APP, margin: 18, radius: 24},
];
const TERMINALS = /^(org\.gnome\.ptyxis|ptyxis|org\.gnome\.console|kgx|gnome-terminal-server|org\.gnome\.terminal|com\.mitchellh\.ghostty|ghostty|kitty|alacritty|org\.wezfurlong\.wezterm|foot|footclient)$/i;

// Mutter skips drawing the parts of a window that an opaque window above it covers.
// The glass under the focused window copies the windows below it, and was copied with
// those parts missing whenever it was redrawn as part of the screen: behind a title bar
// that sees through (Slack, Electron apps), the blur then pulled in the wallpaper from
// under the window's solid body, and a glow came and went as the glass redrew (1.5.13).
// Mutter leaves out any window that carries an effect when it works out what is
// covered, so this empty one on the focused window keeps the windows below it whole.
let NoCull = null;    // made on first use
function noCull() {
    NoCull ??= GObject.registerClass({GTypeName: 'FedoraGlassNoCull'}, class NoCull extends Clutter.Effect {});
    return new NoCull();
}
const NO_CULL = 'fedora-glass-no-cull';
// On a menu window. Its own name: a window's glass takes NO_CULL off again where it shows none.
const MENU_NO_CULL = 'fedora-glass-menu-no-cull';

/**
 * The ids a window carries: its WM class and instance, GTK application id, Flatpak id, and
 * the desktop id (without ".desktop") GNOME matched it to, which is what the app's list
 * holds even when the window's own ids say something else.
 */
export function appIds(w) {
    let app = null;
    try {
        app = Shell.WindowTracker.get_default()?.get_window_app(w)?.get_id() ?? null;
    } catch {
        app = null;     // no app known for this window: its own ids still count
    }
    if (typeof app === 'string')
        app = app.replace(/\.desktop$/i, '');
    return [w.get_wm_class(), w.get_wm_class_instance(), w.get_gtk_application_id(), w.get_sandboxed_app_id(), app]
        .filter(id => typeof id === 'string' && id.length);
}

// The user's list in lower case, worked out once per list (config.js gives a new one on each change).
const lowered = new WeakMap();
function skipSet(skip) {
    let set = lowered.get(skip);
    if (!set) {
        set = new Set(skip.map(id => id.toLowerCase()));
        lowered.set(skip, set);
    }
    return set;
}

/**
 * Whether an app's windows get no glass: one the user listed in the Fedora Glass app
 * (skip, from shell-glass.json: desktop ids, WM classes, app ids), or a built-in game or
 * video player. ids: the window's, as appIds gives them; any of
 * them matching a listed id, whatever its case, counts.
 */
export function withoutGlass(ids, skip) {
    // Without regard to case: a .desktop file's StartupWMClass and the window's class
    // often differ only in that (Gimp and gimp).
    const want = skipSet(skip);
    return ids.some(id => want.has(id.toLowerCase()) || NO_GLASS.test(id));
}

// The built-in part of skip (all but its tail, the user's own `solid` ones), in lower case.
const builtInOf = new WeakMap();
function builtInSet(skip, solid) {
    let set = builtInOf.get(skip);
    if (!set || set.n !== solid.length) {
        set = new Set(skip.slice(0, Math.max(0, skip.length - solid.length)).map(id => id.toLowerCase()));
        set.n = solid.length;
        builtInOf.set(skip, set);
    }
    return set;
}

/**
 * What goes behind an app's windows: 'glass'; 'none' for games, video players, docks and
 * desktop widgets (NO_GLASS, NO_TITLE), and for Fedora Glass on the user's list; 'title' for the other
 * built-in apps without glass, which paint their own solid body: glass behind their
 * title bar only (TITLE_BAND); 'solid' for an app on the user's own list (solid, the
 * tail of skip, see config.js).
 * Fedora Glass's GTK and Qt themes paint a window's background partly see-through, for
 * the glass behind it to blur what lies under it: without the glass that showed the
 * desktop sharp through the window. A solid backdrop makes it look like a plain window.
 * An app the built-in list has too goes by the built-in list.
 */
export function windowKind(ids, skip, solid = []) {
    if (!withoutGlass(ids, skip))
        return 'glass';
    if (ids.some(id => NO_GLASS.test(id) || OWN_APP.test(id)))
        return 'none';
    const builtIn = builtInSet(skip, solid);
    if (!solid.length || ids.some(id => builtIn.has(id.toLowerCase())))
        return ids.some(id => NO_TITLE.test(id)) ? 'none' : 'title';
    return ids.some(id => skipSet(solid).has(id.toLowerCase())) ? 'solid' : 'none';
}

/**
 * The glass look behind an app's windows. An app on the no-glass list gets none at all
 * (see windowKind), so here the first that holds: the user's own strength for the app
 * (appGlass, 'solid' or 'clearer', by any of its ids, whatever their case, like the
 * no-glass list), then the terminals' own look, then the windows' look. A terminal's
 * strength is made from the terminals' look (terminalAppLooks), any other app's from the
 * windows' (appLooks).
 */
export function lookFor(ids, s) {
    const mine = s.appGlass instanceof Map && s.appGlass.size
        ? ids.map(id => s.appGlass.get(id.toLowerCase())).find(Boolean) : undefined;
    const terminal = s.terminalLook && ids.some(id => TERMINALS.test(id));
    // A terminal's strength is made from the terminals' look, so it keeps the direction.
    const own = mine ? (terminal && s.terminalAppLooks ? s.terminalAppLooks : s.appLooks)?.[mine] : null;
    if (own)
        return own;
    if (terminal)
        return s.terminalLook;
    return s.look;
}

/**
 * The settings for app windows while the glass is paused or in safe mode (extension.js):
 * every window that would get glass, or glass behind its title bar, gets a solid backdrop
 * in the theme's window colour instead (see WindowGlass._showSolid). Games, video players
 * and Fedora Glass itself (which then paints itself solid) stay as they are. With the glass behind windows turned off, nothing.
 */
export function allSolid(cfg) {
    const w = cfg?.windows;
    return {...cfg, windows: {...(w ?? {}), enabled: w?.enabled === true, allSolid: true}};
}

/** The card a frameless app draws inside its window ({margin, radius}), or null. */
export function clientCard(ids) {
    return CLIENT_CARDS.find(c => ids.some(id => c.app.test(id))) ?? null;
}

/**
 * Where the window's glass goes: its frame, or for an app that draws its own card in a
 * shadow margin, the card. {rect, radius}, radius null for the usual corners.
 */
export function glassFrame(frame, card, maximized) {
    const {x, y, width, height} = frame;
    if (!card || maximized)
        return {rect: {x, y, width, height}, radius: null};
    const m = card.margin;
    if (width <= 2 * m + 2 || height <= 2 * m + 2)
        return {rect: {x, y, width, height}, radius: null};
    return {rect: {x: x + m, y: y + m, width: width - 2 * m, height: height - 2 * m}, radius: card.radius};
}

// The rect r less its four r×r corners, as two bands that cross: all it covers fully
// with rounded corners of radius r.
function bands(g, r) {
    return [{x: g.x + r, y: g.y, width: g.width - 2 * r, height: g.height},
        {x: g.x, y: g.y + r, width: g.width, height: g.height - 2 * r}].filter(q => q.width > 0 && q.height > 0);
}

function isMaximized(w) {
    if (typeof w.is_maximized === 'function')
        return w.is_maximized();
    return !!(w.maximized_horizontally && w.maximized_vertically);
}

// St's px per CSS px (a style's border-radius in actor px): 1 but on a HiDPI screen
// GNOME scales as a whole (2 on X11 at 200 %, where windows are in device px too).
function cssScale() {
    try {
        return St.ThemeContext.get_for_stage(global.stage)?.scale_factor || 1;
    } catch {
        return 1;
    }
}

// An unmanaged window (closing, its actor still animating) has no monitor left.
function gone(win) {
    return !win || win.get_monitor() < 0;
}

// A full-screen window (a game, a video) on top of a screen hides every window under
// it there: their glass would keep rendering for changes nobody can see.
function underFullscreen(actor, win) {
    const m = win.get_monitor();
    if (m < 0 || win.fullscreen || !Main.layoutManager.monitors[m]?.inFullscreen)
        return false;
    let above = false;
    for (const a of global.get_window_actors()) {
        if (a === actor) {
            above = true;
            continue;
        }
        const w = a.meta_window;
        if (above && w?.fullscreen && !w.minimized && w.get_monitor() === m)
            return true;
    }
    return false;
}

// Glass that can't be seen for this long (the window minimized, on another workspace,
// under a full-screen window or a maximized one) lets go of its pictures. A window's glass
// keeps four of them, each the size of the window: a maximized window's glass held about
// 240 MB on two 1440p screens at 125 %, minimized or not (1.5.17). It is made again, in one
// frame, as soon as the window can be seen.
const DROP_MS = 2000;

// What is left of the rect r once the rects in `cover` are taken out of it, as rects
// that don't overlap; null when that would take more than `max` of them (not worth
// working out).
export function uncovered(r, cover, max = 64) {
    let left = r.width > 0 && r.height > 0 ? [r] : [];
    for (const c of cover) {
        if (!left.length)
            break;
        const next = [];
        for (const p of left) {
            const [px1, py1, cx1, cy1] = [p.x + p.width, p.y + p.height, c.x + c.width, c.y + c.height];
            if (c.width <= 0 || c.height <= 0 || c.x >= px1 || cx1 <= p.x || c.y >= py1 || cy1 <= p.y) {
                next.push(p);
                continue;
            }
            // The bands above and below c, then the parts left and right of it between them.
            if (c.y > p.y)
                next.push({x: p.x, y: p.y, width: p.width, height: c.y - p.y});
            if (cy1 < py1)
                next.push({x: p.x, y: cy1, width: p.width, height: py1 - cy1});
            const [y0, y1] = [Math.max(p.y, c.y), Math.min(py1, cy1)];
            if (c.x > p.x)
                next.push({x: p.x, y: y0, width: c.x - p.x, height: y1 - y0});
            if (cx1 < px1)
                next.push({x: cx1, y: y0, width: px1 - cx1, height: y1 - y0});
        }
        if (next.length > max)
            return null;
        left = next;
    }
    return left;
}

// Whether the windows lying above `win` on its screen hide all of it, together: full-screen
// windows, and windows whose glass is opaque (see WindowGlass.covers). Up to 1.5.22 only one
// full-screen or maximized window counted, so a window under a few others kept its glass,
// and was drawn under them, though nobody could see any of it.
function coveredBy(win, glassOf) {
    const ws = global.workspace_manager.get_active_workspace();
    const f = win.get_frame_rect();
    // A px of slack all round: a maximized window may sit a px off its screen's edge.
    const r = {x: f.x + 1, y: f.y + 1, width: f.width - 2, height: f.height - 2};
    if (r.width <= 0 || r.height <= 0)
        return false;
    const cover = [];
    let above = false;
    for (const a of global.get_window_actors()) {
        const w = a.meta_window;
        if (w === win) {
            above = true;
            continue;
        }
        if (!above || !w || gone(w) || w.minimized || !a.visible || a.opacity < 255 || !w.located_on_workspace(ws))
            continue;
        if (w.fullscreen)
            cover.push(w.get_frame_rect());
        else
            cover.push(...glassOf(a)?.covers() ?? []);
    }
    return cover.length > 0 && uncovered(r, cover)?.length === 0;
}

// Rects next to each other that make one rect together, as that one rect (uncovered cuts
// what is left into more pieces than it needs).
export function joined(rects) {
    const out = rects.map(q => ({...q}));
    for (let again = true; again;) {
        again = false;
        for (let i = 0; i < out.length && !again; i++) {
            for (let j = i + 1; j < out.length; j++) {
                const [a, b] = [out[i], out[j]];
                const below = a.x === b.x && a.width === b.width && (a.y + a.height === b.y || b.y + b.height === a.y);
                const beside = a.y === b.y && a.height === b.height && (a.x + a.width === b.x || b.x + b.width === a.x);
                if (!below && !beside)
                    continue;
                out[i] = {x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), width: below ? a.width : a.width + b.width,
                    height: below ? a.height + b.height : a.height};
                out.splice(j, 1);
                again = true;
                break;
            }
        }
    }
    return out;
}
// Each part drawn on its own draws the glass once more (a little work for the Shell), so
// more parts than this are drawn as up to this many strips across, each the rect around
// what shows of it.
const MAX_PARTS = 8;
export function fewParts(parts, r) {
    if (parts.length <= MAX_PARTS)
        return parts;
    const out = [];
    for (let i = 0; i < MAX_PARTS; i++) {
        const y0 = r.y + Math.floor(r.height * i / MAX_PARTS), y1 = r.y + Math.floor(r.height * (i + 1) / MAX_PARTS);
        let [x1, x2, t, b] = [Infinity, -Infinity, Infinity, -Infinity];
        for (const q of parts) {
            const [qt, qb] = [Math.max(q.y, y0), Math.min(q.y + q.height, y1)];
            if (qb <= qt)
                continue;
            [x1, x2, t, b] = [Math.min(x1, q.x), Math.max(x2, q.x + q.width), Math.min(t, qt), Math.max(b, qb)];
        }
        if (x2 > x1)
            out.push({x: x1, y: t, width: x2 - x1, height: b - t});
    }
    return out;
}

// Whether the actor is drawn where it lies, as it is: not scaled, moved or turned.
function plain(a) {
    return a.scale_x === 1 && a.scale_y === 1 && a.translation_x === 0 && a.translation_y === 0 &&
        a.rotation_angle_x === 0 && a.rotation_angle_y === 0 && a.rotation_angle_z === 0;
}

// The holder of a piece of a window's glass (see WindowGlass._build). Drawn on the screen,
// it leaves out what the opaque glass of windows above covers (see WindowGlass._paintBox),
// and so it does in the glass of the focused window, which copies the windows behind it
// in their order: a window dragged over 20 others drew all of their glass, under its own
// and again for each of the five pieces of its own glass, every frame (1.5.22). Anyone
// else's copy of the window (Alt+Tab, the overview, Dash to Panel's previews) and a
// picture of it (a window screenshot) still get all of it.
let Holder = null;     // made on first use
function holder() {
    Holder ??= GObject.registerClass({GTypeName: 'FedoraGlassHolder'}, class Holder extends Clutter.Actor {
        vfunc_paint(ctx) {
            let box = null;
            try {
                box = this._glass?._paintBox(this, ctx) ?? null;
            } catch {
                box = null;   // draw it all rather than not at all
            }
            if (box === false)
                return;
            if (!box) {
                super.vfunc_paint(ctx);
                return;
            }
            // Each part that shows, on its own: they never overlap, so nothing is drawn twice.
            const fb = ctx.get_framebuffer();
            for (const b of box) {
                fb.push_rectangle_clip(...b);
                try {
                    super.vfunc_paint(ctx);
                } finally {
                    fb.pop_clip();
                }
            }
        }
    });
    return new Holder({name: 'fedora-glass-holder', reactive: false, visible: false});
}

// Sources nobody can see through the glass at (x, y, w, h) are left out: a grid of
// CELL px over it, from the top down, marks what the windows above already cover.
// sources: bottom first, {actor, need (the rect it paints), solid (rects it covers fully)}.
const CELL = 48;
export function visibleOnly(sources, x, y, w, h) {
    const nx = Math.max(1, Math.ceil(w / CELL)), ny = Math.max(1, Math.ceil(h / CELL));
    const covered = new Uint8Array(nx * ny);
    const span = (a0, a1, o, n) => [Math.max(0, Math.floor((a0 - o) / CELL)), Math.min(n, Math.ceil((a1 - o) / CELL))];
    const keep = [];
    for (let i = sources.length - 1; i >= 0; i--) {
        const {actor, need, solid} = sources[i];
        const [i0, i1] = span(need.x, need.x + need.width, x, nx);
        const [j0, j1] = span(need.y, need.y + need.height, y, ny);
        let seen = false;
        for (let j = j0; j < j1 && !seen; j++) {
            for (let k = i0; k < i1; k++) {
                if (!covered[j * nx + k]) {
                    seen = true;
                    break;
                }
            }
        }
        if (!seen)
            continue;
        keep.push(actor);
        // The cells lying wholly inside what this one covers (cells on the far edge
        // end at the glass's edge).
        for (const s of solid) {
            const k0 = Math.max(0, Math.ceil((s.x - x) / CELL)), j0s = Math.max(0, Math.ceil((s.y - y) / CELL));
            for (let j = j0s; j < ny; j++) {
                if (Math.min(y + (j + 1) * CELL, y + h) > s.y + s.height)
                    break;
                for (let k = k0; k < nx; k++) {
                    if (Math.min(x + (k + 1) * CELL, x + w) > s.x + s.width)
                        break;
                    covered[j * nx + k] = 1;
                }
            }
        }
    }
    return keep.reverse();
}

class WindowGlass {
    /** menu: an app's own menu or tooltip, which has glass only where it asks for blur (see _asked). */
    constructor(actor, owner, menu = false) {
        this.actor = actor;
        this.win = actor.meta_window;
        this.owner = owner;
        this.menu = menu;
        this._asked = null;        // a menu: the area it asked GNOME to blur, in its actor's px
        this._askedKey = '';       // ...for the menu at this size
        this._askTries = 0;
        this._askLater = 0;
        this._native = false;      // a menu: holds GNOME's own blur down (see holdNative)
        this._x11 = false;         // a pop-up of an X11 app, maybe a GTK 4 menu (see x11menus.js)
        this._finding = false;     // ...whose menu is being looked for in its picture
        this._x11Size = '';        // ...at this size
        this._signals = new Signals();
        this._pieceSignals = new Signals();
        this._later = 0;
        this._drop = 0;
        this._dead = false;
        // The glass under the window's own background (pane), and over it a hairline of
        // the edge's reflection, outside anything the app draws (rims): made when the
        // window can first be seen (see _build), let go of while it can't (see _hide).
        this.pane = null;
        this.rims = null;
        this._holder = null;
        this._rimHolders = [];
        this._frameKey = '';
        this._settle = 0;
        this._ids = null;          // the app's ids (see appIds)
        this._coverKey = '';       // what it hid from the windows below when last asked (see _noteCover)
        this._coverRect = null;
        this.frame = null;         // its frame when last seen (see Windows._changed)
        this._titleOnly = false;   // glass behind its title bar only (see windowKind)
        this._ownFrame = false;    // and that title bar is the app's own (see THEME_SHADOW)
        this._page = '';           // where its page then lies, while it needs no glass (see _notePage)
        this._toldPid = 0;         // the app was told it has glass (see _tellApp)
        // An app on the user's list: a solid backdrop instead of glass (see _showSolid).
        this._solid = null;
        this._solidSignals = new Signals();
        this._solidKey = '';
        this._solidFrame = '';
        this._solidShape = null;   // where it is, in the actor's px, while it is in the actor
        this._corners = null;      // GTK 3's windows: what cuts their lower corners (see corners.js)
        for (const s of ['position-changed', 'size-changed', 'notify::fullscreen', 'notify::minimized',
            'notify::maximized-horizontally', 'notify::maximized-vertically', 'workspace-changed'])
            this._signals.on(this.win, s, () => this.queue());
        for (const s of ['notify::wm-class', 'notify::gtk-application-id']) {
            this._signals.on(this.win, s, () => {
                this._ids = null;
                this._applyLook();
                this.queue();
            });
        }
        this._signals.on(actor, 'destroy', () => this.destroy());
        // A closing window's actor outlives it while the close animation plays, but
        // Mutter asserts if the window is asked about its monitor once unmanaged.
        // A solid backdrop stays for the close animation, and goes with the actor.
        this._signals.on(this.win, 'unmanaging', () => this.destroy(true));
        this.update(owner.cfg.windows);
    }

    /**
     * The app's ids (WM class, its instance, application id, sandboxed app id). Asked for
     * on every sync, and each is a call into Mutter: kept until the window says one changed.
     */
    appIds() {
        this._ids ??= appIds(this.win);
        return this._ids;
    }

    /** Whether the glass is on screen now (read by the windows above, see coveredBy). */
    get shown() {
        return !!this.pane?.visible && !!this._holder?.get_parent();
    }

    /**
     * What this window covers fully, as rects on the stage: its glass is opaque, so all
     * of its frame but the rounded corners. Nothing while it is see-through, moving or
     * shows no glass (unless its page covers it, see THEME_SHADOW).
     */
    solidRects() {
        if (this.menu)
            return [];      // a menu is see-through, and gone in a moment
        const a = this.actor, w = this.win;
        // A solid backdrop is as opaque as glass.
        const solid = !!this._solidShape;
        if ((!solid && !this._page && (!this._shape || !this.shown || this.pane.opacity < 255)) || gone(w) || a.opacity < 255 ||
            a.scale_x !== 1 || a.scale_y !== 1 || a.translation_x !== 0 || a.translation_y !== 0 ||
            ['opacity', 'scale-x', 'scale-y', 'translation-x', 'translation-y'].some(t => a.get_transition(t)))
            return [];
        // Where its glass is now (its own _place may not have run yet this frame); the
        // usual corners are the largest it has, so this never claims too much.
        const card = glassFrame(w.get_frame_rect(), clientCard(this.appIds()), isMaximized(w));
        const r = Math.ceil(isMaximized(w) ? 0 : (card.radius ?? this.settings.radius ?? 0) * (solid ? cssScale() : 1));
        return bands(card.rect, r);
    }

    /**
     * What this window hides from the windows below it (see coveredBy): what its glass
     * covers fully, but nothing while it copies the windows behind it (the focused one:
     * they show through its blur) or while it moves (it would hide and show them again
     * on every step).
     */
    covers() {
        // A solid backdrop or page shows nothing of what is behind it, focused or not.
        // The windows you are not using see the windows behind them too, but only through a slow
        // copy: a window they hide whole may let go of its glass all the same (see _follow).
        if (this._settle || (!this._solidShape && !this._page && global.display.focus_window === this.win &&
            this.owner.seesWindows(this.win)))
            return [];
        return this.solidRects();
    }

    /**
     * What its glass covers while it is drawn (see Holder), from its actor's top left:
     * where its pane is now, all but the rounded corners. Nothing while it is see-through,
     * moved, turned or drawn through an effect (another extension's animation).
     */
    paintCover() {
        // What lies under a menu must be drawn whole: a menu that reads the screen (Smoother
        // glass) takes it from there.
        if (this.menu)
            return [];
        const a = this.actor, s = this._shape, solid = this._solidShape;
        if (solid) {
            if (a.opacity < 255 || !plain(a) || a.get_effects().length)
                return [];
            return bands(solid, Math.ceil(solid.r));
        }
        if (!s || !this.shown || a.opacity < 255 || this.pane.opacity < 255 || !plain(a))
            return [];
        // Any effect but our own (see NO_CULL): asked for once, not once per effect.
        const fx = a.get_effects();
        if (fx.length > 1 || (fx.length === 1 && fx[0] !== a.get_effect(NO_CULL)))
            return [];
        const p = this.pane.pad;
        const hb = this._holder._box;
        return bands({x: (hb ? hb[0] : this._holder.x) + p, y: (hb ? hb[1] : this._holder.y) + p, width: s.width, height: s.height},
            Math.ceil(s.r ?? 0));
    }

    /**
     * The parts of holder h to draw, in its own px: [[x1, y1, x2, y2], ...], which never
     * overlap; null for all of it, false for none (the opaque glass of the windows above
     * covers it all). On the screen,
     * all windows above count; in our own copy of this window (glass that shows the
     * windows behind it), those it draws over this one; in anyone else's copy, or in a
     * picture of the window (it has no redraw area), none do.
     */
    _paintBox(h, ctx) {
        enterPaint(ctx);
        const a = this.actor, paint = paintCount();
        // The window's own place and whether it is drawn plain: asked once a paint, not
        // for each of the five pieces of its glass in each pane that copies it (nine
        // calls into GNOME each time, up to a thousand times a second in a drag).
        if (this._paintAt !== paint) {
            this._paintAt = paint;
            this._plain = plain(a);
            this._ax = a.x;
            this._ay = a.y;
        }
        if (!this._plain)
            return null;
        let pane = null, ax = this._ax, ay = this._ay, cb = null;
        if (h.is_in_clone_paint()) {
            // In a pane, each window is drawn where its copy lies (see GlassPane._syncClones).
            // A window the pane doesn't copy itself is in someone else's copy (the overview's,
            // which the pane copies while the overview is open).
            const at = copying.pane?._clones?.get(a);
            if (!at)
                return null;
            pane = copying.pane;
            const put = at._at;
            ax = put ? put[0] : at.x;
            ay = put ? put[1] : at.y;
            // A copy draws only what lies inside its pane (see GlassPane._clipClone), but Clutter
            // still draws all of the window for it: the rim's strips each drew every piece of
            // every window's glass behind them, nearly all of it outside the strip.
            cb = at._clipBox ?? null;
        } else if (!hasRedrawArea(ctx)) {
            return null;
        }
        const box = h._box;
        const hw = box ? box[2] : h.width, hh = box ? box[3] : h.height;
        const ox = ax + (box ? box[0] : h.x), oy = ay + (box ? box[1] : h.y);
        let x1 = ox, y1 = oy, x2 = ox + hw, y2 = oy + hh;
        if (cb) {
            x1 = Math.max(x1, ax + cb[0]);
            y1 = Math.max(y1, ay + cb[1]);
            x2 = Math.min(x2, ax + cb[0] + cb[2]);
            y2 = Math.min(y2, ay + cb[1] + cb[3]);
            if (x2 <= x1 || y2 <= y1) {
                this.owner.paintStats.skipped++;
                return false;
            }
        }
        const whole = x1 <= ox && y1 <= oy && x2 >= ox + hw && y2 >= oy + hh;
        // Mostly no glass above reaches this piece: all of it, or all of it in the pane.
        const cover = this.owner.coverAbove(a, pane);
        let hit = false;
        if (cover) {
            for (let i = 0; i < cover.length && !hit; i++) {
                const c = cover[i];
                hit = c.width > 0 && c.height > 0 && c.x < x2 && x1 < c.x + c.width && c.y < y2 && y1 < c.y + c.height;
            }
        }
        if (!hit) {
            if (whole)
                return null;
            this.owner.paintStats.clipped++;
            return [[x1 - ox, y1 - oy, x2 - ox, y2 - oy]];
        }
        const r = {x: x1, y: y1, width: x2 - x1, height: y2 - y1};
        const left = uncovered(r, cover);
        if (!left)
            return null;
        if (!left.length) {
            this.owner.paintStats.skipped++;
            return false;
        }
        const parts = fewParts(joined(left), r);
        if (parts.length === 1 && parts[0].x <= ox && parts[0].y <= oy &&
            parts[0].x + parts[0].width >= ox + hw && parts[0].y + parts[0].height >= oy + hh)
            return null;
        this.owner.paintStats.clipped++;
        return parts.map(q => [q.x - ox, q.y - oy, q.x + q.width - ox, q.y + q.height - oy]);
    }

    _build() {
        if (this.pane)
            return;
        this.pane = new GlassPane();
        // A menu's glass may read the screen (Smoother glass, see _follow): it shows the window under
        // it, so it reads that window's glass too, and a new picture there asks for one here (menusOver).
        if (!this.menu)
            this.pane._onRendered = () => this.owner.menusOver(this.actor);
        // Weather frost changed how much room the glass needs: place it again.
        this.pane.setOnPad(() => this.queue());
        // Each pane sits in a holder that places it, and keeps its finished glass
        // (GlassPane.setKeep). A window's glass is big, and without that the lens
        // would be drawn again for every frame that repaints the window (a workspace
        // switch, an app streaming text); with it, it is drawn again only when what
        // is behind the window changes. Up to 1.5.18 the holder kept it as an
        // offscreen actor, at twice the screen's size under fractional scaling.
        const hold = p => {
            const h = holder();
            h._glass = this;
            h.add_child(p);
            p.setKeep(this._mayKeep(p));
            return h;
        };
        this._holder = hold(this.pane);
        // A menu's glass that reads the screen must be drawn on it: nothing to keep. It shows the
        // window under it, so it reads that window's glass too: a new picture there asks for one here.

        // The rim only draws along the edge: four thin panes, top, bottom, left and
        // right, each copying and drawing only its own strip (top and bottom hold the
        // rounded corners). Up to 1.5.6 it was one pane the size of the window, shown
        // through four clipped copies; every change behind it then copied the backdrop
        // of the whole window and repainted all of the window, for a 3 px line.
        this.rims = [0, 1, 2, 3].map(() => new GlassPane('rim'));
        this._rimHolders = this.rims.map(hold);
        for (const p of [this.pane, ...this.rims]) {
            this._pieceSignals.on(p, 'destroy', () => {
                // Torn down from outside (the window's actor going away): go with it.
                this._pieceSignals.clear();
                this.destroy();
            });
        }
        this._frameKey = '';
        this._applyLook();
    }

    /** Let go of the glass and its pictures. */
    _release() {
        this._holdNative(false);
        if (this._drop)
            GLib.source_remove(this._drop);
        this._drop = 0;
        if (this._settle)
            GLib.source_remove(this._settle);
        this._settle = 0;
        this._pieceSignals.clear();
        const {pane, rims} = this;
        const holders = [this._holder, ...this._rimHolders];
        this.pane = this.rims = this._holder = null;
        this._rimHolders = [];
        this._frameKey = '';
        this._shape = null;
        pane?.destroy();
        rims?.forEach(r => r.destroy());
        for (const h of holders) {
            if (h)
                h._glass = null;
            try {
                h?.destroy();
            } catch {}   // gone with the window
        }
    }

    /**
     * Put the glass into the window's actor, or take it out. Out of it while the window
     * is full screen: Mutter shows a full-screen window straight on the screen (direct
     * scanout, and variable refresh rate for games) only while the top child of its
     * actor is the window itself, and the rim, even hidden, sat above it (1.5.17).
     */
    _attach(on) {
        const holders = [this._holder, ...this._rimHolders].filter(Boolean);
        holders.forEach((h, i) => {
            const parent = h.get_parent();
            if (on && !parent) {
                if (i === 0)
                    this.actor.insert_child_at_index(h, 0);
                else
                    this.actor.add_child(h);
            } else if (!on && parent) {
                parent.remove_child(h);
            }
        });
    }

    update(settings) {
        this.settings = settings;
        if (this._dead)
            return;
        this._applyLook();
        // Laters: every window's glass knows the new settings before any of them asks
        // whether a window above still has glass that hides it (see coveredBy).
        this.queue();
    }

    _applyLook() {
        if (!this.pane || !this.settings)
            return;
        let look = this.menu ? this.settings.menus?.look ?? null : lookFor(this.appIds(), this.settings);
        if (look?.ceiling > OWN_CEILING && this._isOwnApp())
            look = {...look, ceiling: OWN_CEILING};
        this.pane.setLook(look);
        this.rims.forEach(r => r.setLook(look));
    }

    /**
     * Why the window shows no glass now: null when it does; 'out' when its glass must
     * also leave its actor (see _attach); 'solid' for an app on the user's list, which
     * gets a solid backdrop instead (see _showSolid); 'page' for an app whose own page
     * would cover the glass (see THEME_SHADOW); 'hidden' when nobody can see it, so
     * the glass may stay where it is until it lets go of its pictures.
     */
    _whyNot() {
        const w = this.win, s = this.settings;
        if (gone(w))
            return 'out';
        // A menu while the glass is paused or in safe mode: solid, as the windows are then. GTK paints
        // it see-through for a lens, and GNOME's plain blur left its words at 3 to 1 over a white page.
        if (this.menu) {
            if (!s.enabled || !s.menus?.enabled || w.minimized || !this._askedArea())
                return 'out';
            return s.allSolid ? 'solid' : null;
        }
        if (!s.enabled || w.fullscreen || !WINDOW_TYPES.has(w.get_window_type()))
            return 'out';
        if (underFullscreen(this.actor, w))
            return 'out';
        // Full screen stays 'out' (above): nothing may sit in a full-screen window's actor.
        const kind = windowKind(this.appIds(), s.skip, s.solid ?? []);
        this._titleOnly = kind === 'title';
        if (kind === 'none')
            return 'out';
        if (this._titleOnly && this._drawsFrame())
            return 'page';
        // An app on the user's list, or every app while the glass is off (allSolid).
        if (kind === 'solid' || s.allSolid)
            return this._isOwnApp() ? 'out' : 'solid';
        if (w.minimized)
            return 'minimized';
        // The overview, Alt+Tab, the screenshot tool and a touchpad workspace swipe show
        // copies of windows from every workspace, covered ones too: keep their glass.
        if (this.owner.previewing)
            return null;
        // On another workspace, or under a maximized window: the glass stays as it is
        // for a moment (a workspace switch slides the windows out with their glass).
        if (!w.located_on_workspace(global.workspace_manager.get_active_workspace()))
            return 'hidden';
        if (coveredBy(w, a => this.owner.glassOf(a)))
            return 'hidden';
        return null;
    }

    _isOwnApp() {
        return this.appIds().some(id => OWN_APP.test(id));
    }

    // Whether the app draws its own frame (see THEME_SHADOW). Maximized or tiled, no window
    // has a shadow: it goes by what the window was before.
    _drawsFrame() {
        const w = this.win;
        if (w.decorated)
            return false;       // GNOME's frame around an X11 window: the theme's
        const f = w.get_frame_rect();
        if (!this._onWorkArea(f).snapped) {
            const b = w.get_buffer_rect();
            this._ownFrame = f.x - b.x < THEME_SHADOW || b.x + b.width - f.x - f.width < THEME_SHADOW;
        }
        return this._ownFrame;
    }

    // Tells the Fedora Glass app whether glass is behind its window (ownwindow.js). Only its
    // going for good counts: not a window covered, minimised or on another workspace.
    _tellApp(on) {
        if (on === !!this._toldPid || (on && !this._isOwnApp()))
            return;
        const pid = this._toldPid || this.win.get_pid();
        this._toldPid = on ? pid : 0;
        ownWindowGlass(this, pid, on);
    }

    // Whether the settings leave this window without glass, however it lies now.
    _glassOff() {
        const s = this.settings;
        return !s.enabled || !!s.allSolid || this.win.fullscreen ||
            windowKind(this.appIds(), s.skip, s.solid ?? []) !== 'glass';
    }

    /**
     * What lies behind this window: the wallpaper and the windows below it that it
     * overlaps. Only the focused window sees other windows: each window that does
     * re-renders whenever one below it changes, and with several stacked the cost
     * adds up. The others show the wallpaper, which never changes.
     *
     * Of those, only what can be seen is copied: a window hidden behind windows nearer
     * the top (their glass makes them opaque) is left out. Each window copied is painted
     * again on every render, and during a drag that is every frame: with 20 windows
     * behind, a drag took five times as long a frame as with none (1.5.17).
     */
    _sources(x, y, w, h) {
        const out = [{actor: wallpaper.current?.actor ?? Main.layoutManager._backgroundGroup, need: {x, y, width: w, height: h}, solid: []}];
        if (this.menu || this.owner.seesWindows(this.win)) {
            const ws = global.workspace_manager.get_active_workspace();
            for (const actor of global.get_window_actors()) {
                if (actor === this.actor)
                    break;     // bottom first: everything after this is above it
                const win = actor.meta_window;
                if (!actor.visible || !win || gone(win) || win.minimized || !win.located_on_workspace(ws))
                    continue;
                const r = win.get_buffer_rect();
                if (r.x < x + w && r.x + r.width > x && r.y < y + h && r.y + r.height > y)
                    out.push({actor, need: r, solid: this.owner.glassOf(actor)?.solidRects() ?? []});
            }
        }
        // Under the panel nothing of this glass is seen: what windows show there doesn't count.
        const wa = this.win.get_work_area_current_monitor();
        const [vx, vy] = [Math.max(x, wa.x), Math.max(y, wa.y)];
        const [vw, vh] = [Math.min(x + w, wa.x + wa.width) - vx, Math.min(y + h, wa.y + wa.height) - vy];
        return vw > 0 && vh > 0 && this._inside(wa) ? visibleOnly(out, vx, vy, vw, vh) : visibleOnly(out, x, y, w, h);
    }

    // Whether the window's frame lies on its screen's work area (not across two screens).
    _inside(wa) {
        const f = this.win.get_frame_rect();
        return f.x >= wa.x - 1 && f.y >= wa.y - 1 && f.x + f.width <= wa.x + wa.width + 1 && f.y + f.height <= wa.y + wa.height + 1;
    }

    queue() {
        if (this._later || this._dead)
            return;
        this._later = global.compositor.get_laters().add(Meta.LaterType.BEFORE_REDRAW, () => {
            this._later = 0;
            this.sync();
            return GLib.SOURCE_REMOVE;
        });
    }

    /** No glass to see: hide it (or take it out of the actor), and let it go a little later. */
    _hide(why) {
        this._keepBelowWhole(false);
        if (!this.pane)
            return;
        if (why !== 'hidden') {
            this._shape = null;
            for (const p of [this.pane, ...this.rims]) {
                p.hide();
                p.setSources([]);
            }
            this._syncHolder();
        }
        if (why === 'out')
            this._attach(false);
        if (!this._drop) {
            this._drop = GLib.timeout_add(GLib.PRIORITY_DEFAULT, DROP_MS, () => {
                this._drop = 0;
                // Still out of sight? Let go of the pictures; otherwise keep them.
                if (!this._dead && this._whyNot())
                    this._release();
                return GLib.SOURCE_REMOVE;
            });
        }
    }

    sync() {
        if (this._dead)
            return;
        // A closing window drops its glass on 'unmanaging'; one that has briefly lost
        // its monitor (a screen unplugged) just shows none until it has one again.
        const why = this._whyNot();
        if (this._toldPid && this._glassOff())
            this._tellApp(false);
        this._notePage(why === 'page');
        if (why === 'page') {
            this._hideSolid();
            this._hide('out');
            this._cutCorners(false);
            this._noteCover(true);
            return;
        }
        if (why === 'solid') {
            this._hide('out');
            this._showSolid();
            this._cutCorners(true);
            this._noteCover(true);
            return;
        }
        this._hideSolid();
        if (why) {
            this._hide(why);
            if (why === 'hidden' && this.pane && this.pane.visible)
                this._place();   // as it was: it may still slide past during a workspace switch
        } else {
            if (this._drop)
                GLib.source_remove(this._drop);
            this._drop = 0;
            this._build();
            this._attach(true);
            this._place();
            this._tellApp(true);
        }
        if (!why || why === 'out')
            this._cutCorners(!why);
        this._noteCover(true);
    }

    /**
     * A GTK 3 window's lower corners, cut round like the glass or the solid backdrop behind it
     * (see corners.js). Square ones stay (maximized, snapped), and so does an app that paints its
     * own body. And one in GNOME's own frame (X11): that is square below, and GNOME has a mask of its own on it.
     */
    _cutCorners(on) {
        if (this.menu)
            return;
        const w = this.win;
        const f = on ? w.get_frame_rect() : null;
        const b = f && w.get_buffer_rect();
        const k = cssScale();
        const shadow = f && !this.menu && !this._onWorkArea(f).snapped ? this._cornerShadow(f, b, k) : null;
        if (!shadow) {
            this._corners?.clear();
            this._corners = null;
            return;
        }
        const {radius, solidColor} = this.settings;
        this._corners ??= new RoundCorners(this.actor, () => this.queue());
        this._corners.cut(f, b, this._pictureRect(f, b), radius, k, parseInt(solidColor.slice(1, 3), 16) < 128, shadow);
    }

    /**
     * Which windows get round lower corners (see corners.js), and the shadow that lies under them:
     * null for none. GTK 3's windows, and apps that draw their own body under a title bar from the GTK
     * theme (Slack, VS Code: square below up to 1.8.0). GTK 4 and Qt windows, and apps that draw their
     * own frame (Electron without a system title bar), are round by themselves. Not X11 apps in
     * GNOME's own frame (see below), and not a window with no room round it: there is no room to cut in.
     */
    _cornerShadow(f, b, k) {
        const w = this.win, focused = w.appears_focused;
        // An app that draws its own frame (Electron's frameless windows) rounds its own corners, and one
        // in GTK 3's frame (Firefox) draws its own lower edge.
        if (this._titleOnly)
            return f.x - b.x >= THEME_SHADOW && !isGtk3(f, b, k) ? focused ? 'gtk4' : 'gtk4Other' : null;
        // GNOME rounds the top of its own frame with a mask of its own, which ours would replace.
        if (w.decorated)
            return null;
        return isGtk3(f, b, k) ? focused ? 'focused' : 'other' : null;
    }

    /** Where GNOME draws the window's picture. Only a Wayland window's goes from one whole px of the screen to another. */
    _pictureRect(frame, buf) {
        return this.win.get_client_type() === Meta.WindowClientType.X11 ? buf : pictureRect(frame, buf);
    }

    /** The pictures of its cut corners are lost: make new ones before the next frame. */
    cutAnew() {
        this._corners?.drop();
        this.queue();
    }

    // The page of an app that draws its own frame hides the windows below it as glass does,
    // and like glass not while it moves (see covers).
    _notePage(on) {
        const f = on ? this.win.get_frame_rect() : null;
        const at = f ? `${f.x},${f.y},${f.width},${f.height}` : '';
        if (at && this._page && at !== this._page)
            this._moved();
        this._page = at;
    }

    /**
     * What this window hides from the windows below may have changed (its glass came or
     * went, it settled after moving): those it hid or hides now look again. `now`: from
     * inside a sync, where a sync queued would wait for the next frame.
     */
    _noteCover(now) {
        const rects = this._dead || gone(this.win) || this.win.minimized || !this.actor.visible ? [] : this.covers();
        const key = rects.map(q => `${q.x},${q.y},${q.width},${q.height}`).join(' ');
        if (key === this._coverKey)
            return;
        const was = this._coverRect;
        this._coverKey = key;
        this._coverRect = rects.length ? this.win.get_frame_rect() : null;
        this.owner.belowChanged(this, [was, this._coverRect], now);
    }

    /**
     * Where the glass goes and its corners: the frame (or an app's own card), with the
     * usual radius, or square corners when maximized or tiled. radii: corner by corner, from
     * the top left one on, clockwise; r: the largest of them. onWa: which of its sides
     * (left, top, right, bottom) lie on the screen's work area.
     */
    _frameShape() {
        const w = this.win;
        if (this.menu) {
            // Where the menu asked, with the corners of the app's menus (GTK's own, see asks.css).
            const b = w.get_buffer_rect(), a = this._asked;
            const frame = {x: b.x + a.x, y: b.y + a.y, width: a.width, height: a.height};
            const r = Math.max(0, Math.min((this.settings.menus?.radius ?? 0) * cssScale(), frame.width / 2, frame.height / 2));
            return {frame, onWa: [false, false, false, false], snapped: false, r, radii: [r, r, r, r]};
        }
        const card = glassFrame(w.get_frame_rect(), clientCard(this.appIds()), isMaximized(w));
        let frame = card.rect;
        const {onWa, snapped} = this._onWorkArea(frame);
        // An app that paints its own body: glass behind its title bar only, its bottom
        // edge hidden under that body.
        if (this._titleOnly && frame.height > Math.ceil(TITLE_BAND * cssScale())) {
            frame = {...frame, height: Math.ceil(TITLE_BAND * cssScale())};
            onWa[3] = true;   // a cut edge, like one on the screen's: no rim, no lens there
        }
        const r = snapped ? 0 : card.radius ?? this.settings.radius;
        // A title band's bottom lies under the app's body, and GNOME's frame around an X11
        // window is round at the top only. Up to 1.7.20 the glass was round all the way, and
        // its edge line cut off the two square corners below.
        const low = this._titleOnly || w.decorated ? 0 : r;
        return {frame, onWa, snapped, r, radii: [r, r, low, low]};
    }

    // Maximized and tiled windows (snapped) have square corners and no rim on the sides
    // that meet the screen, the panel or the next tile; a floating window loses only the
    // sides that sit exactly on the screen edge.
    _onWorkArea(frame) {
        const wa = this.win.get_work_area_current_monitor();
        const near = (a, b) => Math.abs(a - b) < 1.5;
        const onWa = [near(frame.x, wa.x), near(frame.y, wa.y), near(frame.x + frame.width, wa.x + wa.width),
            near(frame.y + frame.height, wa.y + wa.height)];
        return {onWa, snapped: isMaximized(this.win) || (onWa[1] && onWa[3]) || (onWa[0] && onWa[2])};
    }

    /**
     * An app on the user's list: its window gets a plain solid backdrop where the glass
     * would be, in the theme's window colour made opaque (solidColor), with the glass's
     * corners, under the window's own surface. The themes paint a window's background
     * partly see-through for the glass to blur what is behind it; with nothing behind,
     * the desktop showed sharp through the window. One St box: a flat fill with GNOME's
     * cached corner pieces, no blur, no copy of what is behind it, no shader, and nothing
     * to redraw while windows move behind it (moving it moves its window's actor).
     */
    _showSolid() {
        if (!this._solid) {
            this._solid = new St.Widget({name: 'fedora-glass-solid', reactive: false});
            this._solidKey = '';
            this._solidSignals.on(this._solid, 'destroy', () => {
                this._solidSignals.clear();
                this._solid = null;
                this._solidShape = null;
            });
        }
        if (!this._solid.get_parent())
            this.actor.insert_child_at_index(this._solid, 0);
        const {frame, r, radii} = this._frameShape();
        const buf = this.win.get_buffer_rect();
        const at = {x: frame.x - buf.x, y: frame.y - buf.y, width: frame.width, height: frame.height};
        const scale = cssScale();
        // Its own size and corners change only when the window's do: a move only moves the
        // window's actor, which carries it along.
        // A menu: its own colour (see _whyNot).
        const color = (this.menu ? this.settings.menus?.solidColor : null) ?? this.settings.solidColor ?? '#242424';
        const key = `${at.x},${at.y},${at.width},${at.height},${radii},${scale},${color}`;
        if (key !== this._solidKey) {
            this._solidKey = key;
            this._solid.set_position(at.x, at.y);
            this._solid.set_size(at.width, at.height);
            this._solid.set_style(`background-color: ${color}; border-radius: ${radii.map(v => `${v}px`).join(' ')};`);
        }
        this._solid.show();
        this._solidShape = {...at, r: r * scale};
        // While it moves it hides nothing from the windows below (see covers).
        const fk = `${frame.x},${frame.y},${frame.width},${frame.height}`;
        if (fk !== this._solidFrame) {
            if (this._solidFrame)
                this._moved();
            this._solidFrame = fk;
        }
    }

    /** No solid backdrop (glass instead, none, or full screen): out of the window's actor. */
    _hideSolid() {
        this._solidShape = null;
        this._solidFrame = '';
        const b = this._solid;
        if (!b)
            return;
        this._solidSignals.clear();
        this._solid = null;
        try {
            b.destroy();
        } catch {}   // gone with the window's actor
    }

    _place() {
        const {pane, rims} = this;
        const w = this.win;
        const {frame, onWa, snapped, r, radii} = this._frameShape();
        const buf = w.get_buffer_rect();
        const scr = screenEdges(this.actor, frame.x, frame.y, frame.width, frame.height);
        const edges = snapped ? onWa.map((e, i) => e || scr[i]) : scr;
        if (this._titleOnly)
            edges[3] = edges[3] || onWa[3];
        const p = pane.pad;
        const rp = rims[0].pad;
        const q = Math.max(p, rp);
        const sources = this._sources(frame.x - q, frame.y - q, frame.width + 2 * q, frame.height + 2 * q);
        const [W, H] = [frame.width, frame.height];
        this._shape = {x: frame.x, y: frame.y, width: W, height: H, r};
        const key = `${frame.x},${frame.y},${W},${H}`;
        const moved = key !== this._frameKey;
        if (moved) {
            if (this._frameKey)
                this._moved();
            this._frameKey = key;
        }
        // The holder spans its pane exactly; the pane sits at its top left.
        const [hx, hy] = [frame.x - buf.x - p, frame.y - buf.y - p];
        this._holder.set_position(hx, hy);
        this._holder.set_size(W + 2 * p, H + 2 * p);
        this._holder._box = [hx, hy, W + 2 * p, H + 2 * p];    // read each time it is drawn (see _paintBox)
        const seesWindows = sources.some(s => s.meta_window);
        this._keepBelowWhole(seesWindows);
        this._follow(seesWindows);
        // Restacked only when the window itself moved or changed size: this runs for
        // every window on every frame of any window's drag, and each restack makes the
        // pane lay out and render again, though nothing behind it changed.
        pane.setSources(sources, moved);
        pane.setEdges(edges, this._glassEnds(frame, buf, edges, scr));
        pane.place(p, p, W, H, radii, frame.x, frame.y, null, true);
        pane.show();
        // The rim's strips, in the px of the whole rim (W + 2 rp by H + 2 rp): top and
        // bottom tall enough to hold the rounded corners, the sides a few px into the
        // window. Each reaches rp out past the edge, which the rim mirrors.
        // They meet on a whole px of the screen (wholePx), once the window lies still: each
        // step of a drag would change their size. A title band has no bottom strip.
        const t = Math.ceil(Math.max(r, 3)) + 2;
        const mid = frame.x + W / 2, still = !this._settle;
        const top = still ? wholePx(mid, frame.y + t) - frame.y : t;
        const low = this._titleOnly ? 0 : still ? frame.y + H - wholePx(mid, frame.y + H - t, -1) : t;
        // A side that meets the screen or the panel has no edge to draw, and the edges beside it end
        // there: up to 1.7.20 they ran on past it, a hair 10 px long under a snapped window.
        const [x0, y0] = [edges[0] ? rp : 0, edges[1] ? rp : 0];
        const [x1, y1] = [W + (edges[2] ? rp : 2 * rp), H + (edges[3] ? rp : 2 * rp)];
        const parts = [[x0, y0, x1 - x0, rp + top - y0], [x0, rp + H - low, x1 - x0, y1 - rp - H + low],
            [x0, rp + top, rp + 4 - x0, H - top - low], [rp + W - 4, rp + top, x1 - rp - W + 4, H - top - low]];
        // With edge reflections off the rim draws nothing: skip it and its cost. A menu draws its
        // own edge and light (gtk4.css.tpl): a second line outside it would be one too many.
        const rimOn = !this.menu && (rims[0]._look?.highlight ?? 1) > 0;
        rims.forEach((g, i) => {
            const [ax, ay, aw, ah] = parts[i];
            if (!rimOn || aw < 1 || ah < 1 || (i === 1 && this._titleOnly)) {
                g.hide();
                g.setSources([]);
                return;
            }
            // Its holder sits on the strip; the pane at the holder's top left.
            const [rx, ry] = [Math.round(frame.x - buf.x - rp) + ax, Math.round(frame.y - buf.y - rp) + ay];
            this._rimHolders[i].set_position(rx, ry);
            this._rimHolders[i].set_size(aw, ah);
            this._rimHolders[i]._box = [rx, ry, aw, ah];
            g.setPart(parts[i]);
            g.setRimEnd(this._titleOnly ? RIM_END * cssScale() : 0);
            g.setSources(sources, moved);
            g.setEdges(edges);
            g.place(rp - ax, rp - ay, W, H, radii, frame.x, frame.y, null, true);
            g.show();
        });
        this._syncHolder();
        // GNOME's own blur shows only behind a Wayland menu that asks: an X11 one has nothing to hold down.
        if (this.menu && !this._x11)
            this._holdNative(true);
    }

    /**
     * Where the window's glass stops at the sides that meet a panel or dock (see GlassPane.setEdges):
     * where GNOME draws the last px of the window itself. null for each other side, and for a title
     * band's bottom, whose glass runs on under the app's own body.
     */
    _glassEnds(frame, buf, edges, scr) {
        const at = i => edges[i] && !scr[i] && !(i === 3 && this._titleOnly);
        if (![0, 1, 2, 3].some(at))
            return null;
        const pic = this._pictureRect(frame, buf);
        const [dx, dy] = [pic.x - buf.x, pic.y - buf.y];
        const [dw, dh] = [pic.width - buf.width, pic.height - buf.height];
        return [frame.x + dx, frame.y + dy, frame.x + frame.width + dx + dw, frame.y + frame.height + dy + dh]
            .map((v, i) => (at(i) ? v : null));
    }

    /**
     * The window is moving or changing size: its glass renders anew every frame, so
     * a kept copy of it would only be one more full-size copy to make each frame (a
     * fifth of a frame on software rendering). Keep none until it has settled.
     */
    _moved() {
        for (const p of this.pane ? [this.pane, ...this.rims] : [])
            p.setKeep(false);
        if (this._settle)
            GLib.source_remove(this._settle);
        this._settle = GLib.timeout_add(GLib.PRIORITY_DEFAULT, SETTLE_MS, () => {
            this._settle = 0;
            for (const p of this.pane ? [this.pane, ...this.rims] : [])
                p.setKeep(this._mayKeep(p));
            // Settled: it hides the windows below again (see covers), and the strips of its
            // rim meet on whole px of the screen (see _place).
            if (!this._dead) {
                this._noteCover(false);
                this.queue();
            }
            return GLib.SOURCE_REMOVE;
        });
    }

    /** Whether a pane may keep its finished glass (see GlassPane.setKeep): not while it reads the screen. */
    _mayKeep(p) {
        return !p._reads;
    }

    /**
     * How the glass follows the windows behind it. A menu may read them from the screen with
     * Smoother glass on (see GlassPane.setReadable), so a video behind it moves at its own rate,
     * not in steps of a twentieth of a second. The window you use follows them as usual, the
     * others slowly (OTHERS_EVERY_US), and hold still under a video.
     *
     * The window you use read them too in 1.9.0, and that was too much: it reads, blurs and
     * draws all of itself again in every frame anything behind it moves, where a menu is small
     * and open for a moment. In the test desktop it took twice the graphics work of a frame
     * with Smoother glass off, and the whole desktop lagged on a real PC.
     */
    _follow(seesWindows) {
        const mine = this.menu || global.display.focus_window === this.win;
        const reads = seesWindows && Boolean(this.menu);
        for (const p of [this.pane, ...this.rims]) {
            p.setSlow(seesWindows && !mine ? OTHERS_EVERY_US : 0);
            if (!!p._readable === reads)
                continue;
            p.setReadable(reads);
            if (!this._settle)
                p.setKeep(this._mayKeep(p));
        }
    }

    /**
     * A menu: the area it asked GNOME to blur (see askedblur.js), or null when it asked for none.
     * Worked out again only when the menu changes size. GTK may set it a frame after the menu
     * first shows: it looks again a few times, a frame apart.
     */
    _askedArea() {
        if (this._x11)
            return this._x11Area();
        const b = this.win.get_buffer_rect(), key = `${b.width}x${b.height}`;
        if (key !== this._askedKey) {
            this._askedKey = key;
            this._askTries = 0;
            this._asked = askedRect(this.actor, k => k.name?.startsWith?.('fedora-glass') || k === this._holder ||
                this._rimHolders.includes(k));
            this.asks = (this.asks ?? 0) + 1;     // read by the QA tools
        }
        if (!this._asked && this._askTries < ASK_TRIES && !this._askLater) {
            this._askTries++;
            this._askLater = GLib.timeout_add(GLib.PRIORITY_DEFAULT, ASK_AGAIN_MS, () => {
                this._askLater = 0;
                this._askedKey = '';
                this.queue();
                return GLib.SOURCE_REMOVE;
            });
        }
        return this._asked;
    }

    /**
     * A GTK 4 app's menu through X11 (see x11menus.js): where the menu lies in its picture, found once
     * for each size it takes, and only for an app that has GTK 4 loaded. GTK may draw it a frame late:
     * it looks again a few times.
     */
    _x11Area() {
        const b = this.win.get_buffer_rect(), key = `${b.width}x${b.height}`;
        if (key !== this._askedKey && !this._finding) {
            if (key !== this._x11Size)
                this._askTries = 0;
            this._x11Size = this._askedKey = key;
            this._asked = null;
            this._finding = true;
            withGtk4(this.win.get_pid(), gtk4 => {
                if (!gtk4 || this._dead) {
                    this._finding = false;
                    return;
                }
                findBody(this.actor, area => {
                    this._finding = false;
                    if (this._dead)
                        return;
                    this._asked = area;
                    this.asks = (this.asks ?? 0) + 1;     // read by the QA tools
                    if (!area && this._askTries++ < ASK_TRIES) {
                        this._askLater ||= GLib.timeout_add(GLib.PRIORITY_DEFAULT, ASK_AGAIN_MS * 4, () => {
                            this._askLater = 0;
                            this._askedKey = '';
                            this.queue();
                            return GLib.SOURCE_REMOVE;
                        });
                    }
                    this.queue();
                });
            });
        }
        return this._asked;
    }

    /**
     * A menu with our lens behind it holds GNOME's own blur down (see holdNative). Not while
     * another window on the screen asks for blur of its own: that one keeps GNOME's blur, and
     * so does this menu then (no lens: GNOME would blur it a second time).
     */
    _holdNative(on) {
        if (on === this._native)
            return;
        this._native = on;
        holdNative(this, on);
    }

    /** Windows below this one are drawn whole, also where it covers them (see NoCull). */
    _keepBelowWhole(on) {
        const has = !!this.actor.get_effect(NO_CULL);
        if (on && !has)
            this.actor.add_effect_with_name(NO_CULL, noCull());
        else if (!on && has)
            this.actor.remove_effect_by_name(NO_CULL);
    }

    // An empty holder would ask for a 0×0 picture: hide it with its pane.
    _syncHolder() {
        if (!this._holder)
            return;
        this._holder.visible = !!this.pane?.visible;
        this._rimHolders.forEach((h, i) => (h.visible = !!this.rims?.[i]?.visible));
    }

    /** keepSolid: the window is closing; its solid backdrop and its cut corners stay for the close animation. */
    destroy(keepSolid = false) {
        if (this._dead)
            return;
        this._dead = true;
        if (this._later)
            global.compositor.get_laters().remove(this._later);
        this._later = 0;
        if (this._askLater)
            GLib.source_remove(this._askLater);
        this._askLater = 0;
        this._holdNative(false);
        this._signals.clear();
        this._tellApp(false);
        try {
            this._keepBelowWhole(false);
        } catch {}   // the window's actor is already gone
        try {
            if (keepSolid)
                this._corners?.leave();
            else
                this._corners?.clear();
        } catch {}   // the window's actor is already gone
        this._corners = null;
        if (keepSolid) {
            this._solidSignals.clear();
            this._solid = this._solidShape = null;
        } else {
            this._hideSolid();
        }
        this._release();
        this.owner.forget(this.actor);
    }
}

export class Windows {
    constructor(cfg) {
        this.cfg = cfg;
        this._glass = new Map();
        this._signals = new Signals();
        this._pending = new Set();    // Signals waiting for a new window's first show
        this._menus = new Map();      // menu and tooltip window actors -> their destroy handler
        this._signals.on(global.display, 'window-created', (_d, win) => {
            // The actor exists once the window is shown for the first time. Only that
            // first time: a handler kept for the window's whole life would pile up,
            // one per window ever opened, until the glass is turned off.
            // A menu is often there already, and must be seen to before it first draws.
            if (MENU_TYPES.has(win.get_window_type()) && win.get_compositor_private()) {
                this._add(win.get_compositor_private());
                return;
            }
            const ids = new Signals();
            const done = () => {
                ids.clear();
                this._pending.delete(ids);
            };
            const shown = () => {
                done();
                this._add(win.get_compositor_private());
            };
            ids.on(win, 'shown', shown);
            ids.on(win, 'unmanaged', done);
            this._pending.add(ids);
            // An X11 window that draws its own frame has had its 'shown' before this handler is
            // there, and up to 1.7.20 it never got glass. Its actor is there too, and comes on the
            // screen when the app has drawn: often a few frames later.
            const actor = win.get_client_type() === Meta.WindowClientType.X11 ? win.get_compositor_private() : null;
            if (actor?.visible)
                shown();
            else if (actor)
                ids.on(actor, 'notify::visible', () => actor.visible && shown());
        });
        global.get_window_actors().forEach(a => this._add(a));
        // The graphics driver threw all pictures away (see followPainting in glass.js), the masks of the cut
        // corners with them: an empty mask would hide the whole window.
        if (GObject.signal_lookup('gl-video-memory-purged', global.stage.constructor.$gtype))
            this._signals.on(global.stage, 'gl-video-memory-purged', () => this._glass.forEach(g => g.cutAnew()));
        // Drawn on the screen, each piece of glass leaves out what the windows above cover
        // (see WindowGlass._paintBox): worked out once a frame.
        this._stack = null;
        this.paintStats = {clipped: 0, skipped: 0};    // read by the QA tools
        // A window moved, raised or closed changes what the windows above it show.
        this._onWindows = win => (win ? this._changed(win) : this.sync());
        windowWatch.current?.listeners.add(this._onWindows);
        this._signals.on(global.display, 'notify::focus-window', () => this.sync());
        // A game or video going full screen pauses the glass of the windows it covers.
        this._signals.on(global.display, 'in-fullscreen-changed', () => this.sync());
        // Glass let go of on another workspace is made again as that workspace comes in.
        this._signals.on(global.workspace_manager, 'active-workspace-changed', () => this.sync());
        // ...and for anything that shows copies of windows (see WindowGlass._whyNot).
        this.previewing = false;
        this._previews = new Set();
        const preview = (key, on) => {
            if (on)
                this._previews.add(key);
            else
                this._previews.delete(key);
            const now = this._previews.size > 0;
            if (now !== this.previewing) {
                this.previewing = now;
                this.sync();
            }
        };
        this._signals.on(Main.overview, 'showing', () => preview('overview', true));
        this._signals.on(Main.overview, 'hidden', () => preview('overview', false));
        if (Main.screenshotUI)
            this._signals.on(Main.screenshotUI, 'notify::visible', () => preview('screenshot', Main.screenshotUI.visible));
        // Alt+Tab with app icons only ("Alt+Tab without window previews", alttab.js) shows
        // no windows: until 1.7.12 each press still built the glass of every hidden window
        // (other workspaces, covered ones) and let it go again 2 s after it closed. Such a
        // switcher counts once it does show an app's windows (Alt+`).
        this._switchers = new Map();    // icon-only switcher -> Signals watching for its previews
        this._signals.on(Main.uiGroup, 'child-added', (_g, c) => {
            if (!(c instanceof SwitcherPopup))
                return;
            if (!(AltTab.AppSwitcherPopup && c instanceof AltTab.AppSwitcherPopup && appSwitcherHidesPreviews()) ||
                c._thumbnails) {
                preview(c, true);
                return;
            }
            const ids = new Signals();
            ids.on(c, 'child-added', (_p, t) => {
                if (t && t === c._thumbnails)
                    preview(c, true);
            });
            this._switchers.set(c, ids);
        });
        this._signals.on(Main.uiGroup, 'child-removed', (_g, c) => {
            this._switchers.get(c)?.clear();
            this._switchers.delete(c);
            preview(c, false);
        });
        const swipe = Main.wm?._workspaceAnimation?._swipeTracker;
        if (swipe) {
            this._signals.on(swipe, 'begin', () => preview('swipe', true));
            this._signals.on(swipe, 'end', () => preview('swipe', false));
        }
        // Started with the overview or the screenshot tool already open (the Glass tile in
        // Quick Settings, which the overview shows too): their 'showing' has been and gone.
        // Up to 1.7.8 the windows on other workspaces, and covered ones, then showed there
        // without glass until the overview was closed and opened again.
        if (Main.overview?.visible)
            preview('overview', true);
        if (Main.screenshotUI?.visible)
            preview('screenshot', true);
    }

    _add(actor) {
        if (!actor || this._glass.has(actor) || !actor.meta_window)
            return;
        // Glass behind an app's menus only where they are see-through (data/gtk/asks.css).
        const menus = !!this.cfg.windows?.menus?.enabled;
        // An X11 app's pop-up: glass only if it is a GTK 4 menu (see x11menus.js), found out on the way.
        if (isX11Popup(actor.meta_window)) {
            if (MENU_TYPES.has(actor.meta_window.get_window_type()))
                this._addMenu(actor);
            if (menus) {
                const g = new WindowGlass(actor, this, true);
                g._x11 = true;
                this._glass.set(actor, g);
                g.sync();
            }
            return;
        }
        if (MENU_TYPES.has(actor.meta_window.get_window_type())) {
            this._addMenu(actor);
            // Only a Wayland app can ask for blur (see askedblur.js); while another window asks for
            // GNOME's blur of its own, menus keep GNOME's (see WindowGlass._holdNative).
            if (menus && actor.meta_window.get_client_type() === Meta.WindowClientType.WAYLAND && !this._othersAsk(actor)) {
                const g = new WindowGlass(actor, this, true);
                this._glass.set(actor, g);
                // Before it is first drawn: its first frame shows our glass, not GNOME's.
                g.sync();
            }
            return;
        }
        this._glass.set(actor, new WindowGlass(actor, this));
    }

    /**
     * Mutter leaves out the parts of a window that a menu above it covers, and the glass
     * under that window was copied with those parts missing: a light window turned paler
     * while one of its menus was open. A menu carrying an effect hides nothing (see NoCull).
     */
    _addMenu(actor) {
        if (this._menus.has(actor))
            return;
        this._menus.set(actor, actor.connect('destroy', () => this._menus.delete(actor)));
        this._cullMenu(actor);
    }

    // Only while the windows have glass.
    _cullMenu(actor) {
        const w = this.cfg.windows;
        const on = !!w?.enabled && !w.allSolid;
        if (on && !actor.get_effect(MENU_NO_CULL))
            actor.add_effect_with_name(MENU_NO_CULL, noCull());
        else if (!on && actor.get_effect(MENU_NO_CULL))
            actor.remove_effect_by_name(MENU_NO_CULL);
    }

    forget(actor) {
        this._glass.delete(actor);
    }

    /** Whether a window other than `menu` asks GNOME for blur of its own (see WindowGlass._holdNative). */
    _othersAsk(menu) {
        const ws = global.workspace_manager.get_active_workspace();
        const others = global.get_window_actors().filter(a => {
            const w = a.meta_window;
            return a !== menu && a.visible && w && !gone(w) && !w.minimized && w.located_on_workspace(ws) &&
                w.get_client_type() === Meta.WindowClientType.WAYLAND && !this._glass.get(a)?.menu;
        });
        return anyAsks(others, k => k.name?.startsWith?.('fedora-glass') || !!k._glass);
    }

    /**
     * The glass of the window under `actor` drew a new picture: a menu of an app over it that
     * reads the screen (Smoother glass) shows it, but isn't redrawn for it by itself, as the
     * copies of windows are not drawn while it reads.
     */
    menusOver(actor) {
        for (const g of this._glass.values()) {
            if (g.menu && g.pane?._reads && g.pane._clones?.has(actor))
                g.pane.queueFull();
        }
    }

    /**
     * Whether this window's glass copies the windows behind it (see WindowGlass._sources). Up to
     * 1.8.0 only the focused window did: the others jumped to the bare wallpaper when you clicked
     * away. Now they all do, slowly (WindowGlass._follow), but not on the lightest glass.
     */
    seesWindows(win) {
        const w = this.cfg.windows;
        if (w?.behind === 'wallpaper')
            return false;
        return global.display.focus_window === win || (w?.othersSee !== false && getQuality() < 2);
    }

    /** The glass of a window actor, if it has any. */
    glassOf(actor) {
        return this._glass.get(actor) ?? null;
    }

    update(cfg) {
        this.cfg = cfg;
        for (const g of this._glass.values())
            g.update(cfg.windows);
        for (const actor of this._menus.keys())
            this._cullMenu(actor);
    }

    sync() {
        for (const g of this._glass.values())
            g.queue();
    }

    /**
     * One window moved, changed size, or was minimized or hidden. Up to 1.5.22 every
     * window's glass then worked out again whether it could be seen and what lay behind
     * it, each asking about every other window: for each step of a drag, with 20 windows
     * open, a few thousand calls into Mutter. Only these can change: the window itself,
     * the focused window (its glass shows the windows behind it), and the windows below
     * that it hid before or hides now (see coveredBy).
     */
    _changed(win) {
        let g = null;
        for (const x of this._glass.values()) {
            if (x.win === win)
                g = x;
        }
        if (!g || g._dead || gone(win)) {
            this.sync();
            return;
        }
        g.queue();
        const focus = global.display.focus_window;
        const was = g.frame;
        g.frame = win.get_frame_rect();
        // The windows that see it: the focused one, and the others it lies under or lay under.
        const near = r => r && [was, g.frame].some(f => f && f.x < r.x + r.width && r.x < f.x + f.width &&
            f.y < r.y + r.height && r.y < f.y + f.height);
        for (const x of this._glass.values()) {
            if (x.win === focus || (x !== g && !x.menu && x.shown && this.seesWindows(x.win) && near(x.frame)))
                x.queue();
        }
        if (g._coverKey)
            this.belowChanged(g, [was, g._coverRect, g.frame], false);
    }

    /** The windows below g's that lie in any of rects look again whether they can be seen. */
    belowChanged(g, rects, now) {
        rects = rects.filter(Boolean);
        if (!rects.length)
            return;
        for (const a of global.get_window_actors()) {
            if (a === g.actor)
                break;     // bottom first: the rest are above it
            const x = this._glass.get(a);
            if (!x || x._dead || gone(x.win))
                continue;
            const f = x.win.get_frame_rect();
            if (!rects.some(r => r.x < f.x + f.width && r.x + r.width > f.x && r.y < f.y + f.height && r.y + r.height > f.y))
                continue;
            if (now)
                x.sync();
            else
                x.queue();
        }
    }

    /**
     * What the opaque glass of the windows above `actor` covers this frame (see
     * WindowGlass.paintCover), or null when it has none. With `pane`: only of the windows
     * that pane copies, which it draws over this one (see GlassPane.setSources).
     */
    coverAbove(actor, pane = null) {
        // Worked out once a screen paint (asking the stage to tell us of every frame is one
        // more thing left behind per frame for GNOME's clean-up, see screenList in glass.js).
        if (this._stack?.at !== paintCount())
            this._stack = null;
        if (!this._stack) {
            const list = global.get_window_actors().map(a => ({actor: a, parent: a.get_parent(), rects: null}));
            this._stack = {at: paintCount(), list, index: new Map(list.map((e, i) => [e.actor, i])), above: new Map()};
        }
        const st = this._stack;
        const i = st.index.get(actor);
        if (i === undefined)
            return null;
        let memo = st.above.get(pane);
        if (!memo)
            st.above.set(pane, memo = new Map());
        let out = memo.get(i);
        if (out)
            return out;
        out = [];
        const parent = st.list[i].parent;
        for (let j = i + 1; j < st.list.length; j++) {
            const e = st.list[j];
            // On the screen a window is drawn where its actor is; in a pane, where its copy is.
            const at = pane ? pane._clones?.get(e.actor) : e.actor;
            if (!at || (!pane && e.parent !== parent))
                continue;
            // A copy the pane has put and shown says where (see GlassPane._syncClones).
            const put = pane ? at._at : null;
            if (!put && !at.visible)
                continue;
            e.rects ??= this._glass.get(e.actor)?.paintCover() ?? [];
            if (!e.rects.length)
                continue;
            const x = put ? put[0] : at.x, y = put ? put[1] : at.y;
            for (const q of e.rects)
                out.push({x: q.x + x, y: q.y + y, width: q.width, height: q.height});
        }
        memo.set(i, out);
        return out;
    }

    destroy() {
        releaseNative();
        this._stack = null;
        windowWatch.current?.listeners.delete(this._onWindows);
        this._signals.clear();
        this._pending.forEach(ids => ids.clear());
        this._pending.clear();
        for (const [actor, id] of this._menus) {
            actor.disconnect(id);
            actor.remove_effect_by_name(MENU_NO_CULL);
        }
        this._menus.clear();
        this._switchers?.forEach(p => p.clear());
        this._switchers?.clear();
        for (const g of [...this._glass.values()])
            g.destroy();
        this._glass.clear();
    }
}
