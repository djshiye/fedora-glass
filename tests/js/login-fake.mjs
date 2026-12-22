// A fake greeter for the login screen add-on's tests: an actor tree that keeps parents and
// children, signals, timers and laters run by hand, a file system in a Map, and GNOME's
// lock dialog group with a login dialog in it (the parts the add-on relies on).
import {register} from 'node:module';

import {rulesOf, valueOf} from './css-rules.mjs';

export const TOKEN = '0123456789abcdef0123456789abcdef';
export const LOOK_PATH = '/etc/fedora-glass/login/look.json';
export const NOTE_PATH = '/var/lib/gdm/seat0/state/fedora-glass-login/health.json';
export const CSS_PATH = '/run/user/42/fedora-glass-login/login.css';
export const BOOT = '11111111-2222-3333-4444-555555555555';
export const RUN_PATH = '/var/lib/gdm/seat0/state/fedora-glass-login/run.json';
export const PICTURE_PATH = '/etc/fedora-glass/login/picture.png';
export const LOOK = Object.freeze({version: 1, token: TOKEN, accent: '#3584e4', tint: '#1e1e2a', tint_amount: 0.2,
    frost: 0.35, blur: 60, dim: 0.28, card: true, clock: 'bold', picture: 'wallpaper', fit: 'zoom', battery: true,
    message: 'Hello'});

class Emitter {
    constructor() {
        this._handlers = new Map();
        this._next = 1;
    }

    connect(signal, fn) {
        const id = this._next++;
        this._handlers.set(id, [signal, fn]);
        return id;
    }

    disconnect(id) {
        if (!this._handlers.delete(id))
            throw new Error(`no handler ${id}`);
    }

    emit(signal, ...args) {
        for (const [s, fn] of [...this._handlers.values()]) {
            if (s === signal)
                fn(this, ...args);
        }
    }

    handlerCount() {
        return this._handlers.size;
    }
}

export class Actor extends Emitter {
    constructor(p = {}) {
        super();
        Object.assign(this, {name: '', reactive: false, can_focus: false, opacity: 255, x: 0, y: 0, width: 0, height: 0,
            translation_x: 0, translation_y: 0, style: null, style_class: null, margin_top: 0, margin_bottom: 0}, p);
        this._transitions = new Map();
        this._visible = p.visible ?? true;
        this._children = [];
        this._parent = null;
    }

    get visible() {
        return this._visible;
    }

    set visible(v) {
        if (v === this._visible)
            return;
        this._visible = v;
        this.emit('notify::visible');
    }

    // As Clutter: laid out (shown, in something, and not waiting for a new layout).
    has_allocation() {
        return this._visible && Boolean(this._parent) && !this.needsLayout;
    }

    // As Clutter: a layout that is due is done here and now, before the box is told.
    get_allocation_box() {
        globalThis.fake?.layOutDue?.();
        return {x1: this.x, y1: this.y, x2: this.x + this.width, y2: this.y + this.height};
    }

    get mapped() {
        return this._visible && !this.destroyed && (this._parent ? this._parent.mapped : this._root === true);
    }

    show() {
        this.visible = true;
    }

    hide() {
        this.visible = false;
    }

    add_child(c) {
        this.insert_child_at_index(c, this._children.length);
    }

    insert_child_above(c, sibling) {
        const i = this._children.indexOf(sibling);
        this.insert_child_at_index(c, i < 0 ? this._children.length : i + 1);
    }

    set_clip(x, y, w, h) {
        this._clip = [x, y, w, h];
    }

    get has_clip() {
        return Boolean(this._clip);
    }

    get_clip() {
        return this._clip;
    }

    remove_clip() {
        this._clip = null;
    }

    // As Clutter: how strongly it is painted instead of by its opacity, which stays (-1: by that).
    set_opacity_override(v) {
        this._override = v;
    }

    get_opacity_override() {
        return this._override ?? -1;
    }

    queue_redraw() {
        this.redraws = (this.redraws ?? 0) + 1;
    }

    has_key_focus() {
        return globalThis.global?.stage?.key_focus === this;
    }

    grab_key_focus() {
        const was = globalThis.global.stage.key_focus;
        globalThis.global.stage.key_focus = this;
        was?.emit('key-focus-out');
        this.emit('key-focus-in');
    }

    set(p) {
        Object.assign(this, p);
    }

    insert_child_at_index(c, i) {
        c._parent = this;
        this._children.splice(i, 0, c);
        this.emit('child-added', c);
    }

    get_children() {
        return [...this._children];
    }

    get_first_child() {
        return this._children[0] ?? null;
    }

    get_n_children() {
        return this._children.length;
    }

