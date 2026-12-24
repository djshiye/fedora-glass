// Alt+Tab without window previews (alttab.js): the same as the separate
// "Alt-Tab: No Window Previews" extension, switched on and off from the app, and safe
// next to that extension whichever of the two starts or stops first.
// The AppSwitcherPopup stand-in follows GNOME Shell's js/ui/altTab.js (GPL-2.0-or-later, see
// THIRD-PARTY-NOTICES.md).
import assert from 'node:assert/strict';
import {test, beforeEach} from 'node:test';

// GNOME 50/51's AppSwitcherPopup, as far as alttab.js touches it (altTab.js, the same
// in 50.0-51.1): _select(app, window, forceAppFocus) opens the window previews for a
// window, or after a pause (_timeoutPopupThumbnails) for an app with more than one
// window. Alt+` (switch-group) opens this same popup, on the focused app's windows.
const KEY_Down = 0xff54;
const ACTION = {SWITCH_APPLICATIONS: 25, SWITCH_GROUP: 27, SWITCH_GROUP_BACKWARD: 28};    // as the Meta stub
class AppSwitcherPopup {
    constructor(windows = ['term-1 (focused)', 'term-2', 'term-3']) {
        this.calls = [];
        this._thumbnailTimeoutId = 7;
        this._thumbnailsFocused = true;
        this._items = [{cachedWindows: windows}, {cachedWindows: ['files-1', 'files-2']}, {cachedWindows: ['a', 'b']}];
        this._selectedIndex = 0;
        this._currentWindow = -1;
        this._thumbnails = null;
    }

    _initialSelection(backward, binding) {
        if (binding === 'switch-group') {
            if (backward)
                this._select(0, this._items[0].cachedWindows.length - 1);
            else if (this._items[0].cachedWindows.length > 1)
                this._select(0, 1);
            else
                this._select(0, 0);
        } else if (binding === 'switch-group-backward') {
            this._select(0, this._items[0].cachedWindows.length - 1);
        } else if (this._items.length === 1) {
            this._select(0);
        } else {
            this._select(backward ? this._items.length - 1 : 1);
        }
    }

    _nextWindow() {
        if (this._currentWindow === -1)
            this._currentWindow = 0;
        return (this._currentWindow + 1) % this._items[this._selectedIndex].cachedWindows.length;
    }

    _keyPressHandler(keysym, action) {
        if (action === ACTION.SWITCH_GROUP) {
            if (!this._thumbnailsFocused)
                this._select(this._selectedIndex, 0);
            else
                this._select(this._selectedIndex, this._nextWindow());
        } else if (action === ACTION.SWITCH_APPLICATIONS) {
            this._select((this._selectedIndex + 1) % this._items.length);
        } else if (keysym === KEY_Down) {
            this._select(this._selectedIndex, 0);
        }
        return true;
    }

    _select(app, window, forceAppFocus) {
        this.calls.push(['select', app, window, forceAppFocus]);
        if (app !== this._selectedIndex || window == null)
            this._thumbnails = null;
        this._thumbnailTimeoutId = 0;
        this._thumbnailsFocused = window != null && !forceAppFocus;
        this._selectedIndex = app;
        this._currentWindow = window ? window : -1;
        if (window != null) {
            this._thumbnails ??= {windows: this._items[app].cachedWindows};
            this._currentWindow = window;
        } else if (this._items[app].cachedWindows.length > 1 && !forceAppFocus) {
            this._thumbnailTimeoutId = 99;      // the pause before the previews open
        }
    }

    _timeoutPopupThumbnails() { this.calls.push(['previews']); }

    // The window that gets the focus when Alt is let go.
    _finish() {
        const icon = this._items[this._selectedIndex];
        return this._currentWindow < 0 ? icon.cachedWindows[0] : icon.cachedWindows[this._currentWindow];
    }
}
const ORIGINAL = {select: AppSwitcherPopup.prototype._select, timeout: AppSwitcherPopup.prototype._timeoutPopupThumbnails,
    initial: AppSwitcherPopup.prototype._initialSelection, keys: AppSwitcherPopup.prototype._keyPressHandler};
globalThis.fake = {AppSwitcherPopup, Actor: class {}};

