import QtQuick

// The face of a button or a card: its shade, the light on its edge and its hairline, as the
// desktop draws them. `buttons` is one style's table from render/buttons.py (the app's own is
// Theme.buttons) and `face` names the state: rest, hover, press or off, with "on_" in front for
// a button filled with the accent and "red_" for one that takes something away.
ShaderEffect {
    id: root
    property var buttons: Theme.buttons
    property string face: "rest"
    property real radius: Theme.rS
    readonly property var look: buttons[face]
    readonly property bool filled: face.startsWith("on_") || face.startsWith("red_")

    property color high: look.top           // the fill at the top and at the bottom
    property color low: look.bottom
    property color light: look.light
    property color edge: buttons[face.startsWith("red_") ? "red_edge" : filled ? "on_edge" : "edge"]
    property vector4d highInk: Theme.ink(high)      // what the shader takes, and what glides
    property vector4d lowInk: Theme.ink(low)
    property vector4d lightInk: Theme.ink(light)
    property vector4d edgeInk: Theme.ink(edge)
    property real k: 1                      // px here per desktop px (the preview draws the desktop smaller)
    property vector2d reach: Qt.vector2d(buttons.light_at[0] * k, buttons.light_at[1] * k)
    property real soft: buttons.light_at[2] * k
    property real hair: k
    property real dpr: Theme.dpr            // dots of the screen per px: the edges lie on whole ones
    property size size: Qt.size(width, height)

    property bool animated: true
    Behavior on highInk { enabled: root.animated; PropertyAnimation { duration: Theme.fast } }
    Behavior on lowInk { enabled: root.animated; PropertyAnimation { duration: Theme.fast } }
    Behavior on lightInk { enabled: root.animated; PropertyAnimation { duration: Theme.fast } }
    Behavior on edgeInk { enabled: root.animated; PropertyAnimation { duration: Theme.fast } }

    vertexShader: Qt.resolvedUrl("shaders/face.vert.qsb")
    fragmentShader: Qt.resolvedUrl("shaders/face.frag.qsb")
}
