// Alt+Tab without window previews (alttab.js): the same as the separate
// "Alt-Tab: No Window Previews" extension, switched on and off from the app, and safe
// next to that extension whichever of the two starts or stops first.
import assert from 'node:assert/strict';
import {test, beforeEach} from 'node:test';

// GNOME 50/51's AppSwitcherPopup, as far as alttab.js touches it: _select(app, window,
// forceAppFocus) opens the window previews for a window, or after a pause
// (_timeoutPopupThumbnails) for an app with more than one window.
class AppSwitcherPopup {
    constructor() { this.calls = []; this._thumbnailTimeoutId = 7; this._thumbnailsFocused = true; }
    _select(app, window, forceAppFocus) { this.calls.push(['select', app, window, forceAppFocus]); }
    _timeoutPopupThumbnails() { this.calls.push(['previews']); }
}
const ORIGINAL = {select: AppSwitcherPopup.prototype._select, timeout: AppSwitcherPopup.prototype._timeoutPopupThumbnails};
globalThis.fake = {AppSwitcherPopup, Actor: class {}};

const {AltTabApps, _state} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/alttab.js');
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
