import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Wayland
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Board.js" as Board
import "Detail.js" as Detail
import "Desktop.js" as Desktop

// Glance: an overlay with the projects worked on lately, the latest work in each and what waits
// for the owner (design/look.md), as boxes or as one queue. Draws from
// ~/.local/state/glance/board.json at once, runs glance-collect, and redraws in place when the
// file changes. Enter opens a detail view of the selected project (DetailView, or for the
// wiki the full-screen WikiMap and WikiArea), drawn from detail/<slug>.json, watched only while it is shown.
// It does not open over another full-screen overlay, and closes when one appears. A window
// opened from it lands on the workspace it was showing on (watched for three seconds).
// Otherwise nothing runs while it is closed: no timers, no file watching, no processes.
Item {
  id: root

  property var shell: null
  property var manifest: null

  property bool opened: false
  property bool closing: false
  property var board: Board.parseBoard("")
  // board.json parsed as a board at least once since opening.
  property bool boardValid: false
  property string selectedSlug: ""
  property real nowMs: Date.now()
  // pin/unpin/hide argument lists waiting for the one running to finish.
  property var queue: []
  // 0 to 1: the scrim and header fading in; the whole stage fades out on close.
  property real presence: 0
  property real stageOpacity: 1
  // Why the last collect or command failed, "" when it did not.
  property string collectError: ""
  // The project hidden last while open, {slug, name}: `u` brings it back.
  property var lastHidden: null
  // A project to select as soon as it is on the board again.
  property string returningSlug: ""
  // How many times board.json has been read since loading, for debugState.
  property int loads: 0

  readonly property string home: Quickshell.env("HOME") || ""
  // XDG_STATE_HOME when it is absolute, as the collector reads it.
  readonly property string stateDir: {
    var x = Quickshell.env("XDG_STATE_HOME") || ""
    return (x.charAt(0) === "/" ? x : home + "/.local/state") + "/glance"
  }
  readonly property string boardPath: stateDir + "/board.json"
  // The collector inside this plugin folder, run with the system's Python and no cache files.
  readonly property var collectorCommand: ["/usr/bin/python3", "-B",
    decodeURIComponent(String(Qt.resolvedUrl("../bin/glance-collect")).replace(/^file:\/\//, ""))]
  // Setup opened by itself once; Esc there does not bring it back while this is open.
  property bool setupOffered: false
  readonly property string colorsPath: home + "/.local/state/omarchy/current/theme/colors.toml"
  readonly property var projects: board.projects
  readonly property int selectedIndex: {
    for (var i = 0; i < root.projects.length; i++) if (root.projects[i].slug === root.selectedSlug) return i
    return 0
  }
  readonly property bool gathering: !root.boardValid && collector.running

  // The one line in the header about the data itself (or the hide just made).
  readonly property var notice: {
    if (root.lastHidden) return { text: Detail.fillText(strings.t("header.undo"), [root.lastHidden.name]), tone: "" }
    var f = Board.freshness({
      collecting: collector.running || commander.running, error: root.collectError,
      generated: root.board.generated, warnings: root.board.warnings, nowMs: root.nowMs
    })
    if (f.key === "") return { text: "", tone: "" }
    var a = Board.ageText(f.age, root.nowMs)
    var age = a.key && a.key !== "age.now" ? strings.tn(a.key, a.n).arg(Commons.I18n.formatNumber(a.n)) : ""
    if (f.key === "fresh.failed") return {
      text: Detail.fillText(strings.t(age !== "" ? "fresh.failedFrom" : "fresh.failed"), [f.text, age]), tone: "failed"
    }
    if (f.key === "fresh.warning") {
      var n = root.board.warnings.length
      return { text: Detail.fillText(strings.tn(f.key, n), [Commons.I18n.formatNumber(n), f.text]), tone: "warning" }
    }
    return { text: Detail.fillText(strings.t(f.key), [age]), tone: "" }
  }

  // Ages count up while the overlay is open; closed, nothing runs.
  Timer {
    interval: 60000
    repeat: true
    running: root.opened
    onTriggered: root.nowMs = Date.now()
  }

  // ---- detail views ----
  // "board", "detail" (a project's detail view, or the wiki's map) or "area" (one wiki area).
  property string level: "board"
  // What the board shows, "boxes" or "queue": kept while the shell runs.
  property string mode: "boxes"
  property string detailSlug: ""
  property var detail: null
  property string areaId: ""
  // Set by Return just before the key catcher's activate, so space can mean something else.
  property bool enterKey: false
  readonly property bool mapShown: !!root.detail && root.detail.kind === "wiki" && root.detail.missing === ""
    && Array.isArray(root.detail.areas) && root.detail.areas.length > 0
  readonly property string detailPath: root.opened && root.level !== "board" && root.validSlug(root.detailSlug)
    ? root.stateDir + "/detail/" + root.detailSlug + ".json" : ""
  readonly property int detailRank: root.rankOf(root.detailSlug)
  readonly property var detailProject: root.detailRank >= 0 ? root.projects[root.detailRank] : null

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  // ---- data ----

  // Watched only while open: the path is empty otherwise.
  Commons.WatchedFile {
    id: boardFile
    path: root.opened ? root.boardPath : ""
  }
  Connections {
    target: boardFile
    function onTextChanged() { if (root.opened) root.applyBoard(boardFile.text) }
  }

  // The open detail view's file, watched only while that view is shown: the path is empty
  // otherwise, so returning to the board or closing stops the watcher.
  Commons.WatchedFile {
    id: detailFile
    path: root.detailPath
  }
  Connections {
    target: detailFile
    function onTextChanged() { if (root.opened && root.level !== "board") root.applyDetail(detailFile.text) }
  }

  // The theme's named colours, read on each open (look.md section 4).
  FileView {
    id: colorsFile
    path: root.opened ? root.colorsPath : ""
    blockAllReads: true
    printErrors: false
    preload: false
  }
  readonly property var themeColors: root.parsePalette(root.opened ? colorsFile.text() : "")

  function parsePalette(raw) {
    var out = ({})
    var lines = String(raw || "").split("\n")
    for (var i = 0; i < lines.length; i++) {
      var hex = lines[i].match(/^\s*([a-z_]+)\s*=\s*["']?(#[0-9A-Fa-f]{6})["']?\s*(?:#.*)?$/)
      if (hex) { out[hex[1]] = hex[2]; continue }
      // The selection colour is the first stop of Hyprland's active border.
      var border = lines[i].match(/^\s*hyprland_active_border\s*=\s*["']?\s*(?:rgba?\(\s*([0-9A-Fa-f]{6})|#([0-9A-Fa-f]{6}))/)
      if (border) out.selection_ring = "#" + (border[1] || border[2])
    }
    return out
  }

  function applyBoard(text) {
    var next = Board.parseBoard(text)
    root.loads++
    root.boardValid = root.boardValid || next.generated !== ""
    root.nowMs = Date.now()
    root.setBoard(next)
    if (next.setup && root.opened && !root.closing && root.level === "board" && !root.setupOffered) root.openSetup()
  }

  function openSetup() {
    if (root.level !== "board") return
    root.setupOffered = true
    root.stopWork()
    root.level = "setup"
    setupView.start()
  }

  // `saved` recollects; cancelling a first setup closes the overlay.
  function closeSetup(saved) {
    var first = root.board.setup
    root.level = "board"
    keyCatcher.forceActiveFocus()
    if (saved) root.collect()
    else if (first) root.dismiss()
  }

  function setBoard(next) {
    var oldIndex = root.selectedIndex
    root.board = next
    if (root.returningSlug !== "" && root.rankOf(root.returningSlug) >= 0) {
      root.selectedSlug = root.returningSlug
      root.returningSlug = ""
    }
    var found = false
    for (var i = 0; i < next.projects.length; i++) if (next.projects[i].slug === root.selectedSlug) found = true
    // The selected project left the board: stay where the hand was.
    if (!found && next.projects.length > 0)
      root.selectedSlug = next.projects[Math.min(oldIndex, next.projects.length - 1)].slug
    // A detail view still drawn from the board follows the board.
    if (root.level !== "board" && (!root.detail || root.detail.partial)) root.applyDetail(detailFile.text)
  }

  function rankOf(slug) {
    for (var i = 0; i < root.projects.length; i++) if (root.projects[i].slug === slug) return i
    return -1
  }

  // detail/<slug>.json, or the board's data with "Gathering…" while there is no readable file.
  // A file that stops parsing keeps the last good one on screen.
  function applyDetail(text) {
    var next = Detail.parseDetail(text)
    if (next && next.slug === root.detailSlug) {
      root.detail = next
      root.nowMs = Date.now()
    } else if (!root.detail || root.detail.partial) {
      var fromBoard = root.detailProject ? Detail.detailFromBoard(root.detailProject) : null
      if (fromBoard) root.detail = fromBoard
    }
    // The open area went away, or the map did: back one level.
    if (root.level === "area" && (!root.mapShown || !root.hasArea(root.areaId))) root.level = "detail"
  }

  function hasArea(id) {
    var areas = root.detail && Array.isArray(root.detail.areas) ? root.detail.areas : []
    for (var i = 0; i < areas.length; i++) if (areas[i].id === id) return true
    return false
  }

  // ---- processes: argument lists only, nothing from the board reaches a shell ----

  // The plain collect: runs on open, killed on close (its writes are atomic).
  Process {
    id: collector
    // True from start to exit; cleared first when the overlay stops it on purpose.
    property bool expected: false
    stderr: StdioCollector { id: collectorErrors }
    onRunningChanged: if (!running) Qt.callLater(function() { root.checkStarted(collector) })
    onExited: function(code) {
      if (collector.expected) root.finished(code, collectorErrors.text)
      collector.expected = false
      if (!root.opened || root.closing) return
      // A board.json (or detail file) that did not exist at open is not being watched yet.
      boardFile.reread()
      if (root.level !== "board") detailFile.reread()
    }
  }

  // pin / unpin / hide: start at once, and finish even if the overlay closes,
  // so the override is never lost. Each one recollects the board itself.
  Process {
    id: commander
    property bool expected: false
    stderr: StdioCollector { id: commanderErrors }
    onRunningChanged: if (!running) Qt.callLater(function() { root.checkStarted(commander) })
    onExited: function(code) {
      commander.expected = false
      root.finished(code, commanderErrors.text)
      if (code !== 0) root.commandFailed()
      if (root.opened && !root.closing) {
        boardFile.reread()
        if (root.level !== "board") detailFile.reread()
      }
      root.runNextCommand()
    }
  }

  // How a collect ended, for the header: the first line it printed when it failed.
  function finished(code, errors) {
    if (code === 0) { root.collectError = ""; return }
    var line = String(errors).split("\n")[0].replace(/^glance: /, "").trim()
    root.collectError = Board.text(line !== "" ? line : strings.t("fresh.exit").arg(code))
  }

  // A program that cannot be started stops running without ever exiting.
  function checkStarted(process) {
    if (process.running || !process.expected) return
    process.expected = false
    root.collectError = strings.t("fresh.notFound")
    if (process === commander) { root.commandFailed(); root.runNextCommand() }
  }

  // A pin or hide that did not happen must not look as if it did: back to the board on disk.
  function commandFailed() {
    root.lastHidden = null
    if (root.opened && !root.closing) root.applyBoard(boardFile.text)
  }

  function collect() {
    if (!root.opened || root.closing || collector.running || commander.running) return
    collector.command = root.collectorCommand
    collector.expected = true
    collector.running = true
  }

  function command(args) {
    // A running plain collect (possibly waiting on GitHub) would hold the
    // command up; the command writes a fresh board itself.
    root.stopWork()
    root.queue = root.queue.concat([args])
    root.runNextCommand()
  }

  function runNextCommand() {
    if (root.queue.length === 0 || commander.running) return
    var args = root.queue[0]
    root.queue = root.queue.slice(1)
    commander.command = root.collectorCommand.concat(args)
    commander.expected = true
    commander.running = true
  }

  // Closing stops the plain collect only; queued commands still run.
  function stopWork() {
    collector.expected = false
    if (collector.running) collector.running = false
  }

  Process { id: launcher }

  // ---- the compositor: other overlays, and where an opened window lands ----

  readonly property string layerNamespace: "omarchy-glance"
  // A summon waiting for the layer list before it shows.
  property bool pendingOpen: false
  // The workspace a just-opened project's window belongs on; 0 when not watching.
  property int placeId: 0
  property string placeName: ""
  property string placeCommand: ""
  // The window that asked for attention, and the new window whose process is being looked at.
  property string placeUrgent: ""
  property string placeWindow: ""
  property real placeSince: 0

  Process {
    id: layerCheck
    command: ["hyprctl", "layers", "-j"]
    stdout: StdioCollector { onStreamFinished: root.layersRead(text) }
  }
  // hyprctl missing or stuck: open anyway.
  Timer { id: layerCheckTimeout; interval: 400; onTriggered: root.layersRead("") }

  function checkLayers() {
    if (layerCheck.running) return
    layerCheckTimeout.restart()
    layerCheck.running = true
  }

  function layersRead(text) {
    layerCheckTimeout.stop()
    var taken = Desktop.otherOverlay(text, root.layerNamespace)
    if (root.pendingOpen) {
      root.pendingOpen = false
      if (taken) root.dismiss()
      else root.show()
    } else if (taken && root.opened && !root.closing) {
      root.dismiss()
    }
  }

  Timer { id: placeTimeout; interval: 3000; onTriggered: root.placeId = 0 }

  // Is a new window's process one the launch started? hyprctl gives its pid, ps its age.
  Process {
    id: windowCheck
    command: ["hyprctl", "clients", "-j"]
    stdout: StdioCollector {
      onStreamFinished: {
        var pid = Desktop.clientPid(text, root.placeWindow)
        if (pid <= 0 || root.placeId <= 0 || ageCheck.running) return
        ageCheck.command = ["ps", "-o", "etimes=", "-p", String(pid)]
        ageCheck.running = true
      }
    }
  }
  Process {
    id: ageCheck
    stdout: StdioCollector {
      onStreamFinished: {
        if (root.placeId > 0 && Desktop.startedWith(text, Date.now() - root.placeSince))
          root.place(Desktop.moveCommand(root.placeWindow, root.placeId))
      }
    }
  }

  function place(command) {
    root.placeId = 0
    placeTimeout.stop()
    if (command !== "") { root.placeCommand = command; placeDelay.restart() }
  }
  // The compositor finishes its own focus change before the window is moved.
  Timer {
    id: placeDelay
    interval: 60
    onTriggered: {
      if (root.placeCommand !== "") Hyprland.dispatch(root.placeCommand)
      root.placeCommand = ""
    }
  }

  function watchPlacement() {
    var ws = Hyprland.focusedWorkspace
    root.placeId = ws && ws.id > 0 ? ws.id : 0
    root.placeName = ws ? String(ws.name) : ""
    root.placeUrgent = ""
    root.placeSince = Date.now()
    if (root.placeId > 0) placeTimeout.restart()
  }

  Connections {
    target: Hyprland
    enabled: root.opened || root.placeId > 0
    function onRawEvent(event) {
      if (!event || !event.name) return
      var name = String(event.name)
      var data = String(event.data)
      if (root.placeId > 0) {
        var step = Desktop.placement(name, data, root.placeId, root.placeName, root.placeUrgent)
        root.placeUrgent = step.urgent
        if (step.done) root.place(step.command)
        else if (step.check !== "" && !windowCheck.running && !ageCheck.running) {
          root.placeWindow = step.check
          windowCheck.running = true
        }
      }
      if (name === "openlayer" && data !== root.layerNamespace && root.opened && !root.closing) root.checkLayers()
    }
  }

  function openProject(index) {
    var p = root.projects[index]
    if (p) root.launch(Detail.openCommand(p.slug))
  }

  // Runs one of Detail.js's argument lists (openCommand, noteCommand, urlCommand) detached and
  // closes the overlay. A null or malformed list does nothing.
  function launch(argv) {
    if (!Array.isArray(argv) || argv.length === 0) return
    for (var i = 0; i < argv.length; i++) if (typeof argv[i] !== "string") return
    if (argv[0] === "glance-collect") argv = root.collectorCommand.concat(argv.slice(1))
    // As Util.execArgv: a login shell for the session's environment, the
    // argv only ever in positional parameters.
    launcher.workingDirectory = root.home
    launcher.command = ["env", "-u", "MALLOC_CONF", "bash", "-lc", 'exec -- "$@"', "bash"].concat(argv)
    root.watchPlacement()
    launcher.startDetached()
    root.dismiss()
  }

  function validSlug(slug) {
    return typeof slug === "string" && /^[a-z0-9][a-z0-9-]*$/.test(slug)
  }

  function togglePin() {
    var p = root.level === "board" ? root.projects[root.selectedIndex] : root.detailProject
    if (p && root.validSlug(p.slug)) {
      var pin = !p.pinned
      root.command([pin ? "pin" : "unpin", p.slug])
      // Show the new pin at once, so a second `p` undoes this one instead of
      // repeating it; the order changes when the collector's board arrives.
      root.board = Board.withPinned(root.board, p.slug, pin)
    }
    view.resetHover()
  }

  function hideSelected() {
    var p = root.projects[root.selectedIndex]
    if (p && root.validSlug(p.slug)) {
      root.command(["hide", p.slug])
      root.lastHidden = { slug: p.slug, name: p.name }
      // The tile leaves at once; the collector's board fills the gap.
      root.setBoard(Board.withoutProject(root.board, p.slug))
    }
    view.resetHover()
  }

  function undoHide() {
    if (!root.lastHidden) return
    root.command(["unhide", root.lastHidden.slug])
    root.returningSlug = root.lastHidden.slug
    root.lastHidden = null
    view.resetHover()
  }

  // ---- selection ----

  function select(index) {
    var p = root.projects[index]
    if (p) root.selectedSlug = p.slug
  }

  function moveSelection(dx, dy) {
    if (root.level === "setup") { setupView.move(dx, dy); return }
    var dir = dy > 0 ? "down" : dy < 0 ? "up" : ((dx > 0) !== keyCatcher.LayoutMirroring.enabled ? "right" : "left")
    if (root.level === "area") { if (dy !== 0) areaView.move(dir); return }
    if (root.level === "detail") { if (root.mapShown) mapView.move(dir); else codeView.move(dir); return }
    if (root.projects.length === 0) return
    view.resetHover()
    if (root.mode === "queue") view.moveQueue(dir)
    else root.select(Board.neighbor(view.rects, root.selectedIndex, dir))
  }

  function step(direction) {
    if (root.level === "setup") { setupView.move(0, direction); return }
    if (root.level === "area") { areaView.move(direction > 0 ? "down" : "up"); return }
    if (root.level === "detail") { if (root.mapShown) mapView.step(direction); else codeView.move(direction > 0 ? "next" : "prev"); return }
    var n = root.projects.length
    if (n === 0) return
    view.resetHover()
    if (root.mode === "queue") view.moveQueue(direction > 0 ? "down" : "up")
    else root.select((root.selectedIndex + direction + n) % n)
  }

  // ---- levels: board, detail (or map), area ----

  // `q`: boxes or queue, on the same project where it has something waiting.
  function setMode(mode) {
    if (root.level !== "board" || root.projects.length === 0 || mode === root.mode) return
    root.mode = mode
    view.resetHover()
    if (mode === "queue") view.focusQueue(root.selectedSlug)
  }

  // `o`: the project itself, from the board or any detail view.
  function openSelected() {
    if (root.level === "board") root.openProject(root.selectedIndex)
    else if (root.level !== "setup") root.openDetailProject()
  }

  // Enter or `space` on the board: the selected project's detail view, from its file or, until
  // that can be read, from the board.
  function openDetail() {
    var p = root.projects[root.selectedIndex]
    if (!p || !root.validSlug(p.slug)) return
    root.detailSlug = p.slug
    root.detail = null
    root.areaId = ""
    root.level = "detail"
    root.applyDetail(detailFile.text)
    codeView.reset()
    mapView.reset()
    view.resetHover()
  }

  function openArea(id) {
    if (!root.mapShown || !root.hasArea(id)) return
    root.areaId = id
    root.level = "area"
    areaView.reset()
  }

  // Esc: back one level; on the board, close.
  function back() {
    if (root.level === "setup") setupView.back()
    else if (root.level === "area") root.level = "detail"
    else if (root.level === "detail") root.level = "board"
    else root.dismiss()
  }

  // Space: detail in and out. The board opens the detail view, every other view goes back to
  // the board.
  function space() {
    if (root.level === "board") root.openDetail()
    else if (root.level === "setup") setupView.toggleCurrent()
    else root.level = "board"
  }

  // A click on a key hint does what the key does.
  function hint(action) {
    if (action === "next") root.step(1)
    else if (action === "open") root.activate()
    else if (action === "project") root.openSelected()
    else if (action === "switch") root.setMode(root.mode === "queue" ? "boxes" : "queue")
    else if (action === "board") root.space()
    else if (action === "pin") root.togglePin()
    else if (action === "hide") root.hideSelected()
    else if (action === "setup") root.openSetup()
    else if (action === "back") root.back()
  }

  function openDetailProject() {
    if (root.detail) root.launch(Detail.openCommand(root.detail.slug))
  }

  // ---- lifecycle ----

  function open(payloadJson) {
    // A second summon while open only refocuses.
    if (root.opened && !root.closing) {
      keyCatcher.forceActiveFocus()
      return
    }
    // Shown only once the compositor says no other full-screen overlay is up.
    root.pendingOpen = true
    root.checkLayers()
  }

  function show() {
    closeFade.stop()
    // Reopened during the close fade: drop the detail view at once (its fade is disabled
    // while closing), so it does not fade out over the new board.
    root.resetLevels()
    root.closing = false
    root.stageOpacity = 1
    root.presence = 0
    root.boardValid = false
    root.collectError = ""
    root.lastHidden = null
    root.returningSlug = ""
    root.setupOffered = false
    view.reset()
    root.opened = true
    // Draw from what is on disk now, then gather fresh data.
    root.applyBoard(boardFile.text)
    if (root.mode === "queue") view.focusQueue(root.selectedSlug)
    root.collect()
    Qt.callLater(function() { keyCatcher.forceActiveFocus() })
  }

  function close() {
    root.pendingOpen = false
    if (!root.opened || root.closing) return
    root.closing = true
    root.stopWork()
    openFade.stop()
    if (Style.duration(120) === 0) root.finishClose()
    else closeFade.restart()
  }

  function finishClose() {
    root.closing = false
    root.opened = false
    root.stopWork()
    root.board = Board.parseBoard("")
    root.boardValid = false
    root.resetLevels()
    view.reset()
  }

  function resetLevels() {
    root.level = "board"
    root.detail = null
    root.detailSlug = ""
    root.areaId = ""
  }

  // Back on the board with every detail view faded out: drop the detail, so the hidden
  // views stop recomputing.
  function detailHidden() {
    if (root.level === "board" && !codeView.visible && !mapView.visible && !areaView.visible) root.detail = null
  }

  function dismiss() {
    root.close()
    if (root.shell && typeof root.shell.hide === "function")
      root.shell.hide((root.manifest && root.manifest.id) || "erasmus.glance")
  }

  function toggle() {
    if (root.opened && !root.closing) root.dismiss()
    else root.open("{}")
  }

  // Enter, for `omarchy-shell shell call erasmus.glance activate ""` too.
  function activate() {
    if (!root.opened || root.closing) return
    if (root.level === "setup") setupView.next()
    else if (root.level === "area") areaView.activate()
    else if (root.level === "detail") { if (root.mapShown) mapView.activate(); else codeView.activate() }
    else root.openDetail()
  }

  // Numbers only, for checking the overlay from a terminal.
  function debugState() {
    return JSON.stringify({
      opened: root.opened, closing: root.closing, projects: root.projects.length,
      selected: root.selectedIndex, valid: root.boardValid, collecting: collector.running, commanding: commander.running,
      queued: root.queue.length, loads: root.loads, revealed: panel.contentRevealed, level: root.level, mode: root.mode,
      detail: root.detail ? (root.detail.partial ? "partial" : root.detail.kind) : "", watching: root.detailPath !== ""
    })
  }

  NumberAnimation {
    id: openFade
    target: root
    property: "presence"
    to: 1
    duration: Style.duration(180)
    easing.type: Easing.Bezier
    easing.bezierCurve: Style.easeOut
  }
  NumberAnimation {
    id: closeFade
    target: root
    property: "stageOpacity"
    to: 0
    duration: Style.duration(120)
    easing.type: Easing.Bezier
    easing.bezierCurve: Style.easeOut
    onFinished: if (root.closing) root.finishClose()
  }

  OverlayWindow {
    id: panel
    shown: root.opened
    WlrLayershell.namespace: root.layerNamespace

    onContentRevealedChanged: if (contentRevealed && root.opened && !root.closing) openFade.restart()

    Item {
      id: stage
      anchors.fill: parent
      opacity: root.stageOpacity

      Rectangle {
        anchors.fill: parent
        opacity: root.presence
        color: Qt.alpha(view.named("darker_background", Commons.Color.background), 0.86)
      }

      MouseArea {
        anchors.fill: parent
        // Closes on the board; in a detail view, back one level.
        onClicked: root.back()
      }

      // The shell's shared key dispatcher: arrows and h/j/k/l move, Tab and
      // Shift+Tab step, Enter and Space open a detail view (Space leaves it too), Escape goes
      // back (closes on the board), o opens the project, q switches boxes and queue, x hides
      // and u undoes it (board only); p pins.
      PanelKeyCatcher {
        id: keyCatcher
        anchors.fill: parent
        blocked: root.level === "setup" && setupView.typing

        onMoveRequested: function(dx, dy) { root.moveSelection(dx, dy) }
        onTabRequested: function(direction) { root.step(direction) }
        // Return and Enter send returnRequested just before activateRequested; Space only the latter.
        onReturnRequested: root.enterKey = true
        onActivateRequested: {
          var enter = root.enterKey
          root.enterKey = false
          if (enter) root.activate()
          else root.space()
        }
        onCloseRequested: root.back()
        onDeleteRequested: if (root.level === "board") root.hideSelected()
        onTextKey: function(text, modifiers) {
          // Pin where the pinned state shows: the board and the code view of a project on it.
          if (root.level === "setup") { setupView.text(text); return }
          if ((text === "s" || text === "S") && root.level === "board") { root.openSetup(); return }
          var pinHere = root.level === "board" || (root.level === "detail" && !root.mapShown && root.detailRank >= 0)
          if ((text === "p" || text === "P") && pinHere) root.togglePin()
          else if ((text === "u" || text === "U") && root.level === "board") root.undoHide()
          else if (text === "o" || text === "O") root.openSelected()
          else if (text === "q" || text === "Q") root.setMode(root.mode === "queue" ? "boxes" : "queue")
        }

        BoardView {
          id: view
          anchors.fill: parent
          readonly property bool shown: root.level === "board"
          opacity: shown ? 1 : 0
          visible: opacity > 0
          enabled: shown
          Behavior on opacity {
            id: viewFade
            enabled: root.opened && !root.closing
            // In over 180 ms, out over 120 ms (look.md section 11).
            NumberAnimation { duration: Style.duration(viewFade.targetValue > 0.5 ? 180 : 120); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut }
          }
          projects: root.projects
          themeColors: root.themeColors
          selectedIndex: root.selectedIndex
          strings: strings
          nowMs: root.nowMs
          gathering: root.gathering
          windowDays: root.board.windowDays
          mode: root.mode
          revealed: panel.contentRevealed
          chrome: root.presence

          notice: root.notice
          error: root.collectError
          hiddenCount: root.board.hidden

          onTileHovered: function(index) { root.select(index) }
          onTileDetail: function(index) { root.select(index); root.openDetail() }
          onModeAsked: function(mode) { root.setMode(mode) }
          onQueueSelected: function(slug) { root.selectedSlug = slug }
          onHintClicked: function(action) { root.hint(action) }
          onTileClicked: function(index) { root.select(index); root.openDetail() }
        }

        SetupView {
          id: setupView
          anchors.fill: parent
          visible: root.level === "setup"
          enabled: visible
          ui: view.wideUi
          strings: strings
          nowMs: root.nowMs
          collector: root.collectorCommand
          onSaved: root.closeSetup(true)
          onCancelled: root.closeSetup(false)
        }

        // ---- detail views: each fades in over 180 ms and out over 120 ms ----

        DetailView {
          id: codeView
          objectName: "glanceCodeView"
          anchors.fill: parent
          readonly property bool shown: root.level === "detail" && !root.mapShown
          opacity: shown ? 1 : 0
          visible: opacity > 0
          enabled: shown
          Behavior on opacity {
            id: codeViewFade
            enabled: root.opened && !root.closing
            // In over 180 ms, out over 120 ms (look.md section 11).
            NumberAnimation { duration: Style.duration(codeViewFade.targetValue > 0.5 ? 180 : 120); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut }
          }
          detail: root.mapShown ? null : root.detail
          frame: view.frame
          ui: view.ui
          strings: strings
          nowMs: root.nowMs
          home: root.home
          rank: Math.max(0, root.detailRank)
          boardListed: root.detailRank >= 0
          gathering: collector.running || commander.running
          notice: root.notice
          onHintClicked: function(action) { root.hint(action) }
          onVisibleChanged: root.detailHidden()
          pinned: root.detailProject ? root.detailProject.pinned : (!!root.detail && root.detail.pinned)
          lastActivity: root.detailProject ? root.detailProject.lastActivity : ""
          projectColor: root.detailRank >= 0 ? view.projectColor(root.detailRank)
            : view.named(root.detail ? root.detail.color : "", Commons.Color.accent)
          onRunCommand: function(argv) { root.launch(argv) }
        }

        WikiMap {
          id: mapView
          objectName: "glanceMapView"
          anchors.fill: parent
          readonly property bool shown: root.level === "detail" && root.mapShown
          opacity: shown ? 1 : 0
          visible: opacity > 0
          enabled: shown
          Behavior on opacity {
            id: mapViewFade
            enabled: root.opened && !root.closing
            // In over 180 ms, out over 120 ms (look.md section 11).
            NumberAnimation { duration: Style.duration(mapViewFade.targetValue > 0.5 ? 180 : 120); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut }
          }
          detail: root.mapShown ? root.detail : null
          ui: view.wideUi
          strings: strings
          nowMs: root.nowMs
          projectColor: codeView.projectColor
          notice: root.notice
          onHintClicked: function(action) { root.hint(action) }
          onOpenArea: function(id) { root.openArea(id) }
          onVisibleChanged: root.detailHidden()
        }

        WikiArea {
          id: areaView
          objectName: "glanceAreaView"
          anchors.fill: parent
          readonly property bool shown: root.level === "area"
          opacity: shown ? 1 : 0
          visible: opacity > 0
          enabled: shown
          Behavior on opacity {
            id: areaViewFade
            enabled: root.opened && !root.closing
            // In over 180 ms, out over 120 ms (look.md section 11).
            NumberAnimation { duration: Style.duration(areaViewFade.targetValue > 0.5 ? 180 : 120); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut }
          }
          detail: root.mapShown ? root.detail : null
          areaId: root.areaId
          notice: root.notice
          onHintClicked: function(action) { root.hint(action) }
          onVisibleChanged: root.detailHidden()
          ui: view.wideUi
          strings: strings
          nowMs: root.nowMs
          projectColor: codeView.projectColor
          onRunCommand: function(argv) { root.launch(argv) }
        }
      }
    }
  }
}