    get_parent() {
        return this._parent;
    }

    // As Clutter: 'destroy' is said first, while the children still stand, then they go.
    destroy() {
        if (this.destroyed || this._destroying)
            return;
        this._destroying = true;
        this.emit('destroy');
        for (const c of [...this._children])
            c.destroy();
        this.destroyed = true;
        const parent = this._parent;
        if (parent)
            parent._children = parent._children.filter(x => x !== this);
        this._parent = null;
        parent?.emit('child-removed', this);
    }

    set_position(x, y) {
        [this.x, this.y] = [x, y];
    }

    set_size(width, height) {
        [this.width, this.height] = [width, height];
    }

    // GNOME's ease() as with animations off: there at once. What was asked is kept in `eased`.
    // With fake.animate set, it stays on its way instead (a transition for each property, as
    // Clutter has them) until finishEases() or until something takes it away.
    ease(p) {
        const {duration, mode: _mode, delay, onComplete, onStopped, ...to} = p;
        this.eased = {duration, ...delay === undefined ? {} : {delay}, ...to};
        for (const prop of Object.keys(to))
            this.remove_transition(prop);
        if (globalThis.fake?.animate && duration > 0) {
            const group = {left: Object.keys(to).length, onComplete, onStopped};
            for (const [prop, value] of Object.entries(to)) {
                let ms = duration;
                this._transitions.set(prop, {to: value, delay: delay ?? 0, group,
                    get_duration: () => ms, set_duration: v => { ms = v; }});
            }
            return;
        }
        Object.assign(this, to);
        onComplete?.();
        onStopped?.(true);
    }

    get_transition(prop) {
        return this._transitions.get(prop) ?? null;
    }

    remove_transition(prop) {
        const t = this._transitions.get(prop);
        if (!t)
            return;
        this._transitions.delete(prop);
        if (--t.group.left === 0)
            t.group.onStopped?.(false);
    }

    remove_all_transitions() {
        for (const prop of [...this._transitions.keys()])
            this.remove_transition(prop);
    }

    /** Every transition under way comes to its end, as Clutter would bring it there. */
    finishEases() {
        for (const [prop, t] of [...this._transitions]) {
            this._transitions.delete(prop);
            this[prop] = t.to;
            if (--t.group.left === 0) {
                t.group.onComplete?.();
                t.group.onStopped?.(true);
            }
        }
    }

    get_child() {
        return this._children[0] ?? null;
    }

    has_style_class_name(c) {
        return (this.style_class ?? '').split(' ').includes(c);
    }

    add_style_class_name(c) {
        if (!this.has_style_class_name(c))
            this.style_class = `${this.style_class ?? ''} ${c}`.trim();
    }

    remove_style_class_name(c) {
        this.style_class = (this.style_class ?? '').split(' ').filter(x => x && x !== c).join(' ');
    }

    remove_style_pseudo_class(c) {
        this.pseudo_class = (this.pseudo_class ?? '').split(' ').filter(x => x && x !== c).join(' ');
    }

    get_text_direction() {
        return this.textDirection ?? 1;     // Clutter.TextDirection.LTR
    }

    // As Clutter: a box is as wide as the widest child that shows (nothing shows: 0),
    // and what holds text says it is 0 px tall when asked at no width.
    get_preferred_width() {
        if (this.prefW === undefined && this._children.length)
            return [0, Math.max(0, ...this._children.filter(c => c.visible).map(c => c.get_preferred_width(-1)[1]))];
        return [0, this.prefW ?? 400];
    }

    get_preferred_height(forWidth) {
        return [0, forWidth === 0 ? 0 : this.prefH ?? 100];
    }

    get_preferred_size() {
        return [0, 0, this.get_preferred_width(-1)[1], this.get_preferred_height(-1)[1]];
    }

    // As St: the room a style keeps inside the widget, by side (St.Side: top 0 ... left 3).
    // `pad` is [top, bottom] in px, `sidePad` both sides. Nothing here says what it paints.
    // `themeHeight`: a fixed height the theme gives it (stage px), none (-1) unless set.
    get_theme_node() {
        const pad = side => [this.pad?.[0], this.sidePad, this.pad?.[1], this.sidePad][side] ?? 0;
        return {get_padding: pad, get_border_width: () => 0, get_height: () => this.themeHeight ?? -1,
            get_text_align: () => this.textAlign ?? 'left'};
    }

    // Here every place is one on the stage; Clutter's allocation counts from the parent.
    get allocation() {
        const x1 = this.x - (this._parent?.x ?? 0), y1 = this.y - (this._parent?.y ?? 0);
        const {width, height} = this;
        return {x1, y1, x2: x1 + width, y2: y1 + height, get_width: () => width, get_height: () => height};
    }

