import QtQuick
import QtQuick.Controls.Basic as C
import "roving.js" as Roving

// A round colour choice with a check when selected.
// In a row of swatches set `rovingGroup` to the row: the row is then one Tab stop (the
// selected swatch) and the arrow keys move along it; Space or Enter picks.
C.AbstractButton {
    id: control
    property color swatch: "#3584e4"
    property bool selected: false
    property bool rainbow: false     // the "custom colour" swatch
    property bool split: false       // "system": half accent, half neutral
    property string tip: ""
    property real size: 30
    property Item rovingGroup: null
    property bool rovingStop: selected
    property bool rovingSelects: false
    readonly property bool _groupFocused: rovingGroup !== null && Window.activeFocusItem !== null
                                          && Window.activeFocusItem.rovingGroup === rovingGroup
    // How bright the colour is (WCAG's relative luminance): the check on it is dark from there on.
    function _lin(v) { return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4) }
    readonly property real _bright: 0.2126 * _lin(swatch.r) + 0.7152 * _lin(swatch.g) + 0.0722 * _lin(swatch.b)
    implicitWidth: size
    implicitHeight: size
    hoverEnabled: true
    focusPolicy: !rovingGroup || activeFocus || (rovingStop && !_groupFocused) ? Qt.StrongFocus : Qt.ClickFocus
    Accessible.name: tip
    Accessible.role: Accessible.RadioButton
    Accessible.checkable: true
    Accessible.checked: selected
    Keys.onPressed: (e) => { if (Roving.handleKey(control, e)) e.accepted = true }
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    LgToolTip { shown: control.hovered || control.visualFocus; text: control.tip }

    background: Item {
        Rectangle {     // selection ring
            anchors.fill: parent
            radius: width / 2
            color: "transparent"
            border.width: 2
            border.color: control.selected ? control.swatch : "transparent"
            Behavior on border.color { ColorAnimation { duration: Theme.fast } }
        }
        FocusRing { target: control; gap: 2; radius: width / 2 }
        Rectangle {
            id: dot
            anchors.centerIn: parent
            readonly property real d: control.selected ? parent.width - 8 : (control.hovered ? parent.width - 2 : parent.width - 4)
            width: d
            height: d
            radius: d / 2
            color: control.swatch
            Behavior on width { NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
            Behavior on height { NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
            border.width: 1
            border.color: Qt.rgba(0, 0, 0, 0.12)

            ConicalGradientDot { visible: control.rainbow; anchors.fill: parent }
            Rectangle {
                visible: control.split
                width: parent.width / 2
                height: parent.height
                x: parent.width / 2
                topRightRadius: width
                bottomRightRadius: width
                color: Theme.dark ? "#5e5c64" : "#85858c"
            }
            Icon {
                anchors.centerIn: parent
                visible: control.selected && !control.rainbow
                name: "check"
                size: 14
                strokeWidth: 2.4
                color: control._bright > 0.29 ? "#1a1b20" : "white"
            }
            Rectangle {     // a calm middle: white on the wheel's yellow could not be seen
                visible: control.rainbow
                anchors.centerIn: parent
                width: 18; height: 18; radius: 9
                color: Qt.rgba(0, 0, 0, 0.45)
            }
            Icon {
                anchors.centerIn: parent
                visible: control.rainbow
                name: "plus"
                size: 14
                strokeWidth: 2.4
                color: "white"
            }
        }
    }
}
