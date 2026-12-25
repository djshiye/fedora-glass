import QtQuick

// A thin line between two things. It takes 1 px of room and is drawn in whole dots of the screen:
// at 125 % a line of 1 px came out one dot thick in some places and two in others.
Item {
    id: root
    property bool upright: false
    property color color: Theme.divider
    width: upright ? 1 : parent ? parent.width : 0
    height: !upright ? 1 : parent ? parent.height : 0
    Rectangle {
        width: root.upright ? Theme.hair : root.width
        height: root.upright ? root.height : Theme.hair
        color: root.color
    }
}
