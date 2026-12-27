import QtQuick

// A kicker chip (look.md section 5): filled, dark bold capitals, e.g. "PINNED" or
// "STALE · 4D".
Rectangle {
  id: root

  property string label: ""
  property var ui: ({})
  property int size: 12

  width: chipText.implicitWidth + Math.round((root.ui.u || 8) * 1.25)
  height: chipText.implicitHeight + Math.round((root.ui.u || 8) * 0.25)
  radius: root.ui.chipRadius || 0

  PlainText {
    id: chipText
    anchors.centerIn: parent
    text: root.label
    color: root.ui.darkBg || "black"
    font.pixelSize: root.size
    font.weight: Font.Bold
    font.capitalization: Font.AllUppercase
    font.letterSpacing: root.size * 0.15
  }
}
