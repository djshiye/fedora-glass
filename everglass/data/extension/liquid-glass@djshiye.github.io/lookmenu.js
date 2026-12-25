// The looks in the Glass tile's menu (quicktoggle.js): what the menu shows and what a click on
// one of its rows runs. The answers come from the Everglass program itself:
//
//   everglass looks --json          the saved looks and the presets, the one on the desktop
//                                      marked, and where Go back (or Go forward) leads
//   everglass apply --look ID --json, --preset NAME, --back, --forward
//                                      one click on a row: the same Apply as the app's
//
// so the menu marks a look exactly when the app's Home does, and its Go back is the app's.
// No GNOME Shell in here: the Node tests run it as it is (tests/js/look-menu.test.mjs).

import GLib from 'gi://GLib';

// Five saved looks (the one on the desktop always among them); the rest are in the app. With
// the five presets, Go back and a note, the open menu still fits a 2560x1440 screen at 125 %
// (measured on the test desktop); eight, as GNOME's Wi-Fi lists, ran off its bottom edge.
export const LOOKS_SHOWN = 5;
// A saved look's id, as settings.is_look_id has it: its file name, never an option or a path.
const LOOK_ID = /^[a-z0-9][a-z0-9-]{0,47}$/;
const PRESET_ID = /^[A-Z][A-Za-z]{0,31}$/;
const NAME_MAX = 40;

/**
 * The everglass program, or null. A user install (install.sh) puts it in ~/.local/bin,
 * which the Shell's PATH often lacks, so that folder first, as the extension's own settings
 * page (prefs.js) does; then the one on PATH (the package's /usr/bin). Without it the tile is
 * the plain Glass switch it always was.
 */
export function findProgram() {
    try {
        // The app was called Fedora Glass up to 1.9.2, and so was its command.
        for (const name of ['everglass', 'fedora-glass']) {
            const local = GLib.build_filenamev([GLib.get_home_dir(), '.local', 'bin', name]);
            if (GLib.file_test(local, GLib.FileTest.IS_EXECUTABLE))
                return local;
        }
        return GLib.find_program_in_path('everglass') ?? GLib.find_program_in_path('fedora-glass') ?? null;
    } catch {
        return null;
    }
}

/** A name for one line of a menu: no line breaks or control characters, at most 40 letters. */
function oneLine(text) {
    // eslint-disable-next-line no-control-regex
    return [...String(text).replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]+/g, ' ').trim()].slice(0, NAME_MAX).join('');
}

function rows(list, idOk) {
    if (!Array.isArray(list))
        return null;
    const out = [];
    for (const x of list) {
        if (!x || typeof x.id !== 'string' || !idOk.test(x.id) || typeof x.name !== 'string')
            continue;
        out.push({id: x.id, name: oneLine(x.name) || x.id, current: x.current === true});
    }
    return out;
}

/**
 * What `everglass looks --json` printed, made safe: {looks, presets, step} or null when it
 * isn't that (an older program, a crash). `step` is {kind: 'back'|'forward', to, when} or null.
 */
export function readLooks(text) {
    let d;
    try {
        d = JSON.parse(String(text ?? '').trim().split('\n').pop());
    } catch {
        return null;
    }
    if (!d || typeof d !== 'object' || d.version !== 1)
        return null;
    const looks = rows(d.looks, LOOK_ID), presets = rows(d.presets, PRESET_ID);
    if (!looks || !presets)
        return null;
    const s = d.step;
    const step = s && (s.kind === 'back' || s.kind === 'forward')
        ? {kind: s.kind, to: typeof s.to === 'string' ? oneLine(s.to) : '', when: typeof s.when === 'string' ? oneLine(s.when) : ''}
        : null;
    return {looks, presets, step};
}

/** The saved looks the menu lists: all of them, or the first few and always the one on the desktop. */
export function shownLooks(looks, max = LOOKS_SHOWN) {
    if (looks.length <= max)
        return looks;
    const shown = looks.slice(0, max);
    const on = looks.find(x => x.current);
    if (on && !shown.includes(on))
        shown[max - 1] = on;
    return shown;
}

/**
 * How many saved looks the open menu can list and still stay on the screen, with room kept
 * for what an Apply may add (a note, its action, Go back): fewer on a small screen or with
 * Large Text, never fewer than one (the look on the desktop). Heights in the same pixels.
 */
export function looksThatFit({shown, rowHeight, menuHeight, quickSettingsHeight, screenHeight, reserve = 0}) {
    if (!(rowHeight > 0) || !(screenHeight > 0) || !(shown > 0))
        return shown;
    const over = quickSettingsHeight + menuHeight + reserve - screenHeight;
    if (!(over > 0))
        return shown;
    return Math.max(1, shown - Math.ceil(over / rowHeight));
}

/** The name under "Glass" on the tile: the look on the desktop, a saved one before a preset. */
export function currentName(data) {
    if (!data)
        return null;
    return data.looks.find(x => x.current)?.name ?? data.presets.find(x => x.current)?.name ?? null;
}

/** A row's key: what stays the same while the menu is open, so the row (and its focus) does too. */
export function keyOf(kind, id = '') {
    return kind === 'step' ? 'step' : `${kind}:${id}`;
}

/**
 * The command a click on a row runs, as separate words (never through a shell): only ids
 * the program itself listed, so nothing a person typed ever becomes an option.
 */
export function argsFor(kind, id, data) {
    if (kind === 'look' && LOOK_ID.test(id) && data?.looks.some(x => x.id === id))
        return ['apply', '--look', id, '--json'];
    if (kind === 'preset' && PRESET_ID.test(id) && data?.presets.some(x => x.id === id))
        return ['apply', '--preset', id, '--json'];
    if (kind === 'step' && data?.step)
        return ['apply', `--${data.step.kind}`, '--json'];
    return null;
}

/**
 * How an Apply from the menu ended, from what the program printed and its exit code:
 * 'applied', 'partly' (some parts failed, the rest has the look), 'stopped' (nothing changed,
 * the look before stays) or 'refused' (nothing tried: the look is gone, or Go back was used
 * up elsewhere). `logout`: a log out finishes it.
 */
export function outcomeOf(stdout, exitCode) {
    let d = null;
    try {
        d = JSON.parse(String(stdout ?? '').trim().split('\n').pop());
    } catch {}
    if (d && ['applied', 'partly', 'stopped', 'refused'].includes(d.outcome))
        return {outcome: d.outcome, logout: d.logout === true};
    // No answer to read (an older program, or one that crashed before it got going).
    return {outcome: exitCode === 0 ? 'applied' : exitCode === 2 ? 'refused' : 'stopped', logout: false};
}

/**
 * What the menu says after an Apply, under the looks: {kind, text} or null for nothing (the
 * check that moved says it). `words` are the translated sentences (quicktoggle.js).
 */
export function noteFor(result, paused, words) {
    if (!result)
        return null;
    const {outcome, logout} = result;
    if (outcome === 'stopped')
        return {kind: 'problem', text: words.stopped};
    if (outcome === 'refused')
        return {kind: 'problem', text: words.gone};
    if (outcome === 'partly')
        return {kind: 'problem', text: words.partly};
    if (logout)
        return {kind: 'logout', text: words.logout};
    if (paused)
        return {kind: 'info', text: words.paused};
    return null;
}
