import QtQuick

// The hairline and the light from the top left that the desktop draws round a card (a message in
// the calendar): the same edge on every surface of the app, whatever fills it.
Face {
    high: "transparent"
    low: "transparent"
    light: buttons.card_light
    edge: buttons.card_edge
}
