import QtQuick
import qs.Commons
import qs.Commons as Commons
import "Board.js" as Board

// One project's box (look.md section 2): its latest work and what waits for the owner. Large
// boxes list several waiting items, slim ones the first. BoardView places it and gives the
// sizes in `m`, which its heights are worked out from, so nothing here is ever cut.
Item {
  id: root

  property var project: ({})
  property int rank: 0
  property bool large: true
  // Waiting lines a large box has room for, besides the "+N more" line.
  property int lines: 3
  property bool selected: false
  property var ui: ({})
  property var m: ({})
  property var strings: null
  property real nowMs: 0
  property color projectColor: "white"

  readonly property real u: root.ui.u || 8
  readonly property var waiting: Board.waiting(root.project)
  readonly property var latest: Board.latest(root.project)
  readonly property var status: Board.blockOf(root.project, "status")
  // One item too many takes the "+N more" line itself.
  readonly property int shownItems: !root.large ? Math.min(1, waiting.length)
    : waiting.length <= root.lines + 1 ? waiting.length : root.lines
  readonly property int padX: Math.round(root.u * (root.large ? 3.5 : 2.75))

  function t(key) { return root.strings ? root.strings.t(key) : "" }
  function age(iso) {
    var a = Board.ageText(iso, root.nowMs)
    if (!a.key || !root.strings) return ""
    if (a.key === "age.now") return root.strings.t("age.now")
    return root.strings.tn(a.key, a.n).arg(Commons.I18n.formatNumber(a.n))
  }

  // For screen readers: the name, then what the box says.
  readonly property string spokenName: String(root.project.name || "")
  readonly property string spokenDetail: {
    if (!root.strings) return ""
    var out = []
    if (root.project.pinned) out.push(root.t("chip.pinned"))
    out.push(waiting.length > 0
      ? root.strings.tn("header.waiting", waiting.length).arg(Commons.I18n.formatNumber(waiting.length)) : root.t("waiting.none"))
    if (latest.title !== "") out.push(root.t("label.latest") + ": " + latest.title)
    for (var i = 0; i < shownItems; i++) out.push(waiting[i].kind === "inbox"
      ? root.strings.tn("waiting.inbox", waiting[i].n).arg(Commons.I18n.formatNumber(waiting[i].n)) : waiting[i].text)
    return out.join(", ")
  }

  Frame {
    anchors.fill: parent
    ui: root.ui
    projectColor: root.projectColor
    selected: root.selected
  }

  Item {
    id: content
    x: root.padX
    y: Math.round(root.u * (root.large ? 2.5 : 1.75))
    width: root.width - 2 * root.padX
    height: root.height - y

    // ---- head: rank and chips, name, how much is waiting ----
    Row {
      id: kicker
      height: root.m.kickH
      spacing: Math.round(root.u * 1.25)
      PlainText {
        anchors.verticalCenter: parent.verticalCenter
        text: "0" + String(root.rank + 1)
        color: root.projectColor
        font.pixelSize: root.m.label
        font.weight: Font.Bold
        font.letterSpacing: root.m.label * 0.22
      }
      Chip {
        visible: root.selected
        anchors.verticalCenter: parent.verticalCenter
        label: root.t("chip.details")
        color: root.ui.selection || "white"
        ui: root.ui
        size: root.m.label
      }
      Chip {
        visible: !!root.project.pinned
        anchors.verticalCenter: parent.verticalCenter
        label: root.t("chip.pinned")
        color: root.ui.accent || "white"
        ui: root.ui
        size: root.m.label
      }
      Chip {
        readonly property string statusAge: root.status ? root.age(root.status.updated) : ""
        visible: !!root.status && root.status.stale && statusAge !== ""
        anchors.verticalCenter: parent.verticalCenter
        label: root.t("chip.stale").arg(statusAge)
        color: root.ui.stale || "yellow"
        ui: root.ui
        size: root.m.label
      }
    }
    PlainText {
      id: name
      y: root.m.kickH
      width: content.width - (root.large && bigCount.visible ? bigCount.width + Math.round(root.u * 3) : 0)
      height: root.large ? root.m.nameH : root.m.slimNameH
      verticalAlignment: Text.AlignVCenter
      text: String(root.project.name || "")
      color: root.ui.brightFg || "white"
      font.pixelSize: root.large ? root.m.name : root.m.slimName
      font.weight: Font.ExtraBold
      font.letterSpacing: -(root.large ? root.m.name : root.m.slimName) * 0.03
    }

    Column {
      id: bigCount
      visible: root.large && root.waiting.length > 0
      anchors.right: parent.right
      PlainText {
        anchors.right: parent.right
        text: Commons.I18n.formatNumber(root.waiting.length)
        color: root.ui.brightFg || "white"
        font.pixelSize: root.m.name
        font.weight: Font.Bold
        lineHeight: 0.9
      }
      PlainText {
        anchors.right: parent.right
        text: root.strings ? root.strings.tn("waiting.big", root.waiting.length) : ""
        color: root.ui.darkFg || "grey"
        font.pixelSize: root.m.small
      }
    }
    Item {
      visible: !root.large || root.waiting.length === 0
      anchors.right: parent.right
      width: smallCount.width
      height: root.m.kickH
      Phrase {
        id: smallCount
        anchors.verticalCenter: parent.verticalCenter
        anchors.right: parent.right
        template: !root.strings ? "" : root.waiting.length > 0 ? root.strings.tn("waiting.small", root.waiting.length) : root.t("waiting.none")
        number: Commons.I18n.formatNumber(root.waiting.length)
        numberSize: root.m.small
        wordSize: root.m.small
        numberColor: root.ui.brightFg || "white"
        wordColor: root.ui.darkFg || "grey"
      }
    }

    // ---- latest work ----
    PlainText {
      id: latestLabel
      visible: root.large
      y: root.m.kickH + root.m.nameH + root.m.gap
      height: root.m.labelH
      text: root.t("label.latest")
      color: root.ui.darkFg || "grey"
      font.pixelSize: root.m.label
      font.capitalization: Font.AllUppercase
      font.letterSpacing: root.m.label * 0.22
    }
    Item {
      id: latestLine
      y: root.large ? latestLabel.y + root.m.labelH : root.m.kickH + root.m.slimNameH + Math.round(root.u * 0.5)
      width: content.width
      height: root.large ? root.m.lineH : root.m.slimLineH
      PlainText {
        id: latestTitle
        anchors.verticalCenter: parent.verticalCenter
        width: (latestPr.text !== "" ? latestPr.x : latestAge.x) - Math.round(root.u * 1.5)
        text: root.latest.title !== "" ? root.latest.title : root.t("latest.none")
        color: root.latest.title === "" ? (root.ui.darkFg || "grey") : root.large ? (root.ui.brightFg || "white") : (root.ui.lightFg || "white")
        font.pixelSize: root.large ? root.m.body : root.m.small
        font.weight: root.large && root.latest.title !== "" ? Font.DemiBold : Font.Normal
      }
      PlainText {
        id: latestPr
        anchors.right: latestAge.left
        anchors.rightMargin: latestAge.text !== "" ? Math.round(root.u * 1.5) : 0
        anchors.baseline: latestTitle.baseline
        text: root.latest.pr
        color: root.projectColor
        font.pixelSize: latestTitle.font.pixelSize
      }
      PlainText {
        id: latestAge
        anchors.right: parent.right
        anchors.baseline: latestTitle.baseline
        text: root.age(root.latest.when)
        color: root.ui.darkFg || "grey"
        font.pixelSize: latestTitle.font.pixelSize
      }
    }

    // ---- waiting for you ----
    PlainText {
      id: waitingLabel
      visible: root.large && root.waiting.length > 0
      y: latestLine.y + latestLine.height + root.m.gap
      height: root.m.labelH
      text: root.t("label.waiting")
      color: root.ui.darkFg || "grey"
      font.pixelSize: root.m.label
      font.capitalization: Font.AllUppercase
      font.letterSpacing: root.m.label * 0.22
    }
    Column {
      y: root.large ? waitingLabel.y + root.m.labelH : latestLine.y + latestLine.height
      width: content.width
      Repeater {
        model: root.waiting.slice(0, root.shownItems)
        delegate: WaitingText {
          required property var modelData
          width: content.width
          height: root.large ? root.m.itemH : root.m.slimLineH
          item: modelData
          ui: root.ui
          strings: root.strings
          size: root.large ? root.m.body : root.m.small
        }
      }
      PlainText {
        visible: root.large && root.waiting.length > root.shownItems
        x: Math.round(root.m.body * 0.6 + root.u * 1.25)
        height: root.m.itemH
        verticalAlignment: Text.AlignVCenter
        text: root.t("waiting.more").arg(Commons.I18n.formatNumber(root.waiting.length - root.shownItems))
        color: root.ui.darkFg || "grey"
        font.pixelSize: root.m.body
      }
      // Nothing waiting: say instead when work was left uncommitted.
      PlainText {
        readonly property var git: root.project.signals ? root.project.signals.git : null
        visible: root.waiting.length === 0 && !!git && git.dirty
        height: root.large ? root.m.itemH : root.m.slimLineH
        verticalAlignment: Text.AlignVCenter
        text: root.t("signal.uncommitted")
        color: root.ui.stale || "yellow"
        font.pixelSize: root.m.small
      }
    }
  }
}
