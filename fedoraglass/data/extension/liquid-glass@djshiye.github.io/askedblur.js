// Menus inside apps that ask GNOME for blur behind them.
//
// GNOME 51 lets an app ask for blur behind part of a window (ext-background-effect-v1), and
// GTK 4 asks for it for a pop-up whose style gives it `backdrop-filter: blur()`. Fedora
// Glass's GTK 4 sheet does that for menus, drop-down lists and tooltips (data/gtk/asks.css),
// so those are see-through exactly where they asked. The windows' glass (windows.js) puts the
// desktop's lens behind that area, and while it does, GNOME's own blur is turned down to a plain
// copy, or it would blur the lens a second time. When our glass isn't running, GNOME's blur
// shows there by itself: the menus stay readable either way.
//
// Apps that don't ask (Electron, Qt, X11, GTK 3, older GTK 4 in a sandbox) never get glass from
// here: their menus are solid and stay as they are.

// Very wide for a moment: see askedRect.
const PROBE = 2000;

/** Whether this GNOME knows the request at all. */
export function canAsk() {
    return typeof global.compositor?.get_background_blur_params === 'function' &&
        typeof global.compositor?.set_background_blur_params === 'function';
}

/**
 * The area a window asked GNOME to blur, in its actor's px, or null. GNOME has no call for it,
 * but it widens the paint volume of the surface that asked by twice the blur's strength round
 * that area: with a very wide strength for a moment, the area can be read back from it. A
 * later GNOME that works this out another way only means no lens: GNOME's blur shows instead.
 * skip(child): actors of our own inside the window's actor, left out.
 */
export function askedRect(actor, skip = () => false) {
    if (!canAsk() || !actor)
        return null;
    const c = global.compositor;
    const old = c.get_background_blur_params();
    let out = null;
    c.set_background_blur_params(PROBE, 1, 0);
    try {
        const visit = (a, ox, oy) => {
            for (const k of a.get_children()) {
                if (out)
                    return;
                if (!skip(k))
                    visit(k, ox + k.x, oy + k.y);
            }
            if (out)
                return;
            const pv = a.get_paint_volume?.();
            if (!pv)
                return;
            const o = pv.get_origin(), w = pv.get_width(), h = pv.get_height();
            if (w >= 4 * PROBE && h >= 4 * PROBE)
                out = {x: ox + o.x + 2 * PROBE, y: oy + o.y + 2 * PROBE, width: w - 4 * PROBE, height: h - 4 * PROBE};
        };
        visit(actor, 0, 0);
    } finally {
        c.set_background_blur_params(...old);
    }
    return out && out.width >= 1 && out.height >= 1 ? out : null;
}

/** Whether any of these window actors asks for blur (another app's own blurred window). */
export function anyAsks(actors, skip) {
    return actors.some(a => askedRect(a, skip) !== null);
}

// Who holds GNOME's blur down now, and its strength from before.
const holders = new Set();
let before = null;

/**
 * who: an object that has our lens behind a menu (on) or no longer (off). GNOME's blur is one
 * setting for the whole desktop: it goes down to a plain copy while anyone holds it, and back
 * to what it was when the last one lets go.
 */
export function holdNative(who, on) {
    if (!canAsk())
        return;
    const had = holders.size > 0;
    if (on)
        holders.add(who);
    else
        holders.delete(who);
    const c = global.compositor;
    if (!had && holders.size) {
        before = c.get_background_blur_params();
        c.set_background_blur_params(0, 1, 0);
    } else if (had && !holders.size && before) {
        c.set_background_blur_params(...before);
        before = null;
    }
}

/** Everybody lets go (the glass is turned off): GNOME's blur as it was. */
export function releaseNative() {
    if (!holders.size)
        return;
    holders.clear();
    if (before && canAsk())
        global.compositor.set_background_blur_params(...before);
    before = null;
}

/** For the QA tools and the unit tests: how many hold it now. */
export function nativeHeld() {
    return holders.size;
}
