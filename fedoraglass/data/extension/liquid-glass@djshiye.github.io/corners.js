// The two lower corners of GTK 3 windows, and of apps that draw their body under a title bar from
// our GTK 4 sheet (Slack, VS Code, see windows.js _cornerShadow).
//
// GTK 3 draws a window's shadow, its background and all that lies in it into one picture, and
// cuts none of it to the window's round corners: a list, a text area or a terminal that
// reached the lower edge stuck out of the round glass as two square ears (up to 1.7.20). No
// style sheet can change that, but GNOME can. It draws a window's picture through a mask where
// one is set (its way to show X11's odd-shaped windows), at the price of one more look-up
// per point. The mask here is white but for those two corners. GTK 3's shadow is in
// the same picture and goes with them, so a small piece of the same shadow lies below each.

import Clutter from 'gi://Clutter';
import Cogl from 'gi://Cogl';

import {coglContext} from './glass.js';

/**
 * The room GTK 3 takes around a window for the shadow of our sheet (data/gtk/gtk3.css.tpl), in
 * px: left, top, right, bottom. It takes a blur twice as far as GTK 4 does, so these numbers
 * tell its windows from all others.
 */
export const GTK3_ROOM = [126, 108, 126, 144];

/**
 * That shadow, layer by layer: how far down it lies, its blur (in GTK 3 the sigma itself), its
 * spread, all in px, and its strength for a dark and a light sheet. For a focused window, and for the
 * others. tests/test_gtk3_windows.py compares both with the sheet.
 */
export const SHADOWS = {
    focused: [{down: 0, blur: 0, spread: 1, dark: 0.3, light: 0.3}, {down: 18, blur: 44, spread: 2, dark: 0.34, light: 0.22},
        {down: 4, blur: 12, spread: 0, dark: 0.36, light: 0.16}],
    other: [{down: 0, blur: 0, spread: 1, dark: 0.22, light: 0.22}, {down: 8, blur: 24, spread: 2, dark: 0.36, light: 0.16}],
    // An app that draws its title bar from our GTK 4 sheet and its body itself (Slack, VS Code, see
    // windows.js 'title'): the sheet's window shadow (data/gtk/gtk4.css.tpl, window.csd), where a CSS
    // blur of 48 px is a sigma of 24. tests/test_gtk3_windows.py compares it with the sheet.
    gtk4: [{down: 0, blur: 0, spread: 1, dark: 0.3, light: 0.3}, {down: 18, blur: 24, spread: 4, dark: 0.34, light: 0.22},
        {down: 4, blur: 6, spread: 0, dark: 0.36, light: 0.16}],
    gtk4Other: [{down: 0, blur: 0, spread: 1, dark: 0.22, light: 0.22}, {down: 8, blur: 14, spread: 2, dark: 0.36, light: 0.16}],
};

// Around the window's edge the mask still hides GTK 3's picture for one point of the screen, where half a
// point of what lies in the window may show (at 125 %), and gives it back over the next two.
const HOLD = 1, BACK = 2;

const unit = v => Math.min(1, Math.max(0, v));
// The part of a blur of sigma 1 that lies below z, and how much of it lies at z.
const below = z => 1 / (1 + Math.exp(-1.7 * z));
const bell = z => Math.exp(-z * z / 2) / Math.sqrt(2 * Math.PI);

/** Whether a window is one of GTK 3's with our sheet. frame, buffer: its rects; k: their px per px of a sheet. */
export function isGtk3(frame, buffer, k = 1) {
    const [left, top, right, bottom] = GTK3_ROOM.map(v => v * k);
    return frame.x - buffer.x === left && frame.y - buffer.y === top &&
        buffer.width - frame.width === left + right && buffer.height - frame.height === top + bottom;
}

/**
 * How dark one layer of the shadow is at the points us by vs (px in from the side of the window
 * and up from its lower edge), row by row: a blurred corner of radius r. scale: points per px.
 */
