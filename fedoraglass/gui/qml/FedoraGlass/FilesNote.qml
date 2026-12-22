import QtQuick
import FedoraGlass.Core

// Open apps that still show the old look, and the restart of Files: the same box, with the same
// words, on the results sheet and on the Header bars card. Files stays running in the background,
// so only it gets a button; the restart waits while Files is copying.
Rectangle {
    id: note
    // The Header bars card's own case: the bars changed, and the open apps can't be asked.
    property bool fallback: false
    readonly property string phase: Backend.filesState
    readonly property bool shown: phase !== "" || Backend.staleApps.length > 0 || fallback
    readonly property bool working: phase === "waiting" || phase === "restarting"
    // The other apps' line follows once Files is dealt with, one way or another.
    readonly property string others: phase !== "" && !working ? Backend.staleOthersText : ""
    width: parent ? parent.width : 400
    height: column.implicitHeight + 24
    // Each step has its own height, and the sheet around it follows: a glide, not a jump.
    clip: true
    Behavior on height { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }
    radius: Theme.rS
    color: Theme.well
    Accessible.role: Accessible.StaticText
    Accessible.name: message.text

    Column {
        id: column
        x: 14; y: 12
        width: parent.width - 28
        spacing: 10
        Row {
            width: parent.width
            spacing: 10
            Item {
                width: 18; height: 18
                Spinner { objectName: "filesSpinner"; visible: note.working; size: 18; color: Theme.textDim }
                Icon {
                    visible: !note.working
                    name: note.phase === "done" ? "okCircle" : note.phase === "failed" ? "alert" : "info"
                    color: note.phase === "done" ? Theme.good : note.phase === "failed" ? Theme.warn : Theme.accentText
                    size: 18
                }
            }
            Text {
                id: message
                objectName: "filesNoteText"
                width: parent.width - 28
                wrapMode: Text.WordWrap
                color: Theme.textDim
                font.pixelSize: Theme.fsSmall
                lineHeight: 1.15
                textFormat: Text.PlainText
                text: note.phase === "waiting" ? qsTr("Files is still busy: %1. It restarts by itself as soon as that is done. Keep this window open until then.").arg(Backend.filesDoing)
                    : note.phase === "restarting" ? qsTr("Restarting Files…")
                    : note.phase === "done" ? qsTr("Files is back with the new look, at the same folders.")
                    : note.phase === "unknown" ? qsTr("Fedora Glass can't tell whether Files is still copying, so it only closed its windows. Files may still be copying. It takes the new look by itself once it is done.")
                    : note.phase === "failed" ? qsTr("Could not restart Files. Close all its windows instead.")
                    : Backend.staleApps.length > 0 ? Backend.staleAppsText
                    : qsTr("Open apps keep the old bars until reopened. Terminal updates once all its windows are closed. Files keeps running in the background, so restart it here.")
            }
        }
        Text {
            objectName: "filesNoteOthers"
            visible: note.others !== ""
            x: 28
            width: parent.width - 28
            wrapMode: Text.WordWrap
            color: Theme.textDim
            font.pixelSize: Theme.fsSmall
            lineHeight: 1.15
            textFormat: Text.PlainText
            text: note.others
        }
        LgButton {
            objectName: "restartFiles"
            visible: note.phase === "" && Backend.canRestartFiles && (Backend.filesStale || (note.fallback && Backend.staleApps.length === 0))
            x: 28
            kind: "secondary"
            implicitHeight: 32
            leftPadding: 14; rightPadding: 14
            tipBelow: true
            text: qsTr("Restart Files")
            iconName: "refresh"
            tip: qsTr("Closes Files and opens it again at the same folders. If Files is still copying, it waits until that is done.")
            onClicked: Backend.restartFiles()
        }
        LgButton {
            objectName: "dontRestart"
            visible: note.phase === "waiting"
            x: 8        // its words line up with the message above
            kind: "flat"
            implicitHeight: 32
            leftPadding: 12; rightPadding: 12
            text: qsTr("Don't restart Files")
            onClicked: Backend.cancelRestartFiles()
        }
    }
}
