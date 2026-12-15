// A window closed or minimized while it still opens with the genie: the window itself
// is at opacity 0 under the genie copy, and the close or minimize that followed started
// from that, so it played unseen: the window just vanished.
import assert from 'node:assert/strict';
import {test} from 'node:test';

import {makeFake, windowActor} from './anim-fake.mjs';

const {fake, shellwm, log, advance} = makeFake();
fake.fs = new Map();
// The genie's shader effect, as far as the genie uses it.
const Clutter = (await import('gi://Clutter')).default;
Object.assign(Clutter.ShaderEffect.prototype, {set_uniform_float() {}, queue_repaint() {}});
const {Animations} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/animations.js');
const {cleanMotion} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/curves.js');

for (const [what, signal, preset, completed] of [
    ['closed', 'destroy', 'scalefade', 'completed_destroy'],
    ['closed', 'destroy', 'spring', 'completed_destroy'],
    ['minimized', 'minimize', 'spring', 'completed_minimize'],
    ['minimized', 'minimize', 'scalefade', 'completed_minimize'],
]) {
    test(`${what} (${preset}) while it opens with the genie: it is seen going`, () => {
        const an = new Animations({animations: cleanMotion({open: {preset: 'genie'}, minimize: {preset},
            close: {preset}}), glide: {enabled: false}});
        const a = windowActor(fake);
        log.length = 0;
        shellwm.emit('map', a);
        advance(16);
        advance(16);
        assert.equal(a.opacity, 0, 'under the genie copy the window itself is unseen');
        shellwm.emit('kill-window-effects', a);
        shellwm.emit(signal, a);
        advance(16);
        assert.ok(a.opacity > 100, `the window ${what} unseen (opacity ${a.opacity})`);
        const seen = [a.opacity];
        for (let i = 0; i < 8; i++) {
            advance(16);
            seen.push(a.opacity);
        }
        assert.ok(seen.every(o => o > 0), `the window was unseen while ${what}: ${seen}`);
        an.destroy();
        assert.equal(log.filter(l => l[0] === completed).length, 1);
    });
}
