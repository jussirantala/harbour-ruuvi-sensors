import QtQuick 2.0
import Sailfish.Silica 1.0

// Sign in: email -> 4-character code, or paste an existing access token.
Page {
    id: page
    objectName: "pairingPage"
    allowedOrientations: Orientation.All
    backNavigation: app.appState !== "pairing"

    property bool waiting: false

    Connections {
        target: app
        onPairingMessageChanged: page.waiting = false
        onPairingStepChanged: {
            page.waiting = false
            if (app.pairingStep === "done") {
                app.pairingStep = "email"
                pageStack.pop()
            } else if (app.pairingStep === "code") {
                codeField.forceActiveFocus()
            }
        }
    }

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height + Theme.paddingLarge

        Column {
            id: column
            width: parent.width
            spacing: Theme.paddingMedium

            PageHeader { title: qsTr("Sign in to Ruuvi Cloud") }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * x
                wrapMode: Text.Wrap
                color: Theme.secondaryHighlightColor
                font.pixelSize: Theme.fontSizeSmall
                text: qsTr("Use the email of your Ruuvi account. Ruuvi sends a 4-character code to it.")
            }

            TextField {
                id: emailField
                width: parent.width
                label: qsTr("Email")
                placeholderText: label
                inputMethodHints: Qt.ImhEmailCharactersOnly | Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText
                EnterKey.enabled: text.indexOf("@") > 0 && !page.waiting
                EnterKey.iconSource: "image://theme/icon-m-enter-next"
                EnterKey.onClicked: if (sendButton.enabled) sendButton.clicked(null)
            }

            Button {
                id: sendButton
                anchors.horizontalCenter: parent.horizontalCenter
                text: app.pairingStep === "code" ? qsTr("Send a new code") : qsTr("Send code")
                enabled: emailField.text.indexOf("@") > 0 && !page.waiting
                onClicked: {
                    app.pairingMessage = ""     // first: clearing it fires onPairingMessageChanged
                    page.waiting = true
                    app.call("register", [emailField.text])
                }
            }

            TextField {
                id: codeField
                width: parent.width
                visible: app.pairingStep === "code"
                label: qsTr("Code from the email")
                placeholderText: label
                font.capitalization: Font.AllUppercase
                inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhPreferUppercase
                validator: RegExpValidator { regExp: /^[A-Za-z0-9]{0,4}$/ }
                EnterKey.enabled: text.length === 4 && !page.waiting
                EnterKey.iconSource: "image://theme/icon-m-enter-accept"
                EnterKey.onClicked: if (verifyButton.enabled) verifyButton.clicked(null)
            }

            Button {
                id: verifyButton
                anchors.horizontalCenter: parent.horizontalCenter
                visible: app.pairingStep === "code"
                text: qsTr("Verify")
                enabled: codeField.text.length === 4 && !page.waiting
                onClicked: {
                    app.pairingMessage = ""     // first: clearing it fires onPairingMessageChanged
                    page.waiting = true
                    app.call("verify", [codeField.text.toUpperCase()])
                }
            }

            BusyIndicator {
                anchors.horizontalCenter: parent.horizontalCenter
                size: BusyIndicatorSize.Medium
                running: page.waiting
                visible: running
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * x
                visible: text !== ""
                wrapMode: Text.Wrap
                text: app.pairingMessage
                color: Theme.highlightColor
            }

            SectionHeader { text: qsTr("Or use an access token") }

            PasswordField {
                id: tokenField
                width: parent.width
                label: qsTr("Access token")
                placeholderText: label
                EnterKey.enabled: text.length > 0 && !page.waiting
                EnterKey.iconSource: "image://theme/icon-m-enter-accept"
                EnterKey.onClicked: if (tokenButton.enabled) tokenButton.clicked(null)
            }

            Button {
                id: tokenButton
                anchors.horizontalCenter: parent.horizontalCenter
                text: qsTr("Use token")
                enabled: tokenField.text.length > 0 && !page.waiting
                onClicked: {
                    app.pairingMessage = ""     // first: clearing it fires onPairingMessageChanged
                    page.waiting = true
                    app.call("use_token", [tokenField.text])
                }
            }
        }

        VerticalScrollDecorator { }
    }
}