function layer(us, vs, r, scale, {down, blur, spread}) {
    const out = new Float64Array(us.length * vs.length), R = r + spread;
    // How far inside the round corner a point lies, in px.
    const inside = (a, b) => (a < R && b < R ? R - Math.hypot(R - a, R - b) : Math.min(a, b));
    if (!blur) {
        vs.forEach((v, j) => us.forEach((u, i) => {
            out[j * us.length + i] = unit(inside(u + spread, v + down + spread) * scale + 0.5);
        }));
        return out;
    }
    // A square corner, less the blur of what the round one leaves out of it, px by px.
    const cells = Array.from({length: Math.ceil(R)}, (_, i) => i + 0.5);
    const gone = cells.map(a => cells.map(b => 1 - unit(inside(a, b) + 0.5)));
    const near = (list, from) => list.map(u => cells.map(a => bell((u + from - a) / blur) / blur));
    const across = near(us, spread), up = near(vs, down + spread);
    const dot = (a, b) => a.reduce((sum, v, i) => sum + v * b[i], 0);
    vs.forEach((v, j) => {
        const row = gone.map(g => dot(g, up[j]));
        us.forEach((u, i) => {
            out[j * us.length + i] = below((u + spread) / blur) * below((v + down + spread) / blur) - dot(row, across[i]);
        });
    });
    return out;
}

// Corners worked out so far: the same few for every window, and for every size of one.
const done = new Map();

/**
 * One corner: n by n points from (x0, y0) on. side, bottom: where the window's side and its
 * lower edge lie, in points; r: the radius in px; scale: points per px; dir: 1 for the left corner,
 * -1 for the right one. mask: 255 where GTK 3's picture is drawn; shade: the shadow (0 to 255)
 * where it isn't.
 */
export function corner(x0, y0, n, side, bottom, r, scale, dir, dark, focused) {
    const key = [n, side - x0, bottom - y0, r, scale, dir, dark, focused].join();
    if (done.has(key))
        return done.get(key);
    const index = Array.from({length: n}, (_, i) => i);
    const us = index.map(i => (x0 + i + 0.5 - side) * dir), vs = index.map(j => bottom - (y0 + j + 0.5));
    const q = r * scale;
    // focused: true or false for GTK 3's shadow, or the name of a set in SHADOWS.
    const set = typeof focused === 'string' ? SHADOWS[focused] ?? [] : SHADOWS[focused ? 'focused' : 'other'];
    const layers = set.map(l =>
        [layer(us.map(u => u / scale), vs.map(v => v / scale), r, scale, l), l[dark ? 'dark' : 'light']]);
    const mask = new Uint8Array(n * n), shade = new Uint8Array(n * n);
    for (let j = 0; j < n; j++) {
        for (let i = 0; i < n; i++) {
            const u = us[i], v = vs[j], at = j * n + i;
            let cut = u < q && v < q ? 1 - unit(q - Math.hypot(q - u, q - v) + 0.5) : 0;
            const out = -Math.min(u, v);      // beyond the window's edge
            if (out > 0)
                cut *= (1 - unit((out - HOLD) / BACK)) * unit((q - Math.max(u, v)) / BACK);
            mask[at] = Math.round(255 * (1 - cut));
            const light = layers.reduce((left, [part, strength]) => left * (1 - strength * part[at]), 1);
            shade[at] = Math.round(255 * cut * (1 - light));
        }
    }
    if (done.size >= 32)
        done.clear();
    done.set(key, {mask, shade});
    return done.get(key);
}

// A mask is as big as the window's picture, up to a few MB, and Cogl frees a texture only when GJS
// collects it: one for every step of a resize would pile up to hundreds of MB. So a window keeps one sheet of
// white, bigger than it needs in steps of this many points, and its mask is a piece of that.
const STEP = 512;
// The sheet is filled in strips of this many rows.
const ROWS = 64;

// GNOME draws the part of a picture that the app calls opaque (Electron calls its whole page so) in a way
// that skips the mask, as long as the window is drawn at full strength. One step below that, 254 of 255 (a
// change of less than one shade, which no eye sees), every point of it goes through the mask. The price:
// GNOME no longer leaves out what lies right under that window when it draws a frame.
const NEARLY = 254;

// GNOME's type for the actor that draws a window's picture (MetaSurfaceActorWayland, ...X11). GJS knows
// it by name only: it is not in GNOME's public list of types.
const typeName = a => a.constructor?.$gtype?.name ?? a.constructor?.name ?? '';

