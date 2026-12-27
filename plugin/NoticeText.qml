import QtQuick

// One line about the data itself: refreshing, old, a warning, a failed refresh (Board.freshness)
// or what was just hidden. Empty when there is nothing to say.
PlainText {
  property var notice: ({ text: "", tone: "" })
  property var ui: ({})

  text: notice.text
  color: (notice.tone === "failed" ? ui.danger : notice.tone === "warning" ? ui.stale : ui.darkFg) || "grey"
  Accessible.role: Accessible.StaticText
  Accessible.name: text
}
