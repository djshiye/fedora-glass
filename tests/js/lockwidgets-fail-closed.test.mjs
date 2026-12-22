// "Hide notifications" on the lock screen fails closed: whatever goes wrong with the lock
// screen widgets (a weather or battery hiccup, a clock tick that throws, a chip that can't
// be built), the notifications the owner asked to hide stay hidden while locked. Up to
// 1.7.12 any such error took the widgets away AND gave GNOME's notifications back, on
// the locked screen. Unlock and switching the setting off still give them back.
import assert from 'node:assert/strict';
import {test} from 'node:test';

class Actor {
    constructor(p = {}) {
        Object.assign(this, {visible: true}, p);
        this._h = new Map();
        this._n = 1;
        this._children = [];
    }
    connect(sig, fn) { const id = this._n++; this._h.set(id, [sig, fn]); return id; }
    disconnect(id) { this._h.delete(id); }
    emit(sig, ...a) { for (const [s, fn] of [...this._h.values()]) if (s === sig) fn(this, ...a); }
    add_child(c) { this._children.push(c); }
    insert_child_at_index(c, i) { this._children.splice(i, 0, c); }
    get_children() { return [...this._children]; }
    get_n_children() { return this._children.length; }
    destroy() { this.destroyed = true; this.emit('destroy'); this._h.clear(); }
}
class Label extends Actor {
    constructor(p) { super(p); this.clutter_text = {}; this.text = ''; }
}
class Icon extends Actor {}
class BoxLayout extends Actor {}

// GNOME's notifications box under the lock clock (unlockDialog.js).
class NotificationsBox extends Actor {
    hide() { this.visible = false; this.emit('notify::visible'); }
    show() { this.visible = true; this.emit('notify::visible'); }
    set_size(w, h) { this.size = [w, h]; }
    _updateVisibility() { this.show(); }
    _wakeUpScreenForSource() {}
}

function lockDialog() {
    const clock = new Actor();
    clock._date = new Actor();
    clock.add_child(new Actor());
    clock.add_child(clock._date);
    clock._wallClock = new Actor();
    return Object.assign(new Actor(), {_clock: clock, _notificationsBox: new NotificationsBox()});
}

// GNOME's weather, as its calendar menu keeps it; `broken` makes its info throw.
const weather = Object.assign(new Actor(), {
    available: true, hasLocation: true, loading: false, broken: false,
    get info() {
        return {
            is_valid: () => true, get_temp_summary: () => '3 °C', get_conditions: () => 'Fog',
            get_location_name: () => 'X',
            get_symbolic_icon_name: () => {
                if (weather.broken)
                    throw new Error('GWeatherInfo went away');
                return 'weather-fog-symbolic';
            },
        };
    },
    update() {},
});

const shield = {_dialog: null, _lockDialogGroup: new Actor()};
globalThis.fake = {
    timeouts: {add: () => 1, remove() {}}, Actor, St: {Label, Icon, BoxLayout}, screenShield: shield,
    panel: {statusArea: {dateMenu: {_weatherItem: {_weatherClient: weather}}}},
};
globalThis.global = {stage: {}, compositor: {get_laters: () => ({add: () => 1, remove() {}})}};
const errors = [];
console.error = m => errors.push(String(m));

const {LockWidgets} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/lockwidgets.js');

const cfg = (over = {}) => ({lock: {widgets: {battery: false, weather: true, weatherPlace: false, greeting: false,
    message: 'Back soon', style: 'chips', hideNotifications: true, ...over}}});

function locked() {
    weather.broken = false;
    shield._dialog = lockDialog();
    return shield._dialog._notificationsBox;
}

test('a chip that fails as the lock screen comes up still leaves the notifications hidden', () => {
    const box = locked();
    weather.broken = true;
    const w = new LockWidgets(cfg());
    assert.ok(errors.some(e => e.includes('lock screen widgets turned off')));
    assert.equal(box.visible, false);
    assert.deepEqual(box.size, [0, 0]);
    w.destroy();
    assert.equal(box.visible, true, 'unlocked: GNOME\'s own again');
});

test('a weather update that throws while locked keeps them hidden', () => {
    const box = locked();
    const w = new LockWidgets(cfg());
    assert.equal(box.visible, false);
    assert.ok(w._weatherChip, 'the weather chip is there');
    weather.broken = true;
    weather.emit('changed');
    assert.equal(w._weatherChip, null, 'the widgets went');
    assert.equal(box.visible, false, 'the notifications did not come back');
    // GNOME shows the box when a notification arrives: it is hidden again.
    box.show();
    assert.equal(box.visible, false);
    w.destroy();
    assert.equal(box.visible, true);
    assert.equal(box._h.size, 0, 'nothing left connected to GNOME\'s box');
});

test('a minute tick that throws while locked keeps them hidden', () => {
    const box = locked();
    const w = new LockWidgets(cfg());
    w._tick = () => {
        throw new Error('tick');
    };
    shield._dialog._clock._wallClock.emit('notify::clock');
    assert.equal(box.visible, false);
    w.destroy();
    assert.equal(box.visible, true);
});

test('a settings update that fails while locked keeps them hidden; switched off, they come back', () => {
    const box = locked();
    const w = new LockWidgets(cfg());
    weather.broken = true;
    w.update(cfg());
    assert.equal(box.visible, false);
    weather.broken = false;
    w.update(cfg({hideNotifications: false}));
    assert.equal(box.visible, true, 'the owner turned the hiding off');
    w.update(cfg());
    assert.equal(box.visible, false);
    w.destroy();
    assert.equal(box.visible, true);
});

test('unlocking gives them back once GNOME\'s lock screen goes', () => {
    const box = locked();
    const w = new LockWidgets(cfg());
    w.unlocking();
    assert.equal(box.visible, false, 'still on the sheet sliding away');
    shield._dialog.destroy();
    assert.equal(box.visible, true);
    w.destroy();
});

test('without "Hide notifications", an error leaves GNOME\'s notifications as they are', () => {
    const box = locked();
    const w = new LockWidgets(cfg({hideNotifications: false}));
    weather.broken = true;
    weather.emit('changed');
    assert.equal(box.visible, true);
    w.destroy();
});

test('nothing to show under the date takes no room there', t => {
    // A PC without a battery, as Dino's: the chip is made (the setting is on) and stays hidden.
    t.mock.method(LockWidgets.prototype, '_watchBattery', () => {});
    const under = w => shield._dialog._clock.get_children().find(a => a.name === 'fedora-glass-lock-widgets');
    const battery = {IsPresent: true, Percentage: 80, Type: 2, State: 2};
    locked();
    const w = new LockWidgets(cfg({battery: true, weather: false, message: ''}));
    assert.equal(under(w).visible, false, 'no empty row that holds the clock up');
    w._battery = {...battery, IsPresent: false};
    w._syncBattery();
    assert.equal(under(w).visible, false);
    w._battery = battery;
    w._syncBattery();
    const [row] = under(w).get_children();
    assert.deepEqual([under(w).visible, row.visible, row.get_children()[0].visible], [true, true, true]);
    w.destroy();
    // With a message only the empty row goes, so the message stands right under the date.
    locked();
    const m = new LockWidgets(cfg({battery: true, weather: false}));
    const [empty, message] = under(m).get_children();
    assert.deepEqual([under(m).visible, empty.visible, message.visible], [true, false, true]);
    m.destroy();
    // The weather's chip opens the row as well.
    locked();
    const r = new LockWidgets(cfg({message: ''}));
    assert.equal(under(r).get_children()[0].visible, true);
    r.destroy();
    assert.deepEqual([r._under, r._row], [null, null]);
});
