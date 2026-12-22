import QtQuick

// The word right above a "Log out now…" button: GNOME needs a log out or a restart to
// finish, and the button below is the quicker of the two. Read as a message, not small print.
Rectangle {
    id: note
    property string text: ""
    width: parent ? parent.width : 400
    height: noteText.implicitHeight + 22
    radius: Theme.rS
    color: Theme.well
    Accessible.role: Accessible.StaticText
    Accessible.name: text
    Icon {
        x: 14; y: 12
        name: "logOut"; size: 18
        color: Theme.accentText
    }
    Text {
        id: noteText
        objectName: "logOutNoteText"
        x: 44; y: 11
        width: parent.width - x - 14
        textFormat: Text.PlainText
        text: Theme.tidy(note.text)
        wrapMode: Text.WordWrap
        color: Theme.text
        font.pixelSize: Theme.fsSmall
        lineHeight: 1.15
    }
}
