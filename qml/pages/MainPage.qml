import QtQuick 2.0
import Sailfish.Silica 1.0

Page {
    id: page
    allowedOrientations: Orientation.All

    SilicaListView {
        id: list
        anchors.fill: parent
        model: app.sensors
        spacing: Theme.paddingMedium

        header: PageHeader {
            title: "Ruuvi"
            description: app.stateText
            BusyIndicator {
                size: BusyIndicatorSize.ExtraSmall
                running: app.busy
                visible: running
                anchors { left: parent.left; leftMargin: Theme.horizontalPageMargin
                          verticalCenter: parent.verticalCenter }
            }
        }

        delegate: SensorCard {
            width: list.width
            card: modelData
            cached: app.cached
        }

        PullDownMenu {
            busy: app.busy
            MenuItem {
                text: qsTr("Settings")
                onClicked: pageStack.push(Qt.resolvedUrl("SettingsPage.qml"))
            }
            MenuItem {
                text: app.appState === "pairing" ? qsTr("Sign in") : qsTr("Refresh now")
                enabled: app.appState !== "limited" && !app.busy
                onClicked: app.appState === "pairing" ? app.showPairing() : app.call("refresh")
            }
        }

        ViewPlaceholder {
            enabled: list.count === 0 && app.started && app.appState !== "loading"
            text: app.appState === "pairing" ? qsTr("Not signed in")
                  : app.appState === "ok" ? qsTr("No sensors")
                  : qsTr("No data yet")
            hintText: app.appState === "pairing" ? qsTr("Pull down to sign in to Ruuvi Cloud")
                      : app.appState === "ok" ? qsTr("Claim sensors in the Ruuvi Station app")
                      : app.stateText
        }

        VerticalScrollDecorator { }
    }

    PageBusyIndicator {
        running: list.count === 0 && (app.appState === "loading" || !app.started)
    }
}
