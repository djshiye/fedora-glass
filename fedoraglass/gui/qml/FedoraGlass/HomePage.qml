import QtQuick
import QtQuick.Controls.Basic as C
import QtQuick.Effects
import QtQuick.Window
import FedoraGlass.Core

// Home: the whole look on one screen. A preset, how much glass, light or dark and the
// accent, and the four big switches. Everything else is one click away in the sidebar.
SettingsPage {
    id: page
    objectName: "homePage"
    pageId: "home"
    previewSlot: slot
    previewInSide: false
    property alias frostHeld: frost.held

    readonly property var presetFrost: Backend.presetFrost
    readonly property var presetTips: ({
        "Liquid": qsTr("Clearest glass, brightest rim"),
        "Clear": qsTr("Clear glass with a little haze"),
        "Balanced": qsTr("The default: readable and still glassy"),
        "Frosted": qsTr("Milky, heavily blurred glass"),
        "Solid": qsTr("Almost opaque, for maximum readability")
    })
    // Named after the preset the slider sits nearest to (settings.PRESETS, through Backend).
    function frostName(f) { return Theme.presetLabel(Backend.frostName(f)) }
    // The chip names the look only while it IS that look; after any tweak that un-selects it, it says Custom.
    function lookChip(f) { return Backend.activePreset === "" ? qsTr("Custom") : page.frostName(f) }

    // ---- left: the preview and the presets ------------------------------------------
    Item {
        width: parent.width
        // As big as the room under the title allows, keeping the Look card in view (a lower strip
        // when the looks sit in two rows).
        readonly property real maxH: Math.max(presetRow.narrow ? 170 : 220, page.height - lookCard.implicitHeight - 14 - 6)
        readonly property real most: Math.min(width * 0.75, maxH)
        // Where both columns end nearly level they end on one line: the preview gives or takes a few px.
        readonly property real level: page.sideHeight - lookCard.implicitHeight - 14
        height: level > most - 32 && level < most + 6 ? level : Math.round(most)
        Item {
            id: slot
            objectName: "homePreviewSlot"
            height: parent.height
            width: parent.width
            anchors.horizontalCenter: parent.horizontalCenter
        }
    }

    Card {
        id: lookCard
        width: parent.width
        height: implicitHeight
        padding: 18
        Column {
            width: parent.width
            spacing: 12
            Item {
                width: parent.width
                height: 30
                Row {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 10
                    Text { id: lookTitle; text: qsTr("Look"); color: Theme.text; font.pixelSize: Theme.fsTitle; font.weight: Font.DemiBold }
                    // No look is selected any more: say so, instead of an empty row of tiles.
                    Rectangle {
                        objectName: "lookCustom"
                        id: lookCustomPill
                        visible: Backend.activePreset === ""
                        anchors.verticalCenter: parent.verticalCenter
                        height: 22
                        width: customText.implicitWidth + 18
                        radius: 11
                        color: Theme.well
                        Text { id: customText; anchors.centerIn: parent; text: qsTr("Custom"); color: Theme.text; font.pixelSize: Theme.fsSmall; font.weight: Font.DemiBold }
                        LgToolTip { shown: customHover.hovered; text: qsTr("Your own mix of settings. Pick a look to start over from it.") }
                        HoverHandler { id: customHover }
                    }
                    Text {
                        anchors.baseline: lookTitle.baseline
                        objectName: "lookHint"
                        // Gives way to the buttons in a narrow window: shown whole or not at all.
                        visible: implicitWidth <= lookButtons.x - lookTitle.width - 10 - 16 - (lookCustomPill.visible ? lookCustomPill.width + 10 : 0)
                        text: Backend.activePreset === "" ? qsTr("Your own mix. Pick one to start over.")
                                                          : qsTr("Pick one to start. Everything else follows it.")
                        color: Theme.textFaint
                        font.pixelSize: Theme.fsSmall
                    }
                }
                // Measure the buttons with their words, whatever they show now.
                LgButton { id: saveLookFull; visible: false; kind: "flat"; implicitHeight: 30; leftPadding: 8; rightPadding: 10; iconName: "plus"; text: qsTr("Save look…") }
                LgButton { id: importLookFull; visible: false; kind: "flat"; implicitHeight: 30; leftPadding: 8; rightPadding: 10; iconName: "document"; text: qsTr("Add from file…") }
                Row {
                    id: lookButtons
                    // Too little room for the words (a narrow window, a longer language):
                    // the buttons show only their icons, and say what they do in the tooltip.
                    readonly property bool iconsOnly: saveLookFull.implicitWidth + importLookFull.implicitWidth + 4
                                                      > parent.width - lookTitle.width - 24
                    anchors.right: parent.right
                    anchors.rightMargin: -8
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 4
                    LgButton {
                        objectName: "saveLook"
                        kind: "flat"
                        implicitHeight: 30
                        leftPadding: 8; rightPadding: 10
                        text: lookButtons.iconsOnly ? "" : saveLookFull.text
                        Accessible.name: saveLookFull.text
                        iconName: "plus"
                        tip: qsTr("Keep this look under a name, to pick again or share")
                        tipBelow: true
                        onClicked: savedLooks.saveNew()
                    }
                    LgButton {
                        objectName: "importLook"
                        kind: "flat"
                        implicitHeight: 30
                        leftPadding: 8; rightPadding: 10
                        text: lookButtons.iconsOnly ? "" : importLookFull.text
                        Accessible.name: importLookFull.text
                        iconName: "document"
                        tip: qsTr("Add a look someone shared with you (a .json file)")
                        tipBelow: true
                        onClicked: savedLooks.importFile()
                    }
                }
            }
            Grid {
                id: presetRow
                objectName: "presetRow"
                width: parent.width
                // The tiles stand a little closer where that gives their names more room.
                spacing: (width - 10 * (count - 1)) / count - 10 < widestName ? 6 : 10
                // All the looks side by side while every name fits its tile (the names shrink to 10 px before
                // one is cut); otherwise 3 and 2, so the longest names (Ausgewogen, Equilibrato) are whole.
                readonly property int count: Math.max(1, Backend.presets.length)
                readonly property real rowTileW: (width - spacing * (count - 1)) / count
                FontMetrics { id: nameFont; font.pixelSize: Theme.fsSmall; font.weight: Font.DemiBold }
                readonly property real widestName: {
                    let w = 1
                    for (let i = 0; i < Backend.presets.length; i++)
                        w = Math.max(w, nameFont.advanceWidth(Theme.presetLabel(Backend.presets[i])))
                    return Math.ceil(w)
                }
                // 8 px of the tile is the label's side room (LookTile), 2 more are for safety.
                function nameSizeIn(w) { return Math.min(Theme.fsSmall, Math.floor(Theme.fsSmall * (w - 10) / widestName)) }
                readonly property bool narrow: nameSizeIn(rowTileW) < 10
                // All the names in one size: the longest one's, so none looks smaller than its neighbours.
                readonly property int nameSize: Math.max(10, nameSizeIn(tileW))
                columns: narrow ? Math.min(3, count) : count
                readonly property real tileW: (width - spacing * (columns - 1)) / columns
                Repeater {
                    model: Backend.presets
                    delegate: LookTile {
                        required property string modelData
                        required property int index
                        width: presetRow.tileW
                        thumbHeight: presetRow.narrow ? 40 : 60      // two rows then, so a little lower
                        nameSize: presetRow.nameSize
                        name: modelData
                        frost: page.presetFrost[modelData] !== undefined ? page.presetFrost[modelData] : 0.45
                        // Its own glass: read again when the tiles are told (not on every slider tick).
                        glass: Backend.lookTilesRevision >= 0 ? Backend.tileGlass("preset:" + modelData) : ({})
                        selected: Backend.activePreset === modelData
                        tip: page.presetTips[modelData] || ""
                        rovingGroup: presetRow
                        rovingStop: selected || (index === 0 && Backend.presets.indexOf(Backend.activePreset) < 0)
                        onClicked: Backend.applyPreset(modelData)
                    }
                }
            }
            SavedLooks {
                id: savedLooks
                width: parent.width
                tileW: presetRow.tileW      // as wide as the looks above, also when they sit 3 and 2
            }
        }
    }

    // ---- right: glass, colour, the big switches ------------------------------------
    side: [
        Card {
            width: parent.width
            height: implicitHeight
            Column {
                width: parent.width
                spacing: 8
                Item {
                    width: parent.width
                    height: 28
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("Glass"); color: Theme.text; font.pixelSize: Theme.fsTitle; font.weight: Font.DemiBold
                    }
                    Rectangle {
                        objectName: "frostValue"
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        height: 28
                        width: valueRow.width + 22
                        radius: height / 2
                        color: Theme.well
                        Row {
                            id: valueRow
                            anchors.centerIn: parent
                            spacing: 6
                            Text { text: page.lookChip(Backend.frost); color: Theme.text; font.pixelSize: Theme.fsSmall; font.weight: Font.DemiBold }
                            Text { text: Math.round(Backend.frost * 100) + "%"; color: Theme.textDim; font.pixelSize: Theme.fsSmall; font.features: { "tnum": 1 } }
                        }
                    }
                }
                FrostSlider {
                    id: frost
                    objectName: "homeFrost"
                    width: parent.width
                    value: Backend.frost
                    ticks: Backend.frostTicks
                    onMoved: (v) => Backend.setFrost(v)
                }
            }
        },
        Card {
            width: parent.width
            height: implicitHeight
            Column {
                width: parent.width
                spacing: 14
                Text { text: qsTr("Colour"); color: Theme.text; font.pixelSize: Theme.fsTitle; font.weight: Font.DemiBold }
                Segmented {
                    objectName: "homeScheme"
                    width: parent.width
                    model: [{ value: "auto", label: qsTr("Auto"), tip: qsTr("Follow GNOME's light/dark setting") },
                            { value: "dark", label: qsTr("Dark"), tip: qsTr("Always use the dark style") },
                            { value: "light", label: qsTr("Light"), tip: qsTr("Always use the light style") }]
                    value: Backend.scheme
                    onActivated: (v) => Backend.scheme = v
                    Accessible.name: qsTr("Style")
                }
                AccentRow { width: parent.width; objectName: "homeAccent" }
            }
        },
        Card {
            width: parent.width
            height: implicitHeight
            padding: 12
            Grid {
                id: tiles
                width: parent.width
                columns: 2
                spacing: 10
                readonly property real tileW: (width - spacing) / 2
                // The four titles in one size, too: the one at which the longest fits its tile.
                readonly property int titleSize: Math.max(tileWindows.smallest, Math.floor(Theme.fsBody * Math.min(
                    1, tileWindows.titleFit, tileMotion.titleFit, tileLock.titleFit, tilePointer.titleFit)))
                // Reduce transparency draws no glass at all, so these two tiles lead to its switch.
                readonly property string reduceTip: qsTr("Reduce transparency is on, so no glass is drawn. Click to go to that switch.")
                function openReduce() { Window.window.goTo("advanced", "reduceTransparency") }
                readonly property var pointerName: {
                    if (Backend.cursorTheme === "keep" || Backend.cursorTheme === "")
                        return qsTr("Keep mine", "Home's narrow tile")
                    const s = Cursors.styles.find(c => c.id === Backend.cursorTheme)
                    return s ? s.name : Backend.cursorTheme
                }
                readonly property var motionName: {
                    const s = Backend.motionStyles.find(m => m.id === Backend.motionStyle)
                    return s ? s.label : qsTr("Your own mix")
                }
                QuickTile {
                    id: tileWindows
                    objectName: "tileWindows"
                    width: tiles.tileW
                    titleSize: tiles.titleSize
                    iconName: "window"
                    title: qsTr("Window glass")
                    shortTitle: qsTr("Windows", "Home's narrow tile")
                    isSwitch: true
                    state_: Backend.blurAppWindows && !Backend.reduceTransparency ? qsTr("On") : qsTr("Off")
                    on: Backend.blurAppWindows && !Backend.reduceTransparency
                    tip: Backend.reduceTransparency ? tiles.reduceTip
                         : qsTr("Frosted wallpaper behind see-through app windows. Click to switch it; the arrow opens Glass.")
                    onActivated: Backend.reduceTransparency ? tiles.openReduce() : Backend.blurAppWindows = !Backend.blurAppWindows
                    onMore: Window.window.goTo("glass", "glassAppWindows")
                }
                QuickTile {
                    id: tileMotion
                    objectName: "tileMotion"
                    width: tiles.tileW
                    titleSize: tiles.titleSize
                    iconName: "wave"
                    title: qsTr("Motion")
                    state_: tiles.motionName
                    tip: qsTr("How windows, menus and the panel move")
                    onActivated: Window.window.goTo("motion", "motionStyle")
                }
                QuickTile {
                    id: tileLock
                    objectName: "tileLock"
                    width: tiles.tileW
                    titleSize: tiles.titleSize
                    iconName: "lock"
                    title: qsTr("Glass lock")
                    isSwitch: true
                    state_: Backend.lockGlass && !Backend.reduceTransparency ? qsTr("On") : qsTr("Off")
                    on: Backend.lockGlass && !Backend.reduceTransparency
                    tip: Backend.reduceTransparency ? tiles.reduceTip
                         : qsTr("A sheet of frosted glass on the lock screen. Click to switch it; the arrow opens Lock and login.")
                    onActivated: Backend.reduceTransparency ? tiles.openReduce() : Backend.lockGlass = !Backend.lockGlass
                    onMore: Window.window.goTo("lock", "lockGlass")
                }
                QuickTile {
                    id: tilePointer
                    objectName: "tilePointer"
                    width: tiles.tileW
                    titleSize: tiles.titleSize
                    iconName: "pointer"
                    title: qsTr("Pointer")
                    state_: tiles.pointerName
                    tip: qsTr("Pick a mouse pointer that matches the glass")
                    onActivated: Window.window.goTo("pointer", "cursorCard")
                }
            }
        },
        DayNightCard { width: parent.width; onSaveRequested: savedLooks.saveNew() }
    ]

    // ---- a big switch or shortcut, drawn and used like a Quick Settings tile: a switch tile is
    // filled with the accent while it is on, and the arrow at its end opens its page. A shortcut
    // tile is glass, whatever is set there, and opens its page wherever it is clicked.
    component QuickTile: C.AbstractButton {
        id: qt
        property string iconName: ""
        property string title: ""
        property string shortTitle: ""      // for a tile where the whole one would be smaller than the line below it
        property string state_: ""
        property bool isSwitch: false
        property bool on: false
        property string tip: ""
        signal activated()
        signal more()
        readonly property bool lit: isSwitch && on
        readonly property color ink: lit ? Theme.accentFg : Theme.text
        readonly property bool roomy: width >= 165      // a narrow tile keeps its words and leaves the icon out
        readonly property real side: roomy ? 14 : 12
        readonly property real arrowRoom: !isSwitch ? 30 : roomy ? 34 : 30      // the arrow at the end
        // How much of its full size the title has room for (1 is all of it), and the size it gets.
        readonly property int smallest: 11
        function fit(words) { return Math.min(1, titles.width / Math.ceil(titleFont.advanceWidth(words) + 1)) }
        readonly property string shownTitle: shortTitle.length > 0 && Theme.fsBody * fit(title) < Theme.fsSmall ? shortTitle : title
        readonly property real titleFit: fit(shownTitle)
        property int titleSize: Theme.fsBody
        FontMetrics { id: titleFont; font.pixelSize: Theme.fsBody; font.weight: Font.DemiBold }
        implicitHeight: 60
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        onClicked: activated()
        Accessible.name: isSwitch ? title : qsTr("%1: %2").arg(title).arg(state_)
        Accessible.role: isSwitch ? Accessible.CheckBox : Accessible.Button
        Accessible.checkable: isSwitch
        Accessible.checked: on
        Keys.onReturnPressed: clicked()
        Keys.onEnterPressed: clicked()
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        LgToolTip { shown: qt.tip.length > 0 && (qt.hovered || qt.visualFocus) && !qt.pressed; text: qt.tip }
        background: Face {
            radius: Theme.rM - 2
            face: (qt.lit ? "on_" : "") + (qt.down ? "press" : qt.hovered ? "hover" : "rest")
            FocusRing { target: qt; radius: Theme.rM + 1 }
        }
        contentItem: Item {
            Icon {
                id: ic
                visible: qt.roomy
                x: qt.side
                anchors.verticalCenter: parent.verticalCenter
                name: qt.iconName
                size: 18
                strokeWidth: 1.8
                color: qt.ink
            }
            Column {
                id: titles
                anchors.left: qt.roomy ? ic.right : parent.left
                anchors.leftMargin: qt.roomy ? 11 : qt.side
                anchors.right: moreBtn.left
                anchors.rightMargin: !qt.isSwitch ? 0 : qt.roomy ? 8 : 4
                anchors.verticalCenter: parent.verticalCenter
                Text {
                    width: parent.width
                    textFormat: Text.PlainText
                    text: qt.shownTitle
                    elide: Text.ElideRight
                    color: qt.ink
                    font.pixelSize: qt.titleSize
                    font.weight: Font.DemiBold
                }
                Text {
                    width: parent.width
                    textFormat: Text.PlainText
                    text: qt.state_
                    elide: Text.ElideRight
                    color: qt.lit ? Theme.accentFg : Theme.textDim
                    font.pixelSize: Theme.fsSmall
                }
            }
            // A switch tile's way to its page (reachable with Tab), or a shortcut tile's chevron.
            C.AbstractButton {
                id: moreBtn
                objectName: qt.objectName + "More"
                anchors.right: parent.right
                height: parent.height
                width: qt.arrowRoom
                hoverEnabled: true
                enabled: qt.isSwitch
                focusPolicy: qt.isSwitch ? Qt.StrongFocus : Qt.NoFocus
                Accessible.name: qsTr("Open %1 settings").arg(qt.title)
                Accessible.ignored: !qt.isSwitch
                onClicked: qt.more()
                Keys.onReturnPressed: clicked()
                Keys.onEnterPressed: clicked()
                background: Item {
                    HairLine {      // where the switch ends and the way to its page begins
                        visible: qt.isSwitch
                        upright: true
                        y: 10; height: parent.height - 20
                        color: Theme.alpha(qt.ink, qt.lit ? 0.28 : 0.14)
                    }
                    SoftFill {
                        anchors.centerIn: parent
                        width: 26; height: 26; radius: 13
                        fill: moreBtn.hovered || moreBtn.down ? Theme.alpha(qt.ink, moreBtn.down ? 0.24 : 0.16) : "transparent"
                        FocusRing { target: moreBtn; radius: 13; gap: 1; border.color: qt.lit ? Theme.buttons.on_ring : Theme.ring }
                    }
                }
                contentItem: Item {
                    Icon { anchors.centerIn: parent; name: "chevronRight"; size: 16; strokeWidth: 2; color: qt.lit ? qt.ink : Theme.textDim }
                }
            }
        }
    }
}
