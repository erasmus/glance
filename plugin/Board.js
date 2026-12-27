.pragma library

// Pure helpers for the Glance overlay: validates and normalises board.json,
// and turns dates and signals into translation keys plus numbers.
// Never throws; strings are passed through untouched (no escaping), only
// shortened to a cap so no one string can make the layout slow.

var MAX_PROJECTS = 9
var MAX_INPUT = 1000000
var STATUS_CHARS = 400
var TEXT_CHARS = 200
var DEFAULT_WINDOW_DAYS = 14
var MAX_WINDOW_DAYS = 3650
var MAX_SESSIONS = 5
var MAX_OTHER = 3
var MAX_STATUS_ITEMS = 5
var MAX_ISSUES = 7
var MAX_LABELS = 3
var LABEL_CHARS = 12
var MAX_WARNINGS = 20
// Data older than this gets its age shown: every open refreshes it, so it should not happen.
var OLD_MS = 5 * 60000

function emptyBoard() {
  return { projects: [], setup: false, generated: "", windowDays: DEFAULT_WINDOW_DAYS, hidden: 0, warnings: [] }
}

function isObject(v) {
  return v !== null && typeof v === "object" && !Array.isArray(v)
}

function str(v) {
  if (v === null || v === undefined) return ""
  if (typeof v === "object") {
    try {
      var json = JSON.stringify(v)
      return json === undefined ? "" : json
    } catch (e) {
      return ""
    }
  }
  return String(v)
}

// str(v) cut to `max` characters, never leaving half a surrogate pair at the end.
function capped(v, max) {
  var s = str(v)
  if (s.length <= max) return s
  s = s.slice(0, max)
  var last = s.charCodeAt(s.length - 1)
  return last >= 0xD800 && last <= 0xDBFF ? s.slice(0, -1) : s
}

function text(v) {
  return capped(v, TEXT_CHARS)
}

function num(v) {
  var n = Number(v)
  return (typeof v === "number" || typeof v === "string") && isFinite(n) && n > 0 ? n : 0
}

function strList(v, max) {
  var out = []
  if (!Array.isArray(v)) return out
  for (var i = 0; i < v.length && out.length < max; i++) {
    if (v[i] === null || v[i] === undefined) continue
    out.push(text(v[i]))
  }
  return out
}

function objectItems(v, max, make) {
  var out = []
  if (!Array.isArray(v)) return out
  for (var i = 0; i < v.length && out.length < max; i++) {
    if (isObject(v[i])) out.push(make(v[i]))
  }
  return out
}

// A label name cut to LABEL_CHARS characters, the last one "…" when cut.
function labelName(name) {
  var s = str(name)
  return s.length > LABEL_CHARS ? s.slice(0, LABEL_CHARS - 1) + "…" : s
}

// The first MAX_LABELS label names, capped, with their raw values; a name
// that caps to one already kept is skipped.
function boundedLabels(labels) {
  var out = []
  if (!isObject(labels)) return out
  var names = Object.keys(labels)
  var seen = Object.create(null)
  for (var i = 0; i < names.length && out.length < MAX_LABELS; i++) {
    var name = labelName(names[i])
    if (seen[name]) continue
    seen[name] = true
    out.push({ name: name, value: labels[names[i]] })
  }
  return out
}

function logDate(v) {
  return typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : ""
}

function prUrl(v) {
  return typeof v === "string" && v.indexOf("https://github.com/") === 0 ? v : ""
}

// One open issue, or null when its number or title is malformed.
function issueItem(it) {
  if (!isObject(it)) return null
  var n = it.number
  if (typeof n !== "number" || !isFinite(n) || n < 1 || Math.floor(n) !== n) return null
  if (typeof it.title !== "string") return null
  var c = it.comments
  return {
    number: n, title: text(it.title),
    updated: typeof it.updated === "string" ? text(it.updated) : "",
    comments: typeof c === "number" && isFinite(c) && c > 0 ? Math.floor(c) : 0,
    url: prUrl(it.url)
  }
}

