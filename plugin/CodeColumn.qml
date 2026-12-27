import QtQuick
import qs.Commons
import qs.Commons as Commons
import "Board.js" as Board

// One column of the code view (or of the wiki's fallback view): a row list from
// Detail.codeColumns, drawn as the board draws its blocks, scrolling when it overflows with
// the selected row kept in view. Selection changes move nothing smoothly (look.md section 8).
Item {
  id: root

  property var rows: []
  // A label above rows that bring no heading of their own ("" for none), and its count.
  property string title: ""
  property int titleCount: -1
  // Activity bars under the first heading (the sessions column): {days, sessionsWeek, commitsWeek}.
  property var activity: null
  property string emptyText: ""
  // The selected row's id when the selection is in this column, else "".
  property string selectedId: ""
  property bool stale: false
  property var ui: ({})
  property var m: ({})
  property var strings: null
  property real nowMs: 0
  property color projectColor: "white"

  signal rowClicked(string id)
  signal rowHovered(string id, var item, var mouse)

  readonly property real u: root.ui.u || 8
  readonly property int pad: Math.round(root.u * 1.25)
  readonly property int listRowH: Math.ceil((root.m.row || 12) * 1.4) + Math.round(root.u)
  readonly property int labelH: Math.ceil((root.m.label || 12) * 1.4) + Math.round(root.u * 0.75)
  readonly property int ruleInset: 3 + Math.round(root.u * 2)

  readonly property var shown: {
    var out = []
    if (root.title !== "") out.push({ kind: "heading", id: "h:title", selectable: false, title: root.title, count: root.titleCount })
    out = out.concat(Array.isArray(root.rows) ? root.rows : [])
    // The bars go under the column's first heading.
    if (root.activity && out.length > 0) out.splice(1, 0, { kind: "bars", id: "h:bars", selectable: false })
    return out
  }

  function age(iso) {
    var a = Board.ageText(iso, root.nowMs)
    if (!a.key || !root.strings) return ""
    if (a.key === "age.now") return root.strings.t("age.now")
    return root.strings.tn(a.key, a.n).arg(Commons.I18n.formatNumber(a.n))
  }
  function t(key) { return root.strings ? root.strings.t(key) : "" }
  function number(n) { return (root.strings ? root.strings.t("issue.number") : "#%1").arg(String(n || "")) }

  function headingText(r) {
    if (r.title) return r.title
    switch (r.key) {
    case "sessions": return t("label.sessions")
    case "status": return t("label.status")
    case "questions": return t("label.questions")
    case "next": return t("label.next")
    case "issues": return t("label.issues")
    case "prs": return t("label.prs")
    case "commits": return t("label.commits")
    case "branches": return t("label.branches")
    }
    return ""
  }

  function whenOf(r) {
    switch (r.kind) {
    case "session": return r.lastActive
    case "issue": case "pr": return r.updated
    case "commit": case "branch": return r.when
    case "file": return r.modified
    }
    return ""
  }

  function isList(kind) {
    return kind === "session" || kind === "issue" || kind === "pr" || kind === "commit" || kind === "branch"
      || kind === "log" || kind === "file"
  }

  FontMetrics { id: smallMetrics; font.family: Style.font.family; font.pixelSize: root.m.small || 12 }
  // One age column per list, as wide as its widest age, so titles end in a line.
  readonly property int ageW: {
    var size = smallMetrics.font.pixelSize
    var w = smallMetrics.advanceWidth("00m")
    for (var i = 0; i < shown.length; i++) w = Math.max(w, smallMetrics.advanceWidth(age(whenOf(shown[i]))))
    return Math.ceil(w) + 1
  }
  // Issue and PR numbers share one column, as wide as the widest.
  readonly property int leadW: {
    var size = smallMetrics.font.pixelSize
    var w = 0
    for (var i = 0; i < shown.length; i++)
      if (shown[i].kind === "issue" || shown[i].kind === "pr") w = Math.max(w, smallMetrics.advanceWidth(number(shown[i].number)))
    return Math.ceil(w) + 1
  }

  readonly property real scrollY: scroller.scrollY

  // Back to the top, for a view just opened.
  function toTop() { scroller.toTop() }

  readonly property int selectedRow: {
    if (root.selectedId === "") return -1
    for (var i = 0; i < shown.length; i++) if (shown[i].id === root.selectedId) return i
    return -1
  }

  PlainText {
    visible: (!Array.isArray(root.rows) || root.rows.length === 0) && root.emptyText !== ""
    x: root.pad
    y: root.title !== "" ? root.labelH + (root.activity ? root.m.strip + Math.round(root.u * 3) : 0) : 0
    width: root.width - 2 * root.pad
    wrapMode: Text.Wrap
    maximumLineCount: 3
    text: root.emptyText
    color: root.ui.darkFg || "grey"
    font.pixelSize: root.m.status || 12
  }

  ScrollList {
    id: scroller
    anchors.fill: parent
    model: root.shown
    selectedIndex: root.selectedRow
    pad: root.pad
    barColor: Qt.alpha(root.ui.muted || "grey", 0.9)

    delegate: Component {
      Item {
        id: row
        required property var modelData
        required property int index
        readonly property var r: modelData
        readonly property bool heading: r.kind === "heading"
        readonly property bool isListRow: root.isList(r.kind)
        readonly property bool chosen: index === root.selectedRow
        readonly property bool ruled: root.stale && ((r.kind === "line" && r.section === "status") || (heading && r.key === "status"))
        readonly property bool nextIsList: index + 1 < root.shown.length && root.isList(root.shown[index + 1].kind)
        readonly property int inset: ruled ? root.ruleInset : 0

        width: scroller.rowWidth
        height: heading ? (index > 0 && root.shown[index - 1].kind !== "heading" ? Math.round(root.u * 2.25) : 0) + root.labelH
          : r.kind === "bars" ? root.m.strip + Math.round(root.u * 1.25)
          : r.kind === "line" ? Math.max(lineText.implicitHeight, marker.implicitHeight) + Math.round(root.u * 1.25)
          : root.listRowH

        // The stale rule beside the status heading and lines.
        Rectangle {
          visible: row.ruled
          width: 3
          height: parent.height
          color: root.ui.stale || "yellow"
        }

        Rectangle {
          visible: row.chosen
          x: -root.pad
          width: parent.width + 2 * root.pad
          height: parent.height - (row.isListRow && row.nextIsList ? 1 : 0)
          radius: root.ui.chipRadius || 0
          color: Qt.alpha(root.ui.selection || "white", 0.14)
          border.width: 1
          border.color: root.ui.selection || "white"
        }

        // ---- heading ----
        Row {
          visible: row.heading
          x: row.inset
          anchors.bottom: parent.bottom
          height: root.labelH
          spacing: Math.round(root.u * 1.25)
          PlainText {
            anchors.top: parent.top
            text: row.heading ? root.headingText(row.r) : ""
            color: root.ui.darkFg || "grey"
            font.pixelSize: root.m.label || 12
            font.capitalization: Font.AllUppercase
            font.letterSpacing: (root.m.label || 12) * 0.22
          }
          PlainText {
            anchors.top: parent.top
            visible: row.heading && row.r.count > 0 && row.r.key !== "status"
            text: visible ? Commons.I18n.formatNumber(row.r.count) : ""
            color: root.ui.lightFg || "white"
            font.pixelSize: root.m.label || 12
            font.weight: Font.Bold
          }
          PlainText {
            anchors.top: parent.top
            visible: row.heading && row.r.key === "issues"
            text: !visible ? "" : root.t(row.r.sort === "comments" ? "detail.sort.comments" : "detail.sort.recent")
            color: root.ui.darkFg || "grey"
            font.pixelSize: root.m.label || 12
          }
        }

        ActivityBars {
          visible: row.r.kind === "bars"
          width: parent.width
          height: root.m.strip || 0
          activity: row.r.kind === "bars" ? root.activity : null
          ui: root.ui
          m: root.m
          strings: root.strings
          projectColor: root.projectColor
        }

        // ---- status lines, questions, next steps: wrapped whole ----
        PlainText {
          id: marker
          readonly property bool shown: row.r.kind === "line" && row.r.section !== "status"
          visible: shown
          x: row.inset
          y: Math.round(root.u * 0.5)
          width: shown ? implicitWidth : 0
          text: !shown ? "" : row.r.section === "questions" ? root.t("marker.question") : root.t("marker.next")
          color: row.r.section === "questions" ? (root.ui.questionMark || "white") : (root.ui.green || "white")
          font.pixelSize: root.m.status || 12
          font.weight: Font.Bold
        }
        PlainText {
          id: lineText
          visible: row.r.kind === "line"
          x: row.inset + (marker.width > 0 ? marker.width + Math.round(root.u * 1.25) : 0)
          y: Math.round(root.u * 0.5)
          width: Math.max(0, parent.width - x - (mineChip.visible ? mineChip.width + root.u : 0))
          text: visible ? String(row.r.text || "") : ""
          wrapMode: Text.Wrap
          maximumLineCount: 12
          lineHeight: 1.45 / 1.4
          color: row.r.section === "status" && root.stale ? (root.ui.darkFg || "grey") : (root.ui.lightFg || "white")
          font.pixelSize: root.m.status || 12
        }

        // A step only the owner can do.
        Chip {
          id: mineChip
          visible: row.r.kind === "line" && row.r.mine === true
          anchors.right: parent.right
          y: Math.round(root.u * 0.5)
          label: root.t("chip.you")
          color: root.ui.green || "white"
          ui: root.ui
          size: Math.round((root.m.label || 12) * 0.95)
        }

        // ---- the rest of a long section ----
        PlainText {
          id: moreText
          visible: row.r.kind === "more"
          anchors.verticalCenter: parent.verticalCenter
          text: visible ? root.t("waiting.more").arg(Commons.I18n.formatNumber(row.r.count)) : ""
          color: row.chosen ? (root.ui.lightFg || "white") : (root.ui.darkFg || "grey")
          font.pixelSize: root.m.row || 12
        }

        // ---- list rows: [lead] title …… [side] age ----
        Rectangle {
          visible: row.isListRow && row.nextIsList && !row.chosen
          anchors.bottom: parent.bottom
          width: parent.width
          height: 1
          color: root.ui.hairline || "grey"
        }
        PlainText {
          id: lead
          readonly property bool shown: row.r.kind === "issue" || row.r.kind === "pr" || row.r.kind === "log"
          visible: shown
          anchors.verticalCenter: parent.verticalCenter
          width: !shown ? 0 : row.r.kind === "log" ? implicitWidth : root.leadW
          text: !shown ? "" : row.r.kind === "log" ? String(row.r.date || "").slice(5) : root.number(row.r.number)
          color: row.r.kind === "pr" ? root.projectColor : (root.ui.darkFg || "grey")
          font.pixelSize: root.m.small || 12
        }
        PlainText {
          id: title
          visible: row.isListRow
          anchors.verticalCenter: parent.verticalCenter
          x: lead.width > 0 ? lead.width + Math.round(root.u * 1.5) : 0
          width: Math.max(0, (side.visible && side.text !== "" ? side.x - Math.round(root.u * 2.5) : ageText.x - Math.round(root.u * 2)) - x)
          text: !row.isListRow ? ""
            : row.r.kind === "session" || row.r.kind === "issue" || row.r.kind === "pr" || row.r.kind === "log" ? String(row.r.title || "")
            : row.r.kind === "commit" ? String(row.r.subject || "")
            : row.r.kind === "branch" ? String(row.r.name || "")
            : String(row.r.path || "")
          color: row.r.kind === "branch" && row.r.current ? (root.ui.brightFg || "white") : (root.ui.lightFg || "white")
          font.pixelSize: root.m.row || 12
          font.weight: row.r.kind === "branch" && row.r.current ? Font.DemiBold : Font.Normal
        }
        PlainText {
          id: side
          visible: row.isListRow && text !== ""
          anchors.right: ageText.left
          anchors.rightMargin: Math.round(root.u * 2.5)
          anchors.baseline: title.baseline
          width: Math.min(implicitWidth, Math.round(parent.width * 0.3))
          text: {
            if (!row.isListRow) return ""
            var r = row.r
            if (r.kind === "session") return Board.prNumber(r.prUrl)
            if (r.kind === "issue") return r.comments > 0 && root.strings
              ? root.strings.tn("issue.comments", r.comments).arg(Commons.I18n.formatNumber(r.comments)) : ""
            if (r.kind === "commit") return String(r.branch || "")
            if (r.kind === "branch") {
              var tags = []
              if (r.current) tags.push(root.t("branch.current"))
              if (r.worktree) tags.push(root.t("branch.worktree"))
              return tags.join(" · ")
            }
            return ""
          }
          color: row.r.kind === "session" ? root.projectColor : (root.ui.darkFg || "grey")
          font.pixelSize: root.m.small || 12
        }
        PlainText {
          id: ageText
          visible: row.isListRow
          anchors.right: parent.right
          anchors.baseline: title.baseline
          width: row.r.kind === "log" ? 0 : root.ageW
          horizontalAlignment: Text.AlignRight
          text: row.isListRow ? root.age(root.whenOf(row.r)) : ""
          color: root.ui.darkFg || "grey"
          font.pixelSize: root.m.small || 12
        }

        Accessible.role: row.heading ? Accessible.Heading : row.r.selectable ? Accessible.ListItem : Accessible.Graphic
        Accessible.name: row.heading ? root.headingText(row.r)
          : [lead.text, title.text, lineText.text, moreText.text, side.text, ageText.text].filter(Boolean).join(" ")
        Accessible.focusable: row.r.selectable === true
        Accessible.focused: row.chosen

        // Every row can be selected; only one with a page of its own, or more to show, is a link.
        MouseArea {
          id: pointer
          anchors.fill: parent
          enabled: row.r.selectable === true
          hoverEnabled: true
          cursorShape: row.r.action === "open-url" || row.r.action === "expand" ? Qt.PointingHandCursor : Qt.ArrowCursor
          onPositionChanged: function(mouse) { root.rowHovered(row.r.id, pointer, mouse) }
          onClicked: root.rowClicked(row.r.id)
        }
      }
    }
  }
}
