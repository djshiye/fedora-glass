// The weather in the calendar menu kept the menu still while it loads.
//
// GNOME asks for fresh weather each time the calendar menu opens, and when its last
// numbers are more than 10 minutes old it throws the forecast away and shows one line,
// "Loading…", until the new one arrives a second or two later. The forecast is three rows
// (hours, icons, temperatures), so the menu opened short and then jumped taller under the
// pointer, the glass behind it growing along. Now:
// - while fresh numbers load, the forecast already shown stays until they arrive (same
//   place only: a new place still says "Loading…");
// - a one-line message ("Loading…", "Go Online for Weather Information") keeps the
//   forecast's height, once a forecast has been shown, so the menu does not shrink either.
// GNOME's own work is untouched: the same method, wrapped, and put back as it was.

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {report} from './safety.js';

const keptHeight = new WeakMap();   // a weather section -> its forecast's height, px

function samePlace(a, b) {
    if (!a || !b)
        return false;
    if (a === b)
        return true;
    try {
        return Boolean(a.equal?.(b));
    } catch {
        return false;
    }
}

/** The grid sized by its own content again. */
function letGo(grid) {
    grid.min_height_set = false;
    grid.natural_height_set = false;
}

/** Whether GNOME's forecast grid shows a forecast (hours, icons, temperatures), not one line. */
export function showsForecast(grid) {
    return (grid?.get_n_children?.() ?? 0) > 1;
}

/**
 * What to do when GNOME is about to redo the forecast: 'keep' the one shown (fresh numbers
 * are loading for the same place), or 'redo' it.
 */
export function plan({loading, hasLocation, shown, shownPlace, place}) {
    return loading && hasLocation && shown && samePlace(shownPlace, place) ? 'keep' : 'redo';
}

/** GNOME's weather section in the calendar menu: the class every panel's calendar shares. */
function weatherSectionClass() {
    const item = Main.panel?.statusArea?.dateMenu?._weatherItem;
    if (item)
        return item.constructor;
    for (const p of global.dashToPanel?.panels ?? []) {
        const other = p?.statusArea?.dateMenu?._weatherItem;
        if (other)
            return other.constructor;
    }
    return null;
}

export class WeatherHold {
    constructor(_cfg, Section = weatherSectionClass()) {
        this._sections = new Set();
        const proto = Section?.prototype;
        const own = proto?._updateForecasts;
        if (typeof own !== 'function')
            return;    // no calendar weather, or a GNOME that builds it some other way
        const self = this;
        this._proto = proto;
        this._own = own;
        this._ours = function (...args) {
            let step = 'redo';
            try {
                step = self._before(this);
            } catch (e) {
                report('calendar weather', e);
            }
            if (step === 'keep')
                return undefined;
            const r = own.apply(this, args);
            try {
                self._after(this);
            } catch (e) {
                report('calendar weather', e);
            }
            return r;
        };
        proto._updateForecasts = this._ours;
    }

    _before(section) {
        const grid = section._forecastGrid, client = section._weatherClient;
        if (!grid || !client)
            return 'redo';
        const shown = showsForecast(grid);
        // The forecast's height as laid out, for a one-line message to keep.
        if (shown && grid.has_allocation?.() && grid.height > 0)
            keptHeight.set(section, grid.height);
        return plan({
            loading: client.loading, hasLocation: client.hasLocation, shown,
            shownPlace: section._fedoraGlassPlace, place: client.info?.location,
        });
    }

    _after(section) {
        const grid = section._forecastGrid, client = section._weatherClient;
        if (!grid)
            return;
        if (!this._sections.has(section)) {
            this._sections.add(section);
            section.connectObject?.('destroy', () => this._sections.delete(section), this);
        }
        letGo(grid);
        if (showsForecast(grid)) {
            section._fedoraGlassPlace = client?.info?.location ?? null;
            const [, h] = grid.get_preferred_height?.(-1) ?? [0, 0];
            if (h > 0)
                keptHeight.set(section, h);
            return;
        }
        section._fedoraGlassPlace = null;
        const h = keptHeight.get(section);
        if (grid.get_n_children?.() !== 1 || !(h > 0))
            return;
        // A one-line message, as tall as the forecast was. Its natural height too, never
        // below the minimum: GNOME 51's Clutter stops the whole Shell when a box's child
        // asks for less than its minimum ("natural height 17 < minimum 88").
        const [, own] = grid.get_preferred_height?.(-1) ?? [0, 0];
        grid.min_height = h;
        grid.natural_height = Math.max(h, own);
    }

    update(_cfg) {}

    destroy() {
        if (this._proto && this._proto._updateForecasts === this._ours)
            this._proto._updateForecasts = this._own;
        for (const s of this._sections) {
            s.disconnectObject?.(this);
            delete s._fedoraGlassPlace;
            if (s._forecastGrid)
                letGo(s._forecastGrid);
        }
        this._sections.clear();
        this._proto = null;
    }
}