    // Places are the stage's, but a translation moves what is in it too.
    get_transformed_position() {
        let {x, y} = this;
        for (let a = this; a; a = a._parent) {
            x += a.translation_x;
            y += a.translation_y;
        }
        return [x, y];
    }

    get_transformed_size() {
        return [this.width, this.height];
    }

    get_transformed_extents() {
        const [x, y] = this.get_transformed_position();
        return {origin: {x, y}, size: {width: this.width, height: this.height}};
    }

    transform_stage_point(x, y) {
        return [true, x, y];
    }

    /** Every actor under this one, itself included. */
    all() {
        return [this, ...this._children.flatMap(c => c.all())];
    }
}

export class Label extends Actor {
    constructor(p = {}) {
        super({text: '', ...p});
        // The words themselves: textW x textH px, the whole label unless set.
        this.clutter_text = {
            get_preferred_width: () => [0, this.textW ?? this.width],
            get_preferred_height: () => [0, this.textH ?? this.height],
        };
    }

    set text(t) {
        this._text = t;
        this.emit('notify::text');
    }

    get text() {
        return this._text;
    }
}
export class Icon extends Actor {}
export class Entry extends Actor {}
export class Button extends Actor {}
export class Clone extends Actor {}
export class BoxLayout extends Actor {}

/** One of GNOME's questions (modalDialog.js), in the group GNOME keeps them in. It comes and goes at once. */
export class ModalDialog extends Actor {
    constructor(p = {}) {
        super({name: 'question', visible: false, ...p});
        this._state = 1;        // CLOSED
        globalThis.fake.layoutManager.modalDialogGroup.add_child(this);
    }

    get state() {
        return this._state;
    }

    set state(v) {
        this._state = v;
        this.emit('notify::state');
    }

    open() {
        globalThis.fake.grabbed = this;
        this.state = 2;         // OPENING
        this.show();
        this.state = 0;         // OPENED
    }

    close() {
        this.state = 3;         // CLOSING
        globalThis.fake.grabbed = null;
        this.state = 1;
        this.hide();
    }
}

/** One of GNOME's menus (popupMenu.js), among the actors of the whole screen. at: its box, once it is open. */
export class PopupMenu extends Emitter {
    constructor(at = {}) {
        super();
        this.actor = new Actor({name: 'menu', visible: false});
        this.actor._delegate = this;
        this.box = new Actor({name: 'menu-box', style_class: 'popup-menu-content'});
        this.actor.add_child(this.box);
        this._at = at;
        globalThis.fake.uiGroup.add_child(this.actor);
    }

    // GNOME says so first. Only then the menu is there, and in its place.
    open() {
        this.emit('open-state-changed', true);
        Object.assign(this.box, this._at);
        this.actor.show();
    }

    // ... and it is still seen while it fades.
    close() {
        this.emit('open-state-changed', false);
    }
}

/** GNOME's picture over (or beside) the name, as userWidget.js puts it together. */
export class UserWidget extends BoxLayout {
    constructor(user, orientation = 0) {
        const vertical = orientation === 1;
        super({style_class: `user-widget ${vertical ? 'vertical' : 'horizontal'}`, x_align: vertical ? 2 : 1});
        this._orientation = orientation;
        this._user = user;
        this.add_child(this._avatar = new Icon({name: 'avatar', width: 144, height: 144, prefW: 144}));
        this.add_child(this._label = new Actor({name: 'userLabel'}));
        for (const k of ['_realNameLabel', '_userNameLabel']) {
            this._label.add_child(this._label[k] = new Label({prefW: 60, textW: 60, textAlign: 'center',
                text: (k === '_realNameLabel' ? user?.real : user?.name) ?? ''}));
        }
        this._label._currentLabel = this._label._realNameLabel;
    }

    get orientation() {
        return this._orientation;
    }

    set orientation(v) {
        this._orientation = v;
        this.onTurned?.();
    }
}

const userNamed = name => ({name, real: name[0].toUpperCase() + name.slice(1), get_user_name: () => name});

