import QtQuick

// A vertical list of rows of any height that scrolls when it overflows, used by the detail
// views. Moving the selection scrolls just enough to show the row (with the headings above
// it when it opens its section), at once: no animation, since the keys repeat (look.md
// section 8). Rows are never cut through the middle (look.md section 2): the viewport ends
// at the last row that is whole at the current scroll position.
// `model` items need `selectable` (false for headings); delegates size themselves and use
// `rowWidth`.
Item {
  id: root

  property var model: []
  property Component delegate: null
  property int selectedIndex: -1
  // Horizontal room on each side, so a selection mark can stand out of the text column.
  property int pad: 0
  property color barColor: "grey"
  readonly property real rowWidth: Math.max(0, root.width - 2 * root.pad)
  // How far the list is scrolled, in px (for checks).
  readonly property real scrollY: flick.contentY
  // The height of all rows, for a parent that shrinks to them.
  readonly property real contentHeight: rowColumn.height

  function ensureVisible() {
    var i = root.selectedIndex
    if (i < 0) return
    rowColumn.forceLayout()
    var item = rowsRepeater.itemAt(i)
    if (!item) return
    var top = item.y
    var k = i - 1
    while (k >= 0 && root.model[k] && !root.model[k].selectable) {
      var above = rowsRepeater.itemAt(k)
      if (above) top = above.y
      k--
    }
    if (k < 0) top = 0
    var bottom = item.y + item.height
    if (top < flick.contentY) {
      flick.contentY = top
    } else if (bottom > flick.contentY + root.height) {
      // Scroll down to the first row top that shows the row whole, so the top row is whole too.
      var want = bottom - root.height
      var to = top
      for (var r = 0; r < rowsRepeater.count; r++) {
        var it = rowsRepeater.itemAt(r)
        if (it && it.y >= want - 0.5) { to = Math.min(top, it.y); break }
      }
      flick.contentY = to
    }
    root.updateCut()
  }

  function updateCut() {
    var limit = flick.contentY + root.height
    if (rowColumn.height <= limit + 0.5) { viewport.height = root.height; return }
    var cut = 0
    for (var i = 0; i < rowsRepeater.count; i++) {
      var item = rowsRepeater.itemAt(i)
      if (!item) continue
      var bottom = item.y + item.height
      if (bottom > limit + 0.5) break
      cut = bottom
    }
    viewport.height = Math.max(0, cut - flick.contentY)
  }

  // Back to the top, for a list just opened.
  function toTop() {
    flick.contentY = 0
    root.updateCut()
  }

  onSelectedIndexChanged: Qt.callLater(root.ensureVisible)
  onHeightChanged: { Qt.callLater(root.ensureVisible); Qt.callLater(root.updateCut) }

  Item {
    id: viewport
    width: root.width
    height: root.height
    clip: true

    Flickable {
      id: flick
      width: root.width
      height: root.height
      contentWidth: width
      contentHeight: rowColumn.height
      boundsBehavior: Flickable.StopAtBounds
      flickableDirection: Flickable.VerticalFlick
      onContentYChanged: root.updateCut()

      Column {
        id: rowColumn
        x: root.pad
        width: root.rowWidth
        onPositioningComplete: { root.ensureVisible(); root.updateCut() }

        Repeater {
          id: rowsRepeater
          model: root.model
          delegate: root.delegate
        }
      }
    }
  }

  // A thin scroll bar on the right edge, only when the list overflows.
  Rectangle {
    visible: flick.contentHeight > root.height + 1
    x: root.width - 2
    y: flick.visibleArea.yPosition * root.height
    width: 2
    height: Math.max(12, flick.visibleArea.heightRatio * root.height)
    radius: 1
    color: root.barColor
  }
}
