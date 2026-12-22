import QtQuick
import QtQuick.Effects

// The soft shade where a column scrolls on under an edge (the title, the footer, a sheet's button row),
// so it reads as "there is more" and not as cut off. It is the shadow of that edge: darkest along it and
// gone before the column's own sides, so it never shows as a grey box.
Item {
    id: root
    property bool upper: false      // under an edge above it; else over one below
    height: 18
    clip: true
    RectangularShadow {
        x: 18
        width: Math.max(0, root.width - 36)
        height: 14
        y: root.upper ? -height : root.height
        radius: height / 2
        blur: 26
        color: Theme.scrollShade
    }
}
