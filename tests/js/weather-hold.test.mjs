// The calendar menu's weather keeps its forecast, and its height, while fresh numbers load
// (weatherhold.js): the menu no longer opens short and jumps taller a second later.
import assert from 'node:assert/strict';
import {test} from 'node:test';

globalThis.fake = {panel: {statusArea: {}}};
globalThis.global = {};

const {WeatherHold, plan, showsForecast} = await import(
    '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/weatherhold.js');

class Grid {
    constructor() {
        this.n = 0; this.min_height_set = false; this.natural_height_set = false;
        this._min = 0; this._nat = 0; this.allocated = false;
    }
    get_n_children() { return this.n; }
    has_allocation() { return this.allocated; }
    get height() { return this.n > 1 ? 96 : Math.max(20, this.min_height_set ? this._min : 0); }
    get_preferred_height() {
        const own = this.n > 1 ? 96 : 20;
        const min = this.min_height_set ? this._min : own, nat = this.natural_height_set ? this._nat : own;
        // GNOME 51's Clutter stops the Shell when a box's child asks for less than its minimum.
        assert.ok(nat >= min, `natural height ${nat} < minimum ${min}`);
        return [min, nat];
    }
    set min_height(v) { this._min = v; this.min_height_set = true; }
    get min_height() { return this._min; }
    set natural_height(v) { this._nat = v; this.natural_height_set = true; }
}

const place = {name: 'Zagreb', equal(o) { return o?.name === this.name; }};
const other = {name: 'Split', equal(o) { return o?.name === this.name; }};

// GNOME's WeatherSection, cut down to what weatherhold.js wraps: _updateForecasts throws the
// grid away, then shows "Loading…" (one line) while loading, else the forecast (5 x 3 cells).
class Section {
    constructor() {
        this._forecastGrid = new Grid();
        this._weatherClient = {loading: false, hasLocation: true, info: {location: place, valid: true}};
        this.rebuilt = 0;
    }
    _updateForecasts() {
        this.rebuilt++;
        const c = this._weatherClient;
        this._forecastGrid.n = 0;
        if (!c.hasLocation)
            return;
        this._forecastGrid.n = c.loading || !c.info.valid ? 1 : 15;
    }
}
const own = Section.prototype._updateForecasts;

test('the forecast tells itself apart from a one-line message', () => {
    assert.equal(showsForecast({get_n_children: () => 15}), true);
    assert.equal(showsForecast({get_n_children: () => 1}), false);
    assert.equal(showsForecast(null), false);
});

test('only fresh numbers for the place already shown keep the forecast', () => {
    const base = {loading: true, hasLocation: true, shown: true, shownPlace: place, place};
    assert.equal(plan(base), 'keep');
    assert.equal(plan({...base, loading: false}), 'redo', 'the new numbers arrived');
    assert.equal(plan({...base, place: other}), 'redo', 'a new place says Loading');
    assert.equal(plan({...base, shown: false}), 'redo', 'nothing shown yet');
    assert.equal(plan({...base, hasLocation: false}), 'redo');
});

test('opening the menu with old weather keeps the forecast until the new one arrives (menu kept its height)', () => {
    const hold = new WeatherHold({}, Section);
    try {
        const s = new Section();
        s._updateForecasts();                       // the weather arrived at login
        s._forecastGrid.allocated = true;
        const before = s._forecastGrid.height;
        s._weatherClient.loading = true;            // menu opened 10+ minutes later
        s._updateForecasts();
        assert.equal(s._forecastGrid.n, 15, 'the forecast stays while loading');
        assert.equal(s._forecastGrid.height, before);
        s._weatherClient.loading = false;           // fresh numbers in
        s._updateForecasts();
        assert.equal(s._forecastGrid.n, 15);
        assert.equal(s.rebuilt, 2, 'GNOME rebuilt it once, with the fresh numbers');
    } finally {
        hold.destroy();
    }
});

test('a one-line message keeps the forecast\'s height; a new forecast lets it go', () => {
    const hold = new WeatherHold({}, Section);
    try {
        const s = new Section();
        s._updateForecasts();
        s._forecastGrid.allocated = true;
        s._weatherClient.info = {location: place, valid: false};   // offline
        s._updateForecasts();
        assert.equal(s._forecastGrid.n, 1);
        assert.equal(s._forecastGrid.min_height_set, true);
        assert.equal(s._forecastGrid.height, 96, 'as tall as the forecast');
        assert.deepEqual(s._forecastGrid.get_preferred_height(-1), [96, 96], 'natural never below the minimum');
        s._weatherClient.info = {location: other, valid: true};
        s._updateForecasts();
        assert.equal(s._forecastGrid.min_height_set, false);
        // A new place loading says "Loading…", at the height of the forecast before it.
        s._weatherClient.info = {location: place, valid: true};
        s._weatherClient.loading = true;
        s._updateForecasts();
        assert.equal(s._forecastGrid.n, 1);
        assert.equal(s._forecastGrid.height, 96);
    } finally {
        hold.destroy();
    }
});

test('turning the glass off puts GNOME\'s method back and lets the height go', () => {
    const hold = new WeatherHold({}, Section);
    assert.notEqual(Section.prototype._updateForecasts, own);
    const s = new Section();
    s._updateForecasts();
    s._forecastGrid.allocated = true;
    s._weatherClient.info = {location: place, valid: false};
    s._updateForecasts();
    assert.equal(s._forecastGrid.min_height_set, true);
    hold.destroy();
    assert.equal(Section.prototype._updateForecasts, own);
    assert.equal(s._forecastGrid.min_height_set, false);
    assert.equal(s._forecastGrid.natural_height_set, false);
});

test('a GNOME without the calendar weather (or another shape of it) is left alone', () => {
    const hold = new WeatherHold({}, null);
    hold.destroy();
    class Other {}
    const h2 = new WeatherHold({}, Other);
    h2.destroy();
    assert.equal(Other.prototype._updateForecasts, undefined);
});
