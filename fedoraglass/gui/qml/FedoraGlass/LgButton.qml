import QtQuick
import QtQuick.Controls.Basic as C

// kind: "primary" (accent), "destructive" (red fill), "secondary" (glass), "flat", "danger" (red
// text). The filled ones wear the desktop's button style (Theme.buttons).
C.Button {
    id: control
    property string kind: "secondary"
    property string iconName: ""
    property string tip: ""
    property bool tipBelow: false       // show the tooltip under the button, off the text above it
    property bool busy: false

    readonly property bool _primary: kind === "primary" || kind === "destructive"
    // A red button that can't be used is not an error: it goes plain grey like any other.
    readonly property bool _redOff: !enabled && (kind === "destructive" || kind === "danger")
    readonly property bool _quiet: kind === "flat" || kind === "danger"
    // Its face in the desktop's button table (Face.qml).
    readonly property string _face: (_redOff ? "" : kind === "primary" ? "on_" : kind === "destructive" ? "red_" : "")
                                    + (!enabled ? "off" : down ? "press" : hovered ? "hover" : "rest")
    readonly property color _fg: !enabled ? (kind === "primary" ? Theme.buttons.on_off_fg : Theme.textFaint)
                                 : kind === "destructive" ? "white" : _primary ? Theme.accentFg
                                 : kind === "danger" ? Theme.bad : Theme.text

    implicitHeight: 40
    implicitWidth: Math.max(implicitHeight, row.implicitWidth + (text.length ? 40 : 0))
    leftPadding: 20
    rightPadding: 20
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus

    LgToolTip { shown: control.tip.length > 0 && control.hovered && !control.pressed; text: control.tip; below: control.tipBelow }

    HoverHandler { cursorShape: control.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor }

    contentItem: Item {
        implicitWidth: row.implicitWidth
        implicitHeight: row.implicitHeight
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 8
            Spinner {
                visible: control.busy
                size: 16
                color: control._fg
                anchors.verticalCenter: parent.verticalCenter
            }
            Icon {
                visible: control.iconName.length > 0 && !control.busy
                name: control.iconName
                size: 18
                color: control._fg
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                visible: control.text.length > 0
                text: control.text
                color: control._fg
                font.pixelSize: Theme.fsBody
                font.weight: control._primary ? Font.DemiBold : Font.Medium
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }

    background: Item {
        Face {
            anchors.fill: parent
            visible: !control._quiet
            face: control._face
        }
        Rectangle {     // a quiet button shows its shape only under the pointer
            anchors.fill: parent
            visible: control._quiet
            radius: Theme.rS
            color: !control.enabled ? "transparent" : control.down ? Theme.pressed : control.hovered ? Theme.hover : "transparent"
            Behavior on color { ColorAnimation { duration: Theme.fast } }
        }
        FocusRing { target: control; radius: Theme.rS + 3 }
    }
}
