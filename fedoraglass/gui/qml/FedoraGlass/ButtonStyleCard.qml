import QtQuick
import QtQuick.Controls.Basic as C
import QtQuick.Effects
import FedoraGlass.Core
import "roving.js" as Roving

// How buttons catch the light: the three styles side by side, each drawn with the numbers the
// desktop uses (Backend.menuFaces), on the glass of GNOME's menus. Pointing at a style or
// pressing it shows how its buttons answer.
Card {
    id: root
    objectName: "buttonStyleCard"
    height: implicitHeight
    // Both read once: each read brings the whole table over from Python, on every tick of a slider.
    readonly property var faces: Backend.menuFaces
    readonly property var tokens: Backend.tokens
    readonly property var styles: [
        { id: "soft", name: qsTr("Softer glass"), note: qsTr("Thin edge light") },
        { id: "shiny", name: qsTr("Shiny"), note: qsTr("Bright edge light") },
        { id: "flat", name: qsTr("Flat"), note: qsTr("No edge light") }
    ]

    Column {
        width: parent.width
        spacing: 14
        SectionTitle {
            text: qsTr("Buttons")
            caption: qsTr("How they catch the light, in GNOME's menus and in your apps.")
            resetKeys: ["button_style"]
        }
        Row {
            id: row
            objectName: "buttonStyles"
            width: parent.width
            spacing: 10
            Accessible.role: Accessible.Grouping
            Accessible.name: qsTr("Buttons")
            // One height for the three, whichever has the longest words under it.
            readonly property real tallest: {
                let h = 0
                for (const c of children) h = Math.max(h, c.wanted ?? 0)
                return h
            }
            Repeater {
                model: root.styles
                delegate: C.AbstractButton {
                    id: tile
                    required property var modelData
                    required property int index
                    readonly property bool selected: Backend.buttonStyle === modelData.id
                    // One Tab stop for the three; the arrow keys walk them (roving.js).
                    property Item rovingGroup: row
                    readonly property bool _groupFocused: Window.activeFocusItem !== null
                                                          && Window.activeFocusItem.rovingGroup === rovingGroup
                    focusPolicy: activeFocus || (selected && !_groupFocused) ? Qt.StrongFocus : Qt.ClickFocus
                    Keys.onPressed: (e) => { if (Roving.handleKey(tile, e)) e.accepted = true }
                    objectName: "buttonStyle_" + modelData.id
                    width: (row.width - (root.styles.length - 1) * row.spacing) / root.styles.length
                    readonly property real wanted: words.y + words.height + 12
                    height: row.tallest
                    hoverEnabled: true
                    text: modelData.name
                    Accessible.name: modelData.name
                    Accessible.description: modelData.note
                    Accessible.role: Accessible.RadioButton
                    Accessible.checkable: true
                    Accessible.checked: selected
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    onClicked: {
                        Backend.buttonStyle = modelData.id
                        if (Theme.preview && Theme.preview.scene === "desktop") Theme.preview.scene = "quicksettings"
                    }

                    background: SoftFill {
                        radius: Theme.rM - 2
                        fill: tile.selected ? Theme.alpha(Theme.accent, Theme.dark ? 0.22 : 0.10)
                               : tile.down ? Theme.wellHi : tile.hovered ? Theme.surfaceHi : Theme.surface
                        border.width: tile.selected ? 1.5 : 1
                        border.color: tile.selected ? Theme.accentLine : Theme.border
                        FocusRing { target: tile; radius: Theme.rM + 1 }
                    }
                    contentItem: Item {
                        Item {
                            id: thumb
                            x: 8; y: 8
                            width: parent.width - 16
                            height: 108
                            layer.enabled: true
                            layer.effect: MultiEffect {
                                maskEnabled: true
                                maskSource: thumbShape
                                maskThresholdMin: 0.5
                                maskSpreadAtMin: 1.0
                            }
                            Rectangle {     // without a wallpaper picture: a soft night sky
                                anchors.fill: parent
                                gradient: Gradient {
                                    orientation: Gradient.Horizontal
                                    GradientStop { position: 0; color: "#33296f" }
                                    GradientStop { position: 0.55; color: "#161a35" }
                                    GradientStop { position: 1; color: "#43215a" }
                                }
                            }
                            Image {
                                id: wall
                                anchors.fill: parent
                                source: Backend.wallpaper
                                sourceSize.width: 200
                                fillMode: Image.PreserveAspectCrop
                                asynchronous: true
                                visible: false
                            }
                            MultiEffect {
                                anchors.fill: parent
                                source: wall
                                visible: wall.status === Image.Ready
                                blurEnabled: true
                                blurMax: 32
                                blur: 1
                                autoPaddingEnabled: false
                            }
                            Rectangle {     // the menus' own fill: dark a little clearer, so the wallpaper
                                anchors.fill: parent    // shows; light as milky as the real one
                                color: Theme.alpha(root.tokens.popover, Backend.previewDark ? 0.55 : 0.86)
                            }
                        }
                        Rectangle { id: thumbShape; visible: false; layer.enabled: true; width: thumb.width; height: thumb.height; radius: 9 }
                        // Over the picture, not in it: its rounded corners are cut from a copy, and in a
                        // copy the samples' edges and words are not sharp at 125 %.
                        Column {
                            x: Math.round(thumb.x + (thumb.width - width) / 2)
                            y: thumb.y + 12
                            spacing: 8
                            Repeater {
                                model: [{ on: true, icon: "wifi", label: qsTr("On", "short, on a small button") },
                                        { on: false, icon: "moon", label: qsTr("Off", "short, on a small button") }]
                                delegate: Face {
                                    id: pill
                                    required property var modelData
                                    readonly property color ink: modelData.on ? root.tokens.accent_fg : root.tokens.fg
                                    width: Math.min(148, Math.floor(thumb.width / 4) * 4 - 24)
                                    height: 38
                                    radius: height / 2
                                    buttons: root.faces[tile.modelData.id]
                                    face: (modelData.on ? "on_" : "") + (tile.down ? "press" : tile.hovered ? "hover" : "rest")
                                    Row {
                                        x: 14
                                        anchors.verticalCenter: parent.verticalCenter
                                        spacing: 10
                                        Icon { name: pill.modelData.icon; size: 16; strokeWidth: 2; color: pill.ink; anchors.verticalCenter: parent.verticalCenter }
                                        Text {
                                            anchors.verticalCenter: parent.verticalCenter
                                            textFormat: Text.PlainText
                                            text: pill.modelData.label
                                            color: pill.ink
                                            width: pill.width - 2 * parent.x - 16 - parent.spacing     // never out of the button
                                            fontSizeMode: Text.HorizontalFit
                                            minimumPixelSize: 9
                                            elide: Text.ElideRight
                                            font.pixelSize: Theme.fsSmall
                                            font.weight: Font.DemiBold
                                        }
                                    }
                                }
                            }
                        }
                        Column {
                            id: words
                            x: 12
                            y: thumb.y + thumb.height + 9
                            width: parent.width - 24
                            spacing: 1
                            Text {
                                width: parent.width
                                textFormat: Text.PlainText
                                text: tile.modelData.name
                                elide: Text.ElideRight
                                color: Theme.text
                                font.pixelSize: Theme.fsBody
                                font.weight: tile.selected ? Font.DemiBold : Font.Medium
                            }
                            Text {
                                width: parent.width
                                textFormat: Text.PlainText
                                text: Theme.tidy(tile.modelData.note)
                                wrapMode: Text.WordWrap
                                color: Theme.textDim
                                font.pixelSize: Theme.fsSmall
                            }
                        }
                    }
                }
            }
        }
    }
}
