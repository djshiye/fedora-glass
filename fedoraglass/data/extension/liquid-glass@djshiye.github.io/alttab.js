// Alt+Tab without window previews: the switcher stays a row of app icons. Picking
// an app brings it forward as a whole, and the list of an app's windows (the
// thumbnails that open after a short pause, or with the arrow keys) never opens.
// Alt+` (switch between the windows of one app) works as before.
//
// Same as the separate "Alt-Tab: No Window Previews" extension
// (alttab-no-previews@local), which this replaces: on Apply the app switches that
// one off, and Restore switches it back on.
//
// GNOME's AppSwitcherPopup is made anew on each Alt+Tab, so its prototype is the
// only place to change it. Another extension may change the same methods after us
// and put ours back when it stops, after we stopped. So our versions stay harmless
// when left behind: switched off, they only call the method they replaced.

import * as AltTab from 'resource:///org/gnome/shell/ui/altTab.js';

let ours = null;    // {select, timeout, was: {select, timeout}} while ours are in place
let on = false;     // whether a left-behind copy of ours still hides the previews

function install() {
    const proto = AltTab.AppSwitcherPopup?.prototype;
    if (ours || typeof proto?._select !== 'function' || typeof proto._timeoutPopupThumbnails !== 'function')
        return false;
    const was = {select: proto._select, timeout: proto._timeoutPopupThumbnails};
    const select = function (app, window, forceAppFocus) {
        // Always the app, never one of its windows.
        return on ? was.select.call(this, app, null, true) : was.select.call(this, app, window, forceAppFocus);
    };
    const timeout = function (...args) {
        if (!on)
            return was.timeout.apply(this, args);
        // The pause timer never builds the preview list.
        this._thumbnailTimeoutId = 0;
        this._thumbnailsFocused = false;
        return undefined;
    };
    proto._select = select;
    proto._timeoutPopupThumbnails = timeout;
    ours = {select, timeout, was};
    return true;
}

function uninstall() {
    on = false;
    if (!ours)
        return;
    const proto = AltTab.AppSwitcherPopup.prototype;
    // Only where ours are still on top: over another extension's, theirs stay, and
    // ours under them now only pass the call on.
    if (proto._select === ours.select)
        proto._select = ours.was.select;
    if (proto._timeoutPopupThumbnails === ours.timeout)
        proto._timeoutPopupThumbnails = ours.was.timeout;
    ours = null;
}

export class AltTabApps {
    constructor(cfg) {
        this.update(cfg);
    }

    update(cfg) {
        if (cfg.desktop?.altTabApps) {
            if (ours || install())
                on = true;
            else
                console.warn('Fedora Glass: this GNOME\'s Alt+Tab is not the one we know; it keeps its window previews');
        } else {
            uninstall();
        }
    }

    destroy() {
        uninstall();
    }
}

// For the tests.
export function _state() {
    return {installed: Boolean(ours), on};
}
