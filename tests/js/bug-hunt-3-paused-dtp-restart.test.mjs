// Bug hunt 3, S-1: while the glass is paused, GNOME restarts Dash to Panel without a state
// change of its own ("rebase": another extension started before it is switched off). Dash to
// Panel comes back as a new object with new panels, and GNOME only says that the other
// extension went off. The new panels must still be lifted, as glide.js and panels.js follow
// such a restart: up to 1.7.17 the taskbar went see-through for the rest of the pause.
import assert from 'node:assert/strict';
import {test} from 'node:test';

class Signals {
    constructor() { this.handlers = new Map(); this.next = 1; }
    connect(sig, fn) { const id = this.next++; this.handlers.set(id, [sig, fn]); return id; }
    disconnect(id) { this.handlers.delete(id); }
    emit(sig, ...a) { for (const [s, fn] of [...this.handlers.values()]) if (s === sig) fn(this, ...a); }
}
class FakeTransparency {
    constructor(opacity) { this.opacity = opacity; this._updateAlphaAndSet(); }
    _updateAlpha() { this.alpha = this.opacity; }
    _updateAlphaAndSet() { this._updateAlpha(); }
}
class Theme {
    get_custom_stylesheets() { return []; }
    load_stylesheet() {}
    unload_stylesheet() {}
}
const DTP = 'dash-to-panel@jderose9.github.com';
const OTHER = 'appindicatorsupport@rgcjonas.gmail.com';
// GNOME's ExtensionState: ACTIVE 1, INACTIVE 2, DEACTIVATING 7.
const extensions = new Map([[DTP, {uuid: DTP, state: 1}], [OTHER, {uuid: OTHER, state: 1}]]);
const manager = Object.assign(new Signals(), {lookup: uuid => extensions.get(uuid)});
globalThis.global = {stage: {}};
globalThis.fake = {fs: new Map(), Actor: class {}, Widget: class {}, extensionManager: manager,
    themeContext: {get_theme: () => new Theme(), connect: () => 1, disconnect() {}},
    timeouts: {add: () => 1, remove() {}}};
const DIR = '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io';
const {PausedStyle} = await import(`${DIR}/paused.js`);

function dtpWith(dt) {
    return Object.assign(new Signals(), {panels: [{dynamicTransparency: dt}]});
}

test('Dash to Panel restarted by GNOME while paused (another extension switched off): its new panel is lifted', () => {
    const old = new FakeTransparency(0.29);
    global.dashToPanel = dtpWith(old);
    const p = new PausedStyle({pausedCss: '', pausedAlpha: 0.96});
    assert.equal(old.alpha, 0.96);

    // GNOME 51's _callExtensionDisableWithRebase for OTHER: DEACTIVATING, then Dash to Panel
    // off and on again (no state change of its own), then INACTIVE for OTHER.
    extensions.get(OTHER).state = 7;
    manager.emit('extension-state-changed', extensions.get(OTHER));
    delete global.dashToPanel;
    const fresh = new FakeTransparency(0.29);
    global.dashToPanel = dtpWith(fresh);
    global.dashToPanel.emit('panels-created');
    extensions.get(OTHER).state = 2;
    manager.emit('extension-state-changed', extensions.get(OTHER));

    assert.equal(fresh.alpha, 0.96, 'the restarted Dash to Panel panel stays nearly solid while paused');
    fresh._updateAlphaAndSet();
    assert.equal(fresh.alpha, 0.96, 'and stays so when Dash to Panel works its opacity out again');
    p.destroy();
    assert.equal(fresh.alpha, 0.29, 'its own colour again when the glass comes back');
    assert.equal(manager.handlers.size, 0);
    assert.equal(global.dashToPanel.handlers.size, 0, 'nothing left listening on the new Dash to Panel');
});

test('another extension switched off while Dash to Panel itself is off: nothing to lift', () => {
    extensions.get(DTP).state = 2;
    const dt = new FakeTransparency(0.29);
    global.dashToPanel = dtpWith(dt);
    const p = new PausedStyle({pausedCss: '', pausedAlpha: 0.96});
    const fresh = new FakeTransparency(0.29);
    global.dashToPanel = dtpWith(fresh);
    manager.emit('extension-state-changed', {uuid: OTHER, state: 2});
    assert.equal(fresh.alpha, 0.29, 'Dash to Panel is not running: its object is not followed');
    p.destroy();
    extensions.get(DTP).state = 1;
});
