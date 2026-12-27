import QtQuick
import qs.Commons
import qs.Commons as Commons

// The activity of the whole window as bars, oldest left, today right, bottoms aligned (look.md
// section 6), then "14 sessions · 23 commits this week". Narrower rooms drop "this week",
// then thin the bars, then leave the bars alone. Sized by the parent; `m` holds the sizes.
Item {
  id: root

  property var activity: null
  property var ui: ({})
  property var m: ({})
  property var strings: null
  property color projectColor: "white"

  readonly property real u: root.ui.u || 8
  readonly property real typeB: root.ui.B || 21

  readonly property var days: root.activity && Array.isArray(root.activity.days) ? root.activity.days : []
  readonly property real dayMax: {
    var mx = 0
    for (var i = 0; i < days.length; i++) mx = Math.max(mx, days[i])
    return mx
  }
  readonly property var parts: {
    var a = root.activity || {}
    var out = []
    if (a.sessionsWeek > 0) out.push({ key: "cue.sessions", n: a.sessionsWeek })
    if (a.commitsWeek > 0) out.push({ key: "cue.commits", n: a.commitsWeek })
    return out
  }
  function cueText(withWeek) {
    var out = []
    for (var i = 0; i < parts.length; i++) {
      var key = parts[i].key + (withWeek && i === parts.length - 1 ? "Week" : "")
      out.push(root.strings ? root.strings.tn(key, parts[i].n).arg(Commons.I18n.formatNumber(parts[i].n)) : "")
    }
    return out.join(" · ")
  }
  readonly property int gapW: Math.round(root.u * 3)
  readonly property real fullW: days.length * ((root.m.barW || 2) + (root.m.barGap || 1))
  readonly property bool longCue: fullW + gapW + longMetrics.advanceWidth <= width
  readonly property real cueW: root.longCue ? longMetrics.advanceWidth : shortMetrics.advanceWidth
  readonly property real barW: days.length === 0 ? 0
    : Math.min(root.m.barW || 2, Math.floor((width - gapW - cueW) / days.length - (root.m.barGap || 1)))
  // Too narrow for readable bars beside the words: bars alone.
  readonly property bool words: parts.length > 0 && barW >= Math.round(root.typeB * 0.25)
  TextMetrics { id: longMetrics; font.family: Style.font.family; font.pixelSize: root.m.cue || 12; text: root.cueText(true) }
  TextMetrics { id: shortMetrics; font.family: Style.font.family; font.pixelSize: root.m.cue || 12; text: root.cueText(false) }

  Row {
    id: bars
    height: parent.height
    spacing: root.m.barGap || 1
    Repeater {
      model: root.days
      delegate: Rectangle {
        required property var modelData
        readonly property bool stub: !(modelData > 0) || root.dayMax <= 0
        anchors.bottom: parent.bottom
        width: root.words ? root.barW : (root.m.barW || 2)
        height: stub ? 3 : Math.max(3, Math.round(modelData / root.dayMax * root.m.strip))
        color: root.projectColor
        opacity: stub ? 0.35 : 0.9
      }
    }
  }
  Row {
    visible: root.words
    x: bars.width + root.gapW
    anchors.bottom: parent.bottom
    spacing: 0
    Repeater {
      model: root.parts
      delegate: Row {
        required property var modelData
        required property int index
        PlainText {
          visible: index > 0
          text: " · "
          color: root.ui.darkFg || "grey"
          font.pixelSize: root.m.cue || 12
        }
        Phrase {
          template: root.strings
            ? root.strings.tn(modelData.key + (root.longCue && index === root.parts.length - 1 ? "Week" : ""), modelData.n) : ""
          number: Commons.I18n.formatNumber(modelData.n)
          numberSize: root.m.cue || 12
          wordSize: root.m.cue || 12
          numberColor: root.ui.brightFg || "white"
          wordColor: root.ui.darkFg || "grey"
          numberWeight: Font.DemiBold
        }
      }
    }
  }
}
