import QtQuick

// A glass card: a translucent fill with the desktop's edge (a message in the calendar): a hairline,
// and the light on it. One drawing for all of it, so the fill ends where the line does.
Item {
    id: root
    property real padding: 20
    property color color: Theme.surface
    property real radius: Theme.rM
    default property alias content: body.data
    EdgeLight {
        anchors.fill: parent
        radius: root.radius
        high: root.color
        low: root.color
    }
    implicitHeight: body.childrenRect.height + 2 * padding

    Item {
        id: body
        x: root.padding
        y: root.padding
        width: root.width - 2 * root.padding
        height: root.height - 2 * root.padding
    }
}
