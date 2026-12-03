import QtQuick 2.0
import Sailfish.Silica 1.0

// Repeater + Rectangle bar chart (no QtCharts / Canvas on Qt 5.6).  08-ui-design.md §6
Item {
    id: root

    property var buckets: []          // numbers or null
    property string minText: ""
    property string maxText: ""
    property string note: ""          // shown instead of the bars when not empty
    property real barAreaHeight: Theme.itemSizeExtraSmall / 2
    property bool showLabels: true
    readonly property real barGap: 2

    readonly property var range: {
        var lo = Infinity, hi = -Infinity
        for (var i = 0; i < buckets.length; i++) {
            var v = buckets[i]
            if (v === null || v === undefined) continue
            if (v < lo) lo = v
            if (v > hi) hi = v
        }
        return lo === Infinity ? null : { lo: lo, hi: hi }
    }

    implicitHeight: note !== "" ? noteLabel.implicitHeight : barAreaHeight

    Label {
        id: noteLabel
        visible: root.note !== ""
        width: parent.width
        text: root.note
        font.pixelSize: Theme.fontSizeExtraSmall
        color: Theme.secondaryColor
        truncationMode: TruncationMode.Fade
    }

    Item {
        id: bars
        visible: root.note === ""
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom
                  right: labels.visible ? labels.left : parent.right
                  rightMargin: labels.visible ? Theme.paddingMedium : 0 }

        Row {
            anchors.bottom: parent.bottom
            spacing: root.barGap
            Repeater {
                model: root.buckets.length
                Rectangle {
                    property var v: root.buckets[index]
                    property real n: root.buckets.length
                    width: Math.max(1, (bars.width - (n - 1) * root.barGap) / n)
                    height: {
                        if (v === null || v === undefined || !root.range) return 0
                        var span = root.range.hi - root.range.lo
                        var f = span > 0 ? (v - root.range.lo) / span : 0.5
                        return Math.max(2, 2 + f * (bars.height - 2))
                    }
                    anchors.bottom: parent.bottom
                    color: Theme.highlightColor
                    opacity: index === root.buckets.length - 1 ? 1.0 : 0.6
                }
            }
        }
    }

    Column {
        id: labels
        visible: root.note === "" && root.showLabels
        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
        Label {
            text: qsTr("max %1").arg(root.maxText)
            font.pixelSize: Theme.fontSizeTiny
            color: Theme.secondaryColor
        }
        Label {
            text: qsTr("min %1").arg(root.minText)
            font.pixelSize: Theme.fontSizeTiny
            color: Theme.secondaryColor
        }
    }
}
