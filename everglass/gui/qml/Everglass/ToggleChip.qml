import QtQuick
import QtQuick.Controls.Basic as C

// An on/off chip with a tick: a row of these replaces a stack of switches
// ("Where the glass shows", the lock screen's widgets). Space and Enter toggle it.
C.AbstractButton {
    id: control
    property bool on: false
    property string tip: ""
    signal switched(bool on)
    implicitHeight: 34
    implicitWidth: row.implicitWidth + 28
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    checkable: false
    onClicked: switched(!on)
    Accessible.role: Accessible.CheckBox
    Accessible.checkable: true
    Accessible.checked: on
    Accessible.name: text

    LgToolTip { shown: control.tip.length > 0 && (control.hovered || control.visualFocus) && !control.pressed; text: control.tip }
    HoverHandler { cursorShape: control.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor }

    contentItem: Item {
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 7
            Item {
                width: 15; height: 15
                anchors.verticalCenter: parent.verticalCenter
                Rectangle {     // off: an empty ring where the tick goes, so the gap reads as a box to tick
                    anchors.centerIn: parent
                    width: 13; height: 13; radius: 6.5
                    color: "transparent"
                    border.width: 1.5
                    border.color: control.hovered ? Theme.textDim : Theme.textFaint
                    opacity: control.on ? 0 : 0.8
                    Behavior on opacity { NumberAnimation { duration: Theme.fast } }
                }
                Icon {
                    anchors.centerIn: parent
                    name: "check"
                    size: 15
                    strokeWidth: 2.2
                    color: control.enabled ? Theme.accentFg : Theme.buttons.on_off_fg
                    opacity: control.on ? 1 : 0
                    scale: control.on ? 1 : 0.6
                    Behavior on opacity { NumberAnimation { duration: Theme.fast } }
                    Behavior on scale { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutBack } }
                }
            }
            Text {
                text: control.text
                anchors.verticalCenter: parent.verticalCenter
                color: control.on ? (control.enabled ? Theme.accentFg : Theme.buttons.on_off_fg)
                                  : control.enabled ? Theme.text : Theme.textFaint
                font.pixelSize: Theme.fsBody
                font.weight: control.on ? Font.DemiBold : Font.Medium
                Behavior on color { ColorAnimation { duration: Theme.fast } }
            }
        }
    }
    // On, it is filled with the accent, as a tile in Quick Settings is.
    background: Face {
        radius: height / 2
        face: (control.on ? "on_" : "") + (!control.enabled ? "off" : control.down ? "press" : control.hovered ? "hover" : "rest")
        FocusRing { target: control; radius: height / 2 }
    }
}