export function makeTimers() {
    const t = new Map();
    let next = 1;
    let clock = 0;
    return {
        list: t,
        get clock() {
            return clock;
        },
        add(ms, fn) {
            const id = next++;
            t.set(id, {ms, fn, at: clock + ms});
            return id;
        },
        remove(id) {
            t.delete(id);
        },
        /** Runs the timers due within ms (each once; a repeat is added again). No time passes. */
        run(ms = Infinity) {
            for (const [id, {ms: due, fn}] of [...t]) {
                if (due <= ms && t.has(id)) {
                    t.delete(id);
                    if (fn())
                        t.set(id, {ms: due, fn, at: clock + due});
                }
            }
        },
        /**
         * Lets ms of time pass: each timer runs when it is due, the earlier one first (one
         * added meanwhile too, a repeat again and again), as on a real clock.
         */
        advance(ms) {
            const end = clock + ms;
            for (let n = 0; n < 100000; n++) {
                let first = null;
                for (const [id, e] of t) {
                    if (e.at <= end && (!first || e.at < first[1].at))
                        first = [id, e];
                }
                if (!first)
                    break;
                const [id, e] = first;
                clock = Math.max(clock, e.at);
                t.delete(id);
                if (e.fn())
                    t.set(id, {...e, at: clock + Math.max(e.ms, 1)});
            }
            clock = end;
        },
    };
}

// What differs between the GNOMEs: the fixed height GNOME 51.1's theme gives the prompt.
// GNOME 51.2's theme makes that a most, not a height; its header is the user well. The
// sizes of what is in the prompt are those of the loaded stylesheet (our rules override
// GNOME's own on every one of them).
const PROMPT = {
    '50': {},
    '51.0': {},
    '51.1': {height: 550},
    '51.2': {},
};
const LINE_HEIGHT = 1.2;    // a line of text is this much taller than its font

/** The sheet of ours that is loaded, as rules, or null. */
function sheetOf(fake) {
    if (!fake.themeContext.theme.sheets.includes(CSS_PATH))
        return null;
    const text = fake.fs.get(CSS_PATH)?.text;
    return text ? rulesOf(text) : null;
}

/** The sizes of the prompt's parts in that sheet (stage px), for this text size and scale. */
function partsOf(fake, rules, foreign) {
    const s = fake.themeContext.scale_factor;
    const ts = fake.gsettings['org.gnome.desktop.interface']['text-scaling-factor'] ?? 1;
    const get = (sel, prop) => parseFloat(valueOf(rules, `.login-dialog${sel}`, prop));
    const em = get('', 'font-size') * 4 / 3 * ts;
    const widget = ' .user-widget.vertical';
    const other = (px) => (foreign ? px : 0);     // a theme of someone else's on top
    const avatar = (get(`${widget} .user-icon`, 'icon-size') - other(16)) * s;
    const gap = get(widget, 'spacing') * s;
    const name = (Math.ceil(get(`${widget} .user-widget-label`, 'font-size') * 4 / 3 * LINE_HEIGHT * ts) + other(26)) * s;
    const nameGap = get(`${widget} .user-widget-label`, 'margin-bottom') * s;
    const field = (Math.round(get(' .login-dialog-button-box', 'min-height') * em) + other(6)) * s;
    const message = ' .login-dialog-input-well > .login-dialog-message';
    const msgPad = parseFloat(valueOf(rules, `.login-dialog${message}`, 'padding')) * s;
    const msgSide = parseFloat(valueOf(rules, `.login-dialog${message}`, 'padding').split(' ')[1]) * s;
    const msgRoom = (Math.round(get(message, 'min-height') * em) + other(30)) * s;
    return {s, ts, em: em * s, avatar, gap, name, nameGap, field, msgPad, msgSide, msgRoom,
        header: avatar + gap + name + nameGap,
        width: Math.round(get(' .login-dialog-prompt-layout', 'width') * em) * s};
}

const put = (a, box) => Object.assign(a, box);

// The picture over the name, or beside it, inside the box given.
function layOutUser(w, {x, y, width}, p) {
    if (w.orientation === 1) {
        put(w, {x, y, width, height: p.header});
        put(w._avatar, {x: x + (width - p.avatar) / 2, y, width: p.avatar, height: p.avatar});
        put(w._label, {x, y: y + p.avatar + p.gap, width, height: p.name});
    } else {
        const s = p.s;
        put(w, {x: x + 10 * s, y: y + 10 * s, width: width - 20 * s, height: 64 * s});
        put(w._avatar, {x: x + 10 * s, y: y + 10 * s, width: 64 * s, height: 64 * s});
        put(w._label, {x: x + 86 * s, y: y + 27 * s, width: width - 96 * s, height: 30 * s});
    }
    const {x: lx, y: ly, width: lw, height: lh} = w._label;
    // GNOME shows one of the two names; the other gets no room.
    for (const l of [w._label._realNameLabel, w._label._userNameLabel])
        put(l, l === w._label._currentLabel ? {x: lx, y: ly, width: lw, height: lh, textH: lh} : {width: 0, height: 0});
}

