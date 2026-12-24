// Alt+Tab without window previews (alttab.js) and the mouse wheel. GNOME's wheel over the
// app switcher (AppSwitcherPopup._scrollHandler, altTab.js, the same in 50.0 and 51.0)
// steps into the windows of an app that has more than one: _select(app, 0) going down,
// _select(app, last window) going up. Ours turns those into the app itself, so the
// selection stayed on that app: the wheel could never pass an app with two windows.
// The AppSwitcherPopup stand-in follows GNOME Shell's js/ui/altTab.js (GPL-2.0-or-later, see
// THIRD-PARTY-NOTICES.md).
import assert from 'node:assert/strict';
import {test, beforeEach} from 'node:test';

const UP = 0, DOWN = 1;     // Clutter.ScrollDirection

// GNOME 50/51's AppSwitcherPopup, as far as the wheel goes (SwitcherPopup's _next and
// _previous, AppSwitcherPopup's _scrollHandler and _select).
class AppSwitcherPopup {
    constructor() {
        this._items = [{cachedWindows: ['term-1', 'term-2']}, {cachedWindows: ['files-1', 'files-2']},
            {cachedWindows: ['web-1']}, {cachedWindows: ['mail-1']}];
        this._selectedIndex = 0;
        this._currentWindow = -1;
        this._thumbnails = null;
        this._thumbnailsFocused = false;
        this._thumbnailTimeoutId = 0;
    }

    _next() {
        return (this._selectedIndex + 1) % this._items.length;
    }

    _previous() {
        return (this._selectedIndex - 1 + this._items.length) % this._items.length;
    }

    _nextWindow() {
        if (this._currentWindow === -1)
            this._currentWindow = 0;
        return (this._currentWindow + 1) % this._items[this._selectedIndex].cachedWindows.length;
    }

    _previousWindow() {
        if (this._currentWindow === -1)
            this._currentWindow = 1;
        const n = this._items[this._selectedIndex].cachedWindows.length;
        return (this._currentWindow - 1 + n) % n;
    }

    _initialSelection(_backward, _binding) {
        this._select(1);
    }

    _keyPressHandler() {}

    _scrollHandler(direction) {
        if (direction === UP) {
            if (this._thumbnailsFocused) {
                if (this._currentWindow === 0 || this._currentWindow === -1)
                    this._select(this._previous());
                else
                    this._select(this._selectedIndex, this._previousWindow());
            } else {
                const nwindows = this._items[this._selectedIndex].cachedWindows.length;
                if (nwindows > 1)
                    this._select(this._selectedIndex, nwindows - 1);
                else
                    this._select(this._previous());
            }
        } else if (direction === DOWN) {
            if (this._thumbnailsFocused) {
                if (this._currentWindow === this._items[this._selectedIndex].cachedWindows.length - 1)
                    this._select(this._next());
                else
                    this._select(this._selectedIndex, this._nextWindow());
            } else {
                const nwindows = this._items[this._selectedIndex].cachedWindows.length;
                if (nwindows > 1)
                    this._select(this._selectedIndex, 0);
                else
                    this._select(this._next());
            }
        }
    }

    _select(app, window, forceAppFocus) {
        if (app !== this._selectedIndex || window == null)
            this._thumbnails = null;
        this._thumbnailsFocused = window != null && !forceAppFocus;
        this._selectedIndex = app;
        this._currentWindow = window ? window : -1;
        if (window != null) {
            this._thumbnails ??= {windows: this._items[app].cachedWindows};
            this._currentWindow = window;
        }
    }

    _timeoutPopupThumbnails() {}
}
const ORIGINAL = {...Object.fromEntries(Object.getOwnPropertyNames(AppSwitcherPopup.prototype)
    .map(k => [k, AppSwitcherPopup.prototype[k]]))};
globalThis.fake = {AppSwitcherPopup, Actor: class {}};

const {AltTabApps} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/alttab.js');

const ON = {desktop: {altTabApps: true}};
const OFF = {desktop: {altTabApps: false}};
const proto = AppSwitcherPopup.prototype;

beforeEach(() => {
    new AltTabApps(OFF).destroy();
    Object.assign(proto, ORIGINAL);
});

// The apps the selection passes on n turns of the wheel, starting on the second app.
function wheel(direction, n) {
    const p = new AppSwitcherPopup();
    p._initialSelection(false, 'switch-applications');
    const seen = [];
    for (let i = 0; i < n; i++) {
        p._scrollHandler(direction);
        seen.push(p._selectedIndex);
    }
    return {seen, p};
}

test('without previews, the wheel goes from app to app, also past an app with two windows', () => {
    const a = new AltTabApps(ON);
    const down = wheel(DOWN, 4);
    assert.deepEqual(down.seen, [2, 3, 0, 1], 'down: the next app on every turn');
    assert.equal(down.p._thumbnails, null, 'and no window previews');
    const up = wheel(UP, 4);
    assert.deepEqual(up.seen, [0, 3, 2, 1], 'up: the app before on every turn');
    assert.equal(up.p._thumbnails, null);
    a.destroy();
});

test('switched off, the wheel is GNOME\'s own again: it steps into the windows', () => {
    const a = new AltTabApps(ON);
    a.destroy();
    assert.equal(proto._scrollHandler, ORIGINAL._scrollHandler);
    const {seen, p} = wheel(DOWN, 1);
    assert.deepEqual(seen, [1]);
    assert.ok(p._thumbnails, 'GNOME shows that app\'s windows');
});

test('after Alt+` in the same switcher, the wheel steps through the app\'s windows as in GNOME', () => {
    const a = new AltTabApps(ON);
    const p = new AppSwitcherPopup();
    p._initialSelection(false, 'switch-applications');
    p._fgWindows = true;        // set by ours when Alt+` asks for the app's windows
    p._scrollHandler(DOWN);
    assert.equal(p._selectedIndex, 1);
    assert.ok(p._thumbnails);
    a.destroy();
});
