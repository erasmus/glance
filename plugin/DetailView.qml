import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Board.js" as Board
import "Detail.js" as Detail

// The code project's detail view (spec "Code project detail"): a head with what the tile had
// to cut, then three columns (status, sessions, work) that each scroll. Also the wiki's view
// when its map file is missing or not read yet: log and changed files, no work column.
// Holds its own selection; Glance.qml sends it the keys and runs what it asks for.
Item {
  id: root

  property var detail: null
  property var ui: ({})
  property var strings: null
  property real nowMs: 0
  property string home: ""
  property color projectColor: "white"
  // The project's place on the board (0-based), for the "01" kicker.
  property int rank: 0
  // Pinned as the board knows it now (a `p` here shows at once).
  property bool pinned: false
  // Where the view sits: the board's frame (BoardView.frame).
  property rect frame: Qt.rect(0, 0, 0, 0)
  // False when the project has left the board while its view is open: no rank, no pin.
  property bool boardListed: true
  // The board's last activity for the project, "" when unknown.
  property string lastActivity: ""

  // What to say about the data, in the header (Glance.notice).
  property var notice: ({ text: "", tone: "" })
  signal hintClicked(string action)

  Accessible.role: Accessible.Pane
  Accessible.name: header.crumb

  // Enter on a row with a GitHub address: the argument list to run.
  signal runCommand(var argv)

  readonly property real u: root.ui.u || 8
  readonly property real typeB: root.ui.B || 21
  readonly property bool wiki: !!root.detail && root.detail.kind === "wiki"
  readonly property bool partial: !!root.detail && !!root.detail.partial
  readonly property string missing: root.wiki && typeof root.detail.missing === "string" ? root.detail.missing : ""
  readonly property string missingReason: root.missing !== "" && root.detail.missingReason === "empty" ? "empty" : "unreadable"
  // True while a collect or command run may still write the detail file. A partial view
  // says "Gathering…" only then; otherwise "No detail yet".
  property bool gathering: false

  // Sizes in px, as multiples of B (look.md section 3; between the board's L and M).
  readonly property var m: {
    var B = root.typeB
    var px = function(x) { return Math.round(B * x) }
    return {
      name: px(2.27), meta: px(0.87), label: px(0.77), row: px(0.95), small: px(0.87), status: px(0.95),
      sigNum: px(1.33), sigWord: px(0.87), cue: px(0.87),
      barW: Math.max(2, px(0.5)), barGap: Math.max(1, px(0.2)), strip: px(1.8)
    }
  }

  // ---- rows and selection ----

  // The sections whose "+N more" was opened, by heading key.
  property var expanded: ({})
  readonly property var columns: Detail.codeColumns(root.detail, root.expanded)
  property var sel: ({ column: "status", id: "", index: -1 })
  onColumnsChanged: root.sel = Detail.columnMove(root.columns, root.sel, "stay")

  // The first row, for a view just opened.
  function reset() {
    hoverGate.reset()
    root.expanded = ({})
    root.sel = Detail.columnMove(root.columns, null, "stay")
    sessionsColumn.toTop()
    statusColumn.toTop()
    workColumn.toTop()
  }

  // dir: up, down, left, right, next, prev.
  function move(dir) { hoverGate.reset(); root.sel = Detail.columnMove(root.columns, root.sel, dir) }

  function selectedRow() {
    var rows = root.columns[root.sel.column] || []
    for (var i = 0; i < rows.length; i++) if (rows[i].id === root.sel.id) return rows[i]
    return null
  }

  // Enter: a row's GitHub page, or the rest of a long section. Other rows have nothing to open.
  function activate() {
    var r = root.selectedRow()
    if (!r) return
    if (r.action === "expand") {
      var next = ({})
      for (var k in root.expanded) next[k] = root.expanded[k]
      next[r.key] = true
      // The selection stays at this place, which is now the first row it opened.
      root.expanded = next
      return
    }
    var argv = r.action === "open-url" ? Detail.urlCommand(r.url) : null
    if (argv) root.runCommand(argv)
  }

  function selectRow(column, id) {
    var rows = root.columns[column] || []
    for (var i = 0; i < rows.length; i++)
      if (rows[i].id === id && rows[i].selectable) root.sel = { column: column, id: id, index: i }
  }

  function clickRow(column, id) {
    root.selectRow(column, id)
    root.activate()
  }

  // Measured against the panel, so only a pointer that really moved selects.
  PointerMoveGate { id: hoverGate; referenceItem: panel }
  function hoverRow(column, id, item, mouse) { if (hoverGate.moved(item, mouse)) root.selectRow(column, id) }

  // The selected row's action (Detail.codeColumns), "" without one.
  readonly property string selectedAction: {
    var rows = root.columns[root.sel.column] || []
    for (var i = 0; i < rows.length; i++) if (rows[i].id === root.sel.id) return rows[i].action
    return ""
  }

  // ---- text ----

  function t(key) { return root.strings ? root.strings.t(key) : "" }
  function age(iso) {
    var a = Board.ageText(iso, root.nowMs)
    if (!a.key || !root.strings) return ""
    if (a.key === "age.now") return root.strings.t("age.now")
    return root.strings.tn(a.key, a.n).arg(Commons.I18n.formatNumber(a.n))
  }

  readonly property string activeIso: {
    if (root.lastActivity !== "") return root.lastActivity
    var d = root.detail || {}
    var best = ""
    var candidates = [d.sessions && d.sessions[0] ? d.sessions[0].lastActive : "", d.commits && d.commits[0] ? d.commits[0].when : ""]
    for (var i = 0; i < candidates.length; i++)
      if (typeof candidates[i] === "string" && Date.parse(candidates[i]) > (best === "" ? -Infinity : Date.parse(best))) best = candidates[i]
    return best
  }

  readonly property string metaText: {
    if (!root.detail || !root.strings) return ""
    var parts = [Board.tildePath(root.detail.path, root.home)]
    var a = Board.ageText(root.activeIso, root.nowMs)
    if (a.key === "age.now") parts.push(root.t("active.now"))
    else if (a.key) parts.push(root.t("active.ago").arg(root.age(root.activeIso)))
    if (root.detail.weight > 0)
      parts.push(root.t("detail.weight").arg(Commons.I18n.formatNumber(Math.round(root.detail.weight * 10) / 10, 1)))
    // A fresh status's age ends the line; a stale one gets the chip beside it instead.
    if (root.statusAge !== "" && !root.status.stale) parts.push(root.t("detail.statusAge").arg(root.statusAge))
    return parts.join(" · ")
  }

  readonly property var status: !root.wiki && root.detail ? root.detail.status : null
  readonly property string statusAge: root.status ? root.age(root.status.updated) : ""

  // ---- drawing ----

  ViewHeader {
    id: header
    x: root.frame.x
    y: root.frame.y
    width: root.frame.width
    ui: root.ui
    strings: root.strings
    notice: root.notice
    crumb: root.detail && root.strings ? root.strings.t("detail.crumb").arg(root.detail.name) : ""
  }

  Frame {
    id: panel
    x: header.x
    y: header.y + header.height + Math.round(root.u * 2.75)
    width: header.width
    height: Math.max(0, hints.y - Math.round(root.u * 2.75) - y)
    ui: root.ui
    projectColor: root.projectColor

    // Clicks inside the panel do not reach the scrim (which closes the overlay).
    MouseArea { anchors.fill: parent }
  }

  Item {
    id: content
    x: panel.x + Math.round(root.u * 3.75)
    y: panel.y + Math.round(root.u * 2.5)
    width: panel.width - 2 * Math.round(root.u * 3.75)
    height: panel.height - Math.round(root.u * 2.5) - Math.round(root.u * 2)

    // ---- head ----
    Column {
      id: head
      width: Math.max(0, content.width - signalLine.width - Math.round(root.u * 6))
      spacing: Math.round(root.u * 0.25)

      Row {
        id: kicker
        spacing: Math.round(root.u * 1.25)
        height: Math.ceil(root.m.label * 1.6)

        PlainText {
          visible: root.boardListed
          anchors.verticalCenter: parent.verticalCenter
          text: (root.rank < 9 ? "0" : "") + String(root.rank + 1)
          color: root.projectColor
          font.pixelSize: root.m.label
          font.weight: Font.Bold
          font.letterSpacing: root.m.label * 0.22
        }
        Chip {
          visible: root.pinned
          anchors.verticalCenter: parent.verticalCenter
          label: root.t("chip.pinned")
          color: root.ui.accent || "white"
          ui: root.ui
          size: root.m.label
        }
        PlainText {
          objectName: "partialMark"
          visible: root.partial
          anchors.verticalCenter: parent.verticalCenter
          text: root.t(root.gathering ? "empty.gathering" : "detail.none")
          color: root.ui.darkFg || "grey"
          font.pixelSize: root.m.label
          font.capitalization: Font.AllUppercase
          font.letterSpacing: root.m.label * 0.22
        }
      }

      PlainText {
        id: name
        width: head.width
        text: root.detail ? String(root.detail.name || "") : ""
        color: root.ui.brightFg || "white"
        font.pixelSize: root.m.name
        font.weight: Font.ExtraBold
        font.letterSpacing: -root.m.name * 0.03
      }

      Row {
        id: metaRow
        spacing: Math.round(root.u * 2)
        height: Math.ceil(root.m.meta * 1.6)
        PlainText {
          id: meta
          anchors.verticalCenter: parent.verticalCenter
          width: Math.min(implicitWidth, head.width - (statusMark.visible ? statusMark.width + metaRow.spacing : 0))
          text: root.metaText
          color: root.ui.darkFg || "grey"
          font.pixelSize: root.m.meta
        }
        // A stale status: the chip "STALE · 4D" (look.md section 5).
        Chip {
          id: statusMark
          visible: !!root.status && root.status.stale && root.statusAge !== ""
          anchors.verticalCenter: parent.verticalCenter
          label: root.t("chip.stale").arg(root.statusAge)
          color: root.ui.stale || "yellow"
          ui: root.ui
          size: root.m.label
        }
      }

      // The wiki without its map: say which file was looked for, and why it gave no map.
      PlainText {
        objectName: "missingLine"
        visible: root.missing !== ""
        width: head.width
        height: visible ? Math.ceil(root.m.meta * 1.6) : 0
        text: visible && root.strings
          ? root.strings.t(root.missingReason === "empty" ? "map.empty" : "map.missing").arg(root.missing) : ""
        color: root.ui.lightFg || "white"
        font.pixelSize: root.m.meta
      }
    }

    SignalLine {
      id: signalLine
      anchors.right: parent.right
      anchors.baseline: head.top
      anchors.baselineOffset: name.y + name.baselineOffset
      projectSignals: root.detail ? root.detail.signals : ({})
      ui: root.ui
      strings: root.strings
      nowMs: root.nowMs
      numberSize: root.m.sigNum
      wordSize: root.m.sigWord
      gap: Math.round(root.typeB * 1.25)
      room: Math.round(content.width * 0.45)
    }

    Rectangle {
      id: rule
      y: head.height + Math.round(root.u * 1.5)
      width: parent.width
      height: 1
      color: root.ui.hairline || "grey"
    }

    // ---- columns ----
    Item {
      id: body
      y: rule.y + 1 + Math.round(root.u * 2)
      width: parent.width
      height: Math.max(0, parent.height - y)

      readonly property var shares: root.wiki ? [1, 1] : [1.1, 1, 1]
      readonly property int gap: Math.round(root.u * 3)
      readonly property real unit: (width - gap * (shares.length - 1)) / (shares.length === 2 ? 2 : 3.1)
      function xOf(i) {
        var x = 0
        for (var k = 0; k < i; k++) x += Math.floor(body.unit * body.shares[k]) + body.gap
        return x
      }

      CodeColumn {
        id: statusColumn
        objectName: "statusColumn"
        x: body.xOf(0)
        width: Math.floor(body.unit * body.shares[0])
        height: body.height
        rows: root.columns.status
        // Sections bring their own headings; an empty column still gets its label.
        title: root.wiki ? root.t("label.log") : root.columns.status.length === 0 ? root.t("label.status") : ""
        titleCount: root.wiki ? root.columns.status.length : -1
        emptyText: root.t(root.wiki ? "detail.empty.log" : "detail.empty.status")
        selectedId: root.sel.column === "status" ? root.sel.id : ""
        stale: !!root.status && root.status.stale
        ui: root.ui
        m: root.m
        strings: root.strings
        nowMs: root.nowMs
        projectColor: root.projectColor
        onRowClicked: function(id) { root.clickRow("status", id) }
        onRowHovered: function(id, item, mouse) { root.hoverRow("status", id, item, mouse) }
      }
      CodeColumn {
        id: sessionsColumn
        objectName: "sessionsColumn"
        x: body.xOf(1)
        width: Math.floor(body.unit * body.shares[1])
        height: body.height
        rows: root.columns.sessions
        title: root.wiki ? root.t("label.changed") : root.columns.sessions.length === 0 ? root.t("label.sessions") : ""
        titleCount: root.wiki ? root.columns.sessions.length : -1
        activity: root.wiki || !root.detail ? null : root.detail.activity
        emptyText: root.t(root.wiki ? "detail.empty.files" : "detail.empty.sessions")
        selectedId: root.sel.column === "sessions" ? root.sel.id : ""
        ui: root.ui
        m: root.m
        strings: root.strings
        nowMs: root.nowMs
        projectColor: root.projectColor
        onRowClicked: function(id) { root.clickRow("sessions", id) }
        onRowHovered: function(id, item, mouse) { root.hoverRow("sessions", id, item, mouse) }
      }
      CodeColumn {
        id: workColumn
        objectName: "workColumn"
        visible: !root.wiki
        x: body.xOf(2)
        width: Math.floor(body.unit * (body.shares[2] || 1))
        height: body.height
        rows: root.columns.work
        title: root.columns.work.length === 0 ? root.t("label.work") : ""
        emptyText: root.t("detail.empty.work")
        selectedId: root.sel.column === "work" ? root.sel.id : ""
        ui: root.ui
        m: root.m
        strings: root.strings
        nowMs: root.nowMs
        projectColor: root.projectColor
        onRowClicked: function(id) { root.clickRow("work", id) }
        onRowHovered: function(id, item, mouse) { root.hoverRow("work", id, item, mouse) }
      }
    }
  }

  KeyHints {
    id: hints
    x: header.x
    y: root.frame.y + root.frame.height - height
    ui: root.ui
    strings: root.strings
    size: Math.round(root.typeB * 0.87)
    room: header.width
    onHintClicked: function(action) { root.hintClicked(action) }
    hints: {
      var out = [
        { keys: "←→", word: "hint.column", drop: 2 },
        { keys: "↑↓", word: "header.move", drop: 3 },
        { keys: "Tab", word: "hint.nextColumn", action: "next", drop: 1 }
      ]
      if (root.selectedAction === "open-url" || root.selectedAction === "expand")
        out.push({ keys: "↵", word: root.selectedAction === "expand" ? "hint.showMore" : "hint.openGithub", action: "open" })
      out.push({ keys: "o", word: "header.openProject", action: "project", drop: 5 })
      if (root.boardListed) out.push({ keys: "p", word: "header.pin", action: "pin", drop: 4 })
      return out.concat([{ keys: "esc", word: "hint.back", action: "back" }])
    }
  }
}
