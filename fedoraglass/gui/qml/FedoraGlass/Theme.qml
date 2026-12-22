pragma Singleton
import QtQuick
import FedoraGlass.Core

// The customizer's own look. It follows GNOME's light/dark style and the
// accent being edited; the preview uses the theme's real Tokens instead.
QtObject {
    readonly property bool dark: Backend.uiDark
    readonly property color accent: Backend.uiAccent
    readonly property color accentFg: Backend.uiAccentFg
    readonly property color accentLine: Backend.uiAccentLine    // thin lines and dots: brighter, as nothing is read on them
    readonly property color accentText: Backend.uiAccentText

    // How this app's own buttons and cards look: the style picked under Glass, by the same table
    // the desktop's are drawn from (render/buttons.py, through Backend).
    readonly property var buttons: Backend.uiButtons
    readonly property color ring: buttons.ring      // keyboard focus

    // Real glass lies behind the window (the extension says so): its own fills turn into veils,
    // as solid as other apps' windows are. Without it the window is a picture of glass, solid.
    readonly property bool glass: Backend.windowGlass
    readonly property color veilSide: dark ? Qt.rgba(0.072, 0.076, 0.096, Backend.windowVeil.side)
                                           : Qt.rgba(0.950, 0.957, 0.975, Backend.windowVeil.side)
    readonly property color veilPage: dark ? Qt.rgba(0.062, 0.065, 0.082, Backend.windowVeil.page)
                                           : Qt.rgba(0.968, 0.973, 0.985, Backend.windowVeil.page)

    readonly property color base: dark ? "#101116" : "#eceef3"
    readonly property color scrim: dark ? Qt.rgba(0.06, 0.063, 0.08, 0.80) : Qt.rgba(0.945, 0.95, 0.965, 0.93)
    readonly property color surface: dark ? Qt.rgba(1, 1, 1, 0.045) : Qt.rgba(1, 1, 1, 0.70)
    readonly property color surfaceHi: dark ? Qt.rgba(1, 1, 1, 0.075) : Qt.rgba(1, 1, 1, 0.92)
    readonly property color sheet: dark ? Qt.rgba(0.11, 0.115, 0.14, 1) : Qt.rgba(0.975, 0.978, 0.985, 1)
    readonly property color well: dark ? Qt.rgba(1, 1, 1, 0.075) : Qt.rgba(0, 0, 0, 0.06)
    // A field to type in, and the groove a chosen segment lies in: let into the surface.
    readonly property color field: dark ? Qt.rgba(0, 0, 0, 0.20) : Qt.rgba(1, 1, 1, 0.62)
    readonly property color wellHi: dark ? Qt.rgba(1, 1, 1, 0.12) : Qt.rgba(0, 0, 0, 0.09)
    readonly property color border: dark ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(0, 0, 0, 0.08)
    readonly property color borderHi: dark ? Qt.rgba(1, 1, 1, 0.14) : Qt.rgba(0, 0, 0, 0.13)
    readonly property color rim: dark ? Qt.rgba(1, 1, 1, 0.11) : Qt.rgba(1, 1, 1, 1.0)
    readonly property color divider: dark ? Qt.rgba(1, 1, 1, 0.07) : Qt.rgba(0, 0, 0, 0.07)
    // The shade where a column scrolls on under an edge.
    readonly property color scrollShade: dark ? Qt.rgba(0, 0, 0, 0.60) : Qt.rgba(0.08, 0.1, 0.18, 0.22)
    readonly property color hover: dark ? Qt.rgba(1, 1, 1, 0.06) : Qt.rgba(0, 0, 0, 0.045)
    readonly property color pressed: dark ? Qt.rgba(1, 1, 1, 0.11) : Qt.rgba(0, 0, 0, 0.085)
    readonly property color knob: "#ffffff"
    readonly property color shadow: dark ? Qt.rgba(0, 0, 0, 0.55) : Qt.rgba(0.08, 0.1, 0.18, 0.20)

    // The desktop's own text colours (palette.py fg, fg_dim, fg_hint).
    readonly property color text: dark ? "#f4f5f9" : "#1a1b20"
    readonly property color textDim: alpha(text, dark ? 0.76 : 0.76)
    readonly property color textFaint: alpha(text, dark ? 0.64 : 0.68)

    readonly property color good: dark ? "#4ad48a" : "#1b8a4b"
    readonly property color warn: dark ? "#f5c04f" : "#9a6500"
    readonly property color bad: dark ? "#ff8484" : "#cc2f3e"

    readonly property string mono: Backend.monoFont

    // Type scale (px) and 8 px spacing grid. A page has three sizes: its name (fsHeading), what is
    // read or pressed (fsBody, and the same in bold for a card's title) and captions (fsSmall).
    readonly property int fsSmall: 13
    readonly property int fsBody: 14
    readonly property int fsTitle: 14
    readonly property int fsHeading: 20
    readonly property int fsHero: 26
    readonly property int gap: 8

    // The window's content (header and pages, not the popup overlay): what
    // popups capture to draw real glass. Set from Main.qml.
    property Item backdrop: null
    // The room the window's shadow takes round it, and the window's corners: a dimmed window is
    // dimmed to its own edge, not over its shadow. Set from Main.qml.
    property real windowMargin: 0
    property real windowRadius: 0
    // Dots of the screen per px (1.25 at 125 %; QML's Screen says 2 there), set from Main.qml, and
    // how thick a thin line is in px so that it is whole dots.
    property real dpr: 1
    readonly property real hair: Math.max(1, Math.round(dpr)) / dpr

    // One corner scale for the app (fedoraglass/radius.py at its default base, 18). The app's own
    // chrome is fixed: it does not follow the user's radius slider, which only styles the desktop.
    //   rXs  small things inside a surface (hover tiles, menu rows)
    //   rS   buttons, fields, dropdown buttons, tooltips, nested panels
    //   rM   cards, popups and menus, banners
    //   rL   the window and sheets
    // Capsules (switch, slider, chips, the segmented pill) use height / 2 instead.
    readonly property int rXs: 8
    readonly property int rS: 12
    readonly property int rM: 16
    readonly property int rL: 24
    // (app code uses these four; there is no separate card or control radius)

    // With GNOME's Reduce animation on, everything in this window changes at once as well.
    readonly property bool moves: Backend.systemAnimations
    readonly property int fast: moves ? 150 : 0
    readonly property int normal: moves ? 200 : 0
    readonly property int slow: moves ? 250 : 0

    // The one live preview the pages share (Main places it on the page shown), and the
    // Motion page's player that the preview plays along with. Null until they exist.
    property Item preview: null
    property Item motionDriver: null

    // The shown name of a preset; the English name stays the key everywhere else.
    function presetLabel(name) {
        return ({ Liquid: qsTr("Liquid"), Clear: qsTr("Clear", "preset"), Balanced: qsTr("Balanced"),
                  Frosted: qsTr("Frosted"), Solid: qsTr("Solid") })[name] ?? name
    }
    function alpha(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }
    // Running text that never ends in a line with one short word on it: that word keeps the one before it.
    function tidy(t) {
        return t.length < 30 ? t : t.replace(/(\S+) (\S{1,12})$/, (all, a, b) => a.length > 14 ? all : a + "\u00a0" + b)
    }
    // A colour as the light it adds (premultiplied), which is what may glide from one colour to the
    // next. Half-way from a faint black to a faint white as plain colours lies a dark grey: in the light
    // style every tile went dark for a moment under the pointer. Used by SoftFill and Face.
    function ink(c) { return Qt.vector4d(c.r * c.a, c.g * c.a, c.b * c.a, c.a) }
    function inkColor(v) { return v.w > 0 ? Qt.rgba(v.x / v.w, v.y / v.w, v.z / v.w, v.w) : Qt.rgba(0, 0, 0, 0) }
}
