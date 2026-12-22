// The "Glass" tile in GNOME's Quick Settings: pauses all of Fedora Glass's glass for this
// session, and turns it back on. A pause, not a setting: settings.json and shell-glass.json
// stay as they are, so nothing needs Apply, and the next login starts with the glass on.
// While paused, extension.js takes the glass down the way safe mode does.
//
// Its arrow opens the looks: the presets and the user's saved looks, grouped as the app's
// Home groups them, the one on the desktop checked. One click on a look applies it, the same
// Apply as the app's (fedora-glass apply), and the menu says so before anyone clicks. It
// stays open meanwhile: the row turns while the Apply runs, then the check moves, and "Go
// back" (the app's own, one Apply back) is right there. Without the fedora-glass program the
// tile is the plain switch it always was. What the rows say comes from lookmenu.js.
//
// The tile is GNOME's own QuickMenuToggle, added the way GNOME asks extensions to (a
// SystemIndicator handed to Quick Settings), so it looks like GNOME's tiles and sits with
// them. Only while the session is unlocked: on the lock screen there is no Quick Settings.

import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Pango from 'gi://Pango';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Spinner} from 'resource:///org/gnome/shell/ui/animation.js';
import {QuickMenuToggle, SystemIndicator} from 'resource:///org/gnome/shell/ui/quickSettings.js';
import * as Looks from './lookmenu.js';
import {_} from './strings.js';

export const ICON = 'glass-symbolic.svg';
// GNOME's own icon, should the extension's be missing.
const FALLBACK_ICON = 'display-brightness-symbolic';
// The app, started the way GNOME starts it from its own menus (its desktop file).
const APP_FILE = 'io.github.djshiye.LiquidGlass.desktop';
// Changes to the settings or the saved looks come in bursts (a temp file, then the rename):
// the menu reads them once they are quiet.
const REREAD_MS = 300;
// The Apply starts once the turning row is on screen: starting a program from GNOME Shell
// takes it some 25 ms (measured on the test desktop), which the click must not wait for.
// Should no frame come (the screen just went off), it starts after this anyway.
const FRAME_WAIT_MS = 100;
// Kept free between the open menu and the screen's edge.
const EDGE_PX = 12;
// Where the note on an Apply sits: right under the header, or after the looks (the menu's
// fifth part: presets, "Your looks", the looks, the empty-list line, then it).
const SAID_ABOVE = 0;
const SAID_BELOW = 4;

function icon(dir) {
    try {
        const path = dir ? GLib.build_filenamev([dir, ICON]) : null;
        if (path && GLib.file_test(path, GLib.FileTest.EXISTS))
            return {gicon: new Gio.FileIcon({file: Gio.File.new_for_path(path)})};
    } catch {}
    return {iconName: FALLBACK_ICON};
}

/** The subtitle under "Glass": why there is no glass, an Apply under way, the look on the desktop, or nothing. */
export function subtitleFor(paused, safeMode, applying = false, look = null) {
    if (paused)
        return _('Paused');
    if (safeMode)
        return _('Safe mode');
    if (applying)
        return _('Applying…');
    return look || null;
}

/** Whether the tile shows as on: only while the glass really shows. */
export function isOn(paused, safeMode) {
    return !paused && !safeMode;
}

/** A menu section whose rows keep the menu open when clicked (GNOME's close it). */
function stayOpen() {
    const section = new PopupMenu.PopupMenuSection();
    section.itemActivated = () => {};
    return section;
}

/**
 * As in GNOME's own Quick Settings menus (Wi-Fi, Power Mode): the check right after the name,
 * and the names in line with the rest of the menu. GNOME's PopupImageMenuItem moves the check
 * the same way; on a Shell without that part the check stays where PopupMenuItem puts it.
 */
function checkAfterName(item) {
    if (!item._ornamentIcon || typeof item.set_child_above_sibling !== 'function')
        return;
    item._updateOrnamentStyle = () => {};
    item.remove_style_class_name('popup-ornamented-menu-item');
    item.set_child_above_sibling(item._ornamentIcon, item.label);
}

/** A row of words that wraps instead of being cut, and can't be clicked. */
function sayRow(text, iconName) {
    const item = iconName
        ? new PopupMenu.PopupImageMenuItem(text, iconName, {reactive: false, can_focus: false})
        : new PopupMenu.PopupMenuItem(text, {reactive: false, can_focus: false});
    item.label.clutter_text?.set({line_wrap: true, ellipsize: Pango.EllipsizeMode.NONE});
    item.label.x_expand = true;
    return item;
}

