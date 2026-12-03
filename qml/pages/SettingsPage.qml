import QtQuick 2.0
import Sailfish.Silica 1.0

Page {
    allowedOrientations: Orientation.All

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height + Theme.paddingLarge

        Column {
            id: column
            width: parent.width

            PageHeader { title: qsTr("Settings") }

            TextSwitch {
                text: qsTr("Apply calibration offsets")
                description: qsTr("Add the offsets set in Ruuvi Station to temperature, humidity and pressure.")
                checked: app.settings.applyOffsets
                automaticCheck: false
                onClicked: app.call("set_setting", ["applyOffsets", !checked])
            }

            TextSwitch {
                text: qsTr("24 h graph on cards")
                description: qsTr("One extra request per sensor every 30 minutes.")
                checked: app.settings.cardGraphs
                automaticCheck: false
                onClicked: app.call("set_setting", ["cardGraphs", !checked])
            }

            SectionHeader { text: qsTr("Account") }

            DetailItem {
                label: qsTr("Signed in as")
                value: app.email !== "" ? app.email : (app.appState === "pairing" ? qsTr("not signed in") : "?")
            }

            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: app.appState !== "pairing"
                text: qsTr("Sign out")
                onClicked: remorse.execute(qsTr("Signing out"), function() { app.call("sign_out") })
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * x
                visible: app.appState !== "pairing"
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fontSizeExtraSmall
                color: Theme.secondaryColor
                text: qsTr("Forgets the sign-in on this phone. The session stays listed in your Ruuvi account until it expires.")
            }

            SectionHeader { text: qsTr("About") }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * x
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fontSizeSmall
                color: Theme.secondaryHighlightColor
                text: qsTr("Ruuvisail 0.1 shows all Ruuvi sensors of your Ruuvi Cloud account. Read-only. Not affiliated with Ruuvi Innovations.")
            }
        }

        VerticalScrollDecorator { }
    }

    RemorsePopup { id: remorse }
}