/** The actor that draws a window's picture (GNOME's surface actor), below its window actor. */
function surfaceOf(actor) {
    for (const child of actor.get_children?.() ?? []) {
        if (child.name === 'fedora-glass-corner')
            continue;
        if (/^(unknown_)?MetaSurfaceActor/.test(typeName(child)))
            return child;
        const deeper = surfaceOf(child);
        if (deeper)
            return deeper;
    }
    return null;
}

// GNOME would not do it once (some later version may have no masks): then every window keeps its square
// corners, up to the next login. An error here must not reach the glass, which stops after three (see safety.js).
let refused = false;

export class RoundCorners {
    /** actor: the window's; changed: called when GNOME has taken the mask off (see _watch). */
    constructor(actor, changed) {
        this._actor = actor;
        this._changed = changed;
        this._picture = null;    // the window's picture, once a mask of ours was on it
        this._signal = 0;
        this._on = false;        // our mask is on it now
        this._asking = false;
        this._key = '';
        this._sheet = null;      // {tex, w, h, cuts}, cuts: [x, y, n] of the two corners drawn on it
        this._shades = [];       // the two pieces of shadow, left and right
        this._nearly = null;     // the surface actor we drew at NEARLY, and its strength before
    }

    /**
     * Cut them. frame, buffer: the window's rects; at: where GNOME draws its picture (glass.js, pictureRect);
     * r: its radius in px of a sheet, and k: the rects' px per one of those; dark, focused: which shadow it has.
     */
    cut(frame, buffer, at, r, k, dark, focused) {
        try {
            if (!refused) {
                this._cut(frame, buffer, at, r, k, dark, focused);
                return;
            }
        } catch (e) {
            refused = true;
            console.warn(`Fedora Glass: GTK 3 windows keep their square lower corners: ${e}`);
        }
        this.clear();
    }

    _cut(frame, buffer, at, r, k, dark, focused) {
        const picture = this._actor.get_texture();
        const least = 2 * (r + HOLD + BACK) * k;      // narrower than this, the two would meet
        if (!picture || r <= 0 || frame.width < least || frame.height < least) {
            this.clear();
            return;
        }
        if (picture !== this._picture) {
            this.clear();
            this._watch(picture);
        }
        this._settle();
        const points = this._actor.get_resource_scale();
        // The picture's own size too: an app may draw it anew at another scale, in a buffer of the same size.
        const tex = this._picture.get_texture?.();
        const key = [buffer.width, buffer.height, tex?.get_width?.(), tex?.get_height?.(), at.width, at.height, r, k,
            points, dark, focused].join();
        if (key !== this._key) {
            this._make(frame, buffer, at, r, k, points, dark, focused);
            this._key = key;
        }
        const [dx, dy] = [at.x - buffer.x, at.y - buffer.y];
        this._shades.forEach((s, i) => {
            // Lowest of all, below the glass: only what lies outside the round corner shows.
            if (this._actor.get_child_at_index(i) !== s)
                this._actor.set_child_at_index(s, i);
            if (s.translation_x !== dx || s.translation_y !== dy)
                s.set_translation(dx, dy, 0);
        });
    }

    // GNOME takes a mask off by itself when the picture's size changes, and it notes a new size only
    // once somebody asks for it: ask before a new mask goes on, or it would go with the old one.
    _watch(picture) {
        this._picture = picture;
        this._signal = picture.connect('size-changed', () => {
            this._on = false;
            this._key = '';
            if (!this._asking)
                this._changed();
        });
    }

    _settle() {
        this._asking = true;
        try {
            this._picture.get_preferred_size();
        } finally {
            this._asking = false;
        }
    }

