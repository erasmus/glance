import QtQuick
import qs.Commons
import "Board.js" as Board

// Key hints: each key in a box (1 px muted border, light text), then its word, dimmed
// (look.md section 10). `hints` is [{keys, word, action, drop}], `word` a translation key;
// `keys` is one key or a list of keys that do the same thing, each in its own box. A hint
// with an `action` is a button: clicking it asks for what the key does. Hints that do not fit
// `room` go whole, lowest `drop` rank first (0 or none: last).
Row {
  id: root

  property var hints: []
  property var ui: ({})
  property var strings: null
  property int size: 12
  // The width the hints may take; endless when not set.
  property real room: Infinity

  signal hintClicked(string action)

  readonly property real u: root.ui.u || 8
  readonly property int inner: Math.round(root.u * 0.75)

  spacing: Math.round(root.u * 2.5)

  FontMetrics { id: metrics; font.family: Style.font.family; font.pixelSize: root.size }

  readonly property var shown: {
    var size = metrics.font.pixelSize  // re-measure when the size changes
    var widths = []
    var ranked = []
    for (var i = 0; i < root.hints.length; i++) {
      var h = root.hints[i]
      var keys = [].concat(h.keys)
      var w = metrics.advanceWidth(root.strings ? root.strings.t(h.word) : "") + 2
      for (var k = 0; k < keys.length; k++) w += metrics.advanceWidth(keys[k]) + Math.round(root.u) + root.inner + 1
      widths.push(w)
      ranked.push({ drop: h.drop || 0 })
    }
    return Board.keepSignals(ranked, widths, root.spacing, root.room).map(function(at) { return root.hints[at] })
  }

  Repeater {
    model: root.shown
    delegate: Item {
      id: hint
      required property var modelData
      readonly property string word: root.strings ? root.strings.t(modelData.word) : ""
      readonly property bool button: !!modelData.action

      anchors.verticalCenter: parent.verticalCenter
      implicitWidth: line.implicitWidth
      implicitHeight: line.implicitHeight

      Accessible.role: button ? Accessible.Button : Accessible.StaticText
      Accessible.name: [].concat(modelData.keys).join(" ") + " " + word
      Accessible.onPressAction: if (button) root.hintClicked(modelData.action)

      Row {
        id: line
        spacing: root.inner
        Repeater {
          model: [].concat(hint.modelData.keys)
          delegate: Rectangle {
            required property var modelData
            anchors.verticalCenter: parent.verticalCenter
            width: keyText.implicitWidth + Math.round(root.u)
            height: keyText.implicitHeight + 2
            radius: root.ui.chipRadius || 0
            color: pointer.containsMouse ? Qt.alpha(root.ui.selection || "white", 0.14) : "transparent"
            border.width: 1
            border.color: pointer.containsMouse ? (root.ui.selection || "white") : (root.ui.muted || "grey")
            PlainText {
              id: keyText
              anchors.centerIn: parent
              text: String(modelData)
              color: root.ui.lightFg || "white"
              font.pixelSize: root.size
            }
          }
        }
        PlainText {
          anchors.verticalCenter: parent.verticalCenter
          text: hint.word
          color: pointer.containsMouse ? (root.ui.lightFg || "white") : (root.ui.darkFg || "grey")
          font.pixelSize: root.size
        }
      }

      MouseArea {
        id: pointer
        anchors.fill: parent
        anchors.margins: -Math.round(root.u * 0.75)
        enabled: hint.button
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.hintClicked(hint.modelData.action)
      }
    }
  }
}
