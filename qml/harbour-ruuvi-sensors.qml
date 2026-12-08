import QtQuick 2.0
import Sailfish.Silica 1.0
import io.thp.pyotherside 1.4
import "pages"

ApplicationWindow {
    id: app

    // pairing | loading | ok | offline | limited   (08-ui-design.md §8)
    property string appState: "loading"
    property string stateText: ""
    property bool busy: false
    property var sensors: []
    property bool cached: false
    property string email: ""
    property var settings: ({ applyOffsets: true, cardGraphs: true })
    property string pairingStep: "email"
    property string pairingMessage: ""
    property real now: Date.now() / 1000
    property bool started: false

    signal historyReceived(string mac, string field, int hours, var result)

    initialPage: Component { MainPage { } }
    cover: Qt.resolvedUrl("cover/CoverPage.qml")
    allowedOrientations: defaultAllowedOrientations

    function call(name, args) {
        py.call("backend.backend." + name, args || [])
    }

    function ageText(ts) {
        if (!ts) return qsTr("no data")
        var s = Math.max(0, now - ts)
        if (s < 90) return qsTr("now")
        if (s < 3600) return qsTr("%1 min ago").arg(Math.round(s / 60))
        if (s < 86400) return qsTr("%1 h ago").arg(Math.floor(s / 3600))
        return Qt.formatDateTime(new Date(ts * 1000), "d.M. hh:mm")
    }

    function isStale(ts) {
        return ts > 0 && now - ts > 3600
    }

    function cardFor(mac) {
        for (var i = 0; i < sensors.length; i++)
            if (sensors[i].mac === mac) return sensors[i]
        return null
    }

    function showPairing() {
        if (pageStack.currentPage && pageStack.currentPage.objectName === "pairingPage") return
        pageStack.push(Qt.resolvedUrl("pages/PairingPage.qml"))
    }

    onAppStateChanged: if (appState === "pairing" && started) showPairing()

    Timer {
        interval: 30000
        running: true                       // the age of the readings must keep updating
                                            // while the app runs in the background (cover)
        repeat: true
        triggeredOnStart: true
        onTriggered: app.now = Date.now() / 1000
    }

    Python {
        id: py

        Component.onCompleted: {
            addImportPath(Qt.resolvedUrl("../python"))
            setHandler("state", function(name, text) {
                app.appState = name
                app.stateText = text
            })
            setHandler("busy", function(b) { app.busy = b })
            setHandler("sensors", function(list, isCached) {
                app.sensors = list
                app.cached = isCached
            })
            setHandler("history", function(mac, field, hours, r) {
                app.historyReceived(mac, field, hours, r)
            })
            setHandler("pairing", function(step, message) {
                if (step !== "error") app.pairingStep = step
                app.pairingMessage = message
            })
            setHandler("user", function(e) { app.email = e })
            setHandler("settings", function(s) { app.settings = s })
            importModule("backend", function() {
                call("backend.backend.start", [], function() {
                    app.started = true
                    if (app.appState === "pairing") app.showPairing()
                })
            })
        }

        onError: {
            console.log("python error: " + traceback)
            app.stateText = qsTr("Internal error")
        }
    }

    Connections {
        target: Qt.application
        onStateChanged: app.call("set_active", [Qt.application.state === Qt.ApplicationActive])
    }
}
