import QtQuick

// A rounded fill that glides from one colour to the next (rest, hover, press, chosen), always
// straight there: see Theme.ink. Set `fill`, never `color`.
Rectangle {
    id: root
    property color fill: "transparent"
    property int glide: Theme.fast
    property int curve: Easing.Linear
    property vector4d ink: Theme.ink(fill)
    Behavior on ink { PropertyAnimation { duration: Theme.moves ? root.glide : 0; easing.type: root.curve } }
    color: Theme.inkColor(ink)
}
