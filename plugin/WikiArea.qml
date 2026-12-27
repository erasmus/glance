import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Board.js" as Board
import "Detail.js" as Detail

// The wiki's detail view, level 2 (spec "Wiki detail, level 2: an area"): the area's
// description, then its pages as rows grouped by the map's bullet lead-ins, each with its
// label, one-line description and age. Holds its own selection; Glance.qml sends it the keys
// and runs the command it asks for.
Item {
  id: root

  property var detail: null
  property string areaId: ""
  property var ui: ({})
  property var strings: null
  property real nowMs: 0
  property color projectColor: "white"

  // What to say about the data, in the header (Glance.notice).
  property var notice: ({ text: "", tone: "" })
  signal hintClicked(string action)

  Accessible.role: Accessible.Pane
  Accessible.name: header.crumb

  // Enter on a page: the argument list that opens it (Detail.noteCommand).
  signal runCommand(var argv)

  readonly property real u: root.ui.u || 8
  readonly property real typeB: root.ui.B || 21
  readonly property var area: {
    var areas = root.detail && Array.isArray(root.detail.areas) ? root.detail.areas : []
    for (var i = 0; i < areas.length; i++) if (areas[i].id === root.areaId) return areas[i]
    return null
  }
  readonly property var rows: Detail.areaRows(root.area)
  readonly property int changed: root.area ? Math.max(0, Number(root.area.changedWeek) || 0) : 0
  readonly property real weekAgo: root.nowMs - 7 * 86400000

  readonly property var m: {
    var B = root.typeB
    var px = function(x) { return Math.round(B * x) }
    return {
      name: px(root.height >= 1300 ? 4.0 : 3.0), meta: px(0.85), label: px(0.72), row: px(1.1),
      small: px(0.9), status: px(1.05), dot: Math.max(4, px(0.3))
    }
  }

  property string selectedId: ""
  onRowsChanged: root.selectedId = Detail.rowMove(root.rows, root.selectedId, "stay")

  readonly property int selectedRow: {
    for (var i = 0; i < root.rows.length; i++) if (root.rows[i].id === root.selectedId) return i
    return -1
  }

  // The first page, for an area just opened.
  function reset() {
    hoverGate.reset()
    root.selectedId = Detail.rowMove(root.rows, "", "stay")
    pageList.toTop()
  }
  // dir: up, down.
  function move(dir) { hoverGate.reset(); root.selectedId = Detail.rowMove(root.rows, root.selectedId, dir) }

  // Measured against the panel, so only a pointer that really moved selects.
  PointerMoveGate { id: hoverGate; referenceItem: panel }

  function activate() {
    var r = root.selectedRow >= 0 ? root.rows[root.selectedRow] : null
    if (!r || r.kind !== "page" || !root.detail) return
    var argv = Detail.noteCommand(root.detail.slug, r.file)
    if (argv) root.runCommand(argv)
  }

  function t(key) { return root.strings ? root.strings.t(key) : "" }
  function age(iso) {
    var a = Board.ageText(iso, root.nowMs)
    if (!a.key || !root.strings) return ""
    if (a.key === "age.now") return root.strings.t("age.now")
    return root.strings.tn(a.key, a.n).arg(Commons.I18n.formatNumber(a.n))
  }
  function fresh(iso) {
    var t = typeof iso === "string" ? Date.parse(iso) : NaN
    return isFinite(t) && t >= root.weekAgo
  }

  FontMetrics { id: rowMetrics; font.family: Style.font.family; font.pixelSize: root.m.row; font.weight: Font.DemiBold }
  FontMetrics { id: smallMetrics; font.family: Style.font.family; font.pixelSize: root.m.small }
  // Labels share one column, as wide as the widest (up to 40% of the row), so the
  // descriptions start in a line.
  readonly property int labelW: {
    var size = rowMetrics.font.pixelSize
    var w = 0
    for (var i = 0; i < rows.length; i++) if (rows[i].kind === "page") w = Math.max(w, rowMetrics.advanceWidth(rows[i].label))
    return Math.min(Math.ceil(w) + 1, Math.round(pageList.rowWidth * 0.4))
  }
  readonly property int ageW: {
    var size = smallMetrics.font.pixelSize
    var w = smallMetrics.advanceWidth("00m")
    for (var i = 0; i < rows.length; i++) if (rows[i].kind === "page") w = Math.max(w, smallMetrics.advanceWidth(age(rows[i].modified)))
    return Math.ceil(w) + 1
  }

  ViewHeader {
    id: header
    x: Math.round(root.u * 8)
    y: Math.round(root.u * 6)
    width: root.width - 2 * x
    ui: root.ui
    strings: root.strings
    notice: root.notice
    crumb: root.detail && root.area && root.strings ? Detail.fillText(root.t("area.crumb"), [root.detail.name, root.area.name]) : ""
  }

  Frame {
    id: panel
    x: header.x
    y: header.y + header.height + Math.round(root.u * 4)
    width: header.width
    height: Math.max(0, hints.y - Math.round(root.u * 3) - y)
    ui: root.ui
    projectColor: root.projectColor

    MouseArea { anchors.fill: parent }
  }

  Item {
    id: content
    x: panel.x + Math.round(root.u * 7)
    y: panel.y + Math.round(root.u * 5)
    width: panel.width - 2 * Math.round(root.u * 7)
    height: panel.height - Math.round(root.u * 5) - Math.round(root.u * 3)

    Column {
      id: head
      width: parent.width
      spacing: Math.round(root.u * 0.25)

      // Section, and "● 2 this week".
      Row {
        height: Math.ceil(root.m.label * 1.6)
        spacing: Math.round(root.u * 2)
        PlainText {
          anchors.verticalCenter: parent.verticalCenter
          text: root.area ? String(root.area.section || "") : ""
          color: root.ui.darkFg || "grey"
          font.pixelSize: root.m.label
          font.capitalization: Font.AllUppercase
          font.letterSpacing: root.m.label * 0.22
        }
        Row {
          visible: root.changed > 0
          anchors.verticalCenter: parent.verticalCenter
          spacing: Math.round(root.u * 0.75)
          Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: root.m.dot; height: root.m.dot; radius: root.m.dot / 2
            color: root.projectColor
          }
          PlainText {
            anchors.verticalCenter: parent.verticalCenter
            text: root.strings ? root.strings.tn("map.changed", root.changed).arg(Commons.I18n.formatNumber(root.changed)) : ""
            color: root.ui.darkFg || "grey"
            font.pixelSize: root.m.label
          }
        }
      }

      Item {
        width: parent.width
        height: name.height
        PlainText {
          id: name
          width: Math.max(0, parent.width - count.width - Math.round(root.u * 4))
          text: root.area ? String(root.area.name || "") : ""
          color: root.ui.brightFg || "white"
          font.pixelSize: root.m.name
          font.weight: Font.ExtraBold
          font.letterSpacing: -root.m.name * 0.03
        }
        Phrase {
          id: count
          anchors.right: parent.right
          anchors.baseline: name.baseline
          readonly property int n: root.area ? root.area.pages.length : 0
          template: root.strings ? root.strings.tn("map.pages", n) : ""
          number: Commons.I18n.formatNumber(n)
          numberSize: Math.round(root.typeB * 1.45)
          wordSize: Math.round(root.typeB * 0.85)
          numberColor: root.ui.brightFg || "white"
          wordColor: root.ui.darkFg || "grey"
        }
      }

      PlainText {
        visible: text !== ""
        width: Math.min(parent.width, Math.round(root.typeB * 60))
        topPadding: Math.round(root.u * 0.5)
        text: root.area ? String(root.area.description || "") : ""
        wrapMode: Text.Wrap
        maximumLineCount: 3
        color: root.ui.lightFg || "white"
        font.pixelSize: root.m.status
      }
    }

    Rectangle {
      id: rule
      y: head.height + Math.round(root.u * 3)
      width: parent.width
      height: 1
      color: root.ui.hairline || "grey"
    }

    ScrollList {
      id: pageList
      x: -pad
      y: rule.y + 1 + Math.round(root.u * 2)
      width: parent.width + 2 * pad
      height: Math.max(0, parent.height - y)
      pad: Math.round(root.u * 1.25)
      model: root.rows
      selectedIndex: root.selectedRow
      barColor: Qt.alpha(root.ui.muted || "grey", 0.9)

      delegate: Component {
        Item {
          id: row
          required property var modelData
          required property int index
          readonly property var r: modelData
          readonly property bool group: r.kind === "group"
          readonly property bool chosen: index === root.selectedRow
          readonly property bool isFresh: !group && root.fresh(r.modified)
          readonly property bool nextIsPage: index + 1 < root.rows.length && root.rows[index + 1].kind === "page"
          readonly property int rowH: Math.ceil(root.m.row * 1.4) + Math.round(root.u * 2)

          width: pageList.rowWidth
          height: group ? (index > 0 ? Math.round(root.u * 3) : 0) + (r.name !== "" ? Math.ceil(root.m.label * 1.4) + Math.round(root.u * 0.75) : 0)
            : rowH

          Rectangle {
            visible: row.chosen
            x: -pageList.pad
            width: parent.width + 2 * pageList.pad
            height: parent.height - (row.nextIsPage ? 1 : 0)
            radius: root.ui.chipRadius || 0
            color: Qt.alpha(root.ui.selection || "white", 0.14)
            border.width: 1
            border.color: root.ui.selection || "white"
          }

          // ---- group header: the bullet's lead-in ----
          PlainText {
            visible: row.group && row.r.name !== ""
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Math.round(root.u * 0.75)
            text: visible ? String(row.r.name) : ""
            color: root.ui.darkFg || "grey"
            font.pixelSize: root.m.label
            font.capitalization: Font.AllUppercase
            font.letterSpacing: root.m.label * 0.22
          }

          // ---- page: ● label   description …… age ----
          Rectangle {
            visible: row.isFresh
            x: -Math.round(root.u * 0.25) - width
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(3, Math.round(root.m.dot * 0.75)); height: width; radius: width / 2
            color: root.projectColor
          }
          PlainText {
            id: label
            visible: !row.group
            x: Math.round(root.u * 0.75)
            anchors.verticalCenter: parent.verticalCenter
            width: root.labelW
            text: visible ? String(row.r.label || "") : ""
            color: root.ui.brightFg || "white"
            font.pixelSize: root.m.row
            font.weight: Font.DemiBold
          }
          PlainText {
            visible: !row.group
            x: label.x + label.width + Math.round(root.u * 4)
            anchors.baseline: label.baseline
            width: Math.max(0, ageText.x - Math.round(root.u * 3) - x)
            text: visible ? String(row.r.description || "") : ""
            color: root.ui.lightFg || "white"
            font.pixelSize: root.m.status
          }
          PlainText {
            id: ageText
            visible: !row.group
            anchors.right: parent.right
            anchors.baseline: label.baseline
            width: root.ageW
            horizontalAlignment: Text.AlignRight
            text: visible ? root.age(row.r.modified) : ""
            color: root.ui.darkFg || "grey"
            font.pixelSize: root.m.small
          }
          Rectangle {
            visible: !row.group && row.nextIsPage && !row.chosen
            anchors.bottom: parent.bottom
            width: parent.width
            height: 1
            color: root.ui.hairline || "grey"
          }

          Accessible.role: row.group ? Accessible.Heading : Accessible.ListItem
          Accessible.name: row.group ? String(row.r.name) : String(row.r.label || "")
          Accessible.description: row.group ? "" : [row.r.description, root.age(row.r.modified)].filter(Boolean).join(", ")
          Accessible.focusable: !row.group
          Accessible.focused: row.chosen

          MouseArea {
            id: pointer
            anchors.fill: parent
            enabled: !row.group
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onPositionChanged: function(mouse) { if (hoverGate.moved(pointer, mouse)) root.selectedId = row.r.id }
            onClicked: { root.selectedId = row.r.id; root.activate() }
          }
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
      { keys: "↑↓", word: "header.move", drop: 2 },
      { keys: "Tab", word: "header.next", action: "next", drop: 1 },
      { keys: "↵", word: "hint.openNote", action: "open" },
      { keys: "space", word: "hint.board", action: "board", drop: 3 },
      { keys: "esc", word: "hint.map", action: "back" }
    ]
  }
}
