// A genie draws the window into a texture as big as the way from the window to its icon, at
// twice the screen's px at 125 %. Up to 2.0.3 each one stayed in graphics memory until GJS next
// collected: a few windows minimized and brought back left hundreds of MB. The next genie of
// the same size now draws into the last one's.
import assert from 'node:assert/strict';
import {test} from 'node:test';

import {makeFake, windowActor} from './anim-fake.mjs';

const {fake, shellwm, advance} = makeFake();
fake.fs = new Map();
const Clutter = (await import('gi://Clutter')).default;
let effect = null, made = 0;
Object.assign(Clutter.ShaderEffect.prototype, {set_uniform_float() {}, queue_repaint() { effect = this; },
    vfunc_create_texture(...args) { made++; return {args}; }});
const {Animations} = await import('../../everglass/data/extension/liquid-glass@djshiye.github.io/animations.js');
const {cleanMotion} = await import('../../everglass/data/extension/liquid-glass@djshiye.github.io/curves.js');
const animations = () => new Animations({animations: cleanMotion({minimize: {preset: 'genie'}}), glide: {enabled: false}});

function genie() {
    const a = windowActor(fake);
    effect = null;
    shellwm.emit('minimize', a);
    advance(16);
    assert.ok(effect, 'a genie plays');
    return {a, effect};
}
const land = () => { for (let i = 0; i < 200; i++) advance(16); };

test('the next genie of the same size uses the last one\'s texture', () => {
    const an = animations();
    const one = genie().effect.vfunc_create_texture({}, 900, 700);
    land();
    const two = genie().effect.vfunc_create_texture({}, 900, 700);
    assert.equal(two, one);
    land();
    // GNOME 50 passes no Cogl context.
    assert.equal(genie().effect.vfunc_create_texture(900, 700), one);
    land();
    assert.equal(made, 1);
    assert.notEqual(genie().effect.vfunc_create_texture({}, 800, 700), one, 'another size makes its own');
    land();
    an.destroy();
});

test('two genies at once never share one', () => {
    const an = animations();
    const a = genie().effect, b = genie().effect;
    assert.notEqual(a.vfunc_create_texture({}, 900, 700), b.vfunc_create_texture({}, 900, 700));
    land();
    an.destroy();
});
