import QtQuick 2.0
import Sailfish.Silica 1.0

// One sensor; layout scales with the number of fields (08-ui-design.md §5).
ListItem {
    id: item

    property var card
    property bool cached: false
    readonly property var chips: {
        var c = card.chips.slice(0)
        if (cached) c.push("CACHED")
        if (app.isStale(card.ts)) c.push("STALE")
        return c
    }
    readonly property int columns: (card.cells.length <= 4 ? 2 : 3) + (isLandscape ? 2 : 0)
    readonly property bool isLandscape: app.orientation === Orientation.Landscape
                                        || app.orientation === Orientation.LandscapeInverted

    contentHeight: column.height + 2 * Theme.paddingMedium

    menu: ContextMenu {
        MenuItem {
            text: qsTr("Details")
            onClicked: item.openDetail()
        }
        MenuItem {
            text: qsTr("Refresh")
            onClicked: app.call("refresh")
        }
    }

    function openDetail() {
        pageStack.push(Qt.resolvedUrl("DetailPage.qml"), { mac: card.mac })
    }

    onClicked: openDetail()

    Column {
        id: column
        x: Theme.horizontalPageMargin
        y: Theme.paddingMedium
        width: parent.width - 2 * Theme.horizontalPageMargin
        spacing: Theme.paddingSmall

        Item {
            width: parent.width
            height: nameLabel.height
            Label {
                id: nameLabel
                anchors { left: parent.left; right: ageLabel.left; rightMargin: Theme.paddingMedium }
                text: item.card.name
                font.pixelSize: Theme.fontSizeLarge
                color: item.highlighted ? Theme.highlightColor : Theme.primaryColor
                truncationMode: TruncationMode.Fade
            }
            Label {
                id: ageLabel
                anchors { right: parent.right; baseline: nameLabel.baseline }
                text: app.ageText(item.card.ts)
                font.pixelSize: Theme.fontSizeExtraSmall
                color: Theme.secondaryColor
            }
        }

        Flow {
            width: parent.width
            spacing: Theme.paddingSmall
            visible: item.chips.length > 0
            Repeater {
                model: item.chips
                Chip { text: app.chipText(modelData); alarm: modelData === "ALERT" }
            }
        }

        Item {
            width: parent.width
            height: heroLabel.height
            Label {
                id: heroLabel
                text: item.card.hero.value
                font.pixelSize: Theme.fontSizeHuge
                color: Theme.highlightColor
            }
            Column {
                visible: !!item.card.hero2            // Python None may arrive as undefined, not null
                anchors { right: parent.right; verticalCenter: heroLabel.verticalCenter }
                Label {
                    anchors.right: parent.right
                    text: item.card.hero2 ? app.fieldCaption(item.card.hero2.label) : ""
                    font.pixelSize: Theme.fontSizeTiny
                    color: Theme.secondaryColor
                }
                Label {
                    anchors.right: parent.right
                    text: item.card.hero2 ? item.card.hero2.value : ""
                    font.pixelSize: Theme.fontSizeExtraLarge
                    color: Theme.highlightColor
                }
            }
        }

        Grid {
            id: grid
            width: parent.width
            columns: item.columns
            columnSpacing: Theme.paddingMedium
            rowSpacing: Theme.paddingSmall
            Repeater {
                model: item.card.cells
                Column {
                    width: (grid.width - (grid.columns - 1) * grid.columnSpacing) / grid.columns
                    Label {
                        width: parent.width
                        text: app.fieldCaption(modelData.label)
                        font.pixelSize: Theme.fontSizeTiny
                        color: Theme.secondaryColor
                        truncationMode: TruncationMode.Fade
                    }
                    Label {
                        width: parent.width
                        text: modelData.value
                        font.pixelSize: Theme.fontSizeMedium
                        color: Theme.primaryColor
                        truncationMode: TruncationMode.Fade
                    }
                }
            }
        }

        Sparkline {
            width: parent.width
            visible: app.settings.cardGraphs
            buckets: item.card.spark ? item.card.spark.buckets : []
            minText: item.card.spark ? item.card.spark.min : ""
            maxText: item.card.spark ? item.card.spark.max : ""
            note: app.noteText(item.card.sparkNote)
        }
    }
}