/**
 * The looks in the tile's menu. `isPaused()` says whether the glass is paused now; `changed()`
 * is called whenever the tile's own state (its subtitle, its arrow) may have to change.
 */
class LookMenu {
    constructor(toggle, headIcon, isPaused, changed) {
        this._program = Looks.findProgram();
        this._data = null;
        this._busy = null;          // the key of the row whose Apply runs now
        this._finishing = null;     // how that Apply ended, until the program said what is on now
        this._reads = 0;            // reads started, so an Apply's end waits for one started after it
        this._cap = Looks.LOOKS_SHOWN;  // saved looks listed: fewer when the screen is short
        this._result = null;        // how the last Apply from here ended, until it was seen
        this._seen = false;
        this._items = new Map();    // key -> row
        this._monitors = [];
        this._rereadId = 0;
        if (!this._program)
            return;
        this._toggle = toggle;
        this._isPaused = isPaused;
        this._changed = changed;
        this._cancel = new Gio.Cancellable();
        this._words = {
            stopped: _('This look couldn\'t be applied. Your desktop keeps the look it had.'),
            gone: _('That look isn\'t there any more.'),
            partly: _('Applied, but some parts didn\'t change. Fedora Glass shows which.'),
            logout: _('Applied. Log out to finish'),
            paused: _('Glass is paused from Quick Settings, so your desktop shows the new look once you resume it.'),
        };
        const menu = toggle.menu;
        this._menu = menu;
        this._headIcon = headIcon.gicon ?? headIcon.iconName;
        // Said before anyone clicks: a click on a look is the Apply.
        this._hint = _('Click a look to apply it');
        menu.setHeader(this._headIcon, _('Glass'), this._hint);
        // As on the app's Home: the presets first, then "Your looks".
        this._presets = stayOpen();
        menu.addMenuItem(this._presets);
        this._heading = new PopupMenu.PopupSeparatorMenuItem(_('Your looks'));
        // A heading, not a greyed-out item (the Shell theme's .fedora-glass-looks-heading).
        this._heading.label.add_style_class_name('fedora-glass-looks-heading');
        menu.addMenuItem(this._heading);
        this._saved = stayOpen();
        menu.addMenuItem(this._saved);
        // No saved looks yet: where they would be, a dim line on how they get there.
        this._empty = sayRow(_('Looks you save in Fedora Glass show up here.'));
        this._empty.label.add_style_class_name('device-subtitle');
        menu.addMenuItem(this._empty);
        // How an Apply ended, when there is more to it than the check moving, and "Log out
        // now…" when that finishes it: together, on the side the menu grows from (_place).
        this._said = new PopupMenu.PopupMenuSection();
        this._note = sayRow('', 'dialog-warning-symbolic');
        this._said.addMenuItem(this._note);
        this._logOut = new PopupMenu.PopupMenuItem(_('Log out now…'));
        this._logOut.connect('activate', () => this._logOutNow());
        this._said.addMenuItem(this._logOut);
        menu.addMenuItem(this._said);
        this._saidAt = SAID_BELOW;
        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this._steps = stayOpen();
        menu.addMenuItem(this._steps);
        this._step = new PopupMenu.PopupMenuItem(_('Go back'));
        this._step.label.x_expand = true;
        this._stepTo = new St.Label({style_class: 'device-subtitle', y_expand: true});
        this._stepTo.clutter_text?.set({ellipsize: Pango.EllipsizeMode.END});
        this._stepTo.y_align = this._step.label.y_align;
        this._step.add_child(this._stepTo);
        this._step.connect('activate', () => this._run('step'));
        this._steps.addMenuItem(this._step);
        this._open = menu.addAction(_('Open Fedora Glass'), () => this._openApp());
        this._open.visible = Main.sessionMode?.allowSettings ?? true;     // as GNOME's own "… Settings" rows
        this._openId = menu.connect('open-state-changed', (_m, open) => this._openChanged(open));
        this._watch();
        this._render();
        this._reread();
    }

    /** Whether the menu can be offered: the program is there and has told what to list. */
    get usable() {
        return !!this._program && this._data !== null;
    }