/**
 * The list of users as GNOME lays it out: the box with "Not listed?" and the room around it
 * (our 4em), centred on the screen with the list's margin. The only user's dressed row is as
 * tall as the header of the prompt; another row is GNOME's picture beside the name.
 */
function layOutList(fake, d) {
    const rules = sheetOf(fake);
    if (!rules)
        return;
    const p = partsOf(fake, rules, false);
    const {s} = p;
    const m = fake.layoutManager.primaryMonitor;
    const box = d._userSelectionBox, list = d._userList, link = d._notListedButton;
    const view = '.login-dialog .login-dialog-user-list-view';
    const margin = parseFloat(valueOf(rules, view, 'margin-top') ?? '0') * s;
    const inner = parseFloat(valueOf(rules, `${view} .login-dialog-user-list`, 'margin').split(' ')[1]) * s;
    const spacing = parseFloat(valueOf(rules, `${view} .login-dialog-user-list`, 'spacing')) * s;
    const room = Math.round(parseFloat(valueOf(rules, '.login-dialog .login-dialog-user-selection-box', 'padding-top')) * p.em);
    const rows = list._box.get_children();
    const heights = rows.map(r => (r.has_style_class_name('fedora-glass-only') ? p.header : 84 * s));
    const listH = heights.reduce((a, h) => a + h, 0) + spacing * Math.max(0, rows.length - 1);
    const was = JSON.stringify([list.x, list.y, list.width, list.height]);
    Object.assign(d, {x: m.x, y: m.y, width: m.width, height: m.height});
    const linkGap = 4 * s, linkH = 31 * s;
    box.pad = [room, room];
    box.prefH = 2 * room + margin + listH + linkGap + linkH;
    const x = m.x + Math.floor((m.width - p.width) / 2);
    const boxY = Math.floor(m.y + m.height / 2 - box.prefH / 2);
    put(box, {x, y: boxY, width: p.width, height: box.prefH});
    list.margin_top = margin;
    put(list, {x, y: boxY + room + margin, width: p.width, height: listH});
    let y = list.y;
    rows.forEach((row, i) => {
        put(row, {x: x + inner, y, width: p.width - 2 * inner, height: heights[i]});
        layOutUser(row._userWidget, row, p);
        y += heights[i] + spacing;
    });
    put(list._box, {x: list.x, y: list.y, width: list.width, height: list.height});
    const side = Math.round(1.1 * p.em);
    put(link, {x: x + side, y: list.y + listH + linkGap, width: p.width - 2 * side, height: linkH});
    if (was !== JSON.stringify([list.x, list.y, list.width, list.height]))
        list.emit('notify::allocation');
}

/** One more row in the list, as GNOME's UserList keeps them (_items by user name). */
function addRow(fake, d, name) {
    const list = d._userList, i = list._box.get_children().length;
    const user = userNamed(name);
    const row = new Button({name, style_class: 'login-dialog-user-list-item', x: 778, y: 500 + 88 * i, width: 364, height: 84});
    row.user = user;
    row.add_child(row._userWidget = new UserWidget(user));
    layOutUser(row._userWidget, row, {s: 1, avatar: 64, gap: 0, name: 30, header: 84});
    // Turned: GNOME lays it out again before the next frame, or as soon as someone asks for a box.
    row._userWidget.onTurned = () => {
        fake.layOutDue = () => {
            fake.layOutDue = null;
            if (fake.relayout)
                layOutList(fake, d);
        };
        fake.laters.add(0, () => {
            fake.layOutDue?.();
            return false;
        });
    };
    list._box.add_child(row);
    list._items.set(name, row);
}

function setUsers(fake, d, names, {due = false} = {}) {
    const list = d._userList;
    for (const row of list._box.get_children())
        row.destroy();
    list._items.clear();
    for (const name of names)
        addRow(fake, d, name);
    if (due) {
        d.needsLayout = true;
        fake.layOutDue = () => {
            fake.layOutDue = null;
            d.needsLayout = false;
            layOutList(fake, d);
        };
    } else if (fake.relayout) {
        layOutList(fake, d);
    }
}

/**
 * A fresh greeter. dialog: false = the login dialog is not made yet. gnome: whose login
 * dialog, '51.0' (a fixed top for the prompt), '50' (centred: also gnome50), '51.1'
 * (centred by the fixed height its theme gives the prompt, 50 px lower) or '51.2' (the
 * bottom of the prompt's header, the user well, at the middle).
 *
 * layout: the prompt and the user list are laid out as that GNOME does, each time a
 * stylesheet comes or goes (and fake.relayout()), with the sizes and the margins our
 * stylesheet asks for; otherwise they stay where they are made. foreign: a theme of someone else's on top of GNOME's (a smaller avatar, a
 * bigger name, a taller field and more room for messages). ignoreMargin: a layout that
 * takes no notice of the margin (St still puts it on the prompt).
 */