function normalizeBlock(b) {
  if (!isObject(b)) return null
  var items
  if (b.kind === "sessions") {
    items = objectItems(b.items, MAX_SESSIONS, function (it) {
      return { title: text(it.title), lastActive: text(it.last_active), prUrl: prUrl(it.pr_url) }
    })
    return items.length ? { kind: "sessions", items: items } : null
  }
  if (b.kind === "log") {
    items = objectItems(b.items, MAX_OTHER, function (it) {
      return { date: logDate(it.date), title: text(it.title) }
    })
    return items.length ? { kind: "log", items: items } : null
  }
  if (b.kind === "files") {
    items = objectItems(b.items, MAX_OTHER, function (it) {
      return { path: text(it.path), modified: text(it.modified) }
    })
    return items.length
      ? { kind: "files", label: b.label === "opened" ? "opened" : "changed", items: items }
      : null
  }
  if (b.kind === "issues") {
    items = []
    var raw = Array.isArray(b.items) ? b.items : []
    for (var i = 0; i < raw.length && items.length < MAX_ISSUES; i++) {
      var issue = issueItem(raw[i])
      if (issue) items.push(issue)
    }
    return items.length
      ? { kind: "issues", sort: b.sort === "comments" ? "comments" : "recent", items: items }
      : null
  }
  if (b.kind === "status") {
    var status = capped(b.status, STATUS_CHARS)
    var questions = strList(b.questions, MAX_STATUS_ITEMS)
    var next = strList(b.next, MAX_STATUS_ITEMS)
    if (status === "" && questions.length === 0 && next.length === 0) return null
    return {
      kind: "status", updated: text(b.updated), stale: !!b.stale,
      status: status, questions: questions, next: next
    }
  }
  return null
}

function normalizeSignals(s) {
  var out = {}
  if (!isObject(s)) return out
  if (isObject(s.git)) {
    out.git = {
      dirty: !!s.git.dirty, worktrees: num(s.git.worktrees),
      subject: text(s.git.subject), lastCommit: text(s.git.last_commit)
    }
  }
  if (isObject(s.github)) {
    var labels = {}
    var kept = boundedLabels(s.github.labels)
    for (var i = 0; i < kept.length; i++) labels[kept[i].name] = num(kept[i].value)
    out.github = {
      issues: num(s.github.issues), prs: num(s.github.prs),
      labels: labels, old: !!s.github.old, fetched: text(s.github.fetched)
    }
  }
  if (isObject(s.wiki)) {
    out.wiki = { inbox: num(s.wiki.inbox) }
  }
  return out
}

// Work-this-week numbers. changesWeek is -1 when the key is absent (not a vault).
// days is always exactly 7 non-negative finite numbers, oldest first.
function normalizeActivity(a) {
  var days = []
  var out = { sessionsWeek: 0, commitsWeek: 0, changesWeek: -1, days: [0, 0, 0, 0, 0, 0, 0] }
  if (!isObject(a)) return out
  out.sessionsWeek = num(a.sessions_week)
  out.commitsWeek = num(a.commits_week)
  if (Object.prototype.hasOwnProperty.call(a, "changes_week")) out.changesWeek = num(a.changes_week)
  if (Array.isArray(a.days)) {
    var from = Math.max(0, a.days.length - 7)
    for (var i = from; i < a.days.length; i++) days.push(num(a.days[i]))
    while (days.length < 7) days.unshift(0)
    out.days = days
  }
  return out
}

// A palette key name from the project's config ("bright_cyan"); anything else is "".
function colorName(v) {
  return typeof v === "string" && /^[a-z_]{1,20}$/.test(v) ? v : ""
}

function normalizeProject(p) {
  if (!isObject(p)) return null
  if (typeof p.slug !== "string" || typeof p.name !== "string" || typeof p.path !== "string") return null
  var blocks = []
  if (Array.isArray(p.blocks)) {
    for (var j = 0; j < p.blocks.length; j++) {
      var block = normalizeBlock(p.blocks[j])
      if (block) blocks.push(block)
    }
  }
  return {
    slug: p.slug, name: text(p.name), path: p.path, pinned: !!p.pinned,
    weight: num(p.weight), activity: normalizeActivity(p.activity),
    lastActivity: text(p.last_activity),
    blocks: blocks, signals: normalizeSignals(p.signals),
    color: colorName(p.color)
  }
}

