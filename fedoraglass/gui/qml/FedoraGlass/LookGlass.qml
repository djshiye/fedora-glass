import QtQuick
import "glassrecipe.js" as Recipe

// A part's glass (the panel, a menu, ...) as the desktop draws it after Apply, from the
// theme's tokens `t`: its blur, lens, rainbow split, light on the edge, smoke or milk. The
// preview's panes (PreviewDesktop.qml ShellGlass) and the look tiles (LookTile.qml) are
// this, so a tile shows the same glass the preview does. `deskScale`: px here per desktop px.
GlassSurface {
    id: lg
    property var t: ({})
    property string part: ""
    property real deskScale: 1
    // Off (the Glass effects switches, the glass app switch, Reduce transparency): the
    // theme's own surface with a plain edge, and nothing blurred or bent behind it.
    property bool glass: true
    property bool reduceTransparency: false
    // Weather frost: {blur, frost, flakes}, none by default.
    property var ice: ({})
    // The rainbow split is a px or two on the desktop; at a small size that falls under a
    // pixel, so it is drawn as wide as it looks at full size. At full size: 1.
    property real fringeScale: Math.min(4.5, 1.8 / Math.max(0.33, deskScale))
    // The theme's veil over this part's glass: what the Shell theme paints on it.
    readonly property color veil: Recipe.veilTint(t, part, glass, Recipe.part(t, part, part === "panel" ? "chrome" : "popover", "transparent"))

    desktopBlur: true       // as blurred as on the desktop (GlassSurface)
    blurRadius: (!glass ? 0 : part ? Recipe.partBlur(t, part) * deskScale : (t.blur_radius || 0) * deskScale)
                + (glass ? (ice.blur || 0) * deskScale : 0)
    brightness: glass ? Recipe.brightness(t) : 0
    frost: glass ? ice.frost || 0 : 0
    flakes: glass ? ice.flakes || 0 : 0
    iceScale: deskScale
    saturation: glass && !reduceTransparency ? Math.min(1, Recipe.vivid(t)) : 0
    refraction: !glass || reduceTransparency ? 0 : (part ? Recipe.part(t, part, "lens_bend", 0) : Recipe.lensBend(t)) * deskScale
    bezel: Math.max(4, (part ? Recipe.part(t, part, "lens_width", 0) : Recipe.lensWidth(t)) * deskScale)
    fringe: glass && !reduceTransparency ? Recipe.dispersion(t) * fringeScale : 0
    bleed: glass ? Recipe.look(t, part, "bleed", 0) : 0      // only the parts with app icons have any
    sheen: part && t.glare > 0 ? Math.min(1, Recipe.sheen(t) * Recipe.part(t, part, "glare", t.glare) / t.glare) : Recipe.sheen(t)
    rim: glass ? Recipe.rimFor(t, part) : "transparent"
    // The desktop's numbers: reflections as strong as the part's glare, the lens of the
    // panel and menus, and dark glass's smoke and brightness ceiling (glass.js).
    glare: rim.a > 0.001 ? Recipe.look(t, part, "highlight", t.glare || 0) : 0
    rimStrength: rim.a > 0.001 ? Recipe.look(t, part, "rim", 0.85) : 0
    lensShare: glass ? 1 : 0
    haze: glass ? Recipe.look(t, part, "haze", 0) : 0
    ceiling: glass ? Recipe.look(t, part, "ceiling", 0) : 0
    lift: glass ? Recipe.look(t, part, "lift", 0) : 0
    milk: Recipe.rgb(Recipe.look(t, part, "milk", [0.96, 0.965, 0.98]))
    floorY: glass ? Recipe.look(t, part, "floor", 0) : 0
    edge: t.edge || "transparent"
    rimWidth: Math.max(0.8, 1.6 * deskScale)
    shadowColor: t.shadow || "transparent"
    shadowBlur: 40 * deskScale
    shadowY: 10 * deskScale

    Rectangle {     // the theme's 1 px edge, drawn when the glass doesn't draw its own
        anchors.fill: parent
        z: 10
        visible: !lg.glass
        radius: lg.radius
        color: "transparent"
        border.width: 1
        border.color: lg.t.edge || "transparent"
    }
}