    _make(frame, buffer, at, r, k, points, dark, focused) {
        const A8 = Cogl.PixelFormat.A_8, ctx = coglContext();
        // The picture's own size: an app may draw at the screen's fractional scale (Electron at
        // 125 % draws 1.25 points a px) where GNOME's resource scale says 2.
        const tex = this._picture.get_texture?.();
        const W = tex?.get_width?.() || Math.round(buffer.width * points), H = tex?.get_height?.() || Math.round(buffer.height * points);
        const kx = W / buffer.width, ky = H / buffer.height;
        points = kx;
        const left = (frame.x - buffer.x) * kx, right = left + frame.width * kx;
        const bottom = (frame.y - buffer.y + frame.height) * ky;
        const m = HOLD + BACK + 1, n = Math.ceil(r * k * points) + m + 1, y0 = Math.ceil(bottom) + m - n;
        const cuts = [[Math.floor(left) - m, left, 1], [Math.ceil(right) + m - n, right, -1]].map(([x0, side, dir]) =>
            [x0, y0, n, corner(x0, y0, n, side, bottom, r, k * points, dir, dark, focused)]);
        let sheet = this._sheet;
        const put = (x, y, w, h, bytes) => sheet.tex.set_region(0, 0, x, y, w, h, w, h, A8, w, bytes);
        if (sheet?.w >= W && sheet.h >= H) {
            sheet.cuts.forEach(([x, y, was]) => put(x, y, was, was, new Uint8Array(was * was).fill(255)));
        } else {
            const [w, h] = [W, H].map(v => Math.ceil(v / STEP) * STEP);
            sheet = this._sheet = {tex: Cogl.Texture2D.new_with_format(ctx, w, h, A8), w, h, cuts: []};
            const white = new Uint8Array(w * ROWS).fill(255);
            for (let y = 0; y < h; y += ROWS)
                put(0, y, w, ROWS, white);
        }
        sheet.cuts = cuts;
        cuts.forEach(([x, y, , bytes], i) => {
            put(x, y, n, n, bytes.mask);
            const s = this._shade(i);
            if (s._bytes !== bytes) {
                // A picture of strength alone is black.
                const tex = Cogl.Texture2D.new_from_data(ctx, n, n, A8, n, bytes.shade);
                s.set_content(Clutter.TextureContent.new_from_texture(tex, null));
                s._bytes = bytes;
            }
            // Where those points of the picture end up (see pictureRect).
            s.set_position(x / W * at.width, y / H * at.height);
            s.set_size(n / W * at.width, n / H * at.height);
        });
        this._picture.set_mask_texture(Cogl.SubTexture.new(ctx, sheet.tex, 0, 0, W, H));
        this._on = true;
        this._drawNearly();
    }

    _drawNearly() {
        const surface = surfaceOf(this._actor);
        if (!surface || surface === this._nearly?.actor)
            return;
        this._fullAgain();
        this._nearly = {actor: surface, was: surface.opacity};
        if (surface.opacity === 255)
            surface.opacity = NEARLY;
    }

    _fullAgain() {
        const {actor, was} = this._nearly ?? {};
        this._nearly = null;
        try {
            if (actor && actor.opacity === NEARLY)
                actor.opacity = was;
        } catch {}   // gone with the window
    }

    _shade(i) {
        if (!this._shades[i]) {
            const s = new Clutter.Actor({name: 'fedora-glass-corner', reactive: false});
            // It goes with the window's actor.
            s.connect('destroy', () => (this._shades = this._shades.filter(x => x !== s)));
            this._actor.insert_child_at_index(s, i);
            this._shades[i] = s;
        }
        return this._shades[i];
    }

    /** Their pictures are lost: the next cut makes new ones. */
    drop() {
        this._sheet = null;
        this._key = '';
        this._shades.forEach(s => (s._bytes = null));
    }

    /** The window as it was. */
    clear() {
        const picture = this._picture;
        try {
            if (picture)
                this._settle();        // off already, if its size has changed
        } catch {}   // gone with the window
        const on = this._on;
        this._fullAgain();
        this._forget();
        this._shades.slice().forEach(s => s.destroy());
        this._shades = [];
        if (!picture || !on)
            return;
        // No mask at all can't be had from here (GNOME refuses a null), so one white point: it hides
        // nothing, and goes with the next change of the window's size.
        try {
            const white = new Uint8Array([255]);
            picture.set_mask_texture(Cogl.Texture2D.new_from_data(coglContext(), 1, 1, Cogl.PixelFormat.A_8, 1, white));
        } catch {}   // gone with the window
    }

    /** The window is closing: they stay as they are, for the close animation. */
    leave() {
        this._nearly = null;
        this._forget();
        this._shades = [];
    }

    _forget() {
        this._picture?.disconnect(this._signal);
        this._picture = this._sheet = null;
        this._signal = 0;
        this._on = false;
        this._key = '';
    }
}