// The empty-state window: a whole number of days from 1 to MAX_WINDOW_DAYS, else the default.
function windowDays(v) {
  var n = typeof v === "number" && isFinite(v) ? Math.floor(v) : 0
  return n >= 1 && n <= MAX_WINDOW_DAYS ? n : DEFAULT_WINDOW_DAYS
}

function warningList(v) {
  var out = []
  if (!Array.isArray(v)) return out
  for (var i = 0; i < v.length && out.length < MAX_WARNINGS; i++)
    if (typeof v[i] === "string" && v[i] !== "") out.push(text(v[i]))
  return out
}

function parseBoard(raw) {
  try {
    if (typeof raw !== "string" || raw.length > MAX_INPUT) return emptyBoard()
    var data = JSON.parse(raw)
    if (!isObject(data) || data.version !== 1 || !Array.isArray(data.projects)) return emptyBoard()
    var projects = []
    for (var i = 0; i < data.projects.length && projects.length < MAX_PROJECTS; i++) {
      var p = normalizeProject(data.projects[i])
      if (p) projects.push(p)
    }
    return {
      projects: projects, setup: data.setup === true, generated: text(data.generated), windowDays: windowDays(data.window_days),
      hidden: Math.floor(num(data.hidden)), warnings: warningList(data.warnings)
    }
  } catch (e) {
    return emptyBoard()
  }
}

// A copy of a parsed board with one project's pinned flag set, so a second
// `p` before the collector answers reads the flag the first one asked for.
// Order is kept: re-ranking waits for the collector's board.
function withPinned(board, slug, pinned) {
  if (!isObject(board) || !Array.isArray(board.projects)) return emptyBoard()
  var projects = []
  for (var i = 0; i < board.projects.length; i++) {
    var p = board.projects[i]
    if (isObject(p) && p.slug === slug) {
      var copy = {}
      for (var k in p) if (Object.prototype.hasOwnProperty.call(p, k)) copy[k] = p[k]
      copy.pinned = !!pinned
      projects.push(copy)
    } else {
      projects.push(p)
    }
  }
  return withProjects(board, projects, board.hidden)
}

function withProjects(board, projects, hidden) {
  return {
    projects: projects, setup: board.setup === true, generated: board.generated, windowDays: board.windowDays,
    hidden: hidden, warnings: board.warnings
  }
}

// A copy of a parsed board without one project, so a hidden tile leaves at once.
function withoutProject(board, slug) {
  if (!isObject(board) || !Array.isArray(board.projects)) return emptyBoard()
  var projects = board.projects.filter(function (p) { return p.slug !== slug })
  return withProjects(board, projects, board.hidden + board.projects.length - projects.length)
}

// The slugs of the first `count` projects as a set with no inherited names, so a project
// called "constructor" is only in it when it is on the board.
function slugSet(projects, count) {
  var out = Object.create(null)
  for (var i = 0; i < projects.length && i < count; i++) out[projects[i].slug] = true
  return out
}

// What the header says about the data, the most important thing only: {key, age, text} with
// `key` a translation key or "", `age` the ISO time whose age goes in it and `text` a message
// from the collector. state is {collecting, error, generated, warnings, nowMs}.
function freshness(state) {
  var made = Date.parse(state.generated)
  if (state.error !== "") return { key: "fresh.failed", age: isFinite(made) ? state.generated : "", text: state.error }
  if (state.collecting) return { key: "fresh.refreshing", age: "", text: "" }
  if (state.warnings.length > 0) return { key: "fresh.warning", age: "", text: state.warnings[0] }
  if (state.nowMs - made >= OLD_MS) return { key: "fresh.updated", age: state.generated, text: "" }
  return { key: "", age: "", text: "" }
}

// Age of an ISO date as a translation key and a count.
function ageText(iso, nowMs) {
  var t = typeof iso === "string" && iso !== "" ? Date.parse(iso) : NaN
  if (!isFinite(t)) return { key: "", n: 0 }
  var diff = Number(nowMs) - t
  if (!isFinite(diff)) return { key: "", n: 0 }
  var minutes = Math.floor(diff / 60000)
  if (diff < 0 || minutes < 1) return { key: "age.now", n: 0 }
  if (minutes < 60) return { key: "age.minutes", n: minutes }
  var hours = Math.floor(diff / 3600000)
  if (hours < 24) return { key: "age.hours", n: hours }
  return { key: "age.days", n: Math.floor(diff / 86400000) }
}

