import QtQuick
import QtQuick.Controls.Basic as C
import QtQuick.Effects
import QtQuick.Window
import FedoraGlass.Core
import "roving.js" as Roving
import "glassrecipe.js" as Recipe

// A look as a picture of its own glass: the five built-in presets and the user's own saved
// looks. The picture is the real glass, drawn by the preview's own shader and recipe
// (LookGlass) from the look's tokens (Backend.tileGlass), as a small Quick Settings pane over
// something to see through it: your wallpaper and the corner of a window with a photo and
// lines of text. It is drawn once, kept as a picture, and drawn again only when the look's
// glass, the wallpaper or the tile's size changes; it never moves. A saved look has a menu.
C.AbstractButton {
    id: tile
    property string name: ""
    property real frost: 0.45
    property bool selected: false
    property string tip: ""
    property Item rovingGroup: null
    property bool rovingStop: selected
    // What the look is, as its list has it (the picture is drawn from `glass` below).
    property string tintHex: ""          // a saved look: the glass leans towards this colour
    property string accentHex: ""        // and this is its accent
    property bool hasMenu: false
    property int thumbHeight: 60
    property int nameSize: Theme.fsSmall     // a row of looks gives all its tiles one size
    // The look's tokens, as Backend.tileGlass gives them ({} until known).
    property var glass: ({})
    // Pictures kept by the row, by `shotId`: a tile that scrolled out of a list and back in
    // shows its picture again without drawing it anew.
    property var shots: null
    property string shotId: name
    signal menuRequested(Item from)
    readonly property bool _groupFocused: Window.activeFocusItem !== null && Window.activeFocusItem.rovingGroup === rovingGroup
    focusPolicy: activeFocus || (rovingStop && !_groupFocused) ? Qt.StrongFocus : Qt.ClickFocus
    // The menu key or Shift+F10 opens a saved look's menu, as a right click does.
    Keys.onMenuPressed: if (hasMenu) tile.menuRequested(menuBtn)
    Keys.onPressed: (e) => {
        if (hasMenu && e.key === Qt.Key_F10 && (e.modifiers & Qt.ShiftModifier)) { tile.menuRequested(menuBtn); e.accepted = true }
        // A row or grid of looks: the arrows, Home and End walk it in order.
        else if (Roving.handleKey(tile, e)) e.accepted = true
        // The list of saved looks: the next or the previous look, brought into view.
        else if ((e.key === Qt.Key_Left || e.key === Qt.Key_Right) && !(e.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier | Qt.ShiftModifier)) && tile.ListView.view && tile.ListView.view === tile.rovingGroup) {
            const view = tile.ListView.view
            let at = -1
            for (let k = 0; k < view.count && at < 0; k++)
                if (view.itemAtIndex(k) === tile)
                    at = k
            const to = at + (e.key === Qt.Key_Right ? 1 : -1)
            if (at >= 0 && to >= 0 && to < view.count) {
                view.positionViewAtIndex(to, ListView.Contain)
                const next = view.itemAtIndex(to)
                if (next)
                    next.forceActiveFocus(Qt.TabFocusReason)
            }
            e.accepted = true
        }
    }
    implicitHeight: thumbHeight + 44
    hoverEnabled: true
    readonly property string shownName: hasMenu ? name : Theme.presetLabel(name)   // presets are keyed by their English name
    text: shownName
    Accessible.name: hasMenu ? qsTr("%1, your look").arg(name) : qsTr("%1 preset").arg(shownName)
    Accessible.role: Accessible.RadioButton
    Accessible.checked: selected
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    TapHandler { acceptedButtons: Qt.RightButton; enabled: tile.hasMenu; onTapped: tile.menuRequested(menuBtn) }
    LgToolTip { shown: tile.tip.length > 0 && (tile.hovered || tile.visualFocus) && !tile.pressed && !menuBtn.hovered; text: tile.tip }

    background: SoftFill {
        radius: Theme.rM - 2
        fill: tile.selected ? Theme.alpha(Theme.accent, Theme.dark ? 0.16 : 0.1)
               : tile.down ? Theme.wellHi : tile.hovered ? Theme.surfaceHi : Theme.surface
        border.width: tile.selected ? 1.5 : 1
        border.color: tile.selected ? Theme.accentLine : Theme.border
        FocusRing { target: tile; radius: Theme.rM }
    }
    contentItem: Column {
        spacing: 7
        topPadding: 8
        Item {
            id: thumb
            x: 8
            width: tile.width - 16
            height: tile.thumbHeight
            // The picture of the glass, once drawn (a grabbed copy of the scene below).
            Image {
                anchors.fill: parent
                visible: tile._drawn
                source: tile._drawn ? tile._shot.url : ""
                smooth: true
                cache: false
            }
            // The scene itself, only while it is being drawn: then it gives its picture and goes.
            Loader {
                id: sceneLoader
                anchors.fill: parent
                active: tile.visible && tile.shotKey.length > 0 && !tile._drawn
                sourceComponent: sampleScene
            }
            // No glass to draw (no tokens yet, or a renderer without shaders): the wallpaper.
            Rectangle {
                anchors.fill: parent
                visible: !tile._drawn && !sceneLoader.active
                radius: 9
                clip: true
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: "#33296f" }
                    GradientStop { position: 0.55; color: "#161a35" }
                    GradientStop { position: 1; color: "#43215a" }
                }
            }
        }
        Text {
            x: tile.hasMenu ? 8 : 4
            width: tile.width - 2 * x
            horizontalAlignment: Text.AlignHCenter
            textFormat: Text.PlainText
            text: tile.shownName
            elide: Text.ElideRight
            // A longer name of your own shrinks a little before it is cut.
            fontSizeMode: Text.HorizontalFit
            minimumPixelSize: 10
            color: tile.selected ? Theme.text : Theme.textDim
            font.pixelSize: tile.nameSize
            font.weight: tile.selected ? Font.DemiBold : Font.Normal
        }
    }
    // ---- the picture of the glass ---------------------------------------------------------
    // What the picture shows: a new one is drawn when this changes.
    readonly property bool _shaders: GraphicsInfo.api !== GraphicsInfo.Software && GraphicsInfo.api !== GraphicsInfo.Unknown
    readonly property string shotKey: _shaders && glass && glass.key
        ? [glass.key, Backend.wallpaper, thumb.width, thumb.height, Theme.dpr].join("|") : ""
    property var _shot: null             // the grabbed picture shown (QQuickItemGrabResult)
    property string _shotFor: ""         // and the shotKey it was drawn for
    readonly property bool _drawn: _shot !== null && _shotFor === shotKey && shotKey.length > 0
    // How many pictures this tile drew (the tests and the cost check read it).
    property int shotsTaken: 0
    function _fromRow() {
        const kept = shots && shotId ? shots[shotId] : undefined
        if (kept && kept.key === shotKey) {
            _shot = kept.result
            _shotFor = kept.key
        }
    }
    onShotKeyChanged: { _fromRow(); if (!_drawn) shotTimer.restart() }
    Component.onCompleted: _fromRow()
    // One event later, so the scene has been laid out and drawn once before it is copied.
    Timer {
        id: shotTimer
        interval: 0
        onTriggered: {
            const scene = sceneLoader.item
            if (!scene || !scene.ready || tile._drawn)
                return
            const key = tile.shotKey
            const kept = tile.shots, id = tile.shotId
            const dpr = Math.max(1, Theme.dpr)
            const ok = scene.grabToImage(function (result) {
                // Kept by the row even when this tile has scrolled away meanwhile.
                if (kept && id)
                    kept[id] = { key: key, result: result }
                if (!tile || key !== tile.shotKey)
                    return              // gone, or the look changed meanwhile: a new one is on its way
                tile._shot = result
                tile._shotFor = key
                tile.shotsTaken++
            }, Qt.size(Math.ceil(scene.width * dpr), Math.ceil(scene.height * dpr)))
            if (!ok) {                  // not in a shown window yet: try again a little later
                shotTimer.interval = 200
                shotTimer.restart()
            }
        }
    }

    // The scene behind the glass, and the glass: your wallpaper, a window of the look with a
    // photo and lines of text, and over them a small pane of this look's glass (as its menus
    // have it) with a slider and a switched-on button in its accent. All of it at 0.6 of the
    // desktop's size: the whole pane fits, and its blur, lens and light are still large enough
    // to tell the looks apart. The photo and the lines run from beside the glass in under it:
    // sharp beside it, bent at its edge, blurred and clouded under it.
    Component {
        id: sampleScene
        Item {
            id: scene
            readonly property var t: tile.glass
            readonly property bool dark: t.dark !== false
            readonly property real k: 0.6           // px here per desktop px
            readonly property bool ready: width > 0 && wall.status !== Image.Loading
            onReadyChanged: if (ready) shotTimer.restart()
            layer.enabled: true
            layer.effect: MultiEffect {
                maskEnabled: true
                maskSource: thumbMask
                maskThresholdMin: 0.5
                maskSpreadAtMin: 1.0
            }
            // Wider than the picture: the blur near the pane's edges reads what lies beyond
            // them, as on the desktop, instead of nothing.
            Item {
                id: back
                readonly property real m: 48
                x: -m; y: -m
                width: scene.width + 2 * m; height: scene.height + 2 * m
                Image {
                    id: wall
                    x: back.m; y: back.m
                    width: scene.width; height: scene.height
                    source: Backend.wallpaper
                    // Read at the picture's own size in screen dots (cropped as shown): sharp at
                    // 200 %, and one copy in Qt's image cache for every tile of a row.
                    sourceSize: Qt.size(Math.ceil(scene.width * Math.max(1, Theme.dpr)), Math.ceil(scene.height * Math.max(1, Theme.dpr)))
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    smooth: true
                    visible: false
                }
                // The wallpaper, its edges drawn out to fill the room around it.
                ShaderEffectSource {
                    anchors.fill: parent
                    sourceItem: wall.status === Image.Ready ? wall : null
                    sourceRect: Qt.rect(-back.m, -back.m, back.width, back.height)
                    wrapMode: ShaderEffectSource.ClampToEdge
                    visible: wall.status === Image.Ready
                }
                Rectangle {     // without a wallpaper picture: a soft night sky
                    anchors.fill: parent
                    visible: wall.status !== Image.Ready
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: "#33296f" }
                        GradientStop { position: 0.55; color: "#161a35" }
                        GradientStop { position: 1; color: "#43215a" }
                    }
                }
                // A window of this look, its corner under the glass, with a photo and lines of text
                // in it. The photo lies half under the glass: beside it sharp, under it as sharp,
                // bent or clouded as this glass makes it. Fine lines tell a little blur from none,
                // the photo's bright edge a lot of blur from some.
                Rectangle {
                    id: win
                    readonly property color ink: scene.t.fg || "white"
                    x: back.m - 10; y: back.m + Math.round(scene.height * 0.30)
                    width: Math.round(scene.width * 0.62) + 10; height: scene.height
                    radius: 6
                    color: Recipe.part(scene.t, "windows", "view", scene.dark ? "#1d1d20" : "#ffffff")
                    border.width: 1
                    border.color: scene.t.edge || "transparent"
                    Rectangle {
                        id: photo
                        x: 10 + Math.round(scene.width * 0.20); y: 5
                        width: Math.round(scene.width * 0.26); height: Math.round(scene.height * 0.22)
                        radius: 3
                        // A warm sunset, bright against any wallpaper and accent; top to bottom, so
                        // both halves have the same colours and only the glass tells them apart.
                        gradient: Gradient {
                            GradientStop { position: 0; color: "#ffbe5c" }
                            GradientStop { position: 1; color: "#ee4d6c" }
                        }
                    }
                    Column {
                        x: 15; y: photo.y + photo.height + 4
                        spacing: 4
                        Repeater {
                            // The words of each line, in px.
                            model: [[13, 8, 17, 11], [9, 16, 10, 14], [17, 7, 12, 15], [10, 18, 8, 13], [15, 11, 16, 9]]
                            delegate: Row {
                                id: line
                                required property var modelData
                                required property int index
                                spacing: 3
                                Rectangle {     // a file's icon
                                    width: 5; height: 4; radius: 1
                                    anchors.verticalCenter: parent.verticalCenter
                                    color: scene.dark ? "#62a0ea" : "#3584e4"
                                }
                                Repeater {
                                    model: line.modelData
                                    delegate: Rectangle {
                                        required property int modelData
                                        width: modelData; height: 2
                                        color: win.ink
                                        opacity: line.index % 2 ? 0.72 : 0.95
                                    }
                                }
                            }
                        }
                    }
                }
            }
            // A pane of this look's glass, as its menus have it (Quick Settings): blur, lens,
            // rainbow split, veil, light on the edge and shadow, as the preview and the desktop
            // draw them. Its lens is its own: a pane this small has a narrower one than a menu.
            LookGlass {
                id: pane
                backdrop: back
                sourceRect: Qt.rect(x + back.m - pad, y + back.m - pad, width + 2 * pad, height + 2 * pad)
                pad: 40
                x: Math.round(scene.width * 0.30); y: Math.round(scene.height * 0.14)
                width: Math.round(scene.width * 0.64); height: Math.round(scene.height * 0.72)
                t: scene.t
                part: "quicksettings"
                glass: scene.t.menu_glass !== false
                reduceTransparency: scene.t.reduce_transparency === true
                deskScale: scene.k
                fringeScale: 1
                radius: Math.round(24 * scene.k * Recipe.part(scene.t, "quicksettings", "radius", scene.t.radius || 18) / 18)
                tint: veil
                Item {      // a slider, in the look's accent
                    x: Math.round(pane.radius * 0.6); y: 7
                    width: Math.round(pane.width * 0.5); height: 7
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width; height: 3; radius: 1.5
                        color: Recipe.withAlpha(scene.t.fg || "white", 0.24)
                    }
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.round(parent.width * 0.62); height: 3; radius: 1.5
                        color: scene.t.accent || "#3584e4"
                    }
                    Rectangle {     // its knob, white with a faint edge (on light glass too)
                        x: Math.round(parent.width * 0.62) - 3
                        width: 7; height: 7; radius: 3.5
                        color: "white"
                        border.width: 1
                        border.color: Qt.rgba(0, 0, 0, scene.dark ? 0.3 : 0.16)
                    }
                }
                Rectangle {     // a switched-on button, filled with the accent, over the wallpaper
                    anchors.right: parent.right; anchors.rightMargin: Math.round(pane.radius * 0.6)
                    anchors.bottom: parent.bottom; anchors.bottomMargin: Math.round(pane.height * 0.16)
                    width: Math.round(pane.width * 0.38); height: 7; radius: 3.5
                    color: scene.t.accent || "#3584e4"
                    Rectangle {     // its label
                        x: 4; anchors.verticalCenter: parent.verticalCenter
                        width: Math.round(parent.width * 0.42); height: 2; radius: 1
                        color: scene.t.accent_fg || "white"
                        opacity: 0.9
                    }
                }
            }
        }
    }
    Rectangle { id: thumbMask; visible: false; layer.enabled: true; width: thumb.width; height: thumb.height; radius: 9 }

    // A saved look's menu: update, rename, save as a file, delete.
    C.AbstractButton {
        id: menuBtn
        objectName: "lookMenuButton"
        visible: tile.hasMenu
        x: tile.width - width - 12
        y: 12
        width: 24; height: 24
        hoverEnabled: true
        focusPolicy: Qt.NoFocus
        opacity: tile.hovered || tile.visualFocus || hovered ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.fast } }
        Accessible.name: qsTr("More for %1").arg(tile.name)
        onClicked: tile.menuRequested(menuBtn)
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        background: Rectangle {
            radius: 12
            color: menuBtn.down ? Qt.rgba(0, 0, 0, 0.55) : Qt.rgba(0, 0, 0, menuBtn.hovered ? 0.5 : 0.38)
            border.width: 1
            border.color: Qt.rgba(1, 1, 1, 0.18)
        }
        contentItem: Item {
            Row {
                anchors.centerIn: parent
                spacing: 3
                Repeater { model: 3; delegate: Rectangle { width: 3; height: 3; radius: 1.5; color: "white" } }
            }
        }
    }
}