export function makeGreeter({dialog = true, look = LOOK, note = null, highContrast = false, gnome50 = false,
    gnome = gnome50 ? '50' : '51.0', layout: laidOut = true, foreign = false, ignoreMargin = false,
    monitorScale = 1} = {}) {
    const stage = new Actor({name: 'stage', width: 1920, height: 1080});
    stage._root = true;
    const laters = new Map();
    let nextLater = 1;
    const fs = new Map();
    const fake = {
        Actor, Label, Icon, Entry, Button, Clone, BoxLayout, UserWidget, ModalDialog, PopupMenu, fs, writes: [], monitorScale,
        gsettings: {
            'org.gnome.desktop.background': {'picture-uri': `file://${PICTURE_PATH}`,
                'picture-uri-dark': `file://${PICTURE_PATH}`, 'picture-options': 'zoom'},
            'org.gnome.desktop.interface': {'color-scheme': 'prefer-dark', 'text-scaling-factor': 1},
        }, bgManagers: new Set(), timeouts: makeTimers(), readOnly: false,
        laters: {
            add(_t, fn) {
                const id = nextLater++;
                laters.set(id, fn);
                return id;
            },
            remove(id) {
                laters.delete(id);
            },
            // One frame: what was asked for before it, not what that asks for in turn.
            frame() {
                for (const [id, fn] of [...laters]) {
                    laters.delete(id);
                    fn();
                }
            },
            run() {
                for (let i = 0; i < 10 && laters.size; i++)
                    this.frame();
            },
        },
    };
    if (look)
        fs.set(LOOK_PATH, {text: typeof look === 'string' ? look : JSON.stringify(look)});
    if (note)
        fs.set(NOTE_PATH, {text: JSON.stringify(note)});
    fs.set('/proc/sys/kernel/random/boot_id', {text: `${BOOT}\n`});
    fs.set(PICTURE_PATH, {text: 'PICTURE (a stand-in for a PNG)'});
    const settings = new Emitter();
    settings.high_contrast = highContrast;
    settings.enable_animations = true;
    fake.stSettings = settings;
    const theme = {sheets: [], loads: 0, load_stylesheet(f) {
        this.sheets.push(f.path);
        this.loads++;
        fake.relayout?.();
        return true;
    }, unload_stylesheet(f) {
        this.sheets = this.sheets.filter(p => p !== f.path);
        fake.relayout?.();
    }, get_custom_stylesheets() {
        return this.sheets.map(p => ({path: p, equal: o => o?.path === p}));
    }};
    const ctx = new Emitter();
    ctx.theme = theme;
    ctx.scale_factor = 1;
    ctx.get_theme = () => ctx.theme;
    fake.themeContext = ctx;
    const layout = new Emitter();
    Object.assign(layout, {monitors: [{x: 0, y: 0, width: 1920, height: 1080}], panelBox: {height: 32}, primaryIndex: 0,
        modalDialogGroup: new Actor({name: 'modalDialogGroup'}),
        // GNOME's on-screen keyboard comes in here, right under the screen, and is moved up out of it.
        keyboardIndex: 0, keyboardBox: new Actor({name: 'keyboardBox', visible: false, y: 1080, width: 1920})});
    Object.defineProperty(layout, 'primaryMonitor', {get: () => layout.monitors[0]});
    fake.layoutManager = layout;
    const clock = new Actor({name: 'panel-clock'});
    fake.panel = {statusArea: {dateMenu: {container: clock}}};
    const shield = new Actor({name: 'shield'});
    const group = new Actor({name: 'lockDialogGroup', reactive: true, can_focus: true, width: 1920, height: 1080});
    stage.add_child(shield);
    shield.add_child(group);
    fake.screenShield = {_lockDialogGroup: group, _dialog: null};
    fake.makeDialog = () => {
        const d = new Actor({name: 'LoginDialog', reactive: true});
        group.add_child(d);
        const verifier = new Emitter();
        // Until a stylesheet of ours lays it out: a prompt as GNOME's own theme has it,
        // 300 px tall with room under the entry for messages.
        const prompt = new Actor({name: 'AuthPrompt', visible: false, x: 760, y: 400, width: 400, height: 300});
        prompt._userVerifier = verifier;
        prompt._userWell = new Actor({name: 'userWell', x: 760, y: 400, width: 400, height: 200});
        const shown = new UserWidget(userNamed('dino'), 1);
        Object.assign(shown._avatar, {x: 888, y: 400});
        prompt._userWell.add_child(shown);
        prompt._inputWell = new Actor({name: 'inputWell', x: 760, y: 603, width: 400, height: 114});
        prompt._mainBox = new Actor({name: 'mainBox', x: 760, y: 603, width: 400, height: 44});
        prompt.cancelButton = new Button({name: 'cancel', x: 760, y: 608, width: 34, height: 34});
        prompt._entry = new Entry({name: 'entry', x: 808, y: 603, width: 304, height: 44});
        prompt._message = new Label({name: 'message', x: 760, y: 647, width: 400, height: 70, textH: 20});
        prompt._mainBox.add_child(prompt.cancelButton);
        // GNOME 51 keeps the field in a box of its own, which it hides until GDM asks its
        // question; GNOME 50 has the field itself in the row, and hides it only for a list
        // of ways to log in.
        if (gnome === '50') {
            prompt._mainBox.add_child(prompt._entry);
        } else {
            prompt._entryArea = new Actor({name: 'entryArea', x: 808, y: 603, width: 304, height: 44});
            prompt._entryArea.add_child(prompt._entry);
            prompt._mainBox.add_child(prompt._entryArea);
        }
        prompt._inputWell.add_child(prompt._mainBox);
        prompt._inputWell.add_child(prompt._message);
        prompt.add_child(prompt._userWell);
        prompt.add_child(prompt._inputWell);
        // The user list, as GNOME's UserList: a view (400 px wide in our sheet) with the box of
        // rows in it, one user unless fake.users() says otherwise; "Not listed?" under it.
        Object.assign(d, {width: 1920, height: 1080, _authPrompt: prompt,
            _userSelectionBox: new Actor({name: 'userSelection', x: 760, y: 441, width: 400, height: 198}),
            _userList: new Actor({name: 'userList', x: 760, y: 500, width: 400, height: 84}),
            _notListedButton: new Button({name: 'notListed', x: 776, y: 588, width: 368, height: 31}),
            _bannerView: null});
        if (gnome === '51.0')
            d._getFixedTopActorAllocation = () => null;
        if (gnome === '51.2') {
            // As loginDialog.js and authPrompt.js of GNOME 51.2 have them (the add-on only
            // asks whether they are there: layOut does what they do).
            d._getAuthPromptAllocation = () => null;
            prompt.getYAlignmentOffset = () => prompt._userWell.height;
        }
        if (PROMPT[gnome].height)
            prompt.themeHeight = PROMPT[gnome].height * ctx.scale_factor;
        d._userList._box = new Actor();
        d._userList.add_child(d._userList._box);
        d._userList._items = new Map();
        d.add_child(d._userSelectionBox);
        d._userSelectionBox.add_child(d._userList);
        d._userSelectionBox.add_child(d._notListedButton);
        d.add_child(prompt);
        fake.screenShield._dialog = d;
        fake.foreign = foreign;     // a test may switch the theme of someone else's off
        // due: GNOME has yet to lay the new rows out, which it does before the next frame.
        fake.users = (names, how) => setUsers(fake, d, typeof names === 'number'
            ? ['dino', 'ada', 'bob', 'eve', 'kim', 'lee', 'max', 'zoe'].slice(0, names) : names, how);
        if (laidOut) {
            fake.relayout = () => {
                layOut(fake, d, gnome, {foreign: fake.foreign, ignoreMargin});
                layOutList(fake, d);
            };
        }
        // Someone appears while the others stay (GNOME's user manager found another).
        fake.addUser = name => {
            addRow(fake, d, name);
            fake.relayout?.();
            d._userList.emit('notify::allocation');
        };
        fake.users(['dino']);
        return d;
    };
    // What GNOME does when a user is picked (loginDialog.js, _onUserListActivated): a picture
    // of the list fades out over the screen while the list itself is hidden; then whoever
    // else listens hears of it. The screen's two veils stay above that picture.
    const uiGroup = new Actor({name: 'uiGroup'});
    stage.add_child(uiGroup);
    for (const name of ['veil', 'other-veil'])
        uiGroup.add_child(new Actor({name}));
    fake.uiGroup = layout.uiGroup = uiGroup;
    fake.pickUser = () => {
        const d = fake.screenShield._dialog, box = d._userSelectionBox;
        const picture = new Clone({name: 'list-picture', source: box});
        uiGroup.insert_child_at_index(picture, 0);
        picture.ease({opacity: 0, duration: 250, onComplete: () => picture.destroy()});
        box.hide();
        d._userList.emit('activate', [...d._userList._items.values()][0]);
        return picture;
    };
    if (dialog)
        fake.makeDialog();
    globalThis.fake = fake;
    globalThis.global = {
        // fake.grabbed: whoever gets the keys (one of GNOME's questions, the lock screen).
        stage: Object.assign(stage, {get_size: () => [1920, 1080], get_grab_actor: () => fake.grabbed ?? null}),
        compositor: {get_laters: () => fake.laters},
        display: {get_monitor_scale: () => fake.monitorScale ?? 1},
        ...(() => {
            const e = new Emitter();
            return {connect: (s, f) => e.connect(s, f), disconnect: id => e.disconnect(id), emitShell: s => e.emit(s)};
        })(),
    };
    return fake;
}

