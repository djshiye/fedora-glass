import QtQuick
import QtQuick.Effects

// The ground of something that floats over the page inside the window's own tree (a short message,
// the search results): solid, so nothing under it can be read through it, with the light and the
// hairline of the desktop's own cards and a soft shadow. Pop-ups and sheets lie in the window's
// overlay and can blur what they cover: they use PopupGlass.
Item {
    id: root
    property real radius: Theme.rM
    RectangularShadow {
        anchors.fill: parent
        radius: root.radius
        blur: 24
        offset.y: 6
        spread: -2
        color: Theme.shadow
    }
    Rectangle { anchors.fill: parent; radius: root.radius; color: Theme.sheet }
    EdgeLight { anchors.fill: parent; radius: root.radius }
}