// Bottom-line items for a normalised signals object, zero values omitted.
function signalParts(signals) {
  var parts = []
  var s = isObject(signals) ? signals : {}
  var gh = isObject(s.github) ? s.github : null
  var git = isObject(s.git) ? s.git : null
  if (gh) {
    var labels = boundedLabels(gh.labels)
    for (var i = 0; i < labels.length; i++) {
      var n = num(labels[i].value)
      if (n > 0) parts.push({ key: "signal.label", n: n, label: labels[i].name })
    }
  }
  if (gh && num(gh.issues) > 0) parts.push({ key: "signal.issues", n: num(gh.issues) })
  if (gh && num(gh.prs) > 0) parts.push({ key: "signal.prs", n: num(gh.prs) })
  if (git && num(git.worktrees) > 1) parts.push({ key: "signal.worktrees", n: num(git.worktrees) })
  if (git && git.dirty) parts.push({ key: "signal.uncommitted", n: 1 })
  if (isObject(s.wiki) && num(s.wiki.inbox) > 0) parts.push({ key: "signal.inbox", n: num(s.wiki.inbox) })
  return parts
}

// ---- Boxes (design/look.md sections 1 and 9) ----

// How many of the projects get a large box; the rest are slim.
var MAX_LARGE = 4
// Waiting lines in a large box when there is room.
var BOX_ITEMS = 3

// Boxes per row, top to bottom: large ones two by two, then slim ones up to three.
// `maxLarge` (4, 2 or 0; default 4) is how many may be large.
function boxRows(count, maxLarge) {
  if (typeof count !== "number" || !isFinite(count) || count < 1) return []
  var n = Math.min(MAX_PROJECTS, Math.floor(count))
  var rows = []
  var big = Math.min(n, maxLarge === undefined ? MAX_LARGE : maxLarge)
  for (var left = big; left > 0; left -= 2) rows.push({ large: true, n: Math.min(2, left) })
  var slim = n - big
  while (slim > 0) {
    // Four slim boxes go two and two, not three and one.
    var take = slim === 4 ? 2 : Math.min(3, slim)
    rows.push({ large: false, n: take })
    slim -= take
  }
  return rows
}

function wholeNumber(v) {
  return typeof v === "number" && isFinite(v) && v > 0 ? Math.floor(v) : 0
}

// Integer pixel edges of `cells` cells with `gap` between them inside `total`
// pixels. Cell sizes differ by at most 1 px; the last cell ends exactly at total.
function cellEdges(total, cells, gap) {
  var room = Math.max(0, total - gap * (cells - 1))
  var starts = []
  var ends = []
  var pos = 0
  for (var i = 0; i < cells; i++) {
    var size = Math.floor(room * (i + 1) / cells) - Math.floor(room * i / cells)
    starts.push(pos)
    ends.push(pos + size)
    pos += size + gap
  }
  return { starts: starts, ends: ends }
}

// Where the boxes of `count` projects go: {rects: [{x, y, w, h, large}], height}, project i
// in rects[i]. Every row fills `width`, except that a single project gets one centred box.
function boxLayout(count, width, largeH, slimH, gap, maxLarge) {
  var rows = boxRows(count, maxLarge)
  var g = wholeNumber(gap)
  var W = wholeNumber(width)
  var out = []
  var y = 0
  for (var i = 0; i < rows.length; i++) {
    var h = wholeNumber(rows[i].large ? largeH : slimH)
    if (i > 0) y += g
    if (rows.length === 1 && rows[0].n === 1 && rows[0].large) {
      var w = Math.floor(W * 0.6)
      out.push({ x: Math.floor((W - w) / 2), y: y, w: w, h: h, large: true })
    } else {
      var cells = cellEdges(W, rows[i].n, g)
      for (var c = 0; c < rows[i].n; c++)
        out.push({ x: cells.starts[c], y: y, w: cells.ends[c] - cells.starts[c], h: h, large: rows[i].large })
    }
    y += h
  }
  return { rects: out, height: y }
}

