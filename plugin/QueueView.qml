import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Board.js" as Board
import "Detail.js" as Detail

// Everything that waits for the owner, across projects (look.md section 3): questions to
// decide, then things to try or do, and beside them each project's latest work. Holds the
// selected row; BoardView passes the project it belongs to on.
Item {
  id: root

  property var projects: []
  property var ui: ({})
  property var m: ({})
  property var strings: null
  property real nowMs: 0
  // rank -> colour
  property var colorOf: function(rank) { return "white" }

  signal rowSelected(string slug)
  signal rowClicked()

  readonly property real u: root.ui.u || 8
  readonly property int pad: Math.round(root.u * 1.25)
  readonly property int padX: Math.round(root.u * 3.75)
  readonly property int padY: Math.round(root.u * 2.5)
  readonly property int rowH: Math.ceil((root.m.body || 12) * 1.4) + Math.round(root.u * 2)

  readonly property var rows: Board.queueRows(root.projects)
  property string selectedId: ""
  readonly property int selectedRow: Detail.indexOfId(root.rows, root.selectedId)
  property int lastRow: -1

  function t(key) { return root.strings ? root.strings.t(key) : "" }
  function age(iso) {
    var a = Board.ageText(iso, root.nowMs)
    if (!a.key || !root.strings) return ""
    if (a.key === "age.now") return root.strings.t("age.now")
    return root.strings.tn(a.key, a.n).arg(Commons.I18n.formatNumber(a.n))
  }

  function selectAt(i) {
    if (i < 0 || i >= root.rows.length) { root.selectedId = ""; return }
    root.selectedId = root.rows[i].id
    root.lastRow = i
    root.rowSelected(root.rows[i].slug)
  }
  // Fresh data: the same item, else the one now nearest its place.
  onRowsChanged: {
    var at = Detail.indexOfId(root.rows, root.selectedId)
    root.selectAt(at >= 0 ? at : Detail.nearest(root.rows, root.lastRow))
  }

  function move(dir) { root.selectAt(Detail.indexOfId(root.rows, Detail.rowMove(root.rows, root.selectedId, dir))) }
  function focusProject(slug) {
    for (var i = 0; i < root.rows.length; i++) if (root.rows[i].slug === slug) { root.selectAt(i); return }
    root.selectAt(Detail.nearest(root.rows, 0))
  }
  function resetHover() { hoverGate.reset() }

  PointerMoveGate { id: hoverGate; referenceItem: root }

  // ---- the queue ----
  Frame {
    id: left
    width: root.width - right.width - Math.round(root.u * 3)
    height: Math.min(root.height, scroller.contentHeight + 2 * root.padY)
    visible: root.rows.length > 0
    ui: root.ui
    MouseArea { anchors.fill: parent }
  }
  ScrollList {
    id: scroller
    x: root.padX - root.pad
    y: root.padY
    width: left.width - 2 * x
    height: Math.max(0, root.height - 2 * root.padY)
    model: root.rows
    selectedIndex: root.selectedRow
    pad: root.pad
    barColor: Qt.alpha(root.ui.muted || "grey", 0.9)

    delegate: Component {
      Item {
        id: row
        required property var modelData
        required property int index
        readonly property bool heading: modelData.kind === "heading"
        readonly property bool chosen: index === root.selectedRow
        readonly property var project: heading ? null : root.projects[modelData.rank]

        width: scroller.rowWidth
        height: heading ? root.m.labelH + (index > 0 ? Math.round(root.u * 2.5) : 0) : root.rowH

        Row {
          visible: row.heading
          anchors.bottom: parent.bottom
          height: root.m.labelH
          spacing: Math.round(root.u * 1.25)
          PlainText {
            text: !row.heading ? "" : root.t("label." + row.modelData.key)
            color: root.ui.darkFg || "grey"
            font.pixelSize: root.m.label
            font.capitalization: Font.AllUppercase
            font.letterSpacing: root.m.label * 0.22
          }
          PlainText {
            text: !row.heading ? "" : Commons.I18n.formatNumber(row.modelData.count)
            color: root.ui.brightFg || "white"
            font.pixelSize: root.m.label
            font.weight: Font.Bold
          }
        }

        Rectangle {
          visible: !row.heading && !row.chosen && index + 1 < root.rows.length && root.rows[index + 1].kind !== "heading"
          anchors.bottom: parent.bottom
          width: parent.width
          height: 1
          color: root.ui.hairline || "grey"
        }
        Rectangle {
          visible: row.chosen
          x: -root.pad
          width: parent.width + 2 * root.pad
          height: parent.height - 1
          radius: root.ui.chipRadius || 0
          color: Qt.alpha(root.ui.selection || "white", 0.14)
          border.width: 1
          border.color: root.ui.selection || "white"
        }
        WaitingText {
          id: words
          visible: !!row.project
          width: (chip.visible ? chip.x : who.x) - Math.round(root.u * 2)
          height: parent.height
          item: row.project ? row.modelData : null
          ui: root.ui
          strings: root.strings
          size: root.m.body
        }
        Chip {
          id: chip
          visible: row.chosen
          x: who.x - width - Math.round(root.u * 1.75)
          anchors.verticalCenter: parent.verticalCenter
          label: root.t("chip.details")
          color: root.ui.selection || "white"
          ui: root.ui
          size: root.m.label
        }
        Row {
          id: who
          visible: !!row.project
          x: parent.width - width
          width: Math.round((root.m.body || 12) * 9.5)
          anchors.verticalCenter: parent.verticalCenter
          spacing: root.u
          PlainText {
            id: rankText
            anchors.verticalCenter: parent.verticalCenter
            text: !row.project ? "" : "0" + (row.modelData.rank + 1)
            color: !row.project ? "white" : root.colorOf(row.modelData.rank)
            font.pixelSize: root.m.label
            font.weight: Font.Bold
            font.letterSpacing: root.m.label * 0.22
          }
          PlainText {
            anchors.verticalCenter: parent.verticalCenter
            width: who.width - rankText.width - who.spacing
            text: row.project ? row.project.name : ""
            color: root.ui.darkFg || "grey"
            font.pixelSize: root.m.body
          }
        }

        Accessible.role: row.heading ? Accessible.Heading : Accessible.ListItem
        Accessible.name: row.heading ? root.t("label." + row.modelData.key) : words.words + ", " + (row.project ? row.project.name : "")
        Accessible.focusable: !row.heading
        Accessible.focused: row.chosen
        Accessible.onPressAction: if (!row.heading) { root.selectAt(row.index); root.rowClicked() }

        MouseArea {
          id: pointer
          anchors.fill: parent
          enabled: !row.heading
          hoverEnabled: true
          cursorShape: Qt.PointingHandCursor
          onPositionChanged: function(mouse) { if (hoverGate.moved(pointer, mouse)) root.selectAt(row.index) }
          onClicked: { root.selectAt(row.index); root.rowClicked() }
        }
      }
    }
  }
  PlainText {
    visible: root.rows.length === 0
    width: left.width
    y: Math.round(root.u * 6)
    horizontalAlignment: Text.AlignHCenter
    text: root.t("queue.empty")
    color: root.ui.brightFg || "white"
    font.pixelSize: Math.round((root.m.body || 12) * 1.3)
  }

  // ---- latest work, project by project ----
  Frame {
    id: right
    anchors.right: parent.right
    width: Math.round(root.width * 0.29)
    height: Math.min(root.height, latestColumn.height + 2 * root.padY)
    ui: root.ui
    MouseArea { anchors.fill: parent }

    Column {
      id: latestColumn
      x: root.padX
      y: root.padY
      width: right.width - 2 * root.padX
      PlainText {
        height: root.m.labelH
        text: root.t("label.latestWork")
        color: root.ui.darkFg || "grey"
        font.pixelSize: root.m.label
        font.capitalization: Font.AllUppercase
        font.letterSpacing: root.m.label * 0.22
      }
      Repeater {
        // Whole entries only, on a screen too low for all.
        model: Math.min(root.projects.length, Math.max(0, Math.floor((root.height - 2 * root.padY - root.m.labelH) / root.latestH)))
        delegate: Item {
          id: entry
          required property int index
          // Read from the list itself: a model hands out converted copies Board.js cannot read.
          readonly property var project: root.projects[index] || ({})
          readonly property var latest: Board.latest(project)
          width: latestColumn.width
          height: root.latestH

          PlainText {
            id: entryRank
            y: Math.round(root.u * 1.1)
            height: root.m.slimLineH
            verticalAlignment: Text.AlignVCenter
            text: "0" + (entry.index + 1)
            color: root.colorOf(entry.index)
            font.pixelSize: root.m.label
            font.weight: Font.Bold
            font.letterSpacing: root.m.label * 0.22
          }
          PlainText {
            x: entryRank.width + root.u
            y: entryRank.y
            width: entryAge.x - x - root.u
            height: root.m.slimLineH
            verticalAlignment: Text.AlignVCenter
            text: entry.project.name || ""
            color: root.ui.darkFg || "grey"
            font.pixelSize: root.m.small
          }
          PlainText {
            id: entryAge
            anchors.right: parent.right
            y: entryRank.y
            height: root.m.slimLineH
            verticalAlignment: Text.AlignVCenter
            text: root.age(entry.latest.when)
            color: root.ui.darkFg || "grey"
            font.pixelSize: root.m.small
          }
          PlainText {
            y: entryRank.y + root.m.slimLineH
            width: parent.width
            height: root.m.slimLineH
            verticalAlignment: Text.AlignVCenter
            text: entry.latest.title !== "" ? entry.latest.title : root.t("latest.none")
            color: entry.latest.title !== "" ? (root.ui.lightFg || "white") : (root.ui.darkFg || "grey")
            font.pixelSize: root.m.small
          }
          Rectangle {
            visible: entry.index < root.projects.length - 1
            anchors.bottom: parent.bottom
            width: parent.width
            height: 1
            color: root.ui.hairline || "grey"
          }
        }
      }
    }
  }
  readonly property int latestH: 2 * (root.m.slimLineH || 12) + Math.round(root.u * 2.2)
}
