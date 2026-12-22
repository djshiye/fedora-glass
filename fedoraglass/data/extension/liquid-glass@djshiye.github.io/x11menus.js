// Menus of GTK 4 apps that run through X11.
//
// Our see-through menus (data/gtk/asks.css) ask GNOME for blur, and only a Wayland app can ask. A
// GTK 4 app forced through X11 (GDK_BACKEND=x11) reads the same style sheet, can't ask, and showed its
// menus at 62 % over a sharp page: unreadable. Its menus are windows of their own, mostly without a
// type, and each one's picture holds the menu and its shadow. So: a pop-up of an X11 app that has
// GTK 4 loaded gets our lens like a menu that asks, on the part of its picture that is the menu, which
// is found once from that picture (see body). Every other X11 pop-up (Electron, Qt, Steam, Java) keeps
// what it draws: those are solid.

import Gio from 'gi://Gio';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';

/** The types an X11 app's pop-ups come with. GTK 4 gives its menus none (an override-redirect window). */
const POPUP_TYPES = new Set([Meta.WindowType.OVERRIDE_OTHER, Meta.WindowType.POPUP_MENU, Meta.WindowType.DROPDOWN_MENU,
    Meta.WindowType.COMBO, Meta.WindowType.TOOLTIP]);

/** Whether `win` is an X11 app's pop-up, one that may be a GTK 4 menu. */
export function isX11Popup(win) {
    return win.get_client_type?.() === Meta.WindowClientType.X11 && POPUP_TYPES.has(win.get_window_type()) &&
        !win.decorated;
}

// pid -> true or false, once known; a list of callbacks while its memory map is being read.
const gtk4 = new Map();

/**
 * Calls back with whether the process `pid` has GTK 4 loaded: its map of loaded libraries
 * (/proc/PID/maps, readable for the user's own processes) names libgtk-4. Read once per process, and
 * not on the drawing thread's time: the file can hold a few hundred kB.
 */
export function withGtk4(pid, done) {
    const known = gtk4.get(pid);
    if (known === true || known === false) {
        done(known);
        return;
    }
    if (known) {
        known.push(done);
        return;
    }
    gtk4.set(pid, [done]);
    const answer = has => {
        const waiting = gtk4.get(pid);
        // A process gone or a pid used anew: forget it, so the next one is read again.
        if (gtk4.size > 64)
            gtk4.clear();
        gtk4.set(pid, has);
        (Array.isArray(waiting) ? waiting : []).forEach(f => {
            try {
                f(has);
            } catch (e) {
                console.warn(`Fedora Glass: ${e}`);
            }
        });
    };
    if (!(pid > 0)) {
        answer(false);
        return;
    }
    try {
        Gio.File.new_for_path(`/proc/${pid}/maps`).load_contents_async(null, (file, res) => {
            try {
                const [, bytes] = file.load_contents_finish(res);
                answer(new TextDecoder().decode(bytes).includes('/libgtk-4.so'));
            } catch {
                answer(false);
            }
        });
    } catch {
        answer(false);
    }
}

/**
 * The bounds of the opaque middle in one line of alphas: from the middle outwards, as long as a point is
 * at least `floor`. Two points below it in a row end it (one may be a gap between letters).
 */
export function spanOf(alphas, floor) {
    const mid = alphas.length >> 1;
    let lo = mid, hi = mid;
    for (let i = mid; i >= 0; i--) {
        if (alphas[i] >= floor)
            lo = i;
        else if (i === 0 || alphas[i - 1] < floor)
            break;
    }
    for (let i = mid; i < alphas.length; i++) {
        if (alphas[i] >= floor)
            hi = i;
        else if (i === alphas.length - 1 || alphas[i + 1] < floor)
            break;
    }
    return [lo, hi + 1];
}

/**
 * Where the menu is in a picture of `w` by `h` points (alpha of point i at alphas(i)): a rect in those
 * points, or null when there is no see-through menu in it (a solid one needs no glass).
 * The menu is the see-through fill in the middle (62 %); its shadow and ring outside are fainter.
 * A text field or a button can fill the middle line of a pop-up, and its arrow sticks out of one side:
 * so the fill is the strength most points in the middle of the picture have (letters, lines, a field
 * and the sheen lie on it; GTK paints the fill flat), and each edge is where most of three lines
 * across the menu end (the arrow carries one of them further).
 */