// How many boxes can be large (4, 2 or none) with every row still inside `room`.
function largeBoxes(count, room, largeH, slimH, gap) {
  for (var large = MAX_LARGE; large > 0; large -= 2) {
    var rows = boxRows(count, large)
    var h = gap * Math.max(0, rows.length - 1)
    for (var i = 0; i < rows.length; i++) h += rows[i].large ? largeH : slimH
    if (h <= room) return large
  }
  return 0
}

// How many waiting lines the large boxes can hold for all rows to fit `room`: BOX_ITEMS, or
// fewer on a low screen, but at least 1. A large box is `largeBase` plus `itemH` per line.
function boxItems(count, room, largeBase, itemH, slimH, gap, maxLarge) {
  var rows = boxRows(count, maxLarge)
  for (var k = BOX_ITEMS; k > 1; k--) {
    var h = gap * Math.max(0, rows.length - 1)
    for (var i = 0; i < rows.length; i++) h += rows[i].large ? largeBase + itemH * k : slimH
    if (h <= room) return k
  }
  return 1
}

// ---- What is waiting, and the latest work ----

function blockOf(project, kind) {
  var blocks = isObject(project) && Array.isArray(project.blocks) ? project.blocks : []
  for (var i = 0; i < blocks.length; i++) if (blocks[i].kind === kind) return blocks[i]
  return null
}

// A next step without its "(you)" mark, and whether it had one: only the owner can do it.
function stepText(step) {
  var s = str(step)
  var m = s.match(/^\(you\)\s*:?\s*(\S[\s\S]*)$/i)
  return m ? { text: m[1], mine: true } : { text: s, mine: false }
}

// What waits for the owner in a normalised project, as [{kind, text, n}]: open questions, next
// steps marked "(you)", then the notes in a wiki's inbox (text "", n their number).
function waiting(project) {
  var out = []
  var status = blockOf(project, "status")
  if (status) {
    var i
    for (i = 0; i < status.questions.length; i++) out.push({ kind: "question", text: status.questions[i], n: 0 })
    for (i = 0; i < status.next.length; i++) {
      var step = stepText(status.next[i])
      if (step.mine) out.push({ kind: "step", text: step.text, n: 0 })
    }
  }
  var wiki = isObject(project) && isObject(project.signals) ? project.signals.wiki : null
  if (isObject(wiki) && wiki.inbox > 0) out.push({ kind: "inbox", text: "", n: Math.floor(wiki.inbox) })
  return out
}

function waitingTotal(projects) {
  var n = 0
  for (var i = 0; Array.isArray(projects) && i < projects.length; i++) n += waiting(projects[i]).length
  return n
}

