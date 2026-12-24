import QtQuick
import QtQuick.Controls.Basic as C
import FedoraGlass.Core

// Taking Everglass off the PC: whether removing the package (dnf, apt or pacman) puts the original look back first,
// and a button that does both (Restore original, then removes the app after your password).
Card {
    id: root
    objectName: "removeCard"
    height: implicitHeight
    readonly property bool busy: Backend.removing

    Column {
        width: parent.width
        spacing: 6
        SectionTitle { text: qsTr("Removing Everglass") }
        SwitchRow {
            objectName: "undoOnRemove"
            label: qsTr("Put my original look back")
            caption: qsTr("When Everglass is removed, your desktop goes back to how it was before")
            tip: qsTr("For removing with %1. On: it first does what Restore original does. Off: the glass and themes stay after the app is gone. Remove Everglass… here always restores first. Saved straight away.").arg(Backend.removeCommand)
            checked: Backend.undoOnRemove
            onToggled: (on) => Backend.undoOnRemove = on
        }
        Item { width: 1; height: 6; visible: Backend.canRemoveApp }
        LgButton {
            objectName: "removeApp"
            visible: Backend.canRemoveApp
            kind: "danger"
            text: root.busy ? qsTr("Removing Everglass…") : qsTr("Remove Everglass…")
            iconName: "trash"
            leftPadding: 14
            busy: root.busy
            enabled: !Backend.busy && !root.busy
            tip: qsTr("Puts your original look back, then removes the app. Asks for your password.")
            tipBelow: true
            onClicked: removeSheet.open()
        }
        Item { width: 1; height: 4 }
    }

    Sheet {
        id: removeSheet
        title: qsTr("Remove Everglass?")
        subtitle: qsTr("Your original look comes back first, exactly as Restore original does. Then Everglass is removed from your PC, which needs your password. Your Everglass settings are kept, in case you install it again.")
        iconName: "trash"
        iconColor: Theme.bad
        width: Math.min(520, (parent ? parent.width : 800) - 64)
        buttons: [
            LgButton { text: qsTr("Cancel"); kind: "secondary"; onClicked: removeSheet.close() },
            LgButton {
                objectName: "removeConfirm"
                text: qsTr("Remove")
                kind: "destructive"
                iconName: "trash"
                onClicked: { removeSheet.close(); Backend.removeApp() }
            }
        ]
        Item { width: 1; height: 1 }
    }

    Sheet {
        id: removedSheet
        objectName: "removedSheet"
        title: qsTr("Everglass is removed")
        subtitle: qsTr("Your original look is back.")
        iconName: "okCircle"
        iconColor: Theme.good
        width: Math.min(520, (parent ? parent.width : 800) - 64)
        closePolicy: C.Popup.NoAutoClose
        LogOutNote {
            objectName: "removedLogOutNote"
            text: qsTr("GNOME needs you to log out or restart before it lets go of the glass completely. To save time, just press Log out now below instead of restarting.")
        }
        buttons: [
            LgButton {
                objectName: "removedLogOut"
                text: qsTr("Log out now…")
                kind: "secondary"
                iconName: "logOut"
                tip: qsTr("GNOME asks before it logs you out, so you can save your work first.")
                tipBelow: true
                onClicked: Backend.logOut()
            },
            LgButton { text: qsTr("Close Everglass"); kind: "primary"; onClicked: Qt.quit() }
        ]
        Item { width: 1; height: 1 }
    }

    Connections {
        target: Backend
        function onRemoveFinished(ok) { if (ok) removedSheet.open() }
    }
}
