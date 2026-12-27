import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Board.js" as Board
import "Detail.js" as Detail

// The wiki's detail view, level 1 (spec "Wiki detail, level 1: the map"): one tile per
// research area on a 12 x 8 bento from Detail.mapLayout, every area on screen, and a footer
// strip with the latest log entries, the inbox and the totals by type. Holds its own
// selection; Glance.qml sends it the keys.
Item {
  id: root

  property var detail: null
  property var ui: ({})
  property var strings: null
  property real nowMs: 0
  property color projectColor: "white"

  // What to say about the data, in the header (Glance.notice).
  property var notice: ({ text: "", tone: "" })
  signal hintClicked(string action)

  Accessible.role: Accessible.Pane
  Accessible.name: header.crumb

  // Enter or a click on a tile.
  signal openArea(string id)

  readonly property real u: root.ui.u || 8
  readonly property real typeB: root.ui.B || 21
  readonly property var areas: root.detail && Array.isArray(root.detail.areas) ? root.detail.areas : []
  readonly property var layout: Detail.mapLayout(root.areas, 12, 8)
  readonly property int pageTotal: {
    var n = 0
    for (var i = 0; i < areas.length; i++) n += areas[i].pages.length
    return n
  }

  property string selectedId: ""
  onLayoutChanged: root.selectedId = root.known(root.selectedId) ? root.selectedId : (root.layout.length > 0 ? root.layout[0].id : "")

  function known(id) {
    for (var i = 0; i < root.layout.length; i++) if (root.layout[i].id === id) return true
    return false
  }
  function areaOf(id) {
    for (var i = 0; i < root.areas.length; i++) if (root.areas[i].id === id) return root.areas[i]
    return null
  }

  // The heaviest area, for a map just opened.
  function reset() { hoverGate.reset(); root.selectedId = root.layout.length > 0 ? root.layout[0].id : "" }
  function select(id) { if (root.known(id)) root.selectedId = id }
  // dir: up, down, left, right.
  function move(dir) { hoverGate.reset(); root.selectedId = Detail.mapNeighbor(root.layout, root.selectedId, dir) }
  // Tab and Shift+Tab: weight order, wrapping.
  function step(direction) {
    var n = root.layout.length
    if (n === 0) return
    hoverGate.reset()
    var at = 0
    for (var i = 0; i < n; i++) if (root.layout[i].id === root.selectedId) at = i
    root.selectedId = root.layout[(at + direction + n) % n].id
  }
  // Measured against the grid, so only a pointer that really moved selects.
  PointerMoveGate { id: hoverGate; referenceItem: grid }

  function activate() { if (root.known(root.selectedId)) root.openArea(root.selectedId) }

  ViewHeader {
    id: header
    x: Math.round(root.u * 8)
    y: Math.round(root.u * 6)
    width: root.width - 2 * x
    ui: root.ui
    strings: root.strings
    notice: root.notice
    crumb: root.detail && root.strings
      ? Detail.fillText(root.strings.tn("map.crumb", root.areas.length), [root.detail.name, Commons.I18n.formatNumber(root.areas.length)]) : ""
  }

  // ---- the map ----
  Item {
    id: grid
    x: header.x
    y: header.y + header.height + Math.round(root.u * 4)
    width: header.width
    height: Math.max(0, footer.y - Math.round(root.u * 3) - y)

    readonly property int gap: Math.round(root.u * 2)
    readonly property var cols: Board.cellEdges(width, 12, gap)
    readonly property var rows: Board.cellEdges(height, 8, gap)

    Repeater {
      model: root.layout
      delegate: MapTile {
        required property var modelData
        x: grid.cols.starts[modelData.col - 1]
        y: grid.rows.starts[modelData.row - 1]
        width: grid.cols.ends[modelData.col + modelData.colSpan - 2] - x
        height: grid.rows.ends[modelData.row + modelData.rowSpan - 2] - y
        z: selected ? 1 : 0
        area: root.areaOf(modelData.id) || ({})
        size: modelData.size
        selected: modelData.id === root.selectedId
        ui: root.ui
        strings: root.strings
        nowMs: root.nowMs
        projectColor: root.projectColor
        onHovered: function(item, mouse) { if (hoverGate.moved(item, mouse)) root.selectedId = modelData.id }
        onClicked: { root.selectedId = modelData.id; root.activate() }
      }
    }
  }

  // ---- footer strip: LOG  12-15 Ingest …  12-14 …            4 in inbox · 64 Concepts · … ----
  Item {
    id: footer
    x: header.x
    y: hints.y - Math.round(root.u * 3) - height
    width: header.width
    height: Math.ceil(root.typeB * 0.95 * 1.5)

    readonly property int fontSize: Math.round(root.typeB * 0.85)
    FontMetrics { id: footMetrics; font.family: Style.font.family; font.pixelSize: footer.fontSize }

    // Log entries that fit whole beside the totals; the first one elides rather than vanish.
    readonly property var entries: {
      var log = root.detail && Array.isArray(root.detail.log) ? root.detail.log : []
      var room = width - totals.width - logLabel.implicitWidth - Math.round(root.u * 8)
      var gap = Math.round(root.u * 4)
      var out = []
      var used = 0
      for (var i = 0; i < log.length; i++) {
        var w = footMetrics.advanceWidth(String(log[i].date || "").slice(5)) + Math.round(root.u) + footMetrics.advanceWidth(String(log[i].title || ""))
        if (out.length > 0 && used + gap + w > room) break
        out.push({ date: String(log[i].date || "").slice(5), title: String(log[i].title || ""), w: Math.min(w, room) })
        used += (out.length > 1 ? gap : 0) + w
      }
      return out
    }

    PlainText {
      id: logLabel
      anchors.verticalCenter: parent.verticalCenter
      readonly property bool shown: footer.entries.length > 0
      visible: shown
      width: shown ? implicitWidth : 0
      text: root.strings ? root.strings.t("label.log") : ""
      color: root.ui.darkFg || "grey"
      font.pixelSize: Math.round(root.typeB * 0.72)
      font.capitalization: Font.AllUppercase
      font.letterSpacing: Math.round(root.typeB * 0.72) * 0.22
    }
    Row {
      x: logLabel.width + Math.round(root.u * 2.5)
      anchors.verticalCenter: parent.verticalCenter
      spacing: Math.round(root.u * 4)
      Repeater {
        model: footer.entries
        delegate: Row {
          required property var modelData
          spacing: Math.round(root.u)
          width: modelData.w
          PlainText {
            id: logDate
            text: modelData.date
            color: root.ui.darkFg || "grey"
            font.pixelSize: footer.fontSize
          }
          PlainText {
            width: Math.max(0, modelData.w - logDate.implicitWidth - Math.round(root.u))
            text: modelData.title
            color: root.ui.lightFg || "white"
            font.pixelSize: footer.fontSize
          }
        }
      }
    }

    Row {
      id: totals
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      spacing: Math.round(root.typeB * 1.25)
      Phrase {
        visible: root.detail && root.detail.inbox > 0
        template: root.strings && visible ? root.strings.tn("map.inbox", root.detail.inbox) : ""
        number: visible ? Commons.I18n.formatNumber(root.detail.inbox) : ""
        numberSize: footer.fontSize
        wordSize: footer.fontSize
        numberColor: root.ui.stale || "yellow"
        wordColor: root.ui.stale || "yellow"
      }
      Repeater {
        model: root.detail && Array.isArray(root.detail.totals) ? root.detail.totals : []
        delegate: Phrase {
          required property var modelData
          template: root.strings ? root.strings.t("map.total") : ""
          number: Commons.I18n.formatNumber(modelData.count)
          extra: String(modelData.type || "")
          numberSize: footer.fontSize
          wordSize: footer.fontSize
          numberColor: root.ui.brightFg || "white"
          wordColor: root.ui.darkFg || "grey"
        }
      }
    }
  }

  KeyHints {
    id: hints
    x: header.x
    y: root.height - Math.round(root.u * 4) - height
    ui: root.ui
    strings: root.strings
    size: Math.round(root.typeB * 0.85)
    room: header.width
    onHintClicked: function(action) { root.hintClicked(action) }
    hints: [
      { keys: "←→↑↓", word: "header.move", drop: 2 },
      { keys: "Tab", word: "header.next", action: "next", drop: 1 },
      { keys: "↵", word: "hint.openArea", action: "open" },
      { keys: ["space", "esc"], word: "hint.board", action: "back" }
    ]
  }
}
