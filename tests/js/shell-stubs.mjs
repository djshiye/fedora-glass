// Loader hooks: run extension modules under Node with a fake GNOME Shell.
// gi:// and resource:// imports, and the GPU glass itself, become the stubs below.
const STUBS = {
    'gi/GLib': `export default {
        PRIORITY_HIGH: -100, PRIORITY_DEFAULT: 0, PRIORITY_DEFAULT_IDLE: 0, SOURCE_REMOVE: false, SOURCE_CONTINUE: true,
        timeout_add: (_p, ms, fn) => globalThis.fake.timeouts.add(ms, fn),
        idle_add: (p, fn) => globalThis.fake.timeouts.add(0, fn, p),
        source_remove: id => globalThis.fake.timeouts.remove(id),
        get_monotonic_time: () => globalThis.fake.now?.() ?? 0,
        get_real_time: () => globalThis.fake.realNow?.() ?? globalThis.fake.now?.() ?? 0,
        PRIORITY_LOW: 300,
        timeout_add_seconds: (_p, s, fn) => globalThis.fake.timeouts.add(s * 1000, fn),
        get_language_names: () => globalThis.fake?.languages ?? ['C'],
        get_user_cache_dir: () => '/home/u/.cache',
        get_user_config_dir: () => '/home/u/.config',
        get_user_runtime_dir: () => '/run/user/1000',
        build_filenamev: parts => parts.join('/'),
        mkdir_with_parents: () => 0,
        FileSetContentsFlags: {NONE: 0, CONSISTENT: 1},
        FileTest: {EXISTS: 16, IS_EXECUTABLE: 8},
        file_test: (path, test) => (test === 8 ? globalThis.fake.fs?.get(path)?.exec === true
            : globalThis.fake.fs?.has(path) ?? false),
        get_home_dir: () => '/home/u',
        // Programs on PATH (the looks menu's fedora-glass): a test names them.
        find_program_in_path: name => globalThis.fake.programs?.[name] ?? null,
        Variant: class { constructor(type, value) { Object.assign(this, {type, value}); } },
        file_set_contents_full: (path, bytes, flags, mode) => {
            globalThis.fake.fs.set(path, {text: new TextDecoder().decode(bytes), mode, flags});
            return true;
        },
    };`,
    'gi/Cogl': `export default {SnippetHook: {FRAGMENT: 'fragment', VERTEX: 'vertex'},
        Snippet: {new: (hook, decls, post) => ({hook, decls, post, set_replace(c) { this.replace = c; }})},
        // Textures (corners.js): a test hands in its own.
        PixelFormat: {A_8: 'A8'}, get Texture2D() { return globalThis.fake.Texture2D; }, get SubTexture() { return globalThis.fake.SubTexture; }};`,
    'gi/Meta': `export default {LaterType: {BEFORE_REDRAW: 0},
        KeyBindingAction: {SWITCH_GROUP: 27, SWITCH_GROUP_BACKWARD: 28, SWITCH_APPLICATIONS: 25, SWITCH_APPLICATIONS_BACKWARD: 26},
        WindowType: {NORMAL: 0, DIALOG: 1, MODAL_DIALOG: 2, UTILITY: 3, SPLASHSCREEN: 4,
            DROPDOWN_MENU: 5, POPUP_MENU: 6, COMBO: 7, TOOLTIP: 8},
        WindowClientType: {WAYLAND: 0, X11: 1}};`,
    'gi/Clutter': `export default {EVENT_PROPAGATE: false, ActorAlign: {START: 1, CENTER: 3}, Orientation: {HORIZONTAL: 0, VERTICAL: 1},
        EventType: {MOTION: 3, ENTER: 4, LEAVE: 5, BUTTON_PRESS: 6}, ScrollDirection: {UP: 0, DOWN: 1, LEFT: 2, RIGHT: 3, SMOOTH: 4},
        Event: {add_filter: (_stage, fn) => globalThis.fake.filters.add(fn),
            remove_filter: id => globalThis.fake.filters.remove(id)},
        ActorBox: class { constructor(b) { Object.assign(this, b); } },
        Actor: globalThis.fake?.Actor ?? class {}, ShaderEffect: globalThis.fake?.ShaderEffect ?? class {},
        BindCoordinate: {X: 0, Y: 1, WIDTH: 2, HEIGHT: 3, ALL: 4, SIZE: 5}, RotateAxis: {Z_AXIS: 2},
        Clone: globalThis.fake?.Clone ?? globalThis.fake?.Actor ?? class {}, Effect: class {},
        Timeline: globalThis.fake?.Timeline ?? class {}, PropertyTransition: globalThis.fake?.PropertyTransition ?? class {},
        TextureContent: {new_from_texture: tex => ({tex})},
        BindConstraint: class { constructor(p = {}) { Object.assign(this, {offset: 0}, p); } }};`,
    'gi/Shell': `export default {
        AppSystem: {get_default: () => globalThis.fake.appSystem},
        AppState: {STOPPED: 0, STARTING: 1, RUNNING: 2},
        WindowTracker: {get_default: () => globalThis.fake.windowTracker},
        BlurMode: {ACTOR: 0, BACKGROUND: 1},
        BlurEffect: class { constructor(p) { Object.assign(this, p); } },
    };`,
    'gi/GObject': `export default {
        registerClass: (...a) => a[a.length - 1],
        // GJS's own description: "(DISPOSED)" once the object is gone (a test marks it).
        Object: class { toString() {
            return this?.[Symbol.for('fake-disposed')] ? '[object (DISPOSED) instance wrapper]' : '[object instance wrapper]';
        } },
        // GNOME 50's stage tells of lost pictures, GNOME 51's has no such signal: a test names what there is.
        signal_lookup: name => (globalThis.fake.stageSignals?.includes(name) ? 1 : 0),
        signal_handler_find: (obj, m) => globalThis.fake.gobject.find(obj, m),
        signal_handler_block: (obj, id) => globalThis.fake.gobject.block(obj, id),
        signal_handler_unblock: (obj, id) => globalThis.fake.gobject.unblock(obj, id),
    };`,
    'gi/Graphene': 'export default {Point3D: class {}, Point: class { constructor(p = {}) { Object.assign(this, p); } }};',
    'gi/Gio': `
        const fs = () => globalThis.fake.fs;
        class File {
            constructor(path) { this.path = path; }
            get_path() { return this.path; }
            get_basename() { return this.path.split('/').pop(); }
            get_child(name) { return new File(this.path + '/' + name); }
            get_parent() { return new File(this.path.split('/').slice(0, -1).join('/')); }
            query_info() {
                const f = fs().get(this.path);
                if (!f) throw new Error('No such file');
                return {get_file_type: () => 1, get_size: () => f.text.length};
            }
            load_contents() { return [true, new TextEncoder().encode(fs().get(this.path).text)]; }
            replace_contents(bytes, _etag, _backup, flags) {
                fs().set(this.path, {text: new TextDecoder().decode(bytes), flags});
                return [true, null];
            }
            delete() {
                if (!fs().delete(this.path)) throw new Error('No such file');
                return true;
            }
            equal(other) { return other?.path === this.path; }
            move(dest) {
                const f = fs().get(this.path);
                if (!f) throw new Error('No such file');
                fs().delete(this.path);
                fs().set(dest.path, {...f, moved: true});
                return true;
            }
            monitor_directory() {
                const m = {handlers: [], connect(_s, fn) { this.handlers.push(fn); return this.handlers.length; },
                    disconnect() { this.handlers = []; }, cancel() { this.cancelled = true; }};
                globalThis.fake.monitors?.push([this.path, m]);
                return m;
            }
        }
        export default {
            File: {new_for_path: p => new File(p), new_for_uri: u => new File(u)},
            FileQueryInfoFlags: {NOFOLLOW_SYMLINKS: 1}, FileType: {REGULAR: 1}, FileMonitorFlags: {WATCH_MOVES: 8},
            FileCreateFlags: {PRIVATE: 1, REPLACE_DESTINATION: 2}, FileCopyFlags: {OVERWRITE: 1},
            Settings: globalThis.fake?.Settings ?? class {},
            // D-Bus proxies: a test that needs them sets globalThis.fake.dbus (see power.test.mjs);
            // without it no service answers, as on a PC without them.
            BusType: {SYSTEM: 1, SESSION: 2}, DBusProxyFlags: {NONE: 0, DO_NOT_AUTO_START: 4},
            DBusProxy: {
                new_for_bus: (...a) => globalThis.fake.dbus?.new_for_bus(...a),
                new_for_bus_finish: res => {
                    if (res?.error) throw res.error;
                    return res.proxy;
                },
            },
            FileIcon: class { constructor(p) { this.file = p.file; } },
            Cancellable: class { cancel() { this._c = true; } is_cancelled() { return !!this._c; } },
            FileMonitorFlags: {NONE: 0, WATCH_MOVES: 8},
            // Programs the extension starts (the looks menu): a test answers them (fake.spawn).
            SubprocessFlags: {NONE: 0, STDOUT_PIPE: 2, STDERR_PIPE: 8, STDERR_SILENCE: 16},
            Subprocess: {new: (argv, flags) => globalThis.fake.spawn(argv, flags)},
            DBus: {get session() { return globalThis.fake.sessionBus; }},
            DBusCallFlags: {NONE: 0},
        };`,
    // GJS's own System module: gc() is counted (gcsweep.js).
    'system': 'export default {gc: () => globalThis.fake.gc?.()};',
    'resource/signalTracker.js': 'export const debugGetSignalTrackers = () => globalThis.fake.signalTrackers;',
    'gi/St': `export default {Corner: {TOPLEFT: 0, TOPRIGHT: 1, BOTTOMRIGHT: 2, BOTTOMLEFT: 3},
        Settings: {get: () => globalThis.fake.stSettings},
        get ReducedMotion() { return globalThis.fake.ReducedMotion; },     // GNOME 51 only: a test sets it
        ThemeContext: {get_for_stage: () => globalThis.fake.themeContext},
        Widget: globalThis.fake?.Widget ?? class {},
        // The lock screen widgets' labels and boxes: a test can hand in its own.
        Label: globalThis.fake?.St?.Label ?? class {}, BoxLayout: globalThis.fake?.St?.BoxLayout ?? class {},
        Icon: globalThis.fake?.St?.Icon ?? class {}};`,
    'resource/main.js': `export const layoutManager = globalThis.fake.layoutManager ??
            {uiGroup: globalThis.fake.ui, findMonitorForActor: () => null};
        export const messageTray = globalThis.fake?.messageTray ?? null;
        export const notify = (...a) => globalThis.fake?.notify?.(...a);
        export const wm = globalThis.fake.wm;
        export const panel = globalThis.fake.panel ?? {statusArea: {}};
        export const extensionManager = globalThis.fake.extensionManager;
        export const overview = globalThis.fake.overview;
        export const sessionMode = globalThis.fake.sessionMode;
        export const uiGroup = globalThis.fake.uiGroup;
        export const screenshotUI = globalThis.fake.screenshotUI;
        export const screenShield = globalThis.fake.screenShield;`,
    'resource/quickSettings.js': `export const QuickToggle = globalThis.fake.QuickToggle ?? class {};
        export const QuickMenuToggle = globalThis.fake.QuickMenuToggle ?? globalThis.fake.QuickToggle ?? class {};
        export const SystemIndicator = globalThis.fake.SystemIndicator ?? class {};`,
    // GNOME's turning circle (the looks menu's row while it applies): a test can hand in its own.
    'resource/animation.js': 'export const Spinner = globalThis.fake?.Spinner ?? class {};',
    'gi/Pango': 'export default {EllipsizeMode: {NONE: 0, START: 1, MIDDLE: 2, END: 3}};',
    // GNOME's notifications (updatenote.js): what is shown goes to fake.notes.
    'resource/messageTray.js': `export class Source { constructor(p) { Object.assign(this, p); }
            addNotification(n) { (globalThis.fake.notes ??= []).push(n); } }
        export class Notification { constructor(p) { Object.assign(this, p); } }`,
    'resource/background.js': 'export const BackgroundManager = globalThis.fake.BackgroundManager ?? class {};',
    'resource/fileUtils.js': 'export const loadInterfaceXML = () => "";',
    // GNOME's questions (power off, a password): their group is the layout manager's modalDialogGroup.
    'resource/modalDialog.js': `export const State = {OPENED: 0, CLOSED: 1, OPENING: 2, CLOSING: 3, FADED_OUT: 4};
        export const ModalDialog = globalThis.fake?.ModalDialog ?? class {};`,
    // GNOME's menus: a test can hand in its own, {actor, box, connect}.
    'resource/popupMenu.js': `export const PopupMenu = globalThis.fake?.PopupMenu ?? class {};
        const m = globalThis.fake?.popup ?? {};
        export const Ornament = {NONE: 0, DOT: 1, CHECK: 2, HIDDEN: 3, NO_DOT: 4};
        export const PopupMenuSection = m.PopupMenuSection ?? class {};
        export const PopupMenuItem = m.PopupMenuItem ?? class {};
        export const PopupImageMenuItem = m.PopupImageMenuItem ?? class {};
        export const PopupSeparatorMenuItem = m.PopupSeparatorMenuItem ?? class {};`,
    'resource/overviewControls.js': 'export const ControlsState = {HIDDEN: 0, WINDOW_PICKER: 1, APP_GRID: 2};',
    'resource/boxpointer.js': 'export class BoxPointer extends globalThis.fake.Actor {}',
    'resource/switcherPopup.js': 'export class SwitcherPopup extends globalThis.fake.Actor {}',
    // GNOME's Alt+Tab (alttab.js changes its app switcher): a test can hand in its own.
    'resource/altTab.js': `export const AppSwitcherPopup = globalThis.fake?.AppSwitcherPopup ??
        class AppSwitcherPopup { _select() {} _timeoutPopupThumbnails() {} };`,
    'resource/messageList.js': 'export const NotificationMessageGroup = globalThis.fake.NotificationMessageGroup ?? class {};',
    'glass': `export class GlassPane extends globalThis.fake.Actor {
        constructor(name) { super(); this.name = name; this.pad = globalThis.fake.pads?.[name] ?? 0; }
        setLook(look) { if (globalThis.fake.glassFails) throw new Error('forced test failure'); this._look = look; }
        setSources() {} setEdges(e, ends) { this.edges = e; this.ends = ends; } place() {} setMotion() {} setKeep() {} setPart(p) { this.part = p; }
        setRimEnd(px) { this.rimEnd = px; }
        setSlow(us) { this.slowUs = us; } setReadable(on) { this.readable = on; }
        setOnIce(fn) { this.onIce = fn; fn(false); } setShadeShed(v) { this._shadeShed = v; }
        setOnPad(fn) { this.onPad = fn; } shareIce(pane) { this.iceWith = pane; }
    }
    export const DEFAULT_LOOK = {};
    export function windowLanded() {}
    export const copying = {pane: null};
    export function holdPanes(key) { globalThis.fake.holds?.push(['hold', key]); }
    export function releasePanes(key) { globalThis.fake.holds?.push(['release', key]); }
    export function freezeSource() {} export function thawSource() {}
    export function moving() {} export function stopMoving() {} export function releaseAllPanes() {}
    export function setQuality(l) { globalThis.fake.quality = l; }
    export function getQuality() { return globalThis.fake.quality ?? 0; }
    export function setSmoothGlass(on) { globalThis.fake.smooth = on; }
    export function screenReadState() { return globalThis.fake.screenRead ?? 'yes'; }
    export function setFrost(f, k) { (globalThis.fake.frosts ??= []).push([f, k]); }
    export function getFrost() { return {frost: 0, flakes: globalThis.fake.flakes ?? 0, blur: 0}; }
    export function liquidNow(l) { return l * (1 - 0.75 * (globalThis.fake.flakes ?? 0)); }
    export function glassRenders() { return globalThis.fake.renders ?? 0; }
    export function stirAllPanes() { globalThis.fake.stirs = (globalThis.fake.stirs ?? 0) + 1; }
    export function shownPanes() { return globalThis.fake.shown ?? 0; }
    export function enterPaint() {}
    export function hasRedrawArea(ctx) { return Boolean(ctx.get_redraw_clip()); }
    export function paintCount() { return globalThis.fake.paints ?? 0; }
    export function wholePx(x, y, dir = 1) { return globalThis.fake.wholePx?.(x, y, dir) ?? y; }
    export function pictureRect(frame, buffer) { return globalThis.fake.pictureRect?.(frame, buffer) ?? buffer; }
    export function coglContext() { return 'cogl'; }
    // The real one tells of paints only while glass is drawn or someone holds them
    // (paint-leftovers.test.mjs); here every paint of the fake stage is told of.
    const told = new Map();
    export function tellOfPaints(who, on = true) {
        const ids = told.get(who);
        if (on && !ids) {
            told.set(who, [global.stage.connect('before-paint', (_s, view) => who.before(view)),
                global.stage.connect('after-paint', (_s, view) => who.after(view))]);
        } else if (!on && ids) {
            ids.forEach(id => global.stage.disconnect(id));
            told.delete(who);
        }
    }
    export function holdPaints(on) { globalThis.fake.heldPaints = (globalThis.fake.heldPaints ?? 0) + (on ? 1 : -1); }`,
};

export async function resolve(specifier, context, next) {
    if (specifier.startsWith('gi://'))
        return {url: `stub:gi/${specifier.slice(5)}`, shortCircuit: true};
    if (specifier.startsWith('resource://'))
        return {url: `stub:resource/${specifier.split('/').pop()}`, shortCircuit: true};
    if (specifier === './glass.js')
        return {url: 'stub:glass', shortCircuit: true};
    if (specifier === 'system')
        return {url: 'stub:system', shortCircuit: true};
    return next(specifier, context);
}

export async function load(url, context, next) {
    if (url.startsWith('stub:')) {
        if (!(url.slice(5) in STUBS))
            throw new Error(`no stub for ${url}`);
        return {format: 'module', source: STUBS[url.slice(5)], shortCircuit: true};
    }
    return next(url, context);
}
