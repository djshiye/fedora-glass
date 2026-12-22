import QtQuick
import QtQuick.Controls.Basic as C
import QtQuick.Effects
import QtQuick.Window
import FedoraGlass.Core
import "roving.js" as Roving
import "glassrecipe.js" as Recipe

// A look as a picture of its own glass: the five built-in presets and the user's own saved
// looks. The picture is the real glass, drawn by the preview's own shader and recipe
// (LookGlass) from the look's tokens (Backend.tileGlass), as the corner of a Quick Settings
// pane at full size over something to see through it: your wallpaper and a photo with big
// letters. It is drawn once, kept as a picture, and drawn again only when the look's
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

    // The scene behind the glass, and the glass, at the desktop's own size: your wallpaper, a
    // warm photo with big white letters on it, and over them the corner of a Quick Settings
    // pane of this look's glass, with a slider in its accent. At full size the glass blurs the
    // letters as much as the desktop does: Clear keeps them, Liquid softens them, Balanced
    // smears them, Frosted evens them out and Solid hides them. (A small copy of a whole pane
    // shrinks the blur with it, and then four looks show the same.) The first two letters stay
    // beside the glass, whole and sharp, to compare with; the pane's edge comes down in the gap
    // after them, and its lens bends the next ones where they run in under it.
    Component {
        id: sampleScene
        // The picture is taken of this item, so that the thumb's round corners are in it.
        Item {
            readonly property bool ready: scene.ready
            Item {
                id: scene
                anchors.fill: parent
                readonly property var t: tile.glass
                readonly property bool dark: t.dark !== false
                readonly property real k: 1             // px here per desktop px: full size
                readonly property bool ready: width > 0 && wall.status !== Image.Loading
                // The pane's slider keeps room to read as one, whatever the picture's size: it starts
                // inside the pane's round corner and ends 10 px before the picture's edge, at least
                // 26 px long (its accent is how your own looks are told apart).
                readonly property int sliderFrom: {
                    const r = pane.radius, dy = Math.max(0, r - 10)    // its middle is 10 px below the pane's top
                    return Math.max(12, Math.round(r - Math.sqrt(Math.max(0, r * r - dy * dy))) + 6)
                }
                readonly property int sliderEnd: 10
                readonly property int sliderLeast: 26
                // The letters stand beside the glass: they start a little in from the picture's edge,
                // and the pane's edge comes down in the gap after "Aa" ("A" alone where that doesn't
                // fit). The glass keeps at least 45 % of the picture and the room its slider needs;
                // in a very narrow picture the letter grows smaller instead.
                readonly property int inset: 7
                readonly property real room: Math.min(width * 0.55, width - sliderFrom - sliderLeast - sliderEnd)
                // Sizes worked out from the font at 100 px (no loop through the letters' own size).
                function _gap(px) { return Math.max(3, probeSpace.advanceWidth * px / 200) }
                function _fits(probe, px) { return inset + probe.advanceWidth * px / 100 + _gap(px) <= room }
                // 0.35 of the picture's height: 21 px in a 60 px picture.
                readonly property int fullSize: Math.max(14, Math.round(height * 0.35))
                readonly property bool roomy: _fits(probeTwo, fullSize)
                readonly property int letters: roomy || _fits(probeOne, fullSize) ? fullSize
                    : Math.max(10, Math.floor((room - inset - 3) * 100 / Math.max(1, probeOne.advanceWidth)))
                readonly property string sharp: roomy ? "Aa" : "A"
                readonly property int glassFrom: Math.round(Math.min(room, inset + (roomy ? probeTwo : probeOne).advanceWidth * letters / 100 + _gap(letters)))
                TextMetrics { id: probeTwo; font.pixelSize: 100; font.weight: Font.Bold; text: "Aa" }
                TextMetrics { id: probeOne; font.pixelSize: 100; font.weight: Font.Bold; text: "A" }
                TextMetrics { id: probeSpace; font.pixelSize: 100; font.weight: Font.Bold; text: " " }
                onReadyChanged: if (ready) shotTimer.restart()
                layer.enabled: true
                layer.effect: MultiEffect {
                    maskEnabled: true
                    maskSource: thumbMask
                    maskThresholdMin: 0.5
                    maskSpreadAtMin: 1.0
                }
                // Wider than the picture: the blur near the pane's edges reads what lies beyond
                // them, as on the desktop, instead of nothing (the pane runs 24 px past the
                // picture, and its blur reads `pad` px further).
                Item {
                    id: back
                    readonly property real m: 24 + pane.pad + 8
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
                    // A photo, warm and bright, with big white letters on it. Vivid
                    // colours stay vivid under light glass too (its milk lifts only dark and dull
                    // things), so the letters show the blur in the light style as well. The photo
                    // runs top to bottom, so beside the glass and under it the colours are the same
                    // and only the glass tells them apart.
                    Rectangle {
                        id: win
                        x: back.m - 12; y: back.m + Math.round(scene.height * 0.3)
                        width: Math.round(scene.width * 0.84) + 12; height: scene.height
                        radius: 6
                        gradient: Gradient {
                            GradientStop { position: 0; color: "#ffbe5c" }
                            GradientStop { position: 0.45; color: "#ee4d6c" }
                        }
                        Text {
                            // Letters, not words: nothing to translate, and every look and
                            // language shows the same. Big and bold: a light blur only softens
                            // them, a strong one leaves a haze. They start a little in from the
                            // picture's edge (the photo starts 12 px before it).
                            x: 12 + scene.inset
                            y: Math.round(scene.height * 0.32 - height / 2)
                            text: scene.sharp + " Bb Cc Dd"
                            textFormat: Text.PlainText
                            font.pixelSize: scene.letters
                            font.weight: Font.Bold
                            color: "white"
                            Accessible.ignored: true
                        }
                    }
                }
                // Under the pane: on the desktop its glass hides what is behind it, but a strong
                // blur in Qt (Frosted's) thins out a little and lets a few per cent of what is
                // under the pane through: the sharp letters, faint but readable. Here those few
                // per cent are the photo's own middle colour instead.
                Rectangle {
                    x: pane.x; y: pane.y; width: pane.width; height: pane.height
                    radius: pane.radius
                    color: "#f2856a"
                }
                // The corner of a pane of this look's glass, as its menus have it (Quick
                // Settings), at full size: blur, lens, rainbow split, veil, light on the edge and
                // shadow, as the preview and the desktop draw them.
                LookGlass {
                    id: pane
                    backdrop: back
                    sourceRect: Qt.rect(x + back.m - pad, y + back.m - pad, width + 2 * pad, height + 2 * pad)
                    pad: 40
                    x: scene.glassFrom; y: Math.round(scene.height * 0.12)
                    width: scene.width - x + 24; height: scene.height - y + 24
                    t: scene.t
                    part: "quicksettings"
                    glass: scene.t.menu_glass !== false
                    reduceTransparency: scene.t.reduce_transparency === true
                    deskScale: scene.k
                    fringeScale: 1
                    radius: Math.round(24 * scene.k * Recipe.part(scene.t, "quicksettings", "radius", scene.t.radius || 18) / 18)
                    tint: veil
                    Item {      // a slider in the look's accent, along the pane's top
                        x: scene.sliderFrom
                        y: 5
                        width: Math.max(scene.sliderLeast, scene.width - pane.x - x - scene.sliderEnd); height: 10
                        Rectangle {
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width; height: 3; radius: 1.5
                            color: Recipe.withAlpha(scene.t.fg || "white", 0.24)
                        }
                        Rectangle {
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.round(parent.width * 0.6); height: 3; radius: 1.5
                            color: scene.t.accent || "#3584e4"
                        }
                        Rectangle {     // its knob, white with a faint edge (on light glass too)
                            x: Math.round(parent.width * 0.6) - 5
                            width: 10; height: 10; radius: 5
                            color: "white"
                            border.width: 1
                            border.color: Qt.rgba(0, 0, 0, scene.dark ? 0.3 : 0.16)
                        }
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