/**
 * Where GNOME puts its prompt and what is in it, with the sizes and the margin of our
 * stylesheet (when it is loaded), as loginDialog.js of that GNOME does: 51.0 from a fixed
 * top 275 px above the middle; 50 centred by its natural height, the margin included; 51.1
 * centred by the theme's fixed height (or more, should what it shows need more) and the
 * margin, 50 px lower; 51.2 centred by its natural height and the margin as 50, and then
 * moved so that the bottom of its header (the user well, right under the margin) stands at
 * that centre, never above the screen's top. GNOME rounds down and gives a centred prompt
 * no more than the screen's height; St puts the margin on the actor, and Clutter lays it
 * out under the margin.
 */
function layOut(fake, d, gnome, {foreign, ignoreMargin}) {
    const rules = sheetOf(fake);
    if (!rules)
        return;
    const prompt = d._authPrompt, g = PROMPT[gnome], p = partsOf(fake, rules, foreign);
    const {s} = p;
    const m = fake.layoutManager.primaryMonitor;
    const mid = m.y + m.height / 2;
    const ours = valueOf(rules, '.login-dialog .login-dialog-prompt-layout', 'margin-top');
    const M = (ours ? parseFloat(ours) : gnome === '51.0' ? 80 : 0) * s;
    const placed = ignoreMargin ? 0 : M;
    // From the picture's top to the field's bottom, and the room under it for a message.
    const content = p.header + p.field;
    const room = p.msgPad + p.msgRoom;
    const box = Math.max((g.height ?? 0) * s, content + room);
    // Centred, GNOME gives it no more than the screen's height, the margin included.
    const given = Math.min(placed + box, m.height);
    let top;
    if (gnome === '51.0') {
        top = Math.floor(mid - 275) + placed;
    } else if (gnome === '51.2') {
        const centre = Math.floor(mid - given / 2) + given / 2;
        top = Math.max(m.y, Math.floor(centre - p.header)) + placed;
    } else {
        top = Math.floor(mid - given / 2) + (gnome === '51.1' ? 50 : 0) + placed;
    }
    const x = m.x + Math.floor((m.width - p.width) / 2), {width} = p;
    const fieldTop = top + p.header;
    // The back button at the row's start, and as much room at its end: the field between.
    const back = 34 * s, beside = back + 12 * s;
    prompt.margin_top = M;
    put(prompt, {x, y: top, width, height: gnome === '51.0' ? box : given - placed});
    put(prompt._userWell, {x, y: top, width, height: p.header});
    const shown = prompt._userWell.get_child();
    if (shown)
        layOutUser(shown, {x, y: top, width}, p);
    put(prompt._inputWell, {x, y: fieldTop, width, height: p.field + room});
    put(prompt._mainBox, {x, y: fieldTop, width, height: p.field});
    for (const a of [prompt._entryArea, prompt._entry].filter(a => a))
        put(a, {x: x + beside, y: fieldTop, width: width - 2 * beside, height: p.field});
    put(prompt.cancelButton, {x, y: fieldTop + (p.field - back) / 2, width: back, height: back});
    put(prompt._message, {x, y: fieldTop + p.field, width, height: p.msgPad + p.msgRoom,
        pad: [p.msgPad, 0], sidePad: p.msgSide, textW: width - 4 * p.msgSide, textH: Math.round(20 * p.ts) * s});
    prompt.needsLayout = false;
    prompt.emit('notify::allocation');
}

/** Ours: the actors named fedora-glass-* anywhere under the stage. */
export function ours() {
    return globalThis.global.stage.all().filter(a => /^fedora-glass/.test(a.name ?? ''));
}

export function note() {
    const f = globalThis.fake.fs.get(NOTE_PATH);
    return f ? JSON.parse(f.text) : null;
}

let registered = false;
/** Installs the loader hooks; call before importing any add-on module. */
export function registerStubs() {
    if (registered)
        return;
    registered = true;
    register('./login-stubs.mjs', import.meta.url);
}
