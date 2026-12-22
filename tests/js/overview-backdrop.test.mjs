// The picture behind GNOME's overview (backdrop.js): the names of apps stand right on it, so the
// wallpaper gives way wherever it would take their contrast. What the limits do to every colour
// is worked out in tests/test_overview_readable.py; here is how they get to the screen.
import assert from 'node:assert/strict';
import {test} from 'node:test';

class Actor {
    constructor(props = {}) {
        this.children = [];
        this.effects = [];
        Object.assign(this, props);
    }
    add_constraint(c) {
        this.constraint = c;
    }
    add_effect(e) {
        this.effects.push(e);
    }
    add_child(c) {
        this.children.push(c);
    }
    insert_child_at_index(c, i) {
        this.children.splice(i, 0, c);
        c.parent = this;
    }
    destroy() {
        this.parent.children = this.parent.children.filter(c => c !== this);
    }
}

/** GNOME's effect: every uniform by its name, as the shader would get it. */
class ShaderEffect {
    constructor() {
        this.names = [];
        this.uniforms = {};
        this.repaints = 0;
    }
    get_uniform_location(name) {
        if (!this.names.includes(name))
            this.names.push(name);
        return this.names.indexOf(name);
    }
    set_uniform_float(loc, _n, [value]) {
        this.uniforms[this.names[loc]] = value;
    }
    queue_repaint() {
        this.repaints++;
    }
}

const words = {name: 'the overview'};
const overviewGroup = new Actor({children: [words]});
const wallpaper = {name: 'the wallpaper'};
globalThis.fake = {Actor, Clone: Actor, ShaderEffect, layoutManager: {overviewGroup, _backgroundGroup: wallpaper}};
globalThis.global = {stage: {}};

const ext = '../../fedoraglass/data/extension/liquid-glass@djshiye.github.io/';
const {OverviewBackdrop} = await import(`${ext}backdrop.js`);
const {parse} = await import(`${ext}config.js`);

const cfg = overview => parse(JSON.stringify({overview}));

test('the limits for the words reach the shader, and nothing else dims the picture', () => {
    const b = new OverviewBackdrop(cfg({enabled: true, blur: 30, brightness: 0.74, floor: 0.328, ceiling: 0}));
    const [clone] = b.actor.children;
    assert.equal(clone.source, wallpaper);
    const [tone] = clone.effects, [blur] = b.actor.effects;
    assert.deepEqual(tone.uniforms, {dim: 0.74, floor_y: 0.328, ceil_y: 0});
    // Any dimming after the limits would push the wallpaper back over them.
    assert.equal(blur.brightness, 1);
    assert.equal(blur.radius, 30);
    // The blur keeps its finished picture while the overview moves. The tone lies under it, so
    // it does not run for every frame of that either.
    assert.ok(!clone.effects.includes(blur) && !b.actor.effects.includes(tone));
    assert.equal(overviewGroup.children[0], b.actor, 'under everything the overview shows');
    b.destroy();
    assert.deepEqual(overviewGroup.children, [words]);
});

test('another style or look is taken over while it runs', () => {
    const b = new OverviewBackdrop(cfg({brightness: 0.7, floor: 0.328}));
    const [tone] = b.actor.children[0].effects;
    const before = tone.repaints;
    b.update(cfg({brightness: 0.5, ceiling: 0.081}));
    assert.deepEqual(tone.uniforms, {dim: 0.5, floor_y: 0, ceil_y: 0.081});
    assert.ok(tone.repaints > before);
    b.update(cfg({enabled: false}));
    assert.equal(b.actor.visible, false);
    b.destroy();
});

test('settings written by an older version have no limits; broken ones are kept in range', () => {
    const limits = overview => {
        const {floor, ceiling} = cfg(overview).overview;
        return [floor, ceiling];
    };
    assert.deepEqual(limits({enabled: true, blur: 40, brightness: 0.7}), [0, 0]);
    assert.deepEqual(limits({floor: 7, ceiling: -1}), [0.95, 0]);
    assert.deepEqual(limits({floor: 'high', ceiling: null}), [0, 0]);
});
