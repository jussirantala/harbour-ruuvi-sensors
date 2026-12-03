import QtQuick 2.0
import Sailfish.Silica 1.0

// Text badge (ALERT, CACHED, STALE, CALIBRATING, SHARED). Never colour-only: the word is the signal.
Rectangle {
    property alias text: label.text
    property bool alarm: false

    width: label.implicitWidth + 2 * Theme.paddingSmall
    height: label.implicitHeight + Theme.paddingSmall / 2
    radius: Theme.paddingSmall / 2
    color: "transparent"
    border.width: 1
    border.color: alarm ? Theme.errorColor : Theme.secondaryColor

    Label {
        id: label
        anchors.centerIn: parent
        font.pixelSize: Theme.fontSizeTiny
        font.bold: parent.alarm
        color: parent.alarm ? Theme.errorColor : Theme.secondaryColor
    }
}
