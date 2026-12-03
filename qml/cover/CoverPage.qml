import QtQuick 2.0
import Sailfish.Silica 1.0

CoverBackground {
    Column {
        anchors { left: parent.left; right: parent.right; top: parent.top
                  margins: Theme.paddingLarge }
        spacing: Theme.paddingSmall

        Label {
            text: "Ruuvi"
            color: Theme.highlightColor
            font.pixelSize: Theme.fontSizeSmall
        }

        Repeater {
            model: app.sensors.slice(0, 4)
            Item {
                width: parent.width
                height: valueLabel.height
                Label {
                    anchors { left: parent.left; right: valueLabel.left; rightMargin: Theme.paddingSmall }
                    text: (modelData.alert ? "! " : "") + modelData.name
                    font.pixelSize: Theme.fontSizeExtraSmall
                    truncationMode: TruncationMode.Fade
                }
                Label {
                    id: valueLabel
                    anchors.right: parent.right
                    text: modelData.hero.value.replace(" °C", "°")
                    font.pixelSize: Theme.fontSizeSmall
                    color: Theme.highlightColor
                }
            }
        }

        Label {
            width: parent.width
            visible: app.appState !== "ok" && app.appState !== "loading"
            text: app.appState === "pairing" ? qsTr("Not signed in")
                  : app.appState === "limited" ? qsTr("Rate limited") : qsTr("Offline")
            font.pixelSize: Theme.fontSizeExtraSmall
            color: Theme.secondaryColor
            wrapMode: Text.Wrap
        }
    }

    CoverActionList {
        enabled: app.appState !== "pairing"
        CoverAction {
            iconSource: "image://theme/icon-cover-refresh"
            onTriggered: app.call("refresh")
        }
    }
}
