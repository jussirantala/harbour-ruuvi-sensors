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

    // Backend codes to translatable text. Anything unknown shows as "" or the raw
    // code so a missing translation never breaks the UI.
    function stateMessage(code, arg) {
        switch (code) {
        case "updating": return qsTr("Updating…")
        case "not_signed_in": return qsTr("Not signed in")
        case "signed_out": return qsTr("Signed out")
        case "sign_in_expired": return qsTr("Sign-in expired")
        case "updated": return qsTr("Updated %1 · %n sensor(s)", "", arg[1]).arg(arg[0])
        case "offline_from": return qsTr("Offline · showing data from %1").arg(arg)
        case "offline_no_data": return qsTr("Offline · no data yet")
        case "rate_limited": return qsTr("Rate limited · retrying at %1").arg(arg)
        case "api_error": return qsTr("Error: %1").arg(arg.message)
        }
        return ""
    }

    function pairingText(code, arg) {
        switch (code) {
        case "enter_email": return qsTr("Enter your Ruuvi account email.")
        case "code_sent": return qsTr("Code sent. Check your email and enter the 4 characters.")
        case "no_connection": return qsTr("No connection. Check the network and try again.")
        case "send_code_first": return qsTr("Send a code to your email first.")
        case "paste_token_first": return qsTr("Paste an access token first.")
        case "wrong_code": return qsTr("That code is wrong. Check the email and try again.")
        case "code_used": return qsTr("Code used or expired. Send a new one.")
        case "too_many_attempts": return qsTr("Too many attempts. Wait 15 minutes and try again.")
        case "token_not_accepted": return qsTr("Token not accepted: %1").arg(arg)
        case "internal_error": return qsTr("Internal error: %1").arg(arg)
        case "api_error": return arg.message || arg.code
        }
        return ""
    }

    // Long label for a field or diagnostic code (card details, detail page, alerts).
    function labelText(code) {
        switch (code) {
        case "temperature": return qsTr("Temperature")
        case "humidity": return qsTr("Humidity")
        case "humidityAbsolute": return qsTr("Absolute humidity")
        case "dewPoint": return qsTr("Dew point")
        case "pressure": return qsTr("Pressure")
        case "luminosity": return qsTr("Light")
        case "co2": return qsTr("CO₂")
        case "voc": return qsTr("VOC")
        case "nox": return qsTr("NOX")
        case "pm10": return qsTr("PM 1.0")
        case "pm25": return qsTr("PM 2.5")
        case "pm40": return qsTr("PM 4.0")
        case "pm100": return qsTr("PM 10.0")
        case "aqi": return qsTr("Air quality index")
        case "sound": case "soundInstant": return qsTr("Sound")
        case "soundAverage": return qsTr("Sound avg")
        case "soundPeak": return qsTr("Sound peak")
        case "movement": return qsTr("Movement")
        case "battery": return qsTr("Battery")
        case "offline": return qsTr("Offline")
        case "signal": return qsTr("Signal")
        case "tx_power": return qsTr("TX power")
        case "movements": return qsTr("Movements")
        case "accel_x": return qsTr("Acceleration X")
        case "accel_y": return qsTr("Acceleration Y")
        case "accel_z": return qsTr("Acceleration Z")
        case "measurement_number": return qsTr("Measurement #")
        case "data_format": return qsTr("Data format")
        case "gateway": return qsTr("Gateway")
        case "calibration": return qsTr("Calibration")
        case "calibration_not_applied": return qsTr("Calibration (not applied)")
        }
        return code
    }

    // Short caption for a card cell (TEMP, HUMIDITY, ...).
    function fieldCaption(code) {
        switch (code) {
        case "temperature": return qsTr("TEMP")
        case "humidity": return qsTr("HUMIDITY")
        case "pressure": return qsTr("PRESSURE")
        case "co2": return qsTr("CO₂")
        case "pm10": return qsTr("PM 1.0")
        case "pm25": return qsTr("PM 2.5")
        case "pm40": return qsTr("PM 4.0")
        case "pm100": return qsTr("PM 10.0")
        case "voc": return qsTr("VOC")
        case "nox": return qsTr("NOX")
        case "luminosity": return qsTr("LIGHT")
        }
        return code
    }

    function chipText(code) {
        switch (code) {
        case "ALERT": return qsTr("ALERT")
        case "CALIBRATING": return qsTr("CALIBRATING")
        case "SHARED": return qsTr("SHARED")
        case "CACHED": return qsTr("CACHED")
        case "STALE": return qsTr("STALE")
        }
        return code
    }

    function alertLabel(a) {
        return labelText(a.label) + (a.desc ? " – " + a.desc : "")
    }

    function alertValue(a) {
        var parts = []
        if (a.rangeCode === "movement_any") parts.push(qsTr("any movement"))
        else if (a.range) parts.push(a.range)
        if (a.state === "triggered")
            parts.push(a.since ? qsTr("TRIGGERED since %1").arg(a.since) : qsTr("TRIGGERED"))
        else if (a.state === "off") parts.push(qsTr("off"))
        else parts.push(qsTr("on"))
        return parts.join("  ")
    }

    // Sparkline / history note codes from the backend.
    function noteText(code, detail) {
        switch (code) {
        case "no_history_plan": return qsTr("No history on this plan")
        case "collecting_history": return qsTr("Collecting history…")
        case "not_enough_history": return qsTr("Not enough history yet")
        case "offline": return qsTr("Offline")
        case "api_error": return detail || ""
        }
        return code || ""
    }

    Python {
        id: py

        Component.onCompleted: {
            addImportPath(Qt.resolvedUrl("../python"))
            setHandler("state", function(name, code, arg) {
                app.appState = name
                app.stateText = app.stateMessage(code, arg)
            })
            setHandler("busy", function(b) { app.busy = b })
            setHandler("sensors", function(list, isCached) {
                app.sensors = list
                app.cached = isCached
            })
            setHandler("history", function(mac, field, hours, r) {
                app.historyReceived(mac, field, hours, r)
            })
            setHandler("pairing", function(step, code, arg) {
                if (step !== "error") app.pairingStep = step
                app.pairingMessage = app.pairingText(code, arg)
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
