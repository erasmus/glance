import QtQuick
import qs.Commons
import qs.Commons as Commons
import "Board.js" as Board
import "Detail.js" as Detail

// One research area on the wiki map: its section as a quiet label and a mark when something
// changed this week, the name with its page count, then as many page labels as fit whole,
// most recently changed first. Content is fitted to the tile's real size (its spans), so
// the smallest tiles show the name and count only.
Item {
  id: root

  property var area: ({})
  // The weight class from Detail.mapLayout ("l", "m", "s"), for emphasis only.
  property string size: "s"
  property bool selected: false
  property var ui: ({})
  property var strings: null
  property real nowMs: 0
  property color projectColor: "white"

  signal clicked()
  signal hovered(var item, var mouse)

  Accessible.role: Accessible.Button
  Accessible.name: String(root.area.name || "")
  Accessible.description: root.changed > 0 ? root.countFull + ", " + root.changedFull : root.countFull
  Accessible.focusable: true
  Accessible.focused: root.selected
  Accessible.onPressAction: root.clicked()

  readonly property real u: root.ui.u || 8
  readonly property real typeB: root.ui.B || 21
  readonly property var m: {
    var B = root.typeB
    var px = function(x) { return Math.round(B * x) }
    return {
      name: px(root.size === "l" ? 1.9 : root.size === "m" ? 1.45 : 1.15),
      label: px(0.72), count: px(0.85), page: px(0.95), dot: Math.max(4, px(0.3)),
      padX: Math.round(root.u * (root.size === "l" ? 3 : 2.5)), padY: Math.round(root.u * 2)
    }
  }

  readonly property int kickerH: Math.ceil(m.label * 1.6)
  readonly property int nameH: Math.ceil(m.name * 1.3)
  readonly property int pageH: Math.ceil(m.page * 1.5)
  readonly property int innerH: Math.max(0, root.height - 2 * m.padY)
  readonly property bool showKicker: innerH >= kickerH + Math.round(u * 0.5) + nameH
  readonly property int headBottom: showKicker ? kickerH + Math.round(u * 0.5) + nameH : nameH
  readonly property int pageRoom: innerH - headBottom - Math.round(u * 1.25)
  readonly property var pages: Detail.recentPages(root.area)
  readonly property int pageCount: Math.max(0, Math.min(pages.length, Math.floor(pageRoom / pageH)))
  readonly property real weekAgo: root.nowMs - 7 * 86400000
  readonly property int changed: Math.max(0, Number(root.area.changedWeek) || 0)

  readonly property int pageTotal: root.area.pages ? root.area.pages.length : 0
  readonly property string countFull: root.strings ? root.strings.tn("map.pages", root.pageTotal).arg(Commons.I18n.formatNumber(root.pageTotal)) : ""
  readonly property string changedFull: root.strings ? root.strings.tn("map.changed", root.changed).arg(Commons.I18n.formatNumber(root.changed)) : ""
  TextMetrics { id: countMetrics; font.family: Style.font.family; font.pixelSize: root.m.count; font.weight: Font.Bold; text: root.countFull }
  TextMetrics { id: changedMetrics; font.family: Style.font.family; font.pixelSize: root.m.label; text: root.changedFull }
  // Narrow tiles drop the words "pages" and "this week" before the name or section elides.
  readonly property bool countWords: name.implicitWidth + Math.round(u * 2) + countMetrics.advanceWidth + 2 <= content.width
  readonly property bool changedWords: section.implicitWidth + Math.round(u * 2) + m.dot + Math.round(u * 0.75)
    + changedMetrics.advanceWidth + 2 <= content.width

  function changedRecently(p) {
    var t = p && typeof p.modified === "string" ? Date.parse(p.modified) : NaN
    return isFinite(t) && t >= root.weekAgo
  }

  Frame {
    anchors.fill: parent
    ui: root.ui
    projectColor: root.projectColor
    selected: root.selected
    shadow: false
  }

  Item {
    id: content
    x: root.m.padX
    y: root.showKicker ? root.m.padY : Math.round((root.height - root.nameH) / 2)
    width: root.width - 2 * root.m.padX
    height: root.innerH
    clip: true

    // ---- kicker: section, and "● 2 this week" on the right ----
    Item {
      visible: root.showKicker
      width: parent.width
      height: root.kickerH

      Row {
        id: changedMark
        visible: root.changed > 0
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: Math.round(root.u * 0.75)
        Rectangle {
          anchors.verticalCenter: parent.verticalCenter
          width: root.m.dot; height: root.m.dot; radius: root.m.dot / 2
          color: root.projectColor
        }
        PlainText {
          anchors.verticalCenter: parent.verticalCenter
          text: root.changedWords ? root.changedFull : Commons.I18n.formatNumber(root.changed)
          color: root.ui.darkFg || "grey"
          font.pixelSize: root.m.label
        }
      }
      PlainText {
        id: section
        anchors.verticalCenter: parent.verticalCenter
        width: Math.max(0, (changedMark.visible ? changedMark.x - Math.round(root.u * 2) : parent.width))
        text: String(root.area.section || "")
        color: root.ui.darkFg || "grey"
        font.pixelSize: root.m.label
        font.capitalization: Font.AllUppercase
        font.letterSpacing: root.m.label * 0.22
      }
    }

    // ---- name …… 30 pages ----
    Item {
      id: head
      y: root.showKicker ? root.kickerH + Math.round(root.u * 0.5) : 0
      width: parent.width
      height: root.nameH

      Phrase {
        id: count
        anchors.right: parent.right
        anchors.baseline: name.baseline
        // Tight tiles keep the number and drop the word.
        template: !root.strings ? "" : root.countWords ? root.strings.tn("map.pages", root.pageTotal) : "%1"
        number: Commons.I18n.formatNumber(root.pageTotal)
        numberSize: root.m.count
        wordSize: root.m.count
        numberColor: root.ui.brightFg || "white"
        wordColor: root.ui.darkFg || "grey"
        numberWeight: Font.Bold
      }
      // Without the kicker the change mark follows the name.
      Rectangle {
        id: dot
        readonly property bool shown: !root.showKicker && root.changed > 0
        visible: shown
        x: Math.min(name.implicitWidth, name.width) + Math.round(root.u * 1.25)
        anchors.verticalCenter: name.verticalCenter
        width: shown ? root.m.dot : 0; height: root.m.dot; radius: root.m.dot / 2
        color: root.projectColor
      }
      PlainText {
        id: name
        anchors.verticalCenter: parent.verticalCenter
        width: Math.max(0, count.x - Math.round(root.u * 2) - (dot.shown ? root.m.dot + Math.round(root.u * 1.25) : 0))
        text: String(root.area.name || "")
        color: root.ui.brightFg || "white"
        font.pixelSize: root.m.name
        font.weight: Font.ExtraBold
        font.letterSpacing: -root.m.name * 0.02
      }
    }

    // ---- page labels, most recent first ----
    Column {
      y: head.y + head.height + Math.round(root.u * 1.25)
      width: parent.width
      Repeater {
        model: root.pages.slice(0, Math.min(6, root.pageCount))
        delegate: Item {
          required property var modelData
          readonly property bool fresh: root.changedRecently(modelData)
          width: parent.width
          height: root.pageH
          Rectangle {
            visible: parent.fresh
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(3, Math.round(root.m.dot * 0.75)); height: width; radius: width / 2
            color: root.projectColor
          }
          PlainText {
            x: Math.round(root.u * 1.75)
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - x
            text: String(modelData.label || "")
            color: parent.fresh ? (root.ui.lightFg || "white") : (root.ui.darkFg || "grey")
            font.pixelSize: root.m.page
          }
        }
      }
    }
  }

  MouseArea {
    id: pointer
    anchors.fill: parent
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onPositionChanged: function(mouse) { root.hovered(pointer, mouse) }
    onClicked: root.clicked()
  }
}
