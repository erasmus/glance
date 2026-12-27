import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Board.js" as Board

// The board as drawn: header, then the boxes or the queue, key hints, empty state
// (design/look.md). All in one centred frame, which the code view shares.
// Holds no data of its own beyond what animates: Glance.qml feeds it.
Item {
  id: view

  property var projects: []
  property var themeColors: ({})
  property int selectedIndex: 0
  property var strings: null
  property real nowMs: 0
  property bool gathering: false
  // The collector's window_days, for the empty state.
  property int windowDays: 14
  // What to say about the data: {text, tone} (Glance.notice), text "" for nothing.
  property var notice: ({ text: "", tone: "" })
  // The last collect failed, and how: for the empty state.
  property string error: ""
  property int hiddenCount: 0
  // False while the overlay's surface is not yet on screen; entrances wait for it.
  property bool revealed: true
  // The header and empty state fade with the scrim when the overlay opens.
  property real chrome: 1

  // "boxes" or "queue".
  property string mode: "boxes"

  signal modeAsked(string mode)
  // The queue's selection moved to a row of this project.
  signal queueSelected(string slug)
  signal tileHovered(int index)
  signal tileClicked(int index)
  signal tileDetail(int index)
  signal hintClicked(string action)

  Accessible.role: Accessible.Pane
  Accessible.name: view.strings ? view.strings.t("header.brand") : ""

  // ---- units and colours (look.md sections 0 and 4) ----
  readonly property real u: Style.space(8)
  // The frame needs about 1000 px of height; type shrinks only on screens lower than that.
  readonly property real typeB: Math.round(Style.font.body * 1.25 * Board.typeScale(view.height * 1.44))

  function named(key, fallback) {
    var v = view.themeColors[key]
    return typeof v === "string" && v !== "" ? v : String(fallback)
  }

  // Many themes make the dim text colour too faint to read: it is lifted to WCAG's 4.5:1 on
  // both surfaces it is drawn on.
  readonly property string dimFg: {
    var light = view.named("light_foreground", Commons.Color.foreground)
    var out = view.named("dark_foreground", Commons.Color.muted)
    out = Board.readable(out, light, view.named("dark_background", Commons.Color.background), 4.5)
    return Board.readable(out, light, view.named("darker_background", Commons.Color.background), 4.5)
  }

  readonly property var ui: view.uiFor(view.typeB)
  // The wiki's map and areas fill the screen, in larger type.
  readonly property var wideUi: view.uiFor(Math.round(Style.font.body * 1.75 * Board.typeScale(view.height)))

  function uiFor(typeB) { return {
    u: view.u,
    B: typeB,
    radius: Math.min(Style.cornerRadius, 6),
    chipRadius: Math.min(Style.cornerRadius, 6) / 2,
    brightFg: view.named("bright_foreground", Commons.Color.foreground),
    lightFg: view.named("light_foreground", Commons.Color.foreground),
    darkFg: view.dimFg,
    darkBg: view.named("dark_background", Commons.Color.background),
    darkerBg: view.named("darker_background", Commons.Color.background),
    muted: view.named("muted", Commons.Color.muted),
    hairline: Qt.alpha(view.named("muted", Commons.Color.muted), 0.40),
    accent: view.named("accent", Commons.Color.accent),
    stale: view.named("yellow", Commons.Color.warning),
    danger: view.named("red", Commons.Color.urgent),
    green: view.named("green", Commons.Color.foreground),
    questionMark: view.named("bright_magenta", Commons.Color.accent),
    selection: view.named("selection_ring", Commons.Color.accent)
  } }

  readonly property var colorNames: Board.projectColors(view.projects, view.themeColors)

  function projectColor(index) {
    var name = view.colorNames[index] || ""
    return name !== "" ? view.named(name, Commons.Color.accent) : String(Commons.Color.accent)
  }

  // ---- frame and boxes (look.md section 1) ----
  readonly property int count: Math.min(Board.MAX_PROJECTS, view.projects.length)
  readonly property int waitingCount: Board.waitingTotal(view.projects)

  // Sizes and heights of what a box holds, in px.
  readonly property var m: {
    var B = view.typeB
    var u = view.u
    var px = function(x) { return Math.round(B * x) }
    var out = {
      body: px(1), small: px(0.93), label: px(0.77), name: px(2.27), slimName: px(1.47),
      kickH: Math.ceil(B * 1.4), nameH: Math.ceil(B * 2.8), slimNameH: Math.ceil(B * 1.95),
      labelH: Math.ceil(B * 1.1) + Math.round(u * 0.6), gap: Math.round(u * 1.75),
      lineH: Math.ceil(B * 1.5), itemH: Math.ceil(B * 1.72), slimLineH: Math.ceil(B * 1.45)
    }
    // Everything but the waiting lines; one line is always kept for "+N more".
    out.largeBase = Math.round(u * 2.5) + out.kickH + out.nameH + 2 * (out.gap + out.labelH) + out.lineH + out.itemH + Math.round(u * 2)
    out.slimH = Math.round(u * 1.75) + out.kickH + out.slimNameH + Math.round(u * 0.5) + 2 * out.slimLineH + Math.round(u * 1.75)
    return out
  }

  readonly property int boxGap: Math.round(view.u * 3)
  readonly property int headerGap: Math.round(view.u * 2.75)
  readonly property int maxFrameH: Math.round(view.height * 0.92)
  readonly property int chromeH: header.height + hints.height + 2 * view.headerGap
  // On a low screen fewer boxes are large, so that none is cut off.
  readonly property int largeCount: Board.largeBoxes(view.count, view.maxFrameH - view.chromeH, m.largeBase + m.itemH, m.slimH, view.boxGap)
  readonly property int boxLines: Board.boxItems(view.count, view.maxFrameH - view.chromeH, m.largeBase, m.itemH, m.slimH, view.boxGap, view.largeCount)
  readonly property int frameW: Math.min(Math.round(view.u * 185), Math.round(view.width * 0.92))
  readonly property var layout: Board.boxLayout(view.count, view.frameW, m.largeBase + m.itemH * view.boxLines, m.slimH, view.boxGap, view.largeCount)
  readonly property var rects: view.layout.rects
  // One frame for the boxes, the queue and the code view, so nothing jumps between them.
  readonly property rect frame: {
    var h = Math.min(view.maxFrameH, Math.max(Math.round(view.u * 100), view.chromeH + view.layout.height))
    return Qt.rect(Math.round((view.width - view.frameW) / 2), Math.round((view.height - h) / 2), view.frameW, h)
  }

  function rankOf(slug) {
    for (var i = 0; i < view.projects.length; i++) if (view.projects[i].slug === slug) return i
    return -1
  }

  // Tiles live in a ListModel keyed by slug, so a tile survives a re-rank and
  // can move to its new slot instead of being rebuilt.
  ListModel { id: tileModel }
  property bool entering: true

  function syncTiles() {
    // view.count may not have caught up with projects yet in this handler.
    var count = Math.min(Board.MAX_PROJECTS, view.projects.length)
    var wanted = Board.slugSet(view.projects, count)
    for (var j = tileModel.count - 1; j >= 0; j--) {
      var slug = tileModel.get(j).slug
      if (!wanted[slug] && !tileModel.get(j).leaving) tileModel.setProperty(j, "leaving", true)
      else if (wanted[slug] && tileModel.get(j).leaving) tileModel.setProperty(j, "leaving", false)
    }
    for (var k = 0; k < count; k++) {
      var s = view.projects[k].slug
      var found = false
      for (var n = 0; n < tileModel.count; n++) if (tileModel.get(n).slug === s) { found = true; break }
      if (!found) tileModel.append({ slug: s, leaving: false })
    }
    if (tileModel.count > 0) Qt.callLater(function() { view.entering = false })
  }

  function dropTile(slug) {
    for (var j = 0; j < tileModel.count; j++) {
      if (tileModel.get(j).slug === slug && tileModel.get(j).leaving) { tileModel.remove(j); return }
    }
  }

  // Called by Glance on open: the next tiles to appear make the opening entrance.
  function reset() {
    tileModel.clear()
    view.entering = true
  }

  onProjectsChanged: syncTiles()

  // ---- header (look.md section 10) ----
  Item {
    id: header
    opacity: view.chrome
    x: view.frame.x
    y: view.frame.y
    width: view.frame.width
    height: Math.ceil(view.typeB * 1.33 * 1.4)

    PlainText {
      id: brand
      anchors.verticalCenter: parent.verticalCenter
      text: view.strings ? view.strings.t("header.brand") : ""
      color: view.ui.brightFg
      font.pixelSize: Math.round(view.typeB * 1.33)
      font.capitalization: Font.AllUppercase
      font.letterSpacing: Math.round(view.typeB * 1.33) * 0.34
    }
    // A notice stands in for the subtitle while there is one, so nothing else moves.
    NoticeText {
      x: subtitle.x
      anchors.baseline: brand.baseline
      width: Math.max(0, modes.x - Math.round(view.u * 3) - x)
      notice: view.notice
      ui: view.ui
      font.pixelSize: Math.round(view.typeB * 0.85)
    }
    Row {
      id: subtitle
      x: brand.x + brand.implicitWidth + Math.round(view.u * 2)
      y: brand.y + brand.baselineOffset - waitingWords.baselineOffset
      visible: view.count > 0 && view.notice.text === "" && x + implicitWidth <= modes.x
      spacing: Math.round(view.typeB * 0.55)
      Phrase {
        id: waitingWords
        template: view.strings ? view.strings.tn("header.waiting", view.waitingCount) : ""
        number: Commons.I18n.formatNumber(view.waitingCount)
        numberSize: view.m.small
        wordSize: view.m.small
        numberColor: view.ui.brightFg
        wordColor: view.ui.darkFg
      }
      Phrase {
        template: view.strings ? view.strings.tn("header.projects", view.count) : ""
        number: Commons.I18n.formatNumber(view.count)
        numberSize: view.m.small
        wordSize: view.m.small
        numberColor: view.ui.darkFg
        wordColor: view.ui.darkFg
        numberWeight: Font.Normal
      }
    }

    // The switch between boxes and queue; the one shown is underlined.
    Row {
      id: modes
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      visible: view.count > 0
      spacing: Math.round(view.u * 1.5)
      Repeater {
        model: ["boxes", "queue"]
        delegate: Item {
          id: modeItem
          required property string modelData
          readonly property bool current: view.mode === modelData
          width: modeText.implicitWidth + Math.round(view.u * 1.5)
          height: modeText.implicitHeight + Math.round(view.u * 0.5)
          Accessible.role: Accessible.RadioButton
          Accessible.name: modeText.text
          Accessible.checked: current
          Accessible.onPressAction: view.modeAsked(modelData)
          PlainText {
            id: modeText
            anchors.horizontalCenter: parent.horizontalCenter
            text: view.strings ? view.strings.t("header." + modeItem.modelData) : ""
            color: modeItem.current ? view.ui.brightFg : modePointer.containsMouse ? view.ui.lightFg : view.ui.darkFg
            font.pixelSize: view.m.small
          }
          Rectangle {
            visible: modeItem.current
            anchors.bottom: parent.bottom
            width: parent.width
            height: 1
            color: view.ui.selection
          }
          MouseArea {
            id: modePointer
            anchors.fill: parent
            anchors.margins: -Math.round(view.u * 0.5)
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: view.modeAsked(modeItem.modelData)
          }
        }
      }
    }
  }

  KeyHints {
    id: hints
    opacity: view.chrome
    x: view.frame.x
    // Right under the boxes; the queue uses the whole frame.
    y: area.y + (view.mode === "queue" || view.count === 0 ? area.height : Math.min(area.height, view.layout.height)) + view.headerGap
    ui: view.ui
    strings: view.strings
    size: Math.round(view.typeB * 0.87)
    room: view.frameW
    onHintClicked: function(action) { view.hintClicked(action) }
    hints: view.count === 0 ? [{ keys: "s", word: "header.setup", action: "setup" }, { keys: "esc", word: "header.close", action: "back" }] : [
      { keys: view.mode === "queue" ? "↑↓" : "←→↑↓", word: "header.move", drop: 1 },
      { keys: "↵", word: "header.details", action: "open" },
      { keys: "o", word: "header.openProject", action: "project", drop: 5 },
      { keys: "q", word: "header.switch", action: "switch", drop: 6 },
      { keys: "p", word: "header.pin", action: "pin", drop: 2 },
      { keys: "x", word: "header.hide", action: "hide", drop: 3 },
      { keys: "s", word: "header.setup", action: "setup", drop: 7 },
      { keys: "esc", word: "header.close", action: "back", drop: 4 }
    ]
  }

  // ---- board ----
  Item {
    id: area
    x: view.frame.x
    y: header.y + header.height + view.headerGap
    width: view.frameW
    height: Math.max(0, view.frame.height - view.chromeH)

    Repeater {
      model: tileModel

      delegate: Item {
        id: holder

        required property string slug
        required property bool leaving

        readonly property int rank: view.rankOf(slug)
        readonly property int shownRank: rank >= 0 ? rank : lastRank
        readonly property var target: rank >= 0 && rank < view.count ? view.rects[rank] : null
        property int lastRank: -1
        property int lastCount: -1
        property bool placed: false
        property bool large: true
        property var lastProject: ({})
        property real fade: 0
        property real grow: 1

        visible: view.mode === "boxes"
        opacity: fade
        scale: 0.97 + 0.03 * grow
        z: tile.selected ? 1 : 0

        // Place at once on first layout or a resize; move over 200 ms on a re-rank,
        // switching between large and slim at the end of the move.
        function place() {
          if (!holder.target) return
          var moved = holder.placed && (holder.rank !== holder.lastRank || view.count !== holder.lastCount)
          holder.lastRank = holder.rank
          holder.lastCount = view.count
          if (!moved || Style.duration(200) === 0) {
            move.stop()
            holder.x = holder.target.x; holder.y = holder.target.y
            holder.width = holder.target.w; holder.height = holder.target.h
            holder.large = holder.target.large
          } else {
            mx.to = holder.target.x; my.to = holder.target.y
            mw.to = holder.target.w; mh.to = holder.target.h
            holder.pendingLarge = holder.target.large
            move.restart()
          }
          holder.placed = true
        }
        property bool pendingLarge: true

        onTargetChanged: place()
        onRankChanged: if (rank >= 0) lastProject = view.projects[rank]

        SequentialAnimation {
          id: move
          ParallelAnimation {
            NumberAnimation { id: mx; target: holder; property: "x"; duration: Style.duration(200); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut }
            NumberAnimation { id: my; target: holder; property: "y"; duration: Style.duration(200); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut }
            NumberAnimation { id: mw; target: holder; property: "width"; duration: Style.duration(200); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut }
            NumberAnimation { id: mh; target: holder; property: "height"; duration: Style.duration(200); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut }
          }
          ScriptAction { script: { holder.large = holder.pendingLarge } }
        }

        // Opening: fade from 0 and scale from 0.97 over 220 ms, 25 ms apart by rank.
        SequentialAnimation {
          id: entrance
          PauseAnimation { duration: Style.duration(25 * Math.min(8, Math.max(0, holder.rank))) }
          ParallelAnimation {
            NumberAnimation { target: holder; property: "fade"; to: 1; duration: Style.duration(220); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut }
            NumberAnimation { target: holder; property: "grow"; to: 1; duration: Style.duration(220); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut }
          }
        }
        // A tile arriving while open fades in over 180 ms; a hidden one fades out over 120 ms.
        NumberAnimation { id: arrive; target: holder; property: "fade"; to: 1; duration: Style.duration(180); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut }
        SequentialAnimation {
          id: depart
          NumberAnimation { target: holder; property: "fade"; to: 0; duration: Style.duration(120); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut }
          ScriptAction { script: view.dropTile(holder.slug) }
        }

        function appear() {
          if (!view.revealed) return
          if (view.entering) {
            holder.fade = 0
            holder.grow = 0
            entrance.restart()
          } else {
            arrive.restart()
          }
        }

        onLeavingChanged: {
          if (leaving) { entrance.stop(); arrive.stop(); depart.restart() }
          else { depart.stop(); arrive.restart() }
        }

        Connections {
          target: view
          function onRevealedChanged() { if (view.revealed && holder.fade === 0 && !holder.leaving) holder.appear() }
        }

        Component.onCompleted: {
          if (rank >= 0) lastProject = view.projects[rank]
          place()
          appear()
        }

        Accessible.role: Accessible.Button
        Accessible.name: tile.spokenName
        Accessible.description: tile.spokenDetail
        Accessible.focusable: true
        Accessible.focused: tile.selected
        Accessible.onPressAction: view.tileClicked(holder.rank)

        Tile {
          id: tile
          anchors.fill: parent
          project: holder.rank >= 0 ? view.projects[holder.rank] : holder.lastProject
          rank: Math.max(0, holder.shownRank)
          large: holder.large
          lines: view.boxLines
          m: view.m
          selected: holder.rank >= 0 && holder.rank === view.selectedIndex && !holder.leaving
          ui: view.ui
          strings: view.strings
          nowMs: view.nowMs
          projectColor: holder.rank >= 0 ? view.projectColor(holder.rank) : view.ui.muted
        }

        MouseArea {
          id: pointer
          anchors.fill: parent
          hoverEnabled: true
          enabled: !holder.leaving
          cursorShape: Qt.PointingHandCursor
          // Only a pointer that really moved selects: a tile sliding under a
          // still pointer, or the overlay opening under it, does not.
          onPositionChanged: function(mouse) { if (hoverGate.moved(pointer, mouse)) view.tileHovered(holder.rank) }
          acceptedButtons: Qt.LeftButton | Qt.RightButton
          onClicked: function(mouse) {
            if (mouse.button === Qt.RightButton) view.tileDetail(holder.rank)
            else view.tileClicked(holder.rank)
          }
        }
      }
    }

    QueueView {
      id: queueView
      anchors.fill: parent
      visible: view.mode === "queue" && view.count > 0
      opacity: view.chrome
      projects: view.projects
      ui: view.ui
      m: view.m
      strings: view.strings
      nowMs: view.nowMs
      colorOf: view.projectColor
      onRowSelected: function(slug) { if (view.mode === "queue") view.queueSelected(slug) }
      onRowClicked: view.hintClicked("open")
    }

    // ---- empty state ----
    Column {
      anchors.centerIn: parent
      opacity: view.chrome
      width: Math.min(parent.width, Math.round(view.typeB * 40))
      visible: view.count === 0
      spacing: Math.round(view.u * 1.5)

      PlainText {
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: !view.strings ? ""
          : view.gathering ? view.strings.t("empty.gathering")
          : view.error !== "" ? view.strings.t("empty.failed")
          : view.strings.tn("empty.title", view.windowDays).arg(Commons.I18n.formatNumber(view.windowDays))
        color: view.gathering ? view.ui.darkFg : view.ui.brightFg
        font.pixelSize: Math.round(view.typeB * (view.gathering ? 1.0 : 1.6))
      }
      PlainText {
        visible: !view.gathering
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        maximumLineCount: 3
        text: view.error !== "" ? view.error : view.strings ? view.strings.t("empty.hint") : ""
        color: view.ui.darkFg
        font.pixelSize: Math.round(view.typeB)
      }
      PlainText {
        visible: !view.gathering && view.hiddenCount > 0
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        maximumLineCount: 3
        text: view.strings ? view.strings.tn("empty.hidden", view.hiddenCount).arg(Commons.I18n.formatNumber(view.hiddenCount)) : ""
        color: view.ui.darkFg
        font.pixelSize: Math.round(view.typeB)
      }
    }
  }

  // Measured against the board area, which never moves, so tiles sliding
  // under a still pointer during a re-rank do not count as pointer movement.
  PointerMoveGate { id: hoverGate; referenceItem: area }

  // Keys moved the selection: the stationary pointer must not take it back.
  function resetHover() { hoverGate.reset(); queueView.resetHover() }

  // The queue's selection: "up", "down", or to the first row of a project.
  function moveQueue(dir) { queueView.move(dir) }
  function focusQueue(slug) { queueView.focusProject(slug) }
}