export function bodyIn(alphaAt, w, h) {
    if (w < 8 || h < 8)
        return null;
    const rowAt = y => Array.from({length: w}, (_, x) => alphaAt(x, y));
    const colAt = x => Array.from({length: h}, (_, y) => alphaAt(x, y));
    const step = Math.max(1, Math.round(Math.min(w, h) / 120));
    const count = new Map();
    let seen = 0;
    for (let y = h >> 2; y < h - (h >> 2); y += step) {
        for (let x = w >> 2; x < w - (w >> 2); x += step) {
            const a = alphaAt(x, y);
            seen++;
            if (a >= 24 && a <= 240)
                count.set(a, (count.get(a) ?? 0) + 1);
        }
    }
    let fill = 0, most = 0;
    for (const [a, n] of count) {
        if (n > most)
            [fill, most] = [a, n];
    }
    // Not one strength over a fifth of the middle: no flat see-through fill (solid, or not drawn yet).
    if (!fill || most < seen / 5)
        return null;
    const floor = fill * 0.88;
    const mid = (a, b, c) => [a, b, c].sort((p, q) => p - q)[1];
    const [rx0, rx1] = spanOf(rowAt(h >> 1), floor);
    if (rx1 - rx0 < 8)
        return null;
    const cols = [0.25, 0.5, 0.75].map(f => spanOf(colAt(Math.round(rx0 + (rx1 - 1 - rx0) * f)), floor));
    const y0 = mid(...cols.map(c => c[0])), y1 = mid(...cols.map(c => c[1]));
    if (y1 - y0 < 8)
        return null;
    const rows = [0.25, 0.5, 0.75].map(f => spanOf(rowAt(Math.round(y0 + (y1 - 1 - y0) * f)), floor));
    const x0 = mid(...rows.map(r => r[0])), x1 = mid(...rows.map(r => r[1]));
    if (x1 - x0 < 8)
        return null;
    return {x: x0, y: y0, width: x1 - x0, height: y1 - y0};
}

/**
 * Calls back with where the menu lies in the X11 pop-up `actor`, in px of the screen from its buffer's
 * corner (as askedblur.js gives the area a Wayland menu asks for), or null.
 */
export function findBody(actor, done) {
    // GNOME 51 keeps a picture as planes (Meta.MultiTexture); an X11 window's has one, in RGBA.
    let tex = actor.get_texture?.()?.get_texture?.();
    if (tex && typeof tex.get_plane === 'function')
        tex = tex.get_n_planes() === 1 ? tex.get_plane(0) : null;
    const buffer = actor.meta_window?.get_buffer_rect();
    if (!tex || !buffer?.width) {
        done(null);
        return;
    }
    try {
        // GNOME's screenshot code hands the picture's points back (and writes a PNG we don't keep).
        const stream = Gio.MemoryOutputStream.new_resizable();
        Shell.Screenshot.composite_to_stream(tex, 0, 0, -1, -1, 1, null, 0, 0, 1, stream, (_o, res) => {
            let found = null;
            try {
                const pixbuf = Shell.Screenshot.composite_to_stream_finish(res);
                stream.close(null);
                if (pixbuf?.get_has_alpha()) {
                    const px = pixbuf.read_pixel_bytes().toArray(), stride = pixbuf.get_rowstride();
                    const pw = pixbuf.get_width(), ph = pixbuf.get_height();
                    const r = bodyIn((x, y) => px[y * stride + x * 4 + 3], pw, ph);
                    const kx = buffer.width / pw, ky = buffer.height / ph;
                    found = r && {x: r.x * kx, y: r.y * ky, width: r.width * kx, height: r.height * ky};
                }
            } catch (e) {
                console.warn(`Fedora Glass: an X11 menu keeps no glass: ${e}`);
            }
            done(found);
        });
    } catch (e) {
        console.warn(`Fedora Glass: an X11 menu keeps no glass: ${e}`);
        done(null);
    }
}
