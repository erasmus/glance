import QtQuick
import QtQuick.Effects
import qs.Commons
import qs.Ui

// A tile's surface as on the board (look.md sections 4 and 5): shadow, flat fill,
// 1 px border, or the window manager's active border when selected. The detail views'
// panels and the wiki map's tiles are drawn on it; content goes on top.
Item {
  id: root

  property var ui: ({})
  property color projectColor: "white"
  property bool selected: false
  property bool shadow: true

  readonly property real u: root.ui.u || 8

  RectangularShadow {
    visible: root.shadow
    anchors.fill: frame
    radius: frame.radius
    offset.y: Math.round(root.u * 2.5)
    blur: Math.round(root.u * 6)
    color: Qt.rgba(0, 0, 0, 0.45)
  }

  Rectangle {
    id: frame
    anchors.fill: parent
    radius: root.ui.radius || 0
    color: Qt.alpha(root.ui.darkBg || "black", 0.95)
    clip: true

  }

  Rectangle {
    anchors.fill: frame
    radius: frame.radius
    color: "transparent"
    visible: !root.selected
    border.width: 1
    border.color: Qt.alpha(root.ui.muted || "grey", 0.85)
  }

  // Focus looks like a focused window: the theme's active border, gradient and all.
  BorderSurface {
    visible: root.selected
    anchors.fill: frame
    radius: frame.radius
    color: "transparent"
    // Older Omarchy has no active-border helper: a plain line in the same colour.
    borderSpec: typeof Border.hyprlandActiveSpec === "function"
      ? Border.hyprlandActiveSpec(root.ui.selection || "white", 2) : Border.flat(root.ui.selection || "white", 2)
  }
}
