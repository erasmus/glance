.pragma library

// The setup selector's state: pure functions, each returning a new state. Never throws.

var MAX_COUNT = 9
var MAX_ROWS = 320
var TEXT_CHARS = 300

function text(v) {
  return typeof v === "string" ? v.slice(0, TEXT_CHARS) : ""
}

function clampCount(n, fallback) {
  var v = Math.floor(Number(n))
  if (!isFinite(v)) v = fallback
  return Math.max(1, Math.min(MAX_COUNT, v))
}

function parseCandidates(raw) {
  var data = null
  try { data = JSON.parse(raw) } catch (e) { data = null }
  if (!data || typeof data !== "object" || Array.isArray(data)) data = {}
  var projects = []
  var list = Array.isArray(data.projects) ? data.projects : []
  for (var i = 0; i < list.length && projects.length < MAX_ROWS; i++) {
    var p = list[i]
    if (!p || typeof p.path !== "string" || p.path.charAt(0) !== "/") continue
    projects.push({
      path: p.path, shown: text(p.shown || p.path), name: text(p.name), lastActivity: text(p.last_activity),
      selected: p.selected === true, recommended: p.recommended === true, added: p.added === true
    })
  }
  var searched = []
  var roots = Array.isArray(data.searched) ? data.searched : []
  for (var j = 0; j < roots.length && j < 20; j++) if (typeof roots[j] === "string") searched.push(text(roots[j]))
  return {
    count: clampCount(data.count || 5, 5), fill: data.fill === true, github: data.github !== false,
    searched: searched, error: text(data.error), projects: projects
  }
}

function copy(state, changes) {
  var out = {}
  for (var k in state) out[k] = state[k]
  for (var c in changes) out[c] = changes[c]
  return out
}

// Ticks as the collector suggests them: the current board, else the recommended, up to count.
function suggestedTicks(projects, count) {
  var current = projects.filter(function (p) { return p.selected })
  var from = current.length > 0 ? current : projects.filter(function (p) { return p.recommended })
  return from.slice(0, count).map(function (p) { return p.path })
}

// A state from fresh candidates. `previous` (or null) keeps what the user already chose.
function begin(data, previous) {
  if (!previous || !previous.touched) {
    var count = previous ? previous.count : data.count
    var state = copy(data, { count: count, touched: false, full: false, ticks: suggestedTicks(data.projects, count) })
    if (previous) { state.fill = previous.fill; state.github = previous.github }
    var added = data.projects.filter(function (p) { return p.added })
    for (var a = 0; a < added.length; a++) if (state.ticks.indexOf(added[a].path) < 0) state = toggle(state, added[a].path)
    return state
  }
  var known = data.projects.map(function (p) { return p.path })
  var next = copy(data, {
    count: previous.count, fill: previous.fill, github: previous.github, touched: true, full: false,
    ticks: previous.ticks.filter(function (t) { return known.indexOf(t) >= 0 })
  })
  for (var i = 0; i < data.projects.length; i++) {
    var p = data.projects[i]
    if (p.added && next.ticks.indexOf(p.path) < 0) next = toggle(next, p.path)
  }
  return next
}

function setCount(state, n) {
  var count = clampCount(n, state.count)
  var ticks = state.touched ? state.ticks.slice() : suggestedTicks(state.projects, count)
  // Trim from the bottom of the list, not by the order of ticking.
  if (ticks.length > count) ticks = ordered(state.projects, ticks).slice(0, count)
  return copy(state, { count: count, ticks: ticks, full: false })
}

function ordered(projects, ticks) {
  return projects.map(function (p) { return p.path }).filter(function (path) { return ticks.indexOf(path) >= 0 })
}

// `full` says a tick was refused because the count is reached.
function toggle(state, path) {
  var at = state.ticks.indexOf(path)
  var ticks = state.ticks.slice()
  if (at >= 0) ticks.splice(at, 1)
  else if (ticks.length >= state.count) return copy(state, { full: true })
  else ticks.push(path)
  return copy(state, { ticks: ticks, touched: true, full: false })
}

// The ticked paths in list order.
function ticked(state) {
  return ordered(state.projects, state.ticks)
}

function rows(state) {
  return state.projects.map(function (p) {
    return { path: p.path, shown: p.shown, name: p.name, lastActivity: p.lastActivity, ticked: state.ticks.indexOf(p.path) >= 0 }
  })
}

function selectArgs(state) {
  return ["select", String(state.count), state.fill ? "1" : "0", state.github ? "1" : "0"].concat(ticked(state))
}