const {AltTabApps, _state, appSwitcherHidesPreviews} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/alttab.js');
const {DEFAULTS} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/config.js');

const ON = {desktop: {altTabApps: true}};
const OFF = {desktop: {altTabApps: false}};
const proto = AppSwitcherPopup.prototype;

// The separate extension, as Dino has it (alttab-no-previews@local, extension.js).
class OldExtension {
    enable() {
        this._origSelect = proto._select;
        this._origTimeout = proto._timeoutPopupThumbnails;
        const origSelect = this._origSelect;
        proto._select = function (app, _window, _forceAppFocus) {
            return origSelect.call(this, app, null, true);
        };
        proto._timeoutPopupThumbnails = function () {
            this._thumbnailTimeoutId = 0;
            this._thumbnailsFocused = false;
        };
    }

    disable() {
        proto._select = this._origSelect;
        proto._timeoutPopupThumbnails = this._origTimeout;
    }
}

function previewsShow() {
    const p = new AppSwitcherPopup();
    p._select(2, 1, false);
    p._timeoutPopupThumbnails();
    return {select: p.calls[0], previews: p.calls.some(c => c[0] === 'previews'), timer: p._thumbnailTimeoutId};
}

beforeEach(() => {
    new AltTabApps(OFF).destroy();
    proto._select = ORIGINAL.select;
    proto._timeoutPopupThumbnails = ORIGINAL.timeout;
    proto._initialSelection = ORIGINAL.initial;
    proto._keyPressHandler = ORIGINAL.keys;
});

test('off by default in the extension; the app turns it on', () => {
    assert.equal(DEFAULTS.desktop.altTabApps, false);
});

test('on: Alt+Tab picks the app, never a window, and the pause never opens previews', () => {
    const a = new AltTabApps(ON);
    const r = previewsShow();
    assert.deepEqual(r.select, ['select', 2, null, true]);
    assert.equal(r.previews, false);
    assert.equal(r.timer, 0);
    a.destroy();
});

test('off again: GNOME\'s own Alt+Tab comes back, exactly', () => {
    const a = new AltTabApps(ON);
    a.update(OFF);
    assert.equal(proto._select, ORIGINAL.select);
    assert.equal(proto._timeoutPopupThumbnails, ORIGINAL.timeout);
    const r = previewsShow();
    assert.deepEqual(r.select, ['select', 2, 1, false]);
    assert.equal(r.previews, true);
    a.update(ON);
    assert.deepEqual(previewsShow().select, ['select', 2, null, true]);
    a.destroy();
    assert.equal(proto._select, ORIGINAL.select);
    assert.deepEqual(_state(), {installed: false, on: false});
});

test('an update while on changes nothing twice', () => {
    const a = new AltTabApps(ON);
    const select = proto._select;
    a.update(ON);
    assert.equal(proto._select, select);
    a.destroy();
});

test('with the old extension started after ours, either one can stop first', () => {
    // Ours first, then the old one; ours stops first: the old one still does its job,
    // and once it stops too, GNOME's own Alt+Tab is back.
    let a = new AltTabApps(ON);
    let old = new OldExtension();
    old.enable();
    a.destroy();
    assert.deepEqual(previewsShow().select, ['select', 2, null, true]);
    old.disable();
    assert.deepEqual(previewsShow().select, ['select', 2, 1, false], 'the copy of ours left under it only passes the call on');
    assert.equal(previewsShow().previews, true);

    // Old one stops first: ours keeps working, and leaves GNOME's own when it stops.
    proto._select = ORIGINAL.select;
    proto._timeoutPopupThumbnails = ORIGINAL.timeout;
    a = new AltTabApps(ON);
    old = new OldExtension();
    old.enable();
    old.disable();
    assert.deepEqual(previewsShow().select, ['select', 2, null, true]);
    a.destroy();
    assert.equal(proto._select, ORIGINAL.select);
});

