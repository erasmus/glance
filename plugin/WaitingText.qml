import QtQuick
import qs.Commons as Commons

// One thing that waits for the owner (Board.waiting) on one line: its marker, `?` for an open
// question and `→` for something to do, then the text.
Item {
  id: root

  property var item: ({})
  property var ui: ({})
  property var strings: null
  property int size: 12
  readonly property bool question: !!root.item && root.item.kind === "question"
  readonly property string words: !root.item ? "" : root.item.kind === "inbox" && root.strings
    ? root.strings.tn("waiting.inbox", root.item.n).arg(Commons.I18n.formatNumber(root.item.n)) : String(root.item.text || "")

  PlainText {
    id: marker
    anchors.verticalCenter: parent.verticalCenter
    width: Math.round(root.size * 0.6)
    elide: Text.ElideNone
    text: !root.strings ? "" : root.strings.t(root.question ? "marker.question" : "marker.next")
    color: (root.question ? root.ui.questionMark : root.ui.green) || "white"
    font.pixelSize: root.size
    font.weight: Font.Bold
  }
  PlainText {
    x: marker.width + Math.round((root.ui.u || 8) * 1.25)
    anchors.verticalCenter: parent.verticalCenter
    width: Math.max(0, root.width - x)
    text: root.words
    color: root.ui.lightFg || "white"
    font.pixelSize: root.size
  }
}
