// Whether glass lies behind the Fedora Glass app's own window, said where the app can see it.
//
// The app draws itself see-through only while this says so: after an update the old extension
// runs until the next log out, and the glass can be paused, off or in safe mode. With nothing
// behind it the app would be see-through with nothing blurred.
//
// ~/.cache/liquid-glass/own-window.json ({"version": 1, "pid": <the app's>, "glass": true|false}),
// next to paused.json (pausestate.js), only this user can read it. Written only on a change.

import GLib from 'gi://GLib';

export const OWN_STATE = 'own-window.json';

const glassed = new Map();    // window glass of the app that has its glass -> the app's pid
let said = null;              // the pid the file says has glass, null for none

/** One of the app's windows (by its WindowGlass `key`) got its glass (on) or lost it for good. */
export function ownWindowGlass(key, pid, on) {
    if (on)
        glassed.set(key, pid);
    else
        glassed.delete(key);
    const glass = [...glassed.values()].includes(pid);
    if (glass === (said === pid))
        return;
    try {
        const dir = GLib.build_filenamev([GLib.get_user_cache_dir(), 'liquid-glass']);
        GLib.mkdir_with_parents(dir, 0o700);
        GLib.file_set_contents_full(GLib.build_filenamev([dir, OWN_STATE]),
            new TextEncoder().encode(JSON.stringify({version: 1, pid, glass})),
            GLib.FileSetContentsFlags.CONSISTENT, 0o600);
        said = glass ? pid : null;
    } catch (e) {
        console.warn(`Fedora Glass: could not say the app has glass: ${e}`);
    }
}
