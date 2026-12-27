import QtQuick
import qs.Commons

// A translated phrase with its number set apart: "%1 issues" draws the number
// in one size and colour and the words in another, baselines aligned. %2, if
// the template has one, is replaced by `extra` in the words.
Item {
  id: root

  property string template: ""
  property string number: ""
  property string extra: ""
  property int numberSize: 12
  property int wordSize: 12
  property color numberColor: "white"
  property color wordColor: "white"
  property int numberWeight: Font.Bold

  readonly property var parts: {
    var pieces = root.template.split("%1")
    var fill = function(s) { return s.split("%2").join(root.extra) }
    return pieces.length < 2 ? [fill(pieces[0]), ""] : [fill(pieces[0]), fill(pieces.slice(1).join("%1"))]
  }
  readonly property bool hasNumber: root.template.indexOf("%1") >= 0

  implicitWidth: before.implicitWidth + value.implicitWidth + after.implicitWidth
  implicitHeight: Math.max(value.implicitHeight, before.implicitHeight)
  baselineOffset: value.y + value.baselineOffset

  PlainText {
    id: value
    x: before.implicitWidth
    text: root.hasNumber ? root.number : ""
    color: root.numberColor
    font.pixelSize: root.numberSize
    font.weight: root.numberWeight
  }
  PlainText {
    id: before
    anchors.baseline: value.baseline
    text: root.parts[0]
    color: root.wordColor
    font.pixelSize: root.wordSize
  }
  PlainText {
    id: after
    x: value.x + value.implicitWidth
    anchors.baseline: value.baseline
    text: root.parts[1]
    color: root.wordColor
    font.pixelSize: root.wordSize
  }
}
