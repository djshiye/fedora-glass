import QtQuick
import QtQuick.Effects
import QtQuick.Shapes
import QtQuick.Window
import FedoraGlass.Core

// A miniature of the lock screen and of the login screen (GDM), as the Shell extension and the
// login add-on draw them: the wallpaper softly blurred, the big clock, and the user's picture on
// the edge of the glass card with the password. The two share one look (locklook.js), so both
// are made of the same parts here. Laid out on a virtual 1920x1080 screen and scaled by `s`,
// like the desktop preview.
Item {
    id: root

    property string wallpaper: Backend.wallpaper
    property string mode: "rest"         // the lock screen: rest (the clock) or prompt (typing the password)
    property string screen: "lock"       // lock, or login: the glass login screen (GDM)
    property real slide: 0               // 0 locked .. 1 slid away (the unlock animation)
    readonly property bool resting: mode === "rest"

    readonly property real s: width / 1920
    function u(n) { return n * root.s }
    function pt(n) { return n * 4 / 3 * root.s }      // St's pt at 96 dpi, on the virtual screen
    // A fine line of n px is never drawn thinner than half a px here, but fainter by as much,
    // as a picture of the real screen made this small would show it.
    function line(n) { return Math.max(0.5, root.u(n)) }
    function faint(n) { return Math.max(0, root.u(n)) / root.line(n) }
    // Qt's blur is softer than GNOME's blur of the same number: this much more of it looks
    // the same (compared with pictures of the real screen at blur 10, 30, 60 and 100).
    readonly property real soft: 2.3

    // ---- where things stand, as locklook.js has them (px on the virtual screen; a test
    // compares the numbers) ---------------------------------------------------------------
    readonly property var at: ({ PROMPT_WIDTH: 400, CARD_SIDE: 28,
                                 PORTRAIT: 144, PORTRAIT_GAP: 14, NAME_LINE: 29, NAME_GAP: 16, FIELD_LINE: 44, CARD_FOOT: 36,
                                 CARD_RADIUS: 36, CLOCK_GAP: 24, PROMPT_AT: 0.56, CLOCK_AT: 0.5,
                                 UNDER_DATE: 22, UNDER_CHIPS: 12, SMOKE: 0.4 })
    // The corners of a small pane: the desktop's menus' (LADDER there, its step m). They follow
    // the Corner roundness slider on the lock screen; the login screen isn't told about it.
    readonly property int corner: screen === "lock" && glass ? Math.round(16 * Backend.tokens.menu_radius / 18) : 16
    // A small pane of glass (slab there): how white it is at the top and at the bottom, its line
    // all round, and the light on the edge that faces it.
    readonly property var slab: ({ top: 0.14, bottom: 0.08, line: 0.20, light: 0.20 })
    readonly property int promptH: at.PORTRAIT + at.PORTRAIT_GAP + at.NAME_LINE + at.NAME_GAP + at.FIELD_LINE
    // The top of the user's picture (promptTop) ...
    readonly property int promptY: 4 * Math.round((1080 * at.PROMPT_AT - promptH / 2) / 4)
    // ... and of a clock h px tall above it (clockTop).
    function clockY(h) { return Math.max(48, 4 * Math.round((promptY - h) * at.CLOCK_AT / 4)) }
    // The clock's cuts (clockStyle): the digits in pt, their weight and how close they stand.
    // timeH, dateH: how tall the two lines are on the real screen. gap: px between the lines of
    // the column, which only GNOME's own clock has.
    readonly property var clockCuts: ({
        gnome: { time: 72, weight: Font.ExtraBold, close: 0, timeH: 118, date: 20, dateWeight: Font.Normal, dateH: 33, gap: 29 },
        bold:  { time: 90, weight: Font.ExtraBold, close: -3, timeH: 146, date: 18, dateWeight: Font.DemiBold, dateH: 30, gap: 0 },
        thin:  { time: 98, weight: Font.Light, close: -2, timeH: 159, date: 18, dateWeight: Font.Medium, dateH: 30, gap: 0 }
    })
    // What the sheet of glass does to the picture (sheetLook): Darken and Tint by their square.
    function sheetBright(dim) { return 1 - 0.94 * dim * dim }
    function sheetTint(tint) { return 2.5 * Math.pow(tint * 0.4, 2) }

    // ---- what the extension does with the settings -------------------------------
    readonly property bool glass: Backend.lockGlass && !Backend.reduceTransparency
    // Without the glass GNOME darkens and blurs the picture its own way.
    readonly property real lockBlur: glass ? Backend.lockBlur : 45
    readonly property real lockBright: glass ? sheetBright(Backend.lockDim) : 0.65
    readonly property real lockTinted: glass ? sheetTint(Backend.lockTint) : 0
    // Only the glass restyles and moves GNOME's clock (lock.js).
    readonly property string clockStyle: glass ? Backend.lockClock : "gnome"
    readonly property string clockPosition: glass ? Backend.lockClockPosition : "gnome"

    readonly property bool chips: Backend.lockWidgetStyle !== "plain"
    readonly property bool showNotifications: !Backend.lockHideNotifications

    // The way from the clock (0) to the password (1), step by step as lockWay in locklook.js:
    // the clock goes up to above the password, which comes in once the clock has left.
    property real way: resting ? 0 : 1
    Behavior on way { NumberAnimation { duration: Theme.slow; easing.type: Easing.OutCubic } }
    function part(a, b) { return Math.max(0, Math.min(1, (root.way - a) / (b - a))) }

    property date now: new Date()
    // Not while the window is minimized: nobody sees the clock then. Asked here, on the item:
    // inside the Timer (no item) `Window` gave a warning and nothing, so up to 1.7.8 the clock
    // kept ticking in a minimized app.
    readonly property alias ticking: tick.running
    readonly property bool inView: visible && Window.window !== null && Window.window.visible
                                     && Window.window.visibility !== Window.Minimized
    Timer { id: tick; interval: 30000; running: root.inView; repeat: true; onTriggered: root.now = new Date() }
    // Dates and times as GNOME shows them: in the app's language (in the session's own locale
    // when that speaks it, so its order is kept) and with the session's 12- or 24-hour clock.
    // The same in PreviewDesktop.qml and LockPreview.qml, so both previews tell one time.
    readonly property var loc: {
        const ui = Qt.uiLanguage.split("_")[0]
        return !ui || Qt.locale().name.split("_")[0] === ui ? Qt.locale() : Qt.locale(Qt.uiLanguage)
    }
    readonly property bool h12: Qt.locale().timeFormat(Locale.ShortFormat).replace(/'[^']*'/g, "").search(/a/i) >= 0
    // Without AM/PM, as on GNOME's lock screen ("h" alone counts to 23 in Qt).
    function hm(d, ampm) {
        return !h12 ? d.toLocaleString(loc, "HH:mm") : ampm ? d.toLocaleString(loc, "h:mm AP")
             : (d.getHours() % 12 || 12) + d.toLocaleString(loc, ":mm")
    }
    // The locale's long date, with or without the weekday and the year, its month cut short or not.
    function dateText(d, weekday, year, shortMonth) {
        let f = loc.dateFormat(Locale.LongFormat)
        if (!weekday) f = f.replace(/,?\s*dddd,?/, " ")
        if (!year) f = f.replace(/,?\s*(?:'[^']*'\s*)?y+\.?/, " ")
        if (shortMonth) f = f.replace("MMMM", "MMM")
        return d.toLocaleString(loc, f.trim())
    }
    function greeting() {
        const h = now.getHours()
        return h >= 5 && h < 12 ? qsTr("Good morning") : h >= 12 && h < 17 ? qsTr("Good afternoon")
             : h >= 17 && h < 22 ? qsTr("Good evening") : qsTr("Good night")
    }

    clip: true

    // ---- the desktop the sheet slides away from ------------------------------------
    Image {
        id: wall
        anchors.fill: parent
        source: root.wallpaper
        sourceSize.width: 960
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
    }
    Rectangle { anchors.fill: parent; color: "#1b1c22"; visible: wall.status !== Image.Ready; z: -1 }

    // ---- the lock screen ----------------------------------------------------------
    Item {
        id: lock
        width: parent.width
        height: parent.height
        y: -root.slide * parent.height
        visible: root.slide < 1 && root.screen === "lock"

        Under { id: lockUnder; source: root.wallpaper; bright: root.lockBright; tinted: root.lockTinted }
        Under { id: lockCardUnder; source: root.wallpaper; forCard: true; bright: root.lockBright; tinted: root.lockTinted }
        SheetGlass { backdrop: lockUnder; frostPx: root.lockBlur; ceiling: root.glass ? 0.13 : 0 }
        // The moving sheet's lower edge is glass: a thin bright line while it slides.
        Rectangle {
            visible: root.slide > 0 && root.glass
            anchors.bottom: parent.bottom
            width: parent.width; height: Math.max(1, root.u(2))
            color: Qt.rgba(1, 1, 1, 0.35)
        }

        // Top bar of the lock screen: GNOME's own, only the status icons.
        StatusIcons { }

        ClockBlock {
            id: clock
            objectName: "lockPreviewClock"
            cut: root.clockCuts[root.clockStyle] ?? root.clockCuts.gnome
            greeting: Backend.lockGreeting ? root.greeting() : ""
            battery: Backend.lockWidgetBattery && Backend.hasBattery
            weather: !Backend.lockWidgetWeather || Backend.weatherState !== "ready" ? ""
                   : Backend.lockWeatherPlace ? qsTr("14°  ·  Partly cloudy  ·  Your town") : qsTr("14°  ·  Partly cloudy")
            message: Backend.lockMessage
            // Where it rests: near the top, or in the middle with the hint under it. That is also
            // GNOME's own place (since 51.1; GNOME 50 has it a little higher). Then up to above the
            // password, where there is room for both.
            readonly property real middle: (root.height - height - hint.room) / 2
            readonly property real rest: root.clockPosition === "top" ? root.u(76)
                : root.clockPosition === "middle" ? middle
                : Math.min(middle, root.height - height - (notes.visible ? notes.height + root.u(52) : 0))
            readonly property real above: root.u(root.clockY(height / root.s))
            readonly property bool fits: root.glass && above + height + root.u(root.at.CLOCK_GAP) <= root.u(root.promptY)
            y: rest + (fits ? (above - rest) * root.way : 0)
            opacity: fits ? 1 : 1 - root.part(0, 0.6)
            visible: opacity > 0
        }
        Item {   // GNOME's hint, faded in after a while
            id: hint
            // GNOME keeps more room above it when the clock is its own.
            readonly property real gap: root.u(root.clockStyle === "gnome" ? 59 : 29)
            readonly property real room: gap + height
            width: parent.width; height: root.u(31)
            y: clock.y + clock.height + gap
            opacity: 1 - root.part(0, 0.4)
            visible: opacity > 0
            Words {
                anchors.horizontalCenter: parent.horizontalCenter
                text: qsTr("Click or press a key")
                font.weight: root.glass ? Font.Medium : Font.Bold
            }
        }

        // GNOME's messages, at the bottom of the column: who has news, and how many.
        Slab {
            id: notes
            objectName: "lockPreviewNotes"
            visible: root.showNotifications
            anchors.horizontalCenter: parent.horizontalCenter
            y: root.height - height - root.u(12)
            width: root.u(432)
            height: root.u(58)
            own: !root.glass
            Icon {
                x: root.u(16); size: root.u(32); name: "message"; strokeWidth: Math.max(0.7, root.u(2.4))
                color: "white"; layered: false
                anchors.verticalCenter: parent.verticalCenter
            }
            Words { x: root.u(60); text: qsTr("Messages") }
            Rectangle {
                anchors.right: parent.right
                anchors.rightMargin: root.u(17)
                anchors.verticalCenter: parent.verticalCenter
                width: root.u(33); height: root.u(20); radius: height / 2
                color: Qt.rgba(1, 1, 1, 0.14)
                Words { anchors.horizontalCenter: parent.horizontalCenter; text: "2"; font.weight: Font.Bold }
            }
        }

        Prompt {
            objectName: "lockPreviewPrompt"
            under: lockCardUnder
            frostPx: root.lockBlur
            card: root.glass && Backend.lockCard
            own: !root.glass
            typed: true
            rise: 16 * (1 - root.part(0.3, 1))
            opacity: root.part(0.3, 1)
            visible: opacity > 0
        }
    }

    // ---- the glass login screen ------------------------------------------------------
    // What the login add-on draws from the values the app sends (Backend.glassLoginLook,
    // the editor's, so it follows the sliders).
    Item {
        id: login
        objectName: "loginPreview"
        anchors.fill: parent
        visible: root.screen === "login"
        readonly property var look: Backend.glassLoginLook
        readonly property string picture: look.picture || "wallpaper"
        readonly property string source: visible && picture === "wallpaper" ? Backend.loginWallpaper : ""
        readonly property real bright: root.sheetBright(look.dim ?? 0.28)
        readonly property real tinted: root.sheetTint(look.tint_amount ?? 0.2)
        readonly property real frostPx: look.blur ?? 60

        Under { id: loginUnder; picture: login.picture; source: login.source; bright: login.bright; tinted: login.tinted }
        Under { id: loginCardUnder; picture: login.picture; source: login.source; forCard: true; bright: login.bright; tinted: login.tinted }
        SheetGlass { backdrop: loginUnder; frostPx: login.frostPx }

        // GNOME's top bar on the login screen: its small clock, unless the big one is there,
        // and the status icons.
        Text {
            objectName: "loginPreviewPanelClock"
            visible: loginClock.cut === null
            anchors.horizontalCenter: parent.horizontalCenter
            y: root.u(8)
            text: root.now.toLocaleString(root.loc, "ddd ") + root.dateText(root.now, false, false, true) + "  " + root.hm(root.now, true)
            color: "white"
            font.pixelSize: root.pt(11)
            font.weight: Font.Bold
        }
        StatusIcons { }

        ClockBlock {
            id: loginClock
            objectName: "loginPreviewClock"
            cut: login.look.clock === "gnome" ? null : root.clockCuts[login.look.clock] ?? null
            battery: login.look.battery === true && Backend.hasBattery
            message: login.look.message || ""
            y: root.u(root.clockY(height / root.s))
        }
        Prompt {
            objectName: "loginPreviewPrompt"
            under: loginCardUnder
            frostPx: login.frostPx
            card: login.look.card === true
        }
    }

    // ---- the parts --------------------------------------------------------------------

    // The picture as the glass sees it, darkened and tinted first (the glass then keeps it from
    // being too bright for white text). Never seen itself. forCard: what the card looks through,
    // in brighter colours than the sheet around it (cardLook).
    component Under: Item {
        id: seen
        property string picture: "wallpaper"     // or glow, or system: GDM's own plain dark grey
        property string source: ""
        property bool forCard: false
        property real bright: 1
        property real tinted: 0
        anchors.fill: parent
        visible: false
        Rectangle {
            anchors.fill: parent
            // The glow (glowStyles in style.js): the tint above, some of the accent in it below.
            gradient: Gradient {
                GradientStop { position: 0; color: seen.picture === "glow" ? Qt.tint(Backend.tint, "#8c000000") : "#303036" }
                GradientStop {
                    position: 1
                    color: seen.picture === "glow" ? Qt.tint(Qt.tint(Backend.tint, Qt.alpha(Theme.accent, 0.35)), "#40000000") : "#1e1e23"
                }
            }
        }
        Shape {      // a round light of the accent, low in the middle
            anchors.fill: parent
            visible: seen.picture === "glow"
            ShapePath {
                strokeWidth: -1
                fillGradient: RadialGradient {
                    centerX: root.width / 2; centerY: root.height * 0.85
                    focalX: centerX; focalY: centerY
                    centerRadius: root.height * 0.55
                    GradientStop { position: 0; color: Qt.alpha(Theme.accent, 0.55) }
                    GradientStop { position: 1; color: Qt.alpha(Theme.accent, 0) }
                }
                PathRectangle { width: root.width; height: root.height }
            }
        }
        Image {
            anchors.fill: parent
            visible: seen.picture === "wallpaper"
            source: seen.source
            sourceSize.width: 960
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
        }
        Rectangle { anchors.fill: parent; color: "black"; opacity: 1 - Math.min(1, seen.bright + (seen.forCard ? 0.15 : 0)) }
        Rectangle { anchors.fill: parent; color: Backend.tint; opacity: seen.tinted * (seen.forCard ? 0.6 : 1) }
    }

    // The sheet of frosted glass over the whole screen (sheetLook): flat, without an edge, and
    // never brighter than white text can stand.
    component SheetGlass: GlassSurface {
        property real frostPx: 60
        anchors.fill: parent
        pad: 0
        radius: 0
        blurRadius: root.u(frostPx) * root.soft
        saturation: 0.18
        glare: 0
        rimStrength: 0
        lensShare: 0
        ceiling: 0.13
        iceScale: root.s
    }

    // The clock, the date and what stands under them (lockwidgets.js). cut: one of clockCuts,
    // or null for no big clock.
    component ClockBlock: Column {
        id: block
        property var cut: null
        property string greeting: ""
        property bool battery: false
        property string weather: ""
        property string message: ""
        readonly property real gap: root.u(cut?.gap ?? 0)
        anchors.horizontalCenter: parent.horizontalCenter
        Item {      // the greeting, over the time
            visible: block.greeting.length > 0
            width: root.u(400); height: root.u(30)
            anchors.horizontalCenter: parent.horizontalCenter
            Words {
                anchors.horizontalCenter: parent.horizontalCenter
                text: block.greeting
                font.pixelSize: root.pt(17)
                font.weight: Font.Medium
            }
        }
        Text {
            visible: block.cut !== null
            anchors.horizontalCenter: parent.horizontalCenter
            height: root.u(block.cut?.timeH ?? 0)
            verticalAlignment: Text.AlignVCenter
            text: root.hm(root.now)
            color: "white"
            font.pixelSize: root.pt(block.cut?.time ?? 64)
            font.weight: block.cut?.weight ?? Font.Normal
            font.letterSpacing: root.u(block.cut?.close ?? 0)
            font.features: { "tnum": 1 }
        }
        Item {
            visible: block.cut !== null
            anchors.horizontalCenter: parent.horizontalCenter
            width: date.width
            height: block.gap + root.u(block.cut?.dateH ?? 0)
            Item {
                width: parent.width; y: block.gap; height: parent.height - y
                Words {
                    id: date
                    text: root.dateText(root.now, true)
                    font.pixelSize: root.pt(block.cut?.date ?? 18)
                    font.weight: block.cut?.dateWeight ?? Font.Normal
                }
            }
        }
        Row {
            visible: block.battery || block.weather.length > 0
            anchors.horizontalCenter: parent.horizontalCenter
            topPadding: block.gap + root.u(root.chips ? root.at.UNDER_DATE : 18)
            spacing: root.u(root.chips ? 10 : 22)
            Chip_ { visible: block.battery; icon: "battery"; text: "82%" }
            Chip_ { visible: block.weather.length > 0; icon: "cloud"; text: block.weather }
        }
        Item {      // the owner's message, on a pane of its own
            objectName: block.objectName.replace("Clock", "Message")
            visible: block.message.length > 0
            anchors.horizontalCenter: parent.horizontalCenter
            width: note.width
            height: note.y + note.height
            Slab {
                id: note
                clear: !root.chips
                y: block.battery || block.weather.length > 0 ? root.u(root.chips ? root.at.UNDER_CHIPS : 10)
                                                             : block.gap + root.u(root.chips ? root.at.UNDER_DATE : 18)
                width: words.width + (root.chips ? root.u(34) : 0)
                height: words.height + root.u(root.chips ? 20 : 4)
                Text {
                    id: words
                    anchors.centerIn: parent
                    // One line stands with its capitals in the middle, as Words does.
                    anchors.verticalCenterOffset: lineCount > 1 ? 0 : height / 2 + 0.364 * font.pixelSize - baselineOffset
                    width: Math.min(implicitWidth, root.u(520))
                    text: block.message
                    textFormat: Text.PlainText
                    wrapMode: Text.WordWrap
                    horizontalAlignment: Text.AlignHCenter
                    color: "white"
                    font.pixelSize: root.pt(11.5)
                    font.weight: Font.Medium
                }
            }
        }
    }

    // The password: the user's picture stands half out of the glass card, their name and the
    // field on it (promptRules in locklook.js). It fills the screen, so the card knows which part
    // of the picture lies under it. own: GNOME's own prompt, without our glass.
    component Prompt: Item {
        id: prompt
        property Item under
        property real frostPx: 60
        property bool card: true
        property bool own: false
        property bool typed: false       // some letters in the field, or its hint
        property real rise: 0            // px (virtual) it still stands lower, coming in
        readonly property real size: own ? 160 : root.at.PORTRAIT
        readonly property real from: (own ? 345 : root.promptY) + rise
        readonly property real to: from + (own ? 288 : root.promptH)       // the field's lower edge
        anchors.fill: parent

        GlassSurface {
            objectName: prompt.objectName.replace("Prompt", "Card")
            visible: prompt.card
            backdrop: prompt.under
            width: root.u(root.at.PROMPT_WIDTH)
            x: (parent.width - width) / 2
            y: root.u(prompt.from + prompt.size / 2)
            height: root.u(prompt.to + root.at.CARD_FOOT) - y
            radius: root.u(root.at.CARD_RADIUS)
            blurRadius: root.u(Math.max(16, Math.min(40, Math.round(prompt.frostPx * 0.85))))
            saturation: 0.5
            bezel: root.u(46)
            refraction: root.u(34)
            depth: 0.4
            fringe: 0.4
            glare: 1
            rimStrength: 0.5     // the line keeps its width at any size: at 1 it was too strong here
            lensShare: 0
            ceiling: 0.11
            iceScale: root.s
            pressScale: root.s
            shadowColor: Qt.rgba(0, 0, 0, 0.35)
            shadowBlur: root.u(36)
            shadowY: root.u(8)
        }

        Item {
            id: portrait
            width: root.u(prompt.size); height: width
            x: (parent.width - width) / 2
            y: root.u(prompt.from)
            readonly property bool found: face.status === Image.Ready
            RectangularShadow {
                visible: portrait.found && !prompt.own
                anchors.fill: parent
                radius: width / 2
                blur: root.u(30)
                offset.y: root.u(10)
                color: Qt.rgba(0, 0, 0, 0.4)
            }
            Image {
                id: face
                anchors.fill: parent
                visible: portrait.found
                source: Backend.userPicture
                sourceSize: Qt.size(320, 320)
                mipmap: true
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                layer.enabled: true
                layer.smooth: true
                layer.effect: MultiEffect {
                    maskEnabled: true
                    maskSource: disc
                    maskThresholdMin: 0.5
                    maskSpreadAtMin: 1.0
                }
            }
            Rectangle { id: disc; anchors.fill: parent; radius: width / 2; visible: false; layer.enabled: true; layer.smooth: true }
            // The picture's edge; without a picture GNOME's sign for a person, on a pane of glass.
            Rectangle {
                anchors.fill: parent
                radius: width / 2
                color: portrait.found ? "transparent" : Qt.rgba(1, 1, 1, 0.16)
                border.width: prompt.own ? 0 : root.line(2)
                border.color: Qt.alpha(portrait.found ? "#e6e3ec" : "white", (portrait.found ? 1 : 0.24) * root.faint(2))
                Icon { visible: !portrait.found; anchors.centerIn: parent; name: "user"; size: parent.width / 2; color: "white"; layered: false }
            }
        }
        Text {
            id: name
            objectName: "lockPreviewName"
            // As GNOME does it: the login name where the full one has no room.
            readonly property string full: Backend.fullName || qsTr("You")
            readonly property real room: root.u(prompt.own ? 337 : root.at.PROMPT_WIDTH - 2 * root.at.CARD_SIDE)
            readonly property bool fits: fullName.advanceWidth <= room
            TextMetrics { id: fullName; font: name.font; text: name.full }
            anchors.horizontalCenter: parent.horizontalCenter
            y: portrait.y + portrait.height + root.u(prompt.own ? 26 : root.at.PORTRAIT_GAP) + (root.u(root.at.NAME_LINE) - height) / 2
            width: Math.min(implicitWidth, room)
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: fits ? full : Backend.userName
            color: "white"
            font.pixelSize: root.pt(prompt.own ? 20 : 18)
            font.weight: prompt.own ? Font.Normal : Font.Medium
        }
        Rectangle {
            id: field
            width: root.u(prompt.own ? 320 : 304); height: root.u(root.at.FIELD_LINE)
            x: (parent.width - width) / 2
            y: root.u(prompt.to) - height
            radius: prompt.own ? root.u(12) : height / 2
            // A dip in the glass, darker at its upper edge.
            gradient: Gradient {
                GradientStop { position: 0; color: prompt.own ? "#1afafafb" : Qt.rgba(0, 0, 0, 0.38) }
                GradientStop { position: 1; color: prompt.own ? "#1afafafb" : Qt.rgba(0, 0, 0, 0.24) }
            }
            border.width: root.line(prompt.own ? 2 : 1)
            border.color: Qt.rgba(1, 1, 1, prompt.own ? 0.32 * root.faint(2) : 0.7 * root.faint(1))
            Row {
                visible: prompt.typed
                x: root.u(18)
                anchors.verticalCenter: parent.verticalCenter
                spacing: root.u(7)
                Repeater {
                    model: 6
                    delegate: Rectangle { width: root.u(9); height: width; radius: width / 2; color: "white" }
                }
            }
            Text {
                visible: !prompt.typed
                x: root.u(18)
                anchors.verticalCenter: parent.verticalCenter
                text: qsTr("Password")
                color: Qt.rgba(1, 1, 1, 0.72)
                font.pixelSize: root.pt(11)
            }
            Row {
                anchors.right: parent.right
                anchors.rightMargin: root.u(12)
                anchors.verticalCenter: parent.verticalCenter
                spacing: root.u(16)
                Repeater {
                    model: ["eye", "forward"]
                    delegate: Icon {
                        required property string modelData
                        name: modelData
                        size: root.u(22)
                        strokeWidth: Math.max(0.6, root.u(2))
                        color: "white"
                        layered: false
                    }
                }
            }
        }
    }

    // GNOME's status icons in the top right. At the preview's scale 22 px of the virtual
    // screen is 5 px: the strokes ran together into blobs, and the row sat inside the
    // rounded corner. So they keep a size that reads, and stay clear of the corner.
    component StatusIcons: Row {
        anchors.right: parent.right
        anchors.rightMargin: Math.max(root.u(24), Theme.rM + 4)
        y: Math.max(root.u(10), Theme.rM * 0.6)
        spacing: Math.max(root.u(16), 7)
        Repeater {
            model: ["wifi", "volume", "power"]
            delegate: Icon {
                required property string modelData
                name: modelData
                size: Math.max(root.u(22), 11)
                strokeWidth: size < 16 ? 1.3 : 1.8
                color: "white"
                layered: false
            }
        }
    }

    // One line of small text with its capitals in the middle of what it stands on. Qt rounds a
    // font's height to whole px: at this size that put the text a full px too high in a chip.
    component Words: Text {
        y: parent ? parent.height / 2 + 0.364 * font.pixelSize - baselineOffset : 0
        color: "white"
        font.pixelSize: root.pt(11)
        textFormat: Text.PlainText
    }

    // A small pane of glass on the sky (slab in locklook.js). It takes some of the sky away before
    // it adds its white: on a bright wallpaper it is a darker glass, and its small text can be read.
    // clear: no pane at all, only what stands on it. own: GNOME's own flat one, without our glass.
    component Slab: Rectangle {
        id: pane
        property bool clear: false
        property bool own: false
        function smoked(white) {
            const all = 1 - (1 - root.at.SMOKE) * (1 - white), grey = white / all
            return clear ? "transparent" : own ? Qt.rgba(1, 1, 1, 0.1) : Qt.rgba(grey, grey, grey, all)
        }
        radius: root.u(root.corner)
        gradient: Gradient {
            GradientStop { position: 0; color: pane.smoked(root.slab.top) }
            GradientStop { position: 1; color: pane.smoked(root.slab.bottom) }
        }
        border.width: clear || own ? 0 : root.line(1)
        border.color: Qt.rgba(1, 1, 1, root.slab.line * root.faint(1))
        Shape {      // the light just inside the line, gone at the lower edge
            id: light
            visible: !pane.clear && !pane.own
            anchors.fill: parent
            anchors.margins: pane.border.width
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeWidth: -1
                fillRule: ShapePath.OddEvenFill
                fillGradient: LinearGradient {
                    x1: 0; y1: 0; x2: 0; y2: light.height
                    GradientStop { position: 0; color: Qt.rgba(1, 1, 1, root.slab.light * root.faint(1)) }
                    GradientStop { position: 1; color: Qt.rgba(1, 1, 1, 0) }
                }
                PathRectangle { width: light.width; height: light.height; radius: pane.radius - pane.border.width }
                PathRectangle {
                    x: root.line(1); y: x
                    width: light.width - 2 * x; height: light.height - 2 * y
                    radius: pane.radius - pane.border.width - x
                }
            }
        }
    }

    // A widget chip: a small pane of glass, or plain text (CHIP in locklook.js).
    component Chip_: Slab {
        property string icon: ""
        property string text: ""
        clear: !root.chips
        width: chipRow.width + (root.chips ? root.u(29) : 0)
        height: root.u(root.chips ? 35 : 23)
        radius: height / 2
        Row {
            id: chipRow
            x: root.chips ? root.u(13) : 0
            height: parent.height
            spacing: root.u(8)
            Icon { name: parent.parent.icon; size: root.u(18); strokeWidth: 2; color: "white"; layered: false; anchors.verticalCenter: parent.verticalCenter }
            Words { text: parent.parent.text; font.pixelSize: root.pt(11.5); font.weight: Font.DemiBold }
        }
    }
}