    get busy() {
        return this._busy !== null;
    }

    /** The look on the desktop, for the tile's subtitle. */
    get lookName() {
        return Looks.currentName(this._data);
    }

    // ---- what the program says --------------------------------------------------------
    _watch() {
        const base = GLib.build_filenamev([GLib.get_user_config_dir(), 'liquid-glass']);
        for (const path of [base, GLib.build_filenamev([base, 'looks'])]) {
            try {
                const m = Gio.File.new_for_path(path).monitor_directory(Gio.FileMonitorFlags.NONE, null);
                m.connect('changed', (_m, file) => {
                    const name = file?.get_basename?.() ?? '';
                    // settings.json, settings.previous.json, a saved look; not a temp file on its way.
                    if (name.endsWith('.json') && !name.startsWith('.'))
                        this._soon();
                });
                this._monitors.push(m);
            } catch (e) {
                console.warn(`Fedora Glass: the looks menu does not follow ${path}: ${e}`);
            }
        }
    }

    _soon() {
        if (this._rereadId || this._gone)
            return;
        this._rereadId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, REREAD_MS, () => {
            this._rereadId = 0;
            this._reread();
            return GLib.SOURCE_REMOVE;
        });
    }

    /** Ask the program which looks there are and which one is on: `fedora-glass looks --json`. */
    _reread() {
        if (this._gone)
            return;
        if (this._reading || (this._busy && !this._finishing)) {
            this._again = true;     // once this read, or the Apply, is through
            return;
        }
        this._reading = true;
        const no = ++this._reads;
        let proc;
        try {
            proc = Gio.Subprocess.new([this._program, 'looks', '--json'],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE);
        } catch (e) {
            this._reading = false;
            console.warn(`Fedora Glass: the looks menu can't ask ${this._program}: ${e.message}`);
            this._finish(Infinity);
            this._render();
            this._changed();
            return;
        }
        proc.communicate_utf8_async(null, this._cancel, (p, res) => {
            this._reading = false;
            let out = '';
            try {
                [, out] = p.communicate_utf8_finish(res);
            } catch (e) {
                if (!this._gone)
                    console.warn(`Fedora Glass: the looks menu got no answer: ${e.message}`);
            }
            if (this._gone)
                return;
            const data = Looks.readLooks(out);
            if (data)
                this._data = data;
            this._finish(no);
            this._render();
            // No answer it can read, from a program that never gave one (older than the
            // menu): the tile stays the plain switch. One that answered before keeps its rows.
            this._changed();
            if (this._again) {
                this._again = false;
                this._reread();
            }
        });
    }

    // ---- a click on a row ------------------------------------------------------------
    _run(kind, id = '') {
        if (this._busy || this._gone)
            return;
        const args = Looks.argsFor(kind, id, this._data);
        if (!args)
            return;
        // The row turns in the next frame. The others grey out in the frame after it (each
        // costs GNOME Shell a restyle, some 17 ms for all on the test desktop), though none can
        // be clicked from now on; then the Apply starts.
        this._busy = Looks.keyOf(kind, id);
        this._result = null;
        this._render(true);
        this._changed();
        this._afterFrame(() => {
            this._render();
            this._start(args);
        });
    }

    /** `fn` once the next frame is drawn (at once where there is no stage, as in the tests). */
    _afterFrame(fn) {
        const stage = globalThis.global?.stage;
        if (typeof stage?.connect !== 'function') {
            fn();
            return;
        }
        let paintId = 0, waitId = 0, gone = false;
        const go = () => {
            if (gone)
                return;
            gone = true;
            if (paintId)
                stage.disconnect(paintId);
            if (waitId)
                GLib.source_remove(waitId);
            // Out of the frame's own work, so the frame is shown first.
            GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
                fn();
                return GLib.SOURCE_REMOVE;
            });
        };
        paintId = stage.connect('after-paint', go);
        waitId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, FRAME_WAIT_MS, () => {
            waitId = 0;
            go();
            return GLib.SOURCE_REMOVE;
        });
    }

    _start(args) {
        if (this._gone)
            return;
        let proc;
        try {
            proc = Gio.Subprocess.new([this._program, ...args],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE);
        } catch (e) {
            console.warn(`Fedora Glass: ${this._program} did not start: ${e.message}`);
            this._done({outcome: 'stopped', logout: false});
            return;
        }
        // Not cancelled with the menu: an Apply that started runs to its end, also when the
        // screen locks meanwhile (the next menu reads what it did).
        proc.communicate_utf8_async(null, null, (p, res) => {
            let out = '', err = '', code = -1;
            try {
                [, out, err] = p.communicate_utf8_finish(res);
                code = p.get_if_exited() ? p.get_exit_status() : -1;
            } catch (e) {
                err = e.message;
            }
            if (code !== 0 && err)
                console.warn(`Fedora Glass: ${args.slice(0, 2).join(' ')}: ${String(err).trim().split('\n').pop()}`);
            this._done(Looks.outcomeOf(out, code));
        });
    }

    _done(result) {
        if (this._gone)
            return;
        // The row turns on until the program has said what is on now, so the check moves in
        // one step and the tile never names the old look in between.
        this._finishing = {result, after: this._reads};
        this._again = false;
        this._reread();
    }

    /** The Apply's end, once a read that started after it is in (`no`: that read). */
    _finish(no) {
        if (!this._finishing || no <= this._finishing.after)
            return;
        this._result = this._finishing.result;
        this._finishing = null;
        this._busy = null;
        this._seen = this._menu.isOpen;
    }

    /**
     * As the menu opens (before GNOME measures it): as many saved looks as fit on the screen
     * with Quick Settings, keeping room for a note and its action after an Apply.
     */
    _fit() {
        try {
            const qs = Main.panel?.statusArea?.quickSettings?.menu;
            const layout = Main.layoutManager;
            if (!qs?.box || typeof layout?.getWorkAreaForMonitor !== 'function')
                return;
            this._cap = Looks.LOOKS_SHOWN;
            this._render();
            const actor = this._menu.actor;
            // A closed menu keeps the style it last had (Large Text switched on meanwhile, say)
            // until it shows: its sizes as they will be.
            const restyle = a => {
                a.ensure_style?.();
                a.get_children?.().forEach(restyle);
            };
            restyle(actor);
            const had = actor.height;
            actor.height = -1;
            const [, menuHeight] = actor.get_preferred_height(-1);
            actor.height = had;
            const [, quickSettingsHeight] = qs.box.get_preferred_height(-1);
            const row = this._presets.firstMenuItem ?? [...this._items.values()][0];
            const [, rowHeight] = row ? row.get_preferred_height(-1) : [0, 0];
            // What an Apply may add: a note of up to three lines, or one line and "Log out
            // now…" (about two rows either way), and Go back.
            const reserve = rowHeight * ((this._note.visible || this._logOut.visible ? 0 : 2) +
                (this._step.visible ? 0 : 1));
            const index = layout.findIndexForActor?.(qs.box) ?? layout.primaryIndex;
            const area = layout.getWorkAreaForMonitor(index);
            const fits = Looks.looksThatFit({shown: Looks.LOOKS_SHOWN, rowHeight, menuHeight,
                quickSettingsHeight, screenHeight: area.height - 2 * EDGE_PX, reserve});
            if (fits !== this._cap) {
                this._cap = fits;
                this._render();
            }
        } catch (e) {
            console.warn(`Fedora Glass: the looks menu could not measure the screen: ${e.message}`);
        }
    }

    /**
     * A note that turns up after an Apply makes the menu grow, and a menu that hangs above
     * the panel (a panel at the bottom, as Dash to Panel puts it) grows upwards: everything
     * above the note moves. So the note goes on the side the menu grows from, and the looks
     * stay under the pointer: under the header when the menu grows upwards, after the looks
     * when it grows down from a top bar.
     */
    _place() {
        try {
            const source = Main.panel?.statusArea?.quickSettings?.menu?.sourceActor;
            const monitor = source && Main.layoutManager?.findMonitorForActor?.(source);
            if (!monitor || typeof this._menu.moveMenuItem !== 'function')
                return;
            const [, y] = source.get_transformed_position();
            const [, h] = source.get_transformed_size();
            const at = y + h / 2 > monitor.y + monitor.height / 2 ? SAID_ABOVE : SAID_BELOW;
            if (at !== this._saidAt) {
                this._menu.moveMenuItem(this._said, at);
                this._saidAt = at;
            }
        } catch (e) {
            console.warn(`Fedora Glass: the looks menu could not tell where it opens: ${e.message}`);
        }
    }

    _openChanged(open) {
        if (open) {
            this._place();
            this._fit();
            if (this._result)
                this._seen = true;
            this._reread();
        } else if (this._result && this._seen) {
            // Said once, while someone could read it: the next menu starts fresh.
            this._result = null;
            this._seen = false;
            this._render();
        }
    }

    _openApp() {
        Main.overview.hide?.();
        Main.panel.closeQuickSettings?.();
        try {
            const app = Shell.AppSystem.get_default().lookup_app(APP_FILE);
            if (app) {
                app.activate();
                return;
            }
        } catch {}
        try {
            Gio.Subprocess.new([this._program, 'gui'], Gio.SubprocessFlags.NONE);
        } catch (e) {
            console.warn(`Fedora Glass: the app did not start: ${e.message}`);
        }
    }

    /** GNOME's own log out question (it asks first), as the app's "Log out now…" does. */
    _logOutNow() {
        Main.panel.closeQuickSettings?.();
        Gio.DBus.session.call('org.gnome.SessionManager', '/org/gnome/SessionManager',
            'org.gnome.SessionManager', 'Logout', new GLib.Variant('(u)', [0]), null,
            Gio.DBusCallFlags.NONE, -1, null, (bus, res) => {
                try {
                    bus.call_finish(res);
                } catch (e) {
                    console.warn(`Fedora Glass: GNOME did not log out: ${e.message}`);
                }
            });
    }

    // ---- the rows ----------------------------------------------------------------------
    _row(section, kind, look) {
        const key = Looks.keyOf(kind, look.id);
        const item = new PopupMenu.PopupMenuItem(look.name);
        checkAfterName(item);
        item.connect('activate', () => this._run(kind, look.id));
        section.addMenuItem(item);
        this._items.set(key, item);
        return item;
    }

    /** One section's rows as `list` says, kept where they are while the list stays the same (keyboard focus stays on them too). */
    _fill(section, kind, list) {
        const keys = list.map(x => Looks.keyOf(kind, x.id));
        const had = [...this._items.keys()].filter(k => k.startsWith(`${kind}:`));
        if (had.join('\n') !== keys.join('\n')) {
            had.forEach(k => this._items.delete(k));
            section.removeAll();
            list.forEach(x => this._row(section, kind, x));
        }
        list.forEach(x => {
            const item = this._items.get(Looks.keyOf(kind, x.id));
            if (item.label.text !== x.name)
                item.label.text = x.name;
            item.setOrnament(x.current ? PopupMenu.Ornament.CHECK : PopupMenu.Ornament.NONE);
        });
    }

    /** The rows as things are; `first`: only what the click must show at once. */
    _render(first = false) {
        if (this._gone || !this._menu)
            return;
        const data = this._data ?? {looks: [], presets: [], step: null};
        this._fill(this._presets, 'preset', data.presets);
        const saved = Looks.shownLooks(data.looks, this._cap);
        this._fill(this._saved, 'look', saved);
        this._empty.visible = saved.length === 0;
        // Go back, or forward again: the app's one Apply back, with where it leads.
        const step = data.step;
        this._step.visible = !!step;
        if (step) {
            this._step.label.text = step.kind === 'forward' ? _('Go forward') : _('Go back');
            this._stepTo.text = step.to || step.when;
            this._items.set('step', this._step);
        } else {
            this._items.delete('step');
        }
        // The row whose Apply runs turns where its check goes (Bluetooth's rows turn the same
        // way); every other look waits.
        for (const [key, item] of this._items) {
            const mine = key === this._busy;
            if (!first || mine)
                item.setSensitive(!this._busy || mine);
            if (item._ornamentIcon && key !== 'step')
                item._ornamentIcon.visible = !mine && item._ornament !== PopupMenu.Ornament.HIDDEN;
            if (mine) {
                item._fgSpinner ??= new Spinner(16, {hideOnStop: true});
                if (!item._fgSpinner.get_parent?.())
                    item.add_child(item._fgSpinner);
                item._fgSpinner.play();
            } else {
                item._fgSpinner?.stop();
            }
        }
        // Where Go back leads: dim, and as faint as the row's own words while it waits.
        this._stepTo.visible = this._busy !== 'step';
        if (this._busy && this._busy !== 'step')
            this._stepTo.remove_style_class_name('device-subtitle');
        else
            this._stepTo.add_style_class_name('device-subtitle');
        this._menu.setHeader(this._headIcon, _('Glass'), this._busy ? _('Applying…') : this._hint);
        const note = Looks.noteFor(this._result, this._isPaused(), this._words);
        this._note.visible = !!note;
        if (note) {
            this._note.label.text = note.text;
            this._note.setIcon?.(note.kind === 'problem' ? 'dialog-warning-symbolic'
                : note.kind === 'logout' ? 'system-log-out-symbolic' : 'dialog-information-symbolic');
        }
        this._logOut.visible = note?.kind === 'logout';
    }

    destroy() {
        this._gone = true;
        this._cancel?.cancel();
        if (this._rereadId)
            GLib.source_remove(this._rereadId);
        this._rereadId = 0;
        this._monitors.forEach(m => m.cancel());
        this._monitors = [];
        if (this._openId)
            this._menu?.disconnect(this._openId);
        this._openId = 0;
        this._items.clear();
        this._menu = null;
        this._toggle = null;
        this._changed = () => {};
    }
}