test('with the old extension started first, either one can stop first', () => {
    // Old first, ours second; the old one stops first and puts GNOME's own back over
    // ours. Ours stopping then must not bring the old one's copy back.
    let old = new OldExtension();
    old.enable();
    let a = new AltTabApps(ON);
    assert.deepEqual(previewsShow().select, ['select', 2, null, true]);
    old.disable();
    a.destroy();
    assert.equal(proto._select, ORIGINAL.select);
    assert.equal(proto._timeoutPopupThumbnails, ORIGINAL.timeout);

    // Ours stops first: the old one keeps working, and then GNOME's own is back.
    old = new OldExtension();
    old.enable();
    a = new AltTabApps(ON);
    a.destroy();
    assert.deepEqual(previewsShow().select, ['select', 2, null, true]);
    old.disable();
    assert.equal(proto._select, ORIGINAL.select);
});

test('a GNOME whose Alt+Tab looks different is left alone', () => {
    const select = proto._select;
    delete AppSwitcherPopup.prototype._timeoutPopupThumbnails;
    try {
        const a = new AltTabApps(ON);
        assert.equal(proto._select, select);
        assert.deepEqual(_state(), {installed: false, on: false});
        a.destroy();
    } finally {
        proto._timeoutPopupThumbnails = ORIGINAL.timeout;
    }
});

// GNOME opens Alt+Tab's popup for Alt+` too (windowManager.js, 'switch-group'). Up to
// 1.7.12 the window Alt+` picked was thrown away, so the focused window kept the focus.
function altTab(binding, keys = []) {
    const p = new AppSwitcherPopup();
    p._initialSelection(false, binding);
    for (const [keysym, action] of keys)
        p._keyPressHandler(keysym, action);
    return p;
}

test('Alt+` moves to the next window of the app, as in GNOME', () => {
    const stock = altTab('switch-group')._finish();
    assert.equal(stock, 'term-2');
    const a = new AltTabApps(ON);
    const p = altTab('switch-group');
    assert.equal(p._finish(), 'term-2');
    assert.ok(p._thumbnails, 'it shows the app\'s windows: the only way to see which one comes next');
    // Pressed again with Alt still held: the window after that one.
    p._keyPressHandler(0x60, ACTION.SWITCH_GROUP);
    assert.equal(p._finish(), 'term-3');
    assert.equal(altTab('switch-group-backward')._finish(), 'term-3');
    a.destroy();
});

test('Alt+Tab, then ` with Alt held: the windows of the app picked', () => {
    const a = new AltTabApps(ON);
    const p = altTab('switch-applications');
    assert.equal(p._thumbnails, null);
    assert.equal(p._finish(), 'files-1');
    p._keyPressHandler(0x60, ACTION.SWITCH_GROUP);
    assert.equal(p._finish(), 'files-1');
    assert.ok(p._thumbnails);
    p._keyPressHandler(0x60, ACTION.SWITCH_GROUP);
    assert.equal(p._finish(), 'files-2');
    a.destroy();
});

test('Alt+Tab alone still shows app icons only: no previews from the pause, Down or Tab', () => {
    const a = new AltTabApps(ON);
    assert.equal(appSwitcherHidesPreviews(), true);
    const p = altTab('switch-applications');
    assert.equal(p._thumbnailTimeoutId, 0, 'no pause timer for the previews');
    p._keyPressHandler(KEY_Down, undefined);
    assert.equal(p._thumbnails, null, 'Down keeps to the app');
    p._keyPressHandler(0, ACTION.SWITCH_APPLICATIONS);
    assert.equal(p._thumbnails, null);
    assert.equal(p._thumbnailTimeoutId, 0);
    assert.ok(p.calls.every(c => c[2] === null && c[3] === true), JSON.stringify(p.calls));
    a.destroy();
    assert.equal(appSwitcherHidesPreviews(), false);
    assert.equal(proto._initialSelection, ORIGINAL.initial);
    assert.equal(proto._keyPressHandler, ORIGINAL.keys);
});

test('switched off, Alt+` and Alt+Tab are GNOME\'s own', () => {
    const a = new AltTabApps(ON);
    a.update(OFF);
    const p = altTab('switch-applications');
    assert.equal(p._thumbnailTimeoutId, 99, 'GNOME\'s pause before the previews');
    p._keyPressHandler(KEY_Down, undefined);
    assert.ok(p._thumbnails);
    a.destroy();
});
