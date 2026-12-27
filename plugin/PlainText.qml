import QtQuick
import qs.Commons

// Every piece of text on the board. Board data is untrusted, so it is never
// read as markup, and a line too long for its room ends in "…".
Text {
  textFormat: Text.PlainText
  elide: Text.ElideRight
  maximumLineCount: 1
  font.family: Style.font.family
}
