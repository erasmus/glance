import QtQuick
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Board.js" as Board
import "Setup.js" as Setup

// The setup selector: how many projects, which folders, and (opt-in) the status-note
// instruction. Shown on first open and again with `s`. Glance.qml sends it the keys.
Item {
  id: root

  property var ui: ({})
  property var strings: null
  property var collector: []
  property real nowMs: 0

  signal saved()
  signal cancelled()

  // "count", "folders" or "notes".
  property string step: "count"
  property var choice: Setup.begin(Setup.parseCandidates(""), null)
  property bool loaded: false
  property int cursor: 0
  property string problem: ""
  property var notes: ({ text: "", files: [] })
  readonly property var pending: (notes.files || []).filter(function(f) { return !f.done })
  readonly property var list: Setup.rows(choice)
  // The text field has the keyboard: the key catcher stands aside.
  readonly property bool typing: pathField.activeFocus

  readonly property real u: root.ui.u || 8
  readonly property real typeB: root.ui.B || 21
  readonly property int rowH: Math.ceil(typeB * 1.4) + Math.round(u * 1.5)

  function t(key) { return root.strings ? root.strings.t(key) : "" }
  function fill(key, value) { return root.t(key).replace("%1", function() { return String(value) }) }

  function start() {
    root.step = "count"
    root.cursor = 0
    root.loaded = false
    root.problem = ""
    root.notes = { text: "", files: [] }
    root.choice = Setup.begin(Setup.parseCandidates(""), null)
    root.load([])
    noteCheck.command = root.collector.concat(["status-setup"])
    noteCheck.running = true
  }

  function load(typed) {
    if (lister.running) return
    lister.command = root.collector.concat(["candidates"]).concat(typed)
    lister.running = true
  }

  // ---- keys ----

  readonly property int rowCount: step === "count" ? 3 : step === "folders" ? list.length + 1 : 0

  function move(dx, dy) {
    if (dy !== 0 && root.step === "notes")
      noteScroll.contentY = Math.max(0, Math.min(Math.max(0, noteScroll.contentHeight - noteScroll.height), noteScroll.contentY + dy * root.rowH))
    if (dy !== 0 && root.rowCount > 0) {
      root.cursor = Math.max(0, Math.min(root.rowCount - 1, root.cursor + dy))
      if (root.step === "folders" && root.cursor > 0) folders.positionViewAtIndex(root.cursor - 1, ListView.Contain)
    }
    if (dx !== 0 && root.step === "count") root.change(dx)
  }

  function change(dx) {
    if (root.cursor === 0) root.choice = Setup.setCount(root.choice, root.choice.count + dx)
    else root.toggleCurrent()
  }

  // Space: tick or untick.
  function toggleCurrent() {
    if (root.step === "count") {
      if (root.cursor === 1) root.choice = Object.assign({}, root.choice, { fill: !root.choice.fill })
      else if (root.cursor === 2) root.choice = Object.assign({}, root.choice, { github: !root.choice.github })
    } else if (root.step === "folders") {
      if (root.cursor === 0) pathField.forceActiveFocus()
      else if (root.list[root.cursor - 1]) root.choice = Setup.toggle(root.choice, root.list[root.cursor - 1].path)
    }
  }

  function text(key) {
    var n = Number(key)
    if (root.step === "count" && n >= 1 && n <= 9) root.choice = Setup.setCount(root.choice, n)
    if (root.step === "notes" && (key === "s" || key === "S")) root.saved()
  }

  // Enter: on to the next step.
  function next() {
    if (!root.loaded || saver.running || noteWriter.running) return
    if (root.step === "count") { root.step = "folders"; root.cursor = Math.min(1, root.list.length) }
    else if (root.step === "folders") {
      if (root.cursor === 0) { pathField.forceActiveFocus(); return }
      if (Setup.ticked(root.choice).length === 0) { root.problem = root.t("setup.pickOne"); return }
      saver.command = root.collector.concat(Setup.selectArgs(root.choice))
      saver.running = true
    } else {
      noteWriter.command = root.collector.concat(["status-setup", "apply"])
      noteWriter.running = true
    }
  }

  function back() {
    root.problem = ""
    if (root.step === "folders") { root.step = "count"; root.cursor = 0 }
    else if (root.step === "notes") root.saved()
    else root.cancelled()
  }

  // ---- processes: argument lists only ----

  Process {
    id: lister
    stdout: StdioCollector { id: listed }
    stderr: StdioCollector { id: listErrors }
    onExited: function(code) {
      if (code !== 0) { root.problem = String(listErrors.text).split("\n")[0]; return }
      var data = Setup.parseCandidates(listed.text)
      root.choice = Setup.begin(data, root.loaded ? root.choice : null)
      root.problem = data.error
      root.loaded = true
    }
  }
  Process {
    id: saver
    stderr: StdioCollector { id: saveErrors }
    onExited: function(code) {
      if (code !== 0) { root.problem = String(saveErrors.text).split("\n")[0]; return }
      root.problem = ""
      if (root.pending.length > 0) root.step = "notes"
      else root.saved()
    }
  }
  Process {
    id: noteCheck
    stdout: StdioCollector { id: checked }
    onExited: function(code) { if (code === 0) try { root.notes = JSON.parse(checked.text) } catch (e) {} }
  }
  Process {
    id: noteWriter
    stderr: StdioCollector { id: writeErrors }
    onExited: function(code) {
      if (code !== 0) { root.problem = String(writeErrors.text).split("\n")[0]; return }
      root.saved()
    }
  }

  // ---- drawing ----

  component Choice: Rectangle {
    id: choiceRow
    property string label: ""
    property string detail: ""
    property string mark: ""
    property bool current: false
    signal picked()
    width: parent ? parent.width : 0
    height: root.rowH
    radius: root.ui.chipRadius || 0
    color: current ? Qt.alpha(root.ui.selection || "white", 0.14) : "transparent"
    border.width: current ? 1 : 0
    border.color: root.ui.selection || "white"
    PlainText {
      id: markText
      x: root.u
      width: Math.round(root.typeB * 2.2)
      anchors.verticalCenter: parent.verticalCenter
      text: choiceRow.mark
      color: root.ui.selection || "white"
      font.pixelSize: Math.round(root.typeB * 0.95)
    }
    PlainText {
      x: markText.x + markText.width
      width: Math.max(0, detailText.x - x - root.u)
      anchors.verticalCenter: parent.verticalCenter
      text: choiceRow.label
      color: root.ui.brightFg || "white"
      font.pixelSize: Math.round(root.typeB * 0.95)
    }
    PlainText {
      id: detailText
      anchors.right: parent.right
      anchors.rightMargin: root.u
      anchors.verticalCenter: parent.verticalCenter
      width: Math.min(implicitWidth, parent.width * 0.55)
      text: choiceRow.detail
      color: root.ui.darkFg || "grey"
      font.pixelSize: Math.round(root.typeB * 0.8)
      elide: Text.ElideMiddle
    }
    MouseArea {
      anchors.fill: parent
      cursorShape: Qt.PointingHandCursor
      onClicked: choiceRow.picked()
    }
  }

  component Note: PlainText {
    width: parent ? parent.width : 0
    wrapMode: Text.Wrap
    maximumLineCount: 3
    color: root.ui.darkFg || "grey"
    font.pixelSize: Math.round(root.typeB * 0.85)
  }

  Frame {
    id: panel
    anchors.centerIn: parent
    width: Math.min(parent.width - 4 * root.u, Math.round(root.typeB * 40))
    height: Math.min(parent.height - 4 * root.u, Math.round(root.typeB * 34))
    ui: root.ui
    MouseArea { anchors.fill: parent }
  }

  Item {
    anchors.fill: panel
    anchors.margins: Math.round(root.u * 3)
    clip: true

    Column {
      id: head
      width: parent.width
      spacing: root.u
      PlainText {
        width: parent.width
        text: root.t("setup.title." + root.step)
        color: root.ui.brightFg || "white"
        font.pixelSize: Math.round(root.typeB * 1.4)
        font.weight: Font.ExtraBold
      }
      Note {
        text: root.step === "count" ? root.t("setup.hint.count")
          : root.step === "folders" ? root.fill("setup.hint.folders", Setup.ticked(root.choice).length).replace("%2", function() { return String(root.choice.count) })
          : root.fill("setup.hint.notes", root.pending.map(function(f) { return f.path }).join(", "))
      }
      Note {
        visible: text !== ""
        text: root.problem !== "" ? root.problem : root.choice.full ? root.t("setup.full") : ""
        color: root.ui.stale || "yellow"
      }
    }

    Item {
      id: body
      y: head.height + Math.round(root.u * 2)
      width: parent.width
      height: Math.max(0, foot.y - y - root.u)

      Note {
        visible: !root.loaded
        text: root.t("empty.gathering")
      }

      Column {
        visible: root.loaded && root.step === "count"
        width: parent.width
        spacing: root.u
        Choice {
          label: root.t("setup.count")
          detail: "‹  " + Commons.I18n.formatNumber(root.choice.count) + "  ›"
          current: root.cursor === 0
          onPicked: { root.cursor = 0; root.choice = Setup.setCount(root.choice, root.choice.count % 9 + 1) }
        }
        Choice {
          mark: root.choice.fill ? "[x]" : "[ ]"
          label: root.t("setup.fill")
          current: root.cursor === 1
          onPicked: { root.cursor = 1; root.toggleCurrent() }
        }
        Choice {
          mark: root.choice.github ? "[x]" : "[ ]"
          label: root.t("setup.github")
          current: root.cursor === 2
          onPicked: { root.cursor = 2; root.toggleCurrent() }
        }
      }

      Item {
        visible: root.loaded && root.step === "folders"
        anchors.fill: parent

        Rectangle {
          id: pathBox
          width: parent.width
          height: root.rowH
          radius: root.ui.chipRadius || 0
          color: "transparent"
          border.width: 1
          border.color: root.cursor === 0 || pathField.activeFocus ? (root.ui.selection || "white") : (root.ui.muted || "grey")
          TextInput {
            id: pathField
            anchors.fill: parent
            anchors.leftMargin: root.u
            anchors.rightMargin: root.u
            verticalAlignment: TextInput.AlignVCenter
            clip: true
            maximumLength: 300
            color: root.ui.brightFg || "white"
            font.family: Style.font.family
            font.pixelSize: Math.round(root.typeB * 0.9)
            function leave() { root.parent.forceActiveFocus() }
            Keys.onEscapePressed: { text = ""; leave() }
            Keys.onReturnPressed: { if (text.trim() !== "") root.load([text.trim()]); text = ""; leave() }
            PlainText {
              anchors.verticalCenter: parent.verticalCenter
              visible: parent.text === ""
              text: root.t("setup.addPath")
              color: root.ui.darkFg || "grey"
              font.pixelSize: parent.font.pixelSize
            }
          }
          MouseArea {
            anchors.fill: parent
            visible: !pathField.activeFocus
            onClicked: { root.cursor = 0; pathField.forceActiveFocus() }
          }
        }

        ListView {
          id: folders
          y: pathBox.height + root.u
          width: parent.width
          height: Math.max(0, parent.height - y - searched.height - root.u)
          clip: true
          boundsBehavior: Flickable.StopAtBounds
          model: root.list
          delegate: Choice {
            required property var modelData
            required property int index
            width: folders.width
            mark: modelData.ticked ? "[x]" : "[ ]"
            label: modelData.name
            detail: {
              var a = Board.ageText(modelData.lastActivity, root.nowMs)
              var age = !a.key || !root.strings ? "" : a.key === "age.now" ? root.strings.t("age.now")
                : root.strings.tn(a.key, a.n).arg(Commons.I18n.formatNumber(a.n))
              return age !== "" ? modelData.shown + "  " + age : modelData.shown
            }
            current: root.cursor === index + 1
            onPicked: { root.cursor = index + 1; root.toggleCurrent() }
          }
        }
        Note {
          id: searched
          anchors.bottom: parent.bottom
          maximumLineCount: 2
          text: root.fill("setup.searched", root.choice.searched.join(", "))
        }
      }

      Flickable {
        id: noteScroll
        visible: root.step === "notes"
        anchors.fill: parent
        contentHeight: noteText.height
        clip: true
        PlainText {
          id: noteText
          width: parent.width
          wrapMode: Text.Wrap
          maximumLineCount: 200
          text: root.notes.text || ""
          color: root.ui.lightFg || "white"
          font.pixelSize: Math.round(root.typeB * 0.75)
        }
      }
    }

    Row {
      id: foot
      anchors.bottom: parent.bottom
      spacing: Math.round(root.u * 3)
      Repeater {
        model: root.step === "count" ? [["next", "setup.key.next"], ["back", "setup.key.cancel"]]
          : root.step === "folders" ? [["next", "setup.key.save"], ["back", "setup.key.back"]]
          : [["next", "setup.key.add"], ["back", "setup.key.skip"]]
        delegate: PlainText {
          required property var modelData
          text: root.t(modelData[1])
          color: root.ui.selection || "white"
          font.pixelSize: Math.round(root.typeB * 0.9)
          font.weight: Font.Bold
          MouseArea {
            anchors.fill: parent
            anchors.margins: -root.u
            cursorShape: Qt.PointingHandCursor
            onClicked: modelData[0] === "next" ? root.next() : root.back()
          }
        }
      }
    }
  }
}
