.pragma library

// The glass recipe, read from the theme's tokens (Backend.tokens, or a look tile's own):
// how a part of the desktop blurs, bends, tints and lights its glass, as the Shell extension
// draws it after Apply (render/glass.py). One copy for every picture of the glass in the app:
// the preview (PreviewDesktop.qml), its edge close-up and the look tiles (LookGlass.qml).

// How much of its frost each part blurs on the desktop (render/glass.py FROST_SCALE): a thin
// bar shows the lens best with a light blur, menus hold text and want more.
var FROST_SCALE = { panel: 0.35, arcmenu: 1.2, quicksettings: 1.2, calendar: 1.2, overview: 1.0 }

function frost(t) { return t.frost !== undefined ? t.frost : 0.45 }
function dark(t) { return t.dark !== undefined ? t.dark : true }

// The look of one part (panel, arcmenu, windows, ...): its own tint, roundness, frost and
// lens when the user set them, the global ones otherwise. See Tokens.parts.
function part(t, name, key, fallback) {
    const p = t.parts ? t.parts[name] : undefined
    return p && p[key] !== undefined ? p[key] : fallback
}

// A part's glass look as the extension gets it after Apply (render/glass.py preview_looks):
// its edge reflections, the line along its edge, its smoke and brightness ceiling, its veil.
function look(t, name, key, fallback) {
    const l = t.looks && name ? t.looks[name] : undefined
    return l && l[key] !== undefined && l[key] !== null ? l[key] : fallback
}

// A colour the desktop's numbers give as [r, g, b].
function rgb(v) { return Qt.rgba(v[0], v[1], v[2], 1) }

function withAlpha(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }

function partBlur(t, name) { return Math.round(part(t, name, "blur", t.blur_radius || 0) * (FROST_SCALE[name] ?? 1)) }

// The same lens the Shell extension draws (see render/glass.py), in desktop px.
function lensBend(t) { return t.lens_bend !== undefined ? t.lens_bend : 16 - 11 * frost(t) }
function lensWidth(t) { return t.lens_width !== undefined ? t.lens_width : 20 - 8 * frost(t) }
function dispersion(t) { return t.dispersion !== undefined ? t.dispersion : 0.35 - 0.28 * frost(t) }
function vivid(t) { return t.vibrancy !== undefined ? (t.vibrancy - 1) * 0.5 : 0 }
function sheen(t) { return t.highlight ? Math.min(1, t.highlight.a * 1.6) : 0 }
function brightness(t) { return ((t.blur_brightness || 1) - 1) * 0.35 }

// The theme's veil over a part's glass, as the Shell theme paints it on the desktop:
// a thin coat of the surface colour (and on a menu its own soft shadow under that, which
// St spreads over the whole box), over the glass's own smoke (haze) or milk (lift). Where
// the theme paints no veil, `fallback`.
function veilTint(t, name, on, fallback) {
    const v = on && (look(t, name, "haze", 0) > 0 || look(t, name, "lift", 0) > 0) ? look(t, name, "veil", null) : null
    if (!v || v.length !== 4) return fallback
    const a = 1 - (1 - v[3]) * (1 - look(t, name, "shade", 0))
    return a > 0.001 ? Qt.rgba(v[0] * v[3] / a, v[1] * v[3] / a, v[2] * v[3] / a, a) : fallback
}

// Edge reflections per part (the Reflections slider under Parts): the rim's strength
// scaled by that part's own share of the global reflections.
function rimFor(t, name) {
    const h = t.highlight
    if (!h) return "transparent"
    const p = name && t.parts ? t.parts[name] : undefined
    if (!p || p.glare === undefined) return h
    const g = t.glare || 0
    const a = g > 0.001 ? h.a * p.glare / g : p.glare * (dark(t) ? 0.55 : 1.3)
    return withAlpha(h, Math.min(1, a))
}
