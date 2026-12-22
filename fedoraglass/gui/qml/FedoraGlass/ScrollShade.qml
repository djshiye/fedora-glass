import QtQuick

// The soft shade at the edge of a list that goes on past it, so it reads as "scroll for more" and
// not as cut off. It lies beside the list's Flickable: ScrollShade { view: list }. In a sheet,
// `bleed` takes it out to the sheet's own edges and a hairline ends it, as under a title bar.
Item {
    id: root
    property Flickable view
    property real bleed: 0
    readonly property real above: view ? view.contentY - view.originY : 0
    readonly property real below: view ? view.contentHeight + view.originY - view.contentY - view.height : 0
    anchors.fill: view
    anchors.leftMargin: -bleed
    anchors.rightMargin: -bleed
    visible: view !== null && view.visible

    component Shade: SoftShade {
        property real hidden: 0             // px of the list on the far side of this edge
        width: parent.width
        opacity: Math.max(0, Math.min(1, hidden / 24))
        visible: opacity > 0.01
        HairLine {
            visible: root.bleed > 0
            y: parent.upper ? 0 : parent.height - Theme.hair     // the last dot that the list can reach
            color: Theme.border
        }
    }
    Shade { upper: true; hidden: root.above }
    Shade { y: parent.height - height; hidden: root.below }
}
