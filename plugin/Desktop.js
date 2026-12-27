.pragma library

// What Glance asks of the compositor: whether another full-screen overlay is up, and
// where the window of an opened project ends up. Text from Hyprland is untrusted: only a
// checked hex address and a whole number ever reach a dispatcher string.

// True when `hyprctl layers -j` lists, on any monitor, an overlay-level layer other than
// `own` that covers the whole monitor (as large as the largest layer there).
function otherOverlay(layersJson, own) {
  var data
  try { data = JSON.parse(String(layersJson)) } catch (e) { return false }
  if (!data || typeof data !== "object" || Array.isArray(data)) return false
  for (var name in data) {
    var levels = data[name] && data[name].levels
    if (!levels || typeof levels !== "object") continue
    var w = 0
    var h = 0
    var top = []
    for (var level in levels) {
      var layers = levels[level]
      if (!Array.isArray(layers)) continue
      for (var i = 0; i < layers.length; i++) {
        var layer = layers[i]
        if (!layer || typeof layer !== "object") continue
        if (layer.w > w) w = layer.w
        if (layer.h > h) h = layer.h
        if (String(level) === "3") top.push(layer)
      }
    }
    if (!(w > 0 && h > 0)) continue
    for (var j = 0; j < top.length; j++)
      if (top[j].namespace !== own && top[j].w >= w && top[j].h >= h) return true
  }
  return false
}

function wholeId(value) {
  var n = Number(value)
  return typeof value !== "boolean" && value !== null && value !== "" && n === Math.floor(n) && n > 0 && n < 1e6 ? n : 0
}

// The dispatcher that moves a window (by event address, or the focused one when the
// address is empty) to a workspace and follows it there. "" when either is not valid.
function moveCommand(address, workspaceId) {
  var id = wholeId(workspaceId)
  if (!id) return ""
  var a = String(address === null || address === undefined ? "" : address)
  if (a === "") return "hl.dsp.window.move({ workspace = " + id + " })"
  if (a.indexOf("0x") !== 0) a = "0x" + a
  if (!/^0x[0-9a-f]{1,16}$/i.test(a)) return ""
  return "hl.dsp.window.move({ workspace = " + id + ", window = \"address:" + a + "\" })"
}

// A window address from an event as "0x…", or "" when it is not one.
function windowAddress(value) {
  var a = String(value)
  if (a.indexOf("0x") !== 0) a = "0x" + a
  return /^0x[0-9a-f]{1,16}$/i.test(a) ? a : ""
}

// After a project was opened from workspace `targetId` (named `targetName`): what one Hyprland
// event means. Two things may be the launch's doing:
//  - a new window on another workspace: `check` is its address, and the caller moves it only
//    when its process started with the launch (clientPid, startedWith);
//  - an app that was already running took the focus to its own workspace. Hyprland sends
//    `urgent` for the window first, which it does not when the user switches workspace.
// `urgent` is the address from the last step, to pass back in. Returns { done, command, check,
// urgent }: `done` ends the watch, `command` is a dispatcher or "".
function placement(eventName, eventData, targetId, targetName, urgent) {
  var id = wholeId(targetId)
  var data = String(eventData === null || eventData === undefined ? "" : eventData)
  var out = { done: !id, command: "", check: "", urgent: urgent || "" }
  if (!id) return out
  if (eventName === "urgent") {
    out.urgent = windowAddress(data)
  } else if (eventName === "openwindow") {
    var parts = data.split(",")
    if (parts.length > 1 && parts[1] !== String(targetName)) out.check = windowAddress(parts[0])
  } else if (eventName === "workspacev2" && out.urgent !== "") {
    var ws = wholeId(data.split(",")[0])
    if (ws && ws !== id) return { done: true, command: moveCommand(out.urgent, id), check: "", urgent: "" }
  }
  return out
}

// The process id of the window at `address` in `hyprctl clients -j`, or 0.
function clientPid(clientsJson, address) {
  var list
  try { list = JSON.parse(String(clientsJson)) } catch (e) { return 0 }
  if (!Array.isArray(list)) return 0
  for (var i = 0; i < list.length; i++) {
    var c = list[i]
    if (c && c.address === address) return typeof c.pid === "number" && c.pid > 0 && c.pid === Math.floor(c.pid) ? c.pid : 0
  }
  return 0
}

// True when a process `ps -o etimes=` calls this many whole seconds old started no earlier
// than a launch `sinceMs` ago (ps rounds down, so up to a second is forgiven).
function startedWith(etimes, sinceMs) {
  var m = /^\s*(\d+)\s*$/.exec(String(etimes))
  return !!m && Number(m[1]) * 1000 <= sinceMs + 1000
}