export class GlassSwitch {
    /**
     * dir: the extension's folder (for its icon). onPause(paused) is called when the user
     * flips the tile: true to pause the glass, false to turn it back on.
     */
    constructor(dir, onPause) {
        this._onPause = onPause;
        this._paused = false;
        this._safe = false;
        this._indicator = new SystemIndicator();
        this._toggle = new QuickMenuToggle({title: _('Glass'), toggleMode: true,
            menuButtonAccessibleName: _('Open the looks menu'), ...icon(dir)});
        this._toggle.accessible_name = _('Glass');
        this._toggle.menuEnabled = false;
        // St.Button has flipped `checked` by the time it says clicked: on means glass.
        this._clickedId = this._toggle.connect('clicked', () => {
            const pause = !this._toggle.checked;
            try {
                this._onPause?.(pause);
            } catch (e) {
                logError(e, 'Fedora Glass: the Quick Settings switch');
            }
            this._show();      // what really happened, should the change have failed
        });
        this._indicator.quickSettingsItems.push(this._toggle);
        const qs = Main.panel.statusArea.quickSettings;
        if (typeof qs?.addExternalIndicator === 'function') {
            qs.addExternalIndicator(this._indicator);
        } else {
            // Older Quick Settings had no addExternalIndicator: the same two steps by hand.
            qs._indicators.add_child(this._indicator);
            qs._addItems(this._indicator.quickSettingsItems);
        }
        // The looks: whatever goes wrong with them, the tile still pauses the glass.
        try {
            this._looks = new LookMenu(this._toggle, icon(dir), () => this._paused, () => this._show());
        } catch (e) {
            logError(e, 'Fedora Glass: the looks in Quick Settings');
            this._looks = null;
        }
        this._show();
    }

