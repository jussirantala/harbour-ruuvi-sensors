import QtQuick 2.0
import Sailfish.Silica 1.0

// One sensor: chosen field over 24 h / 7 d, every value, diagnostics, alerts. 08-ui-design.md §9
Page {
    id: page
    allowedOrientations: Orientation.All

    property string mac
    readonly property var card: app.cardFor(mac)
    property string field: "temperature"
    property int hours: 24
    property var result: null
    property bool loading: false

    function load() {
        if (!card) return
        loading = true
        app.call("history", [mac, field, hours])
    }

    onStatusChanged: if (status === PageStatus.Active && result === null) load()

    Connections {
        target: app
        onHistoryReceived: {
            if (mac === page.mac && field === page.field && hours === page.hours) {
                page.result = result
                page.loading = false
            }
        }
    }

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height + Theme.paddingLarge

        PullDownMenu {
            MenuItem {
                text: qsTr("Refresh")
                onClicked: { app.call("refresh"); page.load() }
            }
        }

        Column {
            id: column
            width: parent.width
            spacing: Theme.paddingSmall

            PageHeader {
                title: page.card ? page.card.name : ""
                description: page.card ? page.card.mac + (page.card.format ? " · " + page.card.format : "") : ""
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * x
                visible: !page.card
                text: qsTr("This sensor is no longer in your account.")
                wrapMode: Text.Wrap
                color: Theme.secondaryHighlightColor
            }

            ComboBox {
                id: fieldBox
                visible: !!page.card
                label: qsTr("Graph")
                menu: ContextMenu {
                    Repeater {
                        model: page.card ? page.card.fields : []
                        MenuItem { text: app.labelText(modelData.label) }
                    }
                }
                onCurrentIndexChanged: {
                    if (!page.card || currentIndex < 0) return
                    var f = page.card.fields[currentIndex].key
                    if (f !== page.field) { page.field = f; page.result = null; page.load() }
                }
            }

            ComboBox {
                visible: !!page.card && page.card.historyDays !== 0
                label: qsTr("Range")
                menu: ContextMenu {
                    MenuItem { text: qsTr("24 hours") }
                    MenuItem {
                        text: qsTr("7 days")
                        visible: !page.card || page.card.historyDays < 0 || page.card.historyDays >= 7
                    }
                }
                onCurrentIndexChanged: {
                    var h = currentIndex === 1 ? 168 : 24
                    if (h !== page.hours) { page.hours = h; page.result = null; page.load() }
                }
            }

            Item {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * x
                height: Theme.itemSizeLarge
                visible: !!page.card

                Sparkline {
                    anchors.fill: parent
                    barAreaHeight: parent.height
                    showLabels: false
                    buckets: page.result ? page.result.buckets : []
                    note: page.loading ? "" : (page.result ? app.noteText(page.result.note, page.result.noteDetail) : "")
                }
                BusyIndicator {
                    anchors.centerIn: parent
                    size: BusyIndicatorSize.Small
                    running: page.loading
                }
            }

            Label {
                x: Theme.horizontalPageMargin
                visible: !!page.result && page.result.points > 0
                text: page.result ? qsTr("max %1 · min %2 · %3 readings")
                                    .arg(page.result.max).arg(page.result.min).arg(page.result.points) : ""
                font.pixelSize: Theme.fontSizeExtraSmall
                color: Theme.secondaryColor
            }

            SectionHeader {
                text: qsTr("Latest") + (page.card ? " · " + app.ageText(page.card.ts) : "")
                visible: !!page.card
            }

            Repeater {
                model: page.card ? page.card.details : []
                DetailItem { label: app.labelText(modelData.label); value: modelData.value }
            }

            SectionHeader {
                text: qsTr("Alerts")
                visible: !!page.card && page.card.alerts.length > 0
            }

            Repeater {
                model: page.card ? page.card.alerts : []
                DetailItem {
                    label: app.alertLabel(modelData)
                    value: app.alertValue(modelData)
                    // DetailItem has no colour API on all versions; the word TRIGGERED carries the meaning.
                }
            }
        }

        VerticalScrollDecorator { }
    }
}
