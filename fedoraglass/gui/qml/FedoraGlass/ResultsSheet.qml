import QtQuick
import QtQuick.Controls.Basic as C
import FedoraGlass.Core

// What happened on Apply: applied, info, skipped, reverted and failed, with messages.
Sheet {
    id: sheet
    objectName: "resultsSheet"
    property var results: []
    onResultsChanged: skippedOpen = false
    function count(st) { return results.filter(r => r.status === st).length }
    readonly property int failedCount: count("failed")
    readonly property int appliedCount: count("applied")

    // A new login (log out and back in) is only needed when the glass is applied but GNOME
    // isn't running it yet, or a Shell part waits for it. Themed apps alone (or the glass
    // already running) need none. The backend works it out after every Apply
    // (Backend.restartNeeded, which the footer shows too); these results saying so on their
    // own count as well.
    function restartNeeded(rs) {
        // A glass that can't start (extensions off, an unsupported GNOME, an error) isn't
        // fixed by logging in again: the note says what is.
        if (Backend.glassBlocked) return false
        return Backend.restartNeeded || (!Backend.glassLive && rs.some(r =>
            (r.id === "glass" && r.status === "applied") || (r.status === "info" && r.restart === true)))
    }
    readonly property bool needsRestart: results.length > 0 && restartNeeded(results)
    // The glass runs but shows nothing now: paused from Quick Settings, or off in safe mode.
    // The look is saved and shows once the glass is back, so the sheet doesn't say it's on.
    readonly property bool glassOff: Backend.glassLive && (Backend.glassPaused || Backend.safeMode)
    // Open apps that still show the old look, or what became of the restart of Files. Not while a
    // log out is due: that reopens every app anyway.
    readonly property bool appsBox: !needsRestart && (Backend.staleApps.length > 0 || Backend.filesState !== "")
    // This Apply was the way back to the look from before.
    readonly property bool wentBack: Backend.applyChangedLook && Backend.previousIsForward
    // Apply was pressed with nothing to change.
    readonly property bool sameLook: Backend.applySameLook && !needsRestart
    title: failedCount > 0 ? (failedCount === 1 ? qsTr("Applied, with 1 problem") : qsTr("Applied, with %1 problems").arg(failedCount))
         : results.length === 0 ? qsTr("Settings saved")
         : needsRestart ? qsTr("Applied. Log out to finish")
         : Backend.glassBlocked ? qsTr("Applied, but the glass can't start")
         : glassOff ? qsTr("Your new look is saved")
         : wentBack ? qsTr("Your previous look is back")
         : Backend.glassLive ? qsTr("Fedora Glass is on")
         : sameLook ? qsTr("Your look is applied") : qsTr("Your new look is applied")
    subtitle: results.length === 0 ? qsTr("Nothing to theme was found yet, so only your settings were saved.")
            : failedCount > 0 ? qsTr("Everything else was applied. The details are below.")
            : needsRestart && Backend.glassProblem === "old" ? Backend.glassProblemNote
            : Backend.glassBlocked ? Backend.glassProblemNote
            : glassOff && Backend.glassPaused && !needsRestart ? qsTr("Glass is paused from Quick Settings, so your desktop shows the new look once you resume it.")
            : glassOff && Backend.safeMode && !needsRestart ? qsTr("Glass is off right now, so your desktop shows the new look once you turn it back on.")
            : wentBack ? qsTr("Go forward puts the newer one on again.")
            : sameLook ? qsTr("Your desktop already had this look.")
            : appsBox ? qsTr("Your desktop has the new look.")
            : qsTr("Open apps pick up the new look when you reopen them.")
    iconName: failedCount > 0 || Backend.glassBlocked ? "alert" : "okCircle"
    iconColor: failedCount > 0 || Backend.glassBlocked ? Theme.warn : Theme.good
    // A stray Enter must never log you out: with a log out pending, the sheet opens on "Later".
    initialFocusItem: needsRestart ? laterButton : null
    leading: [
        // The way back, right after an Apply: the look from before it (and then forward again).
        LgButton {
            objectName: "resultsGoBack"
            readonly property bool forward: Backend.previousIsForward
            // Not once something was changed while Apply ran: going back would drop it without a word.
            visible: Backend.applyChangedLook && !Backend.busy && !Backend.dirty && sheet.appliedCount > 0
            text: forward ? qsTr("Go forward") : qsTr("Go back")
            iconName: forward ? "forward" : "back"
            kind: "flat"
            leftPadding: 12; rightPadding: 14
            tip: forward ? qsTr("Applies the look you just went back from") : qsTr("Puts back the look you had before this Apply")
            onClicked: {
                sheet.close()
                Backend.goToPrevious()
            }
        }
    ]
    buttons: [
        LgButton {
            objectName: "resultsResume"
            visible: Backend.glassPaused && !sheet.needsRestart
            text: qsTr("Resume glass")
            kind: "secondary"
            tip: qsTr("Turn the glass back on now, as the Glass tile in Quick Settings does.")
            onClicked: {
                Backend.resumePausedGlass()
                sheet.close()
            }
        },
        LgButton {
            id: laterButton
            objectName: "logOutLater"
            visible: sheet.needsRestart
            text: qsTr("Later")
            kind: "secondary"
            onClicked: sheet.close()
        },
        LgButton {
            // One main button: "Log out now…" when a new login finishes the job, else "Done".
            objectName: sheet.needsRestart ? "logOutNow" : "resultsDone"
            text: sheet.needsRestart ? qsTr("Log out now…") : qsTr("Done")
            iconName: sheet.needsRestart ? "logOut" : ""
            kind: "primary"
            tip: sheet.needsRestart ? qsTr("GNOME asks before it logs you out, so you can save your work first.") : ""
            tipBelow: true      // the pointer still rests here from "Apply": above, it covered the note
            onClicked: {
                const logOut = sheet.needsRestart
                sheet.close()
                if (logOut) Backend.logOut()
            }
        }
    ]

    function meta(st) {
        const n = count(st)
        switch (st) {
        case "applied": return { icon: "okCircle", color: Theme.good, label: qsTr("Applied"), chip: qsTr("%1 applied").arg(n) }
        case "reverted": return { icon: "undo", color: Theme.textDim, label: qsTr("Restored"), chip: qsTr("%1 restored").arg(n) }
        case "info": return { icon: "info", color: Theme.accentText, label: qsTr("Note"),
                              chip: n === 1 ? qsTr("1 note") : qsTr("%1 notes").arg(n) }
        case "skipped": return { icon: "skipCircle", color: Theme.textFaint, label: qsTr("Skipped"), chip: qsTr("%1 skipped").arg(n) }
        default: return { icon: "xCircle", color: Theme.bad, label: qsTr("Failed"), chip: qsTr("%1 failed").arg(n) }
        }
    }

    // Problems first, then what changed, then what was left alone.
    readonly property var order: ["failed", "applied", "info", "reverted", "skipped"]
    readonly property var ordered: order.map(st => results.filter(r => r.status === st))
                                        .reduce((a, b) => a.concat(b), [])
                                        .concat(results.filter(r => order.indexOf(r.status) < 0))
    // Parts that aren't installed here can be many (one per app): three or more fold
    // into one row at the end, which opens to list them. The list itself stays the same
    // when it opens (the skipped rows show or hide), so the folded row keeps the focus.
    readonly property var skippedRows: results.filter(r => r.status === "skipped")
    readonly property bool foldSkipped: skippedRows.length >= 3
    property bool skippedOpen: false
    readonly property var rows: !foldSkipped ? ordered
        : ordered.filter(r => r.status !== "skipped").concat([{ fold: true }]).concat(skippedRows)
    readonly property int shownRows: foldSkipped && !skippedOpen ? rows.length - skippedRows.length : rows.length

    Column {
        width: parent.width
        spacing: 12

        Flow {
            objectName: "resultChips"
            width: parent.width
            spacing: 8
            visible: sheet.results.length > 0
            Repeater {
                model: ["applied", "info", "skipped", "reverted", "failed"].filter(s => sheet.count(s) > 0)
                delegate: Rectangle {
                    required property string modelData
                    readonly property var m: sheet.meta(modelData)
                    height: 26
                    width: chipRow.width + 20
                    radius: height / 2
                    color: Theme.alpha(m.color, 0.14)
                    Row {
                        id: chipRow
                        anchors.centerIn: parent
                        spacing: 6
                        Icon { name: m.icon; size: 14; color: m.color; anchors.verticalCenter: parent.verticalCenter }
                        Text { text: m.chip; color: m.color; font.pixelSize: Theme.fsSmall; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
                    }
                }
            }
        }

        Item {
            width: parent.width
            height: flick.height
            ScrollShade { view: flick; bleed: 24; z: 1 }
            Flickable {
                id: flick
                objectName: "resultsList"
                width: parent.width
                height: cut(sheet.maxBodyHeight - 40)
                contentHeight: list.height
                // Where a long list ends: in the middle of a row, which says there is more. A sliver
                // of the next row under its divider only looked like a slip.
                function cut(most) {
                    let end = Math.min(list.height, most)
                    for (let i = 0; i < parts.count && list.height > most; i++) {
                        const r = parts.itemAt(i)
                        if (r && r.visible && r.y + r.height / 2 <= most)
                            end = r.y + r.height / 2
                    }
                    return end
                }
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                C.ScrollBar.vertical: LgScrollBar {}
                Column {
                    id: list
                    width: parent.width - 8
                    Repeater {
                        id: parts
                        model: sheet.rows
                        delegate: Item {
                            id: row
                            required property var modelData
                            required property int index
                            readonly property bool isFold: modelData.fold === true
                            readonly property bool underFold: sheet.foldSkipped && !isFold && modelData.status === "skipped"
                            readonly property var m: sheet.meta(isFold ? "skipped" : modelData.status)
                            visible: !underFold || sheet.skippedOpen
                            width: list.width
                            height: !visible ? 0 : isFold ? 40 : Math.max(40, txt.height + 18)
                            // It fades as it goes under the list's upper or lower end.
                            opacity: Math.pow(Math.max(0, Math.min(1, (y + height - flick.contentY) / height,
                                                                   (flick.contentY + flick.height - y) / height)), 1.5) || 0
                            HairLine { visible: row.index > 0 }

                            // The folded "not installed here" row.
                            C.AbstractButton {
                                id: foldButton
                                objectName: "skippedFold"
                                visible: row.isFold
                                anchors.fill: parent
                                anchors.topMargin: 1
                                hoverEnabled: true
                                focusPolicy: Qt.StrongFocus
                                Accessible.name: foldText.text
                                Accessible.role: Accessible.Button
                                onClicked: sheet.skippedOpen = !sheet.skippedOpen
                                Keys.onReturnPressed: clicked()
                                Keys.onEnterPressed: clicked()
                                HoverHandler { cursorShape: Qt.PointingHandCursor }
                                background: Rectangle {
                                    radius: Theme.rXs
                                    color: foldButton.hovered ? Theme.hover : "transparent"
                                    FocusRing { target: foldButton; radius: Theme.rXs + 2; gap: 1 }
                                }
                                contentItem: Item {
                                    Icon { x: 2; anchors.verticalCenter: parent.verticalCenter; name: "skipCircle"; size: 18; color: Theme.textFaint }
                                    Text {
                                        id: foldText
                                        objectName: "skippedFoldText"
                                        x: 32
                                        width: parent.width - x - foldChevron.width - 12
                                        anchors.verticalCenter: parent.verticalCenter
                                        textFormat: Text.PlainText
                                        text: qsTr("%1 parts not installed here, skipped").arg(sheet.skippedRows.length)
                                        color: Theme.textDim
                                        font.pixelSize: Theme.fsBody
                                        elide: Text.ElideRight
                                    }
                                    Icon {
                                        id: foldChevron
                                        anchors.right: parent.right
                                        anchors.rightMargin: 2
                                        anchors.verticalCenter: parent.verticalCenter
                                        name: "chevronRight"; size: 16; color: Theme.textDim
                                        rotation: sheet.skippedOpen ? 90 : 0
                                        Behavior on rotation { NumberAnimation { duration: Theme.normal; easing.type: Easing.OutCubic } }
                                    }
                                }
                            }

                            // A result.
                            Icon { visible: !row.isFold; x: row.underFold ? 14 : 2; y: txt.y + (nameLabel.height - height) / 2; name: row.m.icon; size: 18; color: row.m.color }
                            Column {
                                id: txt
                                visible: !row.isFold
                                x: row.underFold ? 44 : 32; y: 9
                                width: parent.width - x - status.width - 8
                                spacing: 2
                                Text { id: nameLabel; textFormat: Text.PlainText; text: row.modelData.name || ""; color: Theme.text; font.pixelSize: Theme.fsBody; font.weight: Font.Medium; width: parent.width; elide: Text.ElideRight }
                                TextEdit {
                                    visible: text.length > 0
                                    width: parent.width
                                    // Why a log out is due stands at the top and in the box below:
                                    // here it is enough to say which parts wait for it.
                                    text: sheet.needsRestart && row.modelData.restart === true && row.modelData.status === "info"
                                        ? qsTr("Finishes when you log out.") : row.modelData.message || ""
                                    readOnly: true
                                    selectByMouse: true
                                    wrapMode: TextEdit.Wrap
                                    color: row.modelData.status === "failed" ? Theme.bad : Theme.textDim
                                    selectionColor: Theme.alpha(Theme.accent, 0.4)
                                    font.pixelSize: Theme.fsSmall
                                }
                            }
                            Text {
                                id: status
                                visible: !row.isFold
                                anchors.right: parent.right
                                y: txt.y + (nameLabel.height - height) / 2
                                textFormat: Text.PlainText
                                text: row.m.label
                                color: row.m.color
                                font.pixelSize: Theme.fsSmall
                                font.weight: Font.DemiBold
                            }
                        }
                    }
                }
            }
        }

        FilesNote {
            objectName: "resultsAppsNote"
            visible: sheet.appsBox
        }

        // GNOME needs a log out or a restart before the glass starts, and the button below is
        // the quicker one: said right above it whenever it shows.
        LogOutNote {
            objectName: "resultsLogOutNote"
            visible: sheet.needsRestart
            text: qsTr("GNOME needs you to log out or restart to finish applying the change. To save time, just press Log out now below instead of restarting.")
        }
    }
}
