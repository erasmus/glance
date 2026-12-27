import QtQuick
import qs.Commons

// The header line of the detail views, where the board has its own (look.md section 10):
// "GLANCE", where you are, dimmed, and on the right what there is to say about the data
// (`notice`, usually nothing). Key hints sit at the bottom of these views instead (KeyHints).
Item {
  id: root

  property var ui: ({})
  property var strings: null
  property string crumb: ""
  // {text, tone}: tone "failed", "warning" or "".
  property var notice: ({ text: "", tone: "" })

  readonly property real typeB: root.ui.B || 21
  readonly property int gap: Math.round((root.ui.u || 8) * 4)

  height: Math.ceil(root.typeB * 1.33 * 1.4)

  PlainText {
    id: brand
    anchors.verticalCenter: parent.verticalCenter
    text: root.strings ? root.strings.t("header.brand") : ""
    color: root.ui.brightFg || "white"
    font.pixelSize: Math.round(root.typeB * 1.33)
    font.capitalization: Font.AllUppercase
    font.letterSpacing: Math.round(root.typeB * 1.33) * 0.34
  }
  PlainText {
    id: crumbText
    x: brand.x + brand.implicitWidth + Math.round((root.ui.u || 8) * 3)
    width: Math.min(implicitWidth, Math.max(0, root.width - x))
    anchors.baseline: brand.baseline
    text: root.crumb
    color: root.ui.darkFg || "grey"
    font.pixelSize: Math.round(root.typeB * 0.85)
  }
  NoticeText {
    anchors.right: parent.right
    anchors.baseline: brand.baseline
    width: Math.min(implicitWidth, Math.max(0, root.width - crumbText.x - crumbText.width - root.gap))
    notice: root.notice
    ui: root.ui
    font.pixelSize: Math.round(root.typeB * 0.85)
  }
}