// The last thing done in a normalised project, {title, when, pr}: the newer of its last
// session and last commit (a commit's trailing "(#12)" becomes `pr`), else the newest log entry.
function latest(project) {
  var none = { title: "", when: "", pr: "" }
  if (!isObject(project)) return none
  var sessions = blockOf(project, "sessions")
  var s = sessions ? sessions.items[0] : null
  var git = isObject(project.signals) && isObject(project.signals.git) ? project.signals.git : null
  if (git && git.subject && !(s && Date.parse(s.lastActive) >= Date.parse(git.lastCommit))) {
    var m = git.subject.match(/^(.*\S)\s*\(#(\d{1,6})\)$/)
    return { title: m ? m[1] : git.subject, when: git.lastCommit, pr: m ? "#" + m[2] : "" }
  }
  if (s) return { title: s.title, when: s.lastActive, pr: prNumber(s.prUrl) }
  var log = blockOf(project, "log")
  return log ? { title: log.items[0].title, when: project.lastActivity || log.items[0].date, pr: "" } : none
}

// The queue as rows for ScrollList: a heading "decide" with every open question, then "do" with
// the owner's steps and inboxes. The first item of each project in board order, then the second
// of each, and so on. {kind: "heading", key, count} or {kind, text, n, slug, rank}, all with
// {id, selectable}.
function queueRows(projects) {
  var decide = []
  var todo = []
  if (!Array.isArray(projects)) return []
  for (var i = 0; i < projects.length; i++) {
    var items = waiting(projects[i])
    var at = { decide: 0, todo: 0 }
    for (var k = 0; k < items.length; k++) {
      var question = items[k].kind === "question"
      var turn = question ? at.decide++ : at.todo++
      var row = {
        kind: items[k].kind, text: items[k].text, n: items[k].n, slug: projects[i].slug, rank: i, selectable: true,
        id: items[k].kind + ":" + projects[i].slug + ":" + items[k].text
      }
      ;(question ? decide : todo).push({ turn: turn, row: row })
    }
  }
  var out = []
  var seen = Object.create(null)
  var add = function (key, list) {
    if (list.length === 0) return
    list.sort(function (a, b) { return a.turn - b.turn || a.row.rank - b.row.rank })
    out.push({ kind: "heading", id: "h:" + key, key: key, count: list.length, selectable: false })
    for (var j = 0; j < list.length; j++) {
      var base = list[j].row.id
      for (var n = 2; seen[list[j].row.id]; n++) list[j].row.id = base + "#" + n
      seen[list[j].row.id] = true
      out.push(list[j].row)
    }
  }
  add("decide", decide)
  add("do", todo)
  return out
}

// Arrow navigation (look.md section 9). Candidates lie wholly on that side of
// the current tile. Score = gap along the axis + 2 * centre offset across it
// (0 when the tiles overlap across the axis). Lowest score wins; ties go to
// the lower index (higher rank). No candidate: `index` is returned unchanged.
function neighbor(rects, index, direction) {
  if (!Array.isArray(rects) || typeof index !== "number" || !isObject(rects[index])) return index
  var horizontal = direction === "left" || direction === "right"
  if (!horizontal && direction !== "up" && direction !== "down") return index
  var cur = rects[index]
  var best = -1
  var bestScore = 0
  for (var i = 0; i < rects.length; i++) {
    var r = rects[i]
    if (i === index || !isObject(r)) continue
    var gap
    if (direction === "right") gap = r.x - (cur.x + cur.w)
    else if (direction === "left") gap = cur.x - (r.x + r.w)
    else if (direction === "down") gap = r.y - (cur.y + cur.h)
    else gap = cur.y - (r.y + r.h)
    if (!(gap >= 0)) continue
    var curLo = horizontal ? cur.y : cur.x
    var curLen = horizontal ? cur.h : cur.w
    var lo = horizontal ? r.y : r.x
    var len = horizontal ? r.h : r.w
    var offset = 0
    if (!(lo < curLo + curLen && curLo < lo + len)) {
      offset = Math.abs((lo + len / 2) - (curLo + curLen / 2))
    }
    var score = gap + 2 * offset
    if (best < 0 || score < bestScore) {
      best = i
      bestScore = score
    }
  }
  return best < 0 ? index : best
}

// FNV-1a (32 bit, over the UTF-8 bytes of the slug) modulo the palette size.
// The QML side supplies the fixed colour list, walks the board in weight order
// taking the next free entry when this one is taken, and applies config overrides.
function colorIndexFor(slug, paletteSize) {
  var size = Math.floor(Number(paletteSize))
  if (!isFinite(size) || size < 1) return 0
  var bytes = unescape(encodeURIComponent(typeof slug === "string" ? slug : ""))
  var h = 2166136261
  for (var i = 0; i < bytes.length; i++) {
    h = (h ^ bytes.charCodeAt(i)) >>> 0
    h = (h + (h << 1) + (h << 4) + (h << 7) + (h << 8) + (h << 24)) >>> 0
  }
  return h % size
}

// ---- Overlay helpers (design/look.md sections 2, 4, 7) ----

var PROJECT_COLORS = ["blue", "magenta", "green", "bright_cyan", "orange", "bright_magenta"]
// Stale and danger; never a project colour.
var RESERVED_COLORS = ["yellow", "red"]

// Colour names for projects in weight order. `available` maps palette names
// the theme defines to a truthy value. A configured colour the palette has
// wins (claimed first); the rest take PROJECT_COLORS[colorIndexFor(slug)] or
// the next free entry. When every entry is taken a colour is reused; with no
// entry in the palette at all the name is "".
function projectColors(projects, available) {
  var out = []
  if (!Array.isArray(projects)) return out
  var has = Object.create(null)
  if (isObject(available)) for (var key in available)
    if (Object.prototype.hasOwnProperty.call(available, key)) has[key] = available[key]
  var taken = Object.create(null)
  for (var i = 0; i < projects.length; i++) {
    var c = isObject(projects[i]) && typeof projects[i].color === "string" ? projects[i].color : ""
    if (c !== "" && has[c] && RESERVED_COLORS.indexOf(c) < 0) {
      out.push(c)
      taken[c] = true
    } else {
      out.push(null)
    }
  }
  var n = PROJECT_COLORS.length
  for (var j = 0; j < projects.length; j++) {
    if (out[j] !== null) continue
    var start = colorIndexFor(isObject(projects[j]) ? projects[j].slug : "", n)
    var pick = ""
    var reuse = ""
    for (var k = 0; k < n; k++) {
      var name = PROJECT_COLORS[(start + k) % n]
      if (!has[name]) continue
      if (reuse === "") reuse = name
      if (!taken[name]) { pick = name; break }
    }
    if (pick === "") pick = reuse
    if (pick !== "") taken[pick] = true
    out[j] = pick
  }
  return out
}

// Indexes of the signal items to show (look.md section 7). Each item has a
// `drop` rank: lower ranks go first and 0 only when nothing else is left to
// drop; then items go whole from the end.
function keepSignals(items, widths, gap, room) {
  var kept = []
  if (!Array.isArray(items)) return kept
  for (var i = 0; i < items.length; i++) kept.push(i)
  function total() {
    var w = 0
    for (var k = 0; k < kept.length; k++) w += (widths[kept[k]] || 0) + (k > 0 ? gap : 0)
    return w
  }
  while (kept.length > 0 && total() > room) {
    var victim = -1
    for (var j = 0; j < kept.length; j++) {
      var d = items[kept[j]].drop
      if (d > 0 && (victim < 0 || d < items[kept[victim]].drop)) victim = j
    }
    // Only never-drop items left and still too wide: drop whole items from
    // the end rather than let the tile cut one through the middle.
    kept.splice(victim < 0 ? kept.length - 1 : victim, 1)
  }
  return kept
}

function prNumber(url) {
  var m = typeof url === "string" ? /\/pull\/(\d{1,6})(?:[/?#]|$)/.exec(url) : null
  return m ? "#" + m[1] : ""
}

function tildePath(path, home) {
  var p = str(path)
  var h = str(home).replace(/\/+$/, "")
  if (h === "") return p
  if (p === h) return "~"
  return p.indexOf(h + "/") === 0 ? "~" + p.slice(h.length) : p
}

// ---- legibility ----

// [r, g, b] of "#rrggbb", or null.
function rgb(hex) {
  var m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(String(hex))
  return m ? [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)] : null
}

function luminance(c) {
  var l = c.map(function (v) {
    v /= 255
    return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)
  })
  return 0.2126 * l[0] + 0.7152 * l[1] + 0.0722 * l[2]
}

// WCAG contrast ratio of two "#rrggbb" colours, 0 when either is not one.
function contrast(a, b) {
  var x = rgb(a)
  var y = rgb(b)
  if (!x || !y) return 0
  var p = luminance(x)
  var q = luminance(y)
  return (Math.max(p, q) + 0.05) / (Math.min(p, q) + 0.05)
}

// `dim` moved toward `light` only as far as it takes to reach `ratio` on `background`; `light`
// itself when no mix does, and `dim` untouched when a colour cannot be read.
function readable(dim, light, background, ratio) {
  var from = rgb(dim)
  var to = rgb(light)
  if (!from || !to || !rgb(background)) return dim
  for (var step = 0; step <= 20; step++) {
    var mix = "#" + from.map(function (v, i) {
      var part = Math.round(v + (to[i] - v) * step / 20).toString(16)
      return part.length < 2 ? "0" + part : part
    }).join("")
    if (contrast(mix, background) >= ratio) return mix
  }
  return light
}

// Type is designed for a 1440 px high screen and shrinks with lower ones, to 0.7 at least.
function typeScale(height) {
  return height > 0 ? Math.max(0.7, Math.min(1, height / 1440)) : 1
}
