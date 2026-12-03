// Loader hooks for weather-frost-rebase.test.mjs: like extension-stubs.mjs, but frost.js is
// the real one, so the weather frost's kept reading can be followed through extension.js.
const EXPORTS = {
    'animations.js': ['Animations'], 'arcrescue.js': ['ArcMenuRescue'], 'config.js': ['Config'],
    'desktop.js': ['DesktopBehaviour'], 'lock.js': ['LockGlass'], 'lockwidgets.js': ['LockWidgets'],
    'popupstyle.js': ['PopupStyle'], 'paused.js': ['PausedStyle'], 'pausestate.js': ['PauseState'], 'safety.js': ['Safety', 'guarded'], 'speed.js': ['Speed'],
    'surfaces.js': ['GlassManager'], 'quicktoggle.js': ['GlassSwitch'], 'themetidy.js': ['UserThemesTidy'], 'gcsweep.js': ['SettingsSweep'], 'tuning.js': ['effectiveConfig'], 'windows.js': ['Windows', 'allSolid'], 'updatenote.js': ['UpdateNote'],
    'Extension': ['Extension'],
};

export async function resolve(specifier, context, next) {
    if (specifier === 'resource:///org/gnome/shell/extensions/extension.js')
        return {url: 'stubmod:Extension', shortCircuit: true};
    if (context.parentURL?.endsWith('/liquid-glass@djshiye.github.io/extension.js') && specifier.startsWith('./') && specifier !== './frost.js')
        return {url: `stubmod:${specifier.slice(2)}`, shortCircuit: true};
    return next(specifier, context);
}

export async function load(url, context, next) {
    if (url.startsWith('stubmod:')) {
        const name = url.slice(8);
        if (!(name in EXPORTS))
            throw new Error(`no stub for ${name}`);
        // GNOME's Extension is a base class; the rest are called with or without new, and a
        // plain function that returns an object works for both.
        // The update note is left out unless a test hands one in: it only shows a notification.
        if (name === 'updatenote.js')
            return {format: 'module', shortCircuit: true, source: `export const UpdateNote = function (...a) {
                return globalThis.fakeMods['updatenote.js']?.UpdateNote(...a) ?? {destroy() {}}; };`};
        const source = name === 'Extension' ? 'export class Extension {}' : EXPORTS[name]
            .map(n => `export const ${n} = function (...a) { return globalThis.fakeMods['${name}'].${n}(...a); };`)
            .join('\n');
        return {format: 'module', source, shortCircuit: true};
    }
    return next(url, context);
}
