// A taskbar icon still under the pointer after its app's launch bounce (you clicked it to
// start the app and left the pointer there) goes back to its hover lift, as it does after
// a window lands in it. It used to settle flat and stay so until the pointer left and came back.
import assert from 'node:assert/strict';
import {test} from 'node:test';

import {Actor, makeFake} from './anim-fake.mjs';

const {fake, advance} = makeFake();
fake.fs = new Map();
const app = {id: 'files', state: 0};
const inner = new Actor({width: 48, height: 40});
const icon = new Actor({app, _iconContainer: inner, hover: false, _container: new Actor()});
const panel = new Actor({taskbar: {_getAppIcons: () => [icon]}, statusArea: {}});
globalThis.global.dashToPanel = Object.assign(new Actor(), {panels: [panel]});

const {Animations} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/animations.js');
const {cleanMotion} = await import('../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/curves.js');

const snap = a => ({sx: +a.scale_x.toFixed(3), ty: +a.translation_y.toFixed(2)});

function state(s) {
    app.state = s;
    fake.appSystem.emit('app-state-changed', app);
}

function run(hovered) {
    const an = new Animations({animations: cleanMotion({hover: {preset: 'spring'}, launch: {preset: 'bounce'}}),
        glide: {enabled: false}});
    icon.hover = true;
    icon.emit('notify::hover');
    for (let i = 0; i < 40; i++)
        advance(16);
    const lifted = snap(inner);
    state(1);    // starting: the icon bounces
    for (let i = 0; i < 30; i++)
        advance(16);
    if (!hovered) {
        icon.hover = false;
        icon.emit('notify::hover');
    }
    state(2);    // running: the bounce lands
    for (let i = 0; i < 80; i++)
        advance(16);
    const end = snap(inner);
    an.destroy();
    state(0);
    icon.hover = false;
    return {lifted, end};
}

test('the icon under the pointer is lifted again once its launch bounce lands', () => {
    const {lifted, end} = run(true);
    assert.ok(lifted.sx > 1.03 && lifted.ty < -1, 'the icon should be lifted before the click');
    assert.deepEqual(end, lifted);
});

test('the pointer left during the launch: the icon ends at rest', () => {
    const {end} = run(false);
    assert.deepEqual(end, {sx: 1, ty: 0});
});
