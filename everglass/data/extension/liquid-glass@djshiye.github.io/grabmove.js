// A window that really moves or resizes, not only one that is held.
//
// Mutter starts a window move ("grab op") as soon as a button goes down on a title
// bar, and Dash to Panel (like GNOME's own top bar) starts one when you press an
// empty part of the taskbar above a maximized window. That window may never move:
// a maximized window only comes loose when it is pulled up or down, so a press
// dragged sideways along the taskbar holds it for the whole drag. The glass used to
// switch to its lighter "something moves" look on every such press and back just
// after letting go, so the taskbar's edge flickered while you dragged along it.
// Here the glass hears that a window moves only once it really does.
//
// Mutter's "grab-op-end" does not always come (the speed log once held a "move" of 72,491
// frames), so a move also ends when its window is gone, when a new grab begins, and when
// nothing has moved for a few seconds. It starts again with the window's next step.
//
// Public API:
//   new GrabMove(display, changed)   changed(true) once the grabbed window moves or
//                                    resizes, changed(false) when that move is over
//   grabMove.destroy()               stop listening (changed is not called again)

import GLib from 'gi://GLib';

const MOVES = ['position-changed', 'size-changed'];
// A move that has not taken a step for this long is over (checked this often, so it
// may take up to twice as long to notice).
const IDLE_MS = 5000;

export class GrabMove {
    constructor(display, changed) {
        this._display = display;
        this._changed = changed;
        this._window = null;
        this._ids = [];
        this._timer = 0;
        this._movedAt = 0;
        this.on = false;
        this._displayIds = [
            display.connect('grab-op-begin', (_d, window) => this._begin(window)),
            display.connect('grab-op-end', () => this._end()),
        ];
    }

    _begin(window) {
        this._end();    // a new grab: the one before is over, told or not
        if (typeof window?.connect !== 'function') {
            this._moved();    // nothing to watch: count it as a move, as before
            return;
        }
        this._window = window;
        this._ids = MOVES.map(s => window.connect(s, () => this._moved()));
        // Closed: nothing more to wait for.
        this._ids.push(window.connect('unmanaged', () => this._end()));
    }

    _moved() {
        this._movedAt = GLib.get_monotonic_time();
        if (this.on)
            return;
        this._set(true);
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, IDLE_MS, () => {
            if (GLib.get_monotonic_time() - this._movedAt < IDLE_MS * 1000)
                return GLib.SOURCE_CONTINUE;
            this._timer = 0;
            this._set(false);
            return GLib.SOURCE_REMOVE;
        });
    }

    _stopTimer() {
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = 0;
    }

    _end() {
        this._unwatch();
        this._stopTimer();
        if (this.on)
            this._set(false);
    }

    _set(on) {
        this.on = on;
        this._changed(on);
    }

    _unwatch() {
        for (const id of this._ids) {
            try {
                this._window.disconnect(id);
            } catch {}   // the window is already gone
        }
        this._ids = [];
        this._window = null;
    }

    destroy() {
        this._unwatch();
        this._stopTimer();
        for (const id of this._displayIds)
            this._display.disconnect(id);
        this._displayIds = [];
        this.on = false;
    }
}