    /** Whether the glass is paused, and whether safe mode keeps it off. */
    setState(paused, safeMode) {
        this._paused = !!paused;
        this._safe = !!safeMode;
        this._show();
    }

    _show() {
        if (!this._toggle)
            return;
        // In safe mode there is no glass to show: the tile says so, off, and has nothing to
        // pause (the glass comes back from the Fedora Glass app). A pause can still be ended.
        this._toggle.checked = isOn(this._paused, this._safe);
        this._toggle.reactive = this._paused || !this._safe;
        // The looks while the glass is paused too (apps take them now, the glass on resume),
        // but not in safe mode: the glass just failed, and the app is where that is explained.
        const menu = !!this._looks?.usable && !this._safe;
        if (!menu && this._toggle.menu?.isOpen)
            this._toggle.menu.close();
        this._toggle.menuEnabled = menu;
        this._toggle.subtitle = subtitleFor(this._paused, this._safe, !!this._looks?.busy,
            menu ? this._looks.lookName : null);
    }

    destroy() {
        if (this._clickedId)
            this._toggle?.disconnect(this._clickedId);
        this._clickedId = 0;
        try {
            this._looks?.destroy();
        } catch (e) {
            logError(e, 'Fedora Glass: removing the looks in Quick Settings');
        }
        this._looks = null;
        this._indicator?.quickSettingsItems.forEach(item => item.destroy());
        this._indicator?.destroy();
        this._indicator = null;
        this._toggle = null;
        this._onPause = null;
    }
}
