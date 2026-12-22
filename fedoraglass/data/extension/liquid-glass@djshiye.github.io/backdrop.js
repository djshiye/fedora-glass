// Behind GNOME's overview: your wallpaper, blurred, and kept off the words on it.
//
// The names of apps stand right on this picture, with no card under them. So it gives way where
// it has to, pixel by pixel. Under the light style's dark words, what is too dark gets lighter;
// under the dark style's white words, what is too bright gets darker. The rest of the wallpaper
// keeps its own colours. Up to 1.7.20 it was dimmed by the same share everywhere: over a white
// wallpaper white names had 1.3 to 1 in the light style and 2.5 in the dark one.

import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {Shader, ShaderBase, withShader} from './glsl.js';

// The limits are linear Y, worked out in render/glass.py (overview_tone). Both are eased into, as
// the glass's own are (glass.js), so no line shows where they begin.
const TONE_SHADER = `
uniform float dim;       // how much of the wallpaper's brightness is kept, 0..1
uniform float floor_y;   // 0 = off; the darkest it may get
uniform float ceil_y;    // 0 = off; the brightest it may get

void main() {
    const vec3 Y = vec3(0.2126, 0.7152, 0.0722);
    vec4 px = texture2D(cogl_sampler0, cogl_tex_coord_in[0].st);
    vec3 lin = pow(max(px.rgb * dim, vec3(0.0)), vec3(2.2));
    float y = dot(lin, Y);
    if (ceil_y > 0.0) {
        float knee = 0.3 * ceil_y, room = ceil_y - knee;
        if (y > knee)
            lin *= (knee + room * (1.0 - exp((knee - y) / room))) / y;
    }
    if (floor_y > 0.0) {
        float knee = min(1.5 * floor_y, 0.95), room = knee - floor_y;
        if (y < knee) {
            float to = knee - room * (1.0 - exp((y - knee) / room));
            // Lighter in its own colour, not in plain white: a purple night turns into a
            // lilac haze, not into grey. Near black there is no colour to speak of.
            float most = max(lin.r, max(lin.g, lin.b));
            vec3 milk = mix(vec3(1.0), lin / max(most, 1e-4), 0.45 * smoothstep(0.0, 0.02, most));
            lin = mix(lin, milk, clamp((to - y) / max(dot(milk, Y) - y, 1e-4), 0.0, 1.0));
        }
    }
    cogl_color_out = vec4(pow(lin, vec3(1.0 / 2.2)) * px.a, px.a) * cogl_color_in.a;
}
`;

const TONE = new Shader(TONE_SHADER);

const ToneEffect = GObject.registerClass(
withShader(class FedoraGlassTone extends ShaderBase {
    setTone(values) {
        TONE.set(this, values);
        this.queue_repaint();
    }
}, TONE));

export class OverviewBackdrop {
    constructor(cfg) {
        this.actor = new Clutter.Actor({name: 'fedora-glass-overview', clip_to_allocation: true, reactive: false});
        this.actor.add_constraint(new Clutter.BindConstraint({source: global.stage, coordinate: Clutter.BindCoordinate.ALL}));
        // The tone is set before the blur, which keeps its finished picture: neither runs again
        // while the overview moves on top.
        this._clone = new Clutter.Clone({source: Main.layoutManager._backgroundGroup});
        this._tone = new ToneEffect();
        this._clone.add_effect(this._tone);
        this.actor.add_child(this._clone);
        this._blur = new Shell.BlurEffect({mode: Shell.BlurMode.ACTOR});
        this.actor.add_effect(this._blur);
        Main.layoutManager.overviewGroup.insert_child_at_index(this.actor, 0);
        this.update(cfg);
    }

    update(cfg) {
        const o = cfg.overview;
        this.actor.visible = o.enabled;
        this._blur.radius = o.blur;
        this._blur.brightness = 1;
        this._tone.setTone({dim: o.brightness, floor_y: o.floor, ceil_y: o.ceiling});
    }

    destroy() {
        this.actor.destroy();
    }
}
