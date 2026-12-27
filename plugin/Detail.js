.pragma library
.import "Board.js" as Board

// Pure helpers for the Glance overlay's full-screen detail views: validates and normalises
// detail/<slug>.json (contract version 1), lays out the wiki map, builds the row lists of the
// code view and the area view, moves the selection, and builds the commands Enter runs.
// Never throws. Strings are passed through untouched (no escaping), only capped, exactly as
// Board.js does; the views must show them with the plain-text component.
//
// Shapes returned to the views use the overlay's camelCase names (see parseDetail).

var MAX_INPUT = 2000000
var STATUS_LINE_CHARS = 400
var DEFAULT_WINDOW = 14
var MAX_WINDOW = 366
var MAX_SESSIONS = 20
var MAX_STATUS_ITEMS = 20
var MAX_ISSUES = 20
var MAX_PRS = 20
var MAX_COMMITS = 15
var MAX_BRANCHES = 20
var MAX_AREAS = 40
var MAX_PAGES = 60
var MAX_LOG = 10
var MAX_FILES = 20
var MAX_TOTALS = 40
var GITHUB = "https://github.com/"
var MAX_URL = 2000
var MAX_ID = 500

var isObject = Board.isObject
var text = Board.text
var num = Board.num

// ---- parsing --------------------------------------------------------------------------------

function strings(v, max, chars) {
  var out = []
  if (!Array.isArray(v)) return out
  for (var i = 0; i < v.length && out.length < max; i++) {
    if (typeof v[i] !== "string" || v[i] === "") continue
    out.push(Board.capped(v[i], chars))
  }
  return out
}

function items(v, max, make) {
  var out = []
  if (!Array.isArray(v)) return out
  for (var i = 0; i < v.length && out.length < max; i++) {
    var item = isObject(v[i]) ? make(v[i]) : null
    if (item) out.push(item)
  }
  return out
}

function positiveInt(n) {
  return typeof n === "number" && isFinite(n) && n >= 1 && Math.floor(n) === n
}

// The URL when urlCommand would open it (a GitHub https address without whitespace or control
// characters) and it is at most 2000 characters, else "". A row is only tagged "open-url" when
// Enter can really open it.
function githubUrl(v) {
  return typeof v === "string" && v.length <= MAX_URL && urlCommand(v) !== null ? v : ""
}

// True when `file` is a path inside the vault the overlay may hand to Obsidian: a string ending
// in ".md", not starting with "/", with no ".." segment, no backslash and no NUL.
function safePageFile(file) {
  if (typeof file !== "string" || file === "" || file.charAt(0) === "/") return false
  if (file.indexOf("\u0000") >= 0 || file.indexOf("\\") >= 0) return false
  if (!/\.md$/i.test(file)) return false
  var parts = file.split("/")
  for (var i = 0; i < parts.length; i++) if (parts[i] === "..") return false
  return true
}

function windowOf(v) {
  var n = typeof v === "number" && isFinite(v) ? Math.floor(v) : 0
  return n >= 1 && n <= MAX_WINDOW ? n : DEFAULT_WINDOW
}

// Exactly `length` non-negative numbers, the newest (last) ones kept, zeros in front.
function days(v, length) {
  var out = []
  var list = Array.isArray(v) ? v : []
  for (var i = Math.max(0, list.length - length); i < list.length; i++) out.push(num(list[i]))
  while (out.length < length) out.unshift(0)
  return out
}

function session(it) {
  if (typeof it.title !== "string") return null
  return { title: text(it.title), lastActive: text(it.last_active), prUrl: githubUrl(it.pr_url) }
}

function issue(it) {
  var i = Board.issueItem(it)
  return i ? { number: i.number, title: i.title, updated: i.updated, comments: i.comments, url: githubUrl(i.url) } : null
}

function pr(it) {
  if (!positiveInt(it.number) || typeof it.title !== "string") return null
  return { number: it.number, title: text(it.title), updated: typeof it.updated === "string" ? text(it.updated) : "", url: githubUrl(it.url) }
}

function commit(it) {
  if (typeof it.subject !== "string") return null
  return {
    subject: text(it.subject), when: typeof it.when === "string" ? text(it.when) : "",
    branch: typeof it.branch === "string" ? text(it.branch) : "", url: githubUrl(it.url)
  }
}

function branch(it) {
  if (typeof it.name !== "string" || it.name === "") return null
  return { name: text(it.name), when: typeof it.when === "string" ? text(it.when) : "", worktree: !!it.worktree, current: !!it.current, url: githubUrl(it.url) }
}

function statusOf(s) {
  if (!isObject(s)) return null
  var out = {
    updated: text(s.updated), stale: !!s.stale,
    lines: strings(s.status, MAX_STATUS_ITEMS, STATUS_LINE_CHARS),
    questions: strings(s.questions, MAX_STATUS_ITEMS, STATUS_LINE_CHARS),
    next: strings(s.next, MAX_STATUS_ITEMS, STATUS_LINE_CHARS)
  }
  return out.lines.length || out.questions.length || out.next.length ? out : null
}

function issuesOf(b) {
  if (!isObject(b)) return null
  return { sort: b.sort === "comments" ? "comments" : "recent", items: items(b.items, MAX_ISSUES, issue) }
}

function logItem(it) {
  return { date: Board.logDate(it.date), title: text(it.title) }
}

function fileItem(it) {
  return { path: text(it.path), modified: text(it.modified) }
}

function page(it) {
  if (!safePageFile(it.file) || it.file.length > MAX_ID) return null
  return {
    label: text(it.label), file: it.file, description: text(it.description),
    modified: text(it.modified), group: text(it.group)
  }
}

function areasOf(v) {
  var out = []
  var seen = {}
  if (!Array.isArray(v)) return out
  for (var i = 0; i < v.length && out.length < MAX_AREAS; i++) {
    var a = v[i]
    if (!isObject(a) || typeof a.id !== "string" || a.id === "" || a.id.length > MAX_ID || seen["$" + a.id]) continue
    var pages = items(a.pages, MAX_PAGES, page)
    if (pages.length === 0) continue
    seen["$" + a.id] = true
    out.push({
      id: a.id, name: text(a.name), section: text(a.section), description: text(a.description),
      weight: num(a.weight), changedWeek: num(a.changed_week), pages: pages
    })
  }
  return out
}

function totalsOf(v) {
  return items(v, MAX_TOTALS, function (it) {
    if (it.type === null || it.type === undefined || !(num(it.count) > 0)) return null
    return { type: text(it.type), count: num(it.count) }
  })
}

// Fields every detail has, from a raw file object or null when the identity is malformed.
function commonOf(d, windowDays) {
  if (typeof d.slug !== "string" || typeof d.name !== "string" || typeof d.path !== "string") return null
  return {
    version: 1, kind: d.kind, partial: false, generated: text(d.generated), slug: d.slug,
    name: text(d.name), path: d.path, color: Board.colorName(d.color), pinned: !!d.pinned,
    signals: Board.normalizeSignals(d.signals), weight: num(d.weight),
    windowDays: windowDays
  }
}

// detail/<slug>.json (a string) -> the detail object, or null when the text is not a string,
// is over 2 000 000 characters, is not JSON, is not version 1, has an unknown kind, or its
// slug/name/path are malformed. Every other field is type-checked and capped; malformed
// list items are dropped. Shape (camelCase; [] and "" stand in for absent values):
//   common: {version: 1, kind: "code"|"wiki", partial: false, generated, slug, name, path,
//            color, pinned, signals (as Board.parseBoard), weight, windowDays}
//   code:   sessions: [{title, lastActive, prUrl}]                     (<= 20)
//           status: null | {updated, stale, lines: [], questions: [], next: []}  (<= 20 each)
//           issues: null | {sort: "recent"|"comments", items: [{number, title, updated, comments, url}]}
//           prs: [{number, title, updated, url}]   commits: [{subject, when, branch, url}]
//           branches: [{name, when, worktree, current, url}]
//           activity: {days: [windowDays numbers, oldest first], sessionsWeek, commitsWeek}
//   wiki:   mapFile, catalogFile, missing ("" or the map file name when the map gives no areas),
//           missingReason ("" with no missing map, else "empty" when the file read but had no
//           area with a page, "unreadable" otherwise: also for an older or unknown reason),
//           vault,
//           areas: [{id, name, section, description, weight, changedWeek,
//                    pages: [{label, file, description, modified, group}]}]  (file order kept)
//           log: [{date, title}], files: [{path, modified}], inbox, totals: [{type, count}]
// URLs are "" unless they start with https://github.com/; page files fail safePageFile ->
// the page is dropped, and an area left with no page is dropped.
function parseDetail(raw) {
  try {
    if (typeof raw !== "string" || raw.length > MAX_INPUT) return null
    var d = JSON.parse(raw)
    if (!isObject(d) || d.version !== 1 || (d.kind !== "code" && d.kind !== "wiki")) return null
    var w = windowOf(d.window_days)
    var out = commonOf(d, w)
    if (!out) return null
    if (d.kind === "code") {
      var act = isObject(d.activity) ? d.activity : {}
      out.sessions = items(d.sessions, MAX_SESSIONS, session)
      out.status = statusOf(d.status)
      out.issues = issuesOf(d.issues)
      out.prs = items(d.prs, MAX_PRS, pr)
      out.commits = items(d.commits, MAX_COMMITS, commit)
      out.branches = items(d.branches, MAX_BRANCHES, branch)
      out.activity = { days: days(act.days, w), sessionsWeek: num(act.sessions_week), commitsWeek: num(act.commits_week) }
    } else {
      out.mapFile = text(d.map_file)
      out.catalogFile = text(d.catalog_file)
      out.missing = typeof d.missing === "string" ? text(d.missing) : ""
      out.missingReason = out.missing === "" ? "" : d.missing_reason === "empty" ? "empty" : "unreadable"
      out.vault = typeof d.vault === "string" ? text(d.vault) : ""
      out.areas = areasOf(d.areas)
      out.log = items(d.log, MAX_LOG, logItem)
      out.files = items(d.files, MAX_FILES, fileItem)
      out.inbox = num(d.inbox)
      out.totals = totalsOf(d.totals)
    }
    return out
  } catch (e) {
    return null
  }
}

function blockOf(project, kind) {
  var blocks = Array.isArray(project.blocks) ? project.blocks : []
  for (var i = 0; i < blocks.length; i++) if (isObject(blocks[i]) && blocks[i].kind === kind) return blocks[i]
  return null
}

function copyItems(block) {
  return block && Array.isArray(block.items) ? block.items.slice() : []
}

// A project from Board.parseBoard -> a detail of the same shape as parseDetail's, with
// partial: true, for the "Gathering…" state before the detail file exists or parses.
// kind is "wiki" when the board marks the project a vault (changesWeek >= 0 or signals.wiki).
// windowDays is 7 (the board carries a week of days); lists the board lacks are [] and the
// wiki's missing/missingReason/vault/mapFile are "".
// Not a board project -> null.
function detailFromBoard(project) {
  if (!isObject(project) || typeof project.slug !== "string" || typeof project.name !== "string") return null
  if (typeof project.path !== "string") return null
  var act = isObject(project.activity) ? project.activity : {}
  var signals = isObject(project.signals) ? project.signals : {}
  var dayList = Array.isArray(act.days) ? act.days.slice() : [0, 0, 0, 0, 0, 0, 0]
  var wiki = (typeof act.changesWeek === "number" && act.changesWeek >= 0) || isObject(signals.wiki)
  var out = {
    version: 1, kind: wiki ? "wiki" : "code", partial: true, generated: "", slug: project.slug,
    name: project.name, path: project.path, color: typeof project.color === "string" ? project.color : "",
    pinned: !!project.pinned, signals: signals, weight: num(project.weight),
    windowDays: dayList.length
  }
  if (wiki) {
    out.mapFile = ""
    out.catalogFile = ""
    out.missing = ""
    out.missingReason = ""
    out.vault = ""
    out.areas = []
    out.log = copyItems(blockOf(project, "log"))
    out.files = copyItems(blockOf(project, "files"))
    out.inbox = isObject(signals.wiki) ? num(signals.wiki.inbox) : 0
    out.totals = []
    return out
  }
  var status = blockOf(project, "status")
  var issues = blockOf(project, "issues")
  out.sessions = copyItems(blockOf(project, "sessions"))
  out.status = status ? {
    updated: status.updated, stale: !!status.stale,
    lines: typeof status.status === "string" && status.status !== "" ? [status.status] : [],
    questions: Array.isArray(status.questions) ? status.questions.slice() : [],
    next: Array.isArray(status.next) ? status.next.slice() : []
  } : null
  out.issues = issues ? { sort: issues.sort, items: copyItems(issues) } : null
  out.prs = []
  out.commits = []
  out.branches = []
  out.activity = { days: dayList, sessionsWeek: num(act.sessionsWeek), commitsWeek: num(act.commitsWeek) }
  return out
}

// ---- wiki map layout ------------------------------------------------------------------------

// Spans [colSpan, rowSpan] of each size at scale 1. At about 21 areas on 12x8 this gives
// roughly 6 l, 8 m and 7 s tiles that fill the grid; with fewer areas the spans are scaled up.
var TILE = { l: [4, 2], m: [2, 2], s: [2, 1] }
var SCALE_X = [3, 2, 1.5, 1]
var SCALE_Y = [4, 3, 2, 1]
var SIZE_ORDER = { l: 3, m: 2, s: 1 }

function mapAreas(areas, limit) {
  var list = []
  var seen = {}
  for (var i = 0; i < areas.length && list.length < limit; i++) {
    var a = areas[i]
    if (!isObject(a) || typeof a.id !== "string" || a.id === "" || a.id.length > MAX_ID || seen["$" + a.id]) continue
    seen["$" + a.id] = true
    list.push({ id: a.id, weight: num(a.weight), at: list.length })
  }
  list.sort(function (x, y) { return y.weight - x.weight || x.at - y.at })
  return list
}

// Largest third "l", middle third "m", the rest "s"; equal weights share the larger size.
function terciles(list) {
  var n = list.length
  var out = []
  for (var i = 0; i < n; i++) {
    var size = i < Math.ceil(n / 3) ? "l" : i < Math.ceil(2 * n / 3) ? "m" : "s"
    if (i > 0 && list[i].weight === list[i - 1].weight) size = out[i - 1]
    out.push(size)
  }
  return out
}

// One step down, largest size first: the lightest "l" becomes "m", else the lightest "m" "s".
function stepDown(sizes) {
  var from = sizes.indexOf("l") >= 0 ? "l" : sizes.indexOf("m") >= 0 ? "m" : ""
  if (from === "") return false
  sizes[sizes.lastIndexOf(from)] = from === "l" ? "m" : "s"
  return true
}

function spanOf(size, sx, sy, cols, rows, tiny) {
  if (tiny) return [1, 1]
  var t = TILE[size]
  return [Math.max(1, Math.min(cols, Math.round(t[0] * sx))), Math.max(1, Math.min(rows, Math.round(t[1] * sy)))]
}

// Places the tiles in weight order, each at the first free cell (reading order) where it
// fits; free cells it passes become holes. Returns null when a tile finds no place.
function pack(sizes, sx, sy, cols, rows, tiny) {
  var grid = []
  var cells = cols * rows
  for (var g = 0; g < cells; g++) grid.push(-1)
  var tiles = []
  var cursor = 0
  for (var i = 0; i < sizes.length; i++) {
    var span = spanOf(sizes[i], sx, sy, cols, rows, tiny)
    var placed = false
    for (; cursor < cells && !placed; cursor++) {
      if (grid[cursor] !== -1) continue
      var r = Math.floor(cursor / cols)
      var c = cursor % cols
      if (!free(grid, cols, rows, r, c, span[0], span[1])) continue
      tiles.push({ col: c, row: r, colSpan: span[0], rowSpan: span[1] })
      fill(grid, cols, tiles[i], i)
      placed = true
    }
    if (!placed) return null
    cursor--  // the loop stepped past the tile's own first cell; it is taken anyway
  }
  return { grid: grid, tiles: tiles }
}

function free(grid, cols, rows, r, c, w, h) {
  if (c + w > cols || r + h > rows) return false
  for (var y = r; y < r + h; y++) for (var x = c; x < c + w; x++) if (grid[y * cols + x] !== -1) return false
  return true
}

function fill(grid, cols, t, index) {
  for (var y = t.row; y < t.row + t.rowSpan; y++) for (var x = t.col; x < t.col + t.colSpan; x++) grid[y * cols + x] = index
}

// Grows tiles right or down (never left or up, so reading order holds) into holes. For each
// hole in reading order the heaviest tile that borders it and can grow takes it. Returns the
// number of cells still empty.
function grow(layout, cols, rows) {
  var grid = layout.grid
  var tiles = layout.tiles
  var changed = true
  while (changed) {
    changed = false
    for (var p = 0; p < grid.length; p++) {
      if (grid[p] !== -1) continue
      var r = Math.floor(p / cols)
      var c = p % cols
      var left = c > 0 ? grid[p - 1] : -1
      var up = r > 0 ? grid[p - cols] : -1
      var right = left >= 0 && free(grid, cols, rows, tiles[left].row, c, 1, tiles[left].rowSpan)
      var down = up >= 0 && free(grid, cols, rows, r, tiles[up].col, tiles[up].colSpan, 1)
      var pick = -1
      if (right && (!down || left < up)) pick = left
      else if (down) pick = up
      if (pick < 0) continue
      if (pick === left && right) tiles[pick].colSpan++
      else tiles[pick].rowSpan++
      fill(grid, cols, tiles[pick], pick)
      changed = true
    }
  }
  var empty = 0
  for (var e = 0; e < grid.length; e++) if (grid[e] === -1) empty++
  return empty
}

// Pairs where a lighter area ended up with a bigger tile than a heavier one.
function inversions(list, tiles) {
  var n = 0
  for (var i = 0; i < tiles.length; i++) {
    for (var j = i + 1; j < tiles.length; j++) {
      if (list[i].weight > list[j].weight &&
          tiles[j].colSpan * tiles[j].rowSpan > tiles[i].colSpan * tiles[i].rowSpan) n++
    }
  }
  return n
}

function areaSum(sizes, sx, sy, cols, rows, tiny) {
  var sum = 0
  for (var i = 0; i < sizes.length; i++) {
    var s = spanOf(sizes[i], sx, sy, cols, rows, tiny)
    sum += s[0] * s[1]
  }
  return sum
}

// The best packing of `sizes` over every scale, or null when none places every tile. Better
// is: fewer empty cells after growing, then fewer size inversions, then fewer holes before
// growing (less stretching), then the larger scale.
function bestPacking(list, sizes, cols, rows, tiny) {
  var best = null
  var xs = tiny ? [1] : SCALE_X
  var ys = tiny ? [1] : SCALE_Y
  for (var i = 0; i < xs.length; i++) {
    for (var j = 0; j < ys.length; j++) {
      if (areaSum(sizes, xs[i], ys[j], cols, rows, tiny) > cols * rows) continue
      var layout = pack(sizes, xs[i], ys[j], cols, rows, tiny)
      if (!layout) continue
      var holes = 0
      for (var h = 0; h < layout.grid.length; h++) if (layout.grid[h] === -1) holes++
      var empty = grow(layout, cols, rows)
      var score = [empty, inversions(list, layout.tiles), holes]
      if (!best || better(score, best.score)) best = { score: score, tiles: layout.tiles }
    }
  }
  return best
}

function better(a, b) {
  for (var i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i] < b[i]
  return false
}

function gridSize(v) {
  return typeof v === "number" && isFinite(v) && v >= 1 ? Math.min(100, Math.floor(v)) : 0
}

// Wiki map tiles for `areas` ([{id, weight}], e.g. a parsed detail's areas) on a cols x rows
// grid -> [{id, col, row, colSpan, rowSpan, size}] in weight order (heaviest first), with
// col/row 1-based (as the wiki map draws them). size is "l" | "m" | "s" from weight terciles (equal
// weights share a size); when the tiles do not fit, sizes step down largest first (the
// lightest "l" becomes "m", then "m" becomes "s"; as a last resort "s" tiles are 1x1).
// Spans are scaled up when there are few areas, then tiles grow right or down into leftover
// cells so the grid is covered whenever that is possible; views should size their content
// from the spans, and may use `size` for emphasis. Heavier areas come first in reading order,
// tiles never overlap or leave the grid, and the result depends only on the input. At most
// 40 areas (and at most cols * rows) are placed; duplicate or empty ids are skipped.
// Bad input -> [].
function mapLayout(areas, cols, rows) {
  var nc = gridSize(cols)
  var nr = gridSize(rows)
  if (!Array.isArray(areas) || nc === 0 || nr === 0) return []
  var list = mapAreas(areas, Math.min(MAX_AREAS, nc * nr))
  if (list.length === 0) return []
  var sizes = terciles(list)
  var tiny = false
  var best = null
  while (!(best = bestPacking(list, sizes, nc, nr, tiny))) {
    if (!stepDown(sizes)) {
      if (tiny) return []  // cannot happen: n <= cols * rows always fits as 1x1 tiles
      tiny = true
    }
  }
  var out = []
  for (var i = 0; i < list.length; i++) {
    var t = best.tiles[i]
    out.push({ id: list[i].id, col: t.col + 1, row: t.row + 1, colSpan: t.colSpan, rowSpan: t.rowSpan, size: sizes[i] })
  }
  return out
}

// Arrow keys on the map: the id of the tile `dir` ("up"|"down"|"left"|"right") of tile `id`
// in a mapLayout result, chosen as on the board (Board.neighbor). No tile that way, or an
// unknown dir: `id`. Unknown id: the first tile's id. Empty layout: "".
function mapNeighbor(layout, id, dir) {
  if (!Array.isArray(layout) || layout.length === 0 || !isObject(layout[0])) return ""
  var rects = []
  var index = -1
  for (var i = 0; i < layout.length; i++) {
    var t = isObject(layout[i]) ? layout[i] : {}
    rects.push({ x: t.col, y: t.row, w: t.colSpan, h: t.rowSpan })
    if (t.id === id && index < 0) index = i
  }
  if (index < 0) return String(layout[0].id)
  return String(layout[Board.neighbor(rects, index, dir)].id)
}

// The area's pages, most recently modified first; equal times keep map order and pages
// without a readable time go last. For the labels a map tile shows.
function recentPages(area) {
  var pages = isObject(area) && Array.isArray(area.pages) ? area.pages : []
  var keyed = []
  for (var i = 0; i < pages.length; i++) {
    var t = isObject(pages[i]) && typeof pages[i].modified === "string" ? Date.parse(pages[i].modified) : NaN
    keyed.push({ page: pages[i], t: isFinite(t) ? t : -Infinity, i: i })
  }
  keyed.sort(function (a, b) { return a.t !== b.t ? (b.t > a.t ? 1 : -1) : a.i - b.i })
  var out = []
  for (var k = 0; k < keyed.length; k++) out.push(keyed[k].page)
  return out
}

// ---- row lists and selection ----------------------------------------------------------------

// The area view's rows, pages in map order with a group header wherever the group changes:
//   {kind: "group", id: "g:<n>", selectable: false, name}   (name "" after a named group ends)
//   {kind: "page", id: "p:<file>" (a repeat gets "#2"…), selectable: true, index (into pages), label, file,
//    description, modified, group}
// Not an area -> [].
function areaRows(area) {
  var out = []
  var pages = isObject(area) && Array.isArray(area.pages) ? area.pages : []
  var group = ""
  for (var i = 0; i < pages.length; i++) {
    var p = pages[i]
    if (!isObject(p)) continue
    var g = typeof p.group === "string" ? p.group : ""
    if (g !== group) {
      out.push({ kind: "group", id: "g:" + out.length, selectable: false, name: g })
      group = g
    }
    out.push({
      kind: "page", id: "p:" + p.file, selectable: true, index: i, label: p.label, file: p.file,
      description: p.description, modified: p.modified, group: g
    })
  }
  return uniqueRows(out)
}

function selectableAt(rows, from, step) {
  for (var i = from; i >= 0 && i < rows.length; i += step) {
    if (isObject(rows[i]) && rows[i].selectable) return i
  }
  return -1
}

function indexOfId(rows, id) {
  for (var i = 0; i < rows.length; i++) if (isObject(rows[i]) && rows[i].id === id && rows[i].selectable) return i
  return -1
}

// The selectable row nearest to index `at` (ties go up), or -1.
function nearest(rows, at) {
  var i = Math.max(0, Math.min(rows.length - 1, at))
  var down = selectableAt(rows, i, 1)
  var up = selectableAt(rows, i, -1)
  if (up < 0) return down
  if (down < 0) return up
  return i - up <= down - i ? up : down
}

// Up/down in a row list (areaRows, or one codeColumns column): the id of the next selectable
// row that way, staying put at the ends. dir "stay" (or anything else) keeps `id` when it is
// still there. An id no longer in the list gives the first selectable row; none gives "".
function rowMove(rows, id, dir) {
  if (!Array.isArray(rows)) return ""
  var at = indexOfId(rows, id)
  if (at < 0) {
    var first = selectableAt(rows, 0, 1)
    return first < 0 ? "" : rows[first].id
  }
  var to = dir === "down" ? selectableAt(rows, at + 1, 1) : dir === "up" ? selectableAt(rows, at - 1, -1) : -1
  return rows[to < 0 ? at : to].id
}

function uniqueRows(rows) {
  var seen = {}
  for (var i = 0; i < rows.length; i++) {
    var base = rows[i].id
    var id = base
    for (var n = 2; seen["$" + id]; n++) id = base + "#" + n
    seen["$" + id] = true
    rows[i].id = id
  }
  return rows
}

function row(kind, id, url, fields) {
  var out = {
    kind: kind, id: id, selectable: kind !== "heading",
    action: kind === "heading" ? "" : url ? "open-url" : "none", url: url || ""
  }
  for (var k in fields) if (Object.prototype.hasOwnProperty.call(fields, k)) out[k] = fields[k]
  return out
}

function heading(key, count, extra) {
  var fields = { key: key, count: count }
  if (extra) for (var k in extra) if (Object.prototype.hasOwnProperty.call(extra, k)) fields[k] = extra[k]
  return row("heading", "h:" + key, "", fields)
}

function list(v) {
  return Array.isArray(v) ? v : []
}

// The list's objects only: hand-made input may hold null or other non-objects.
function objects(v) {
  return list(v).filter(isObject)
}

// The list's strings only.
function texts(v) {
  return list(v).filter(function (x) { return typeof x === "string" })
}

// Rows a section shows before its "more" row, by heading key.
var SECTION_ROWS = { sessions: 8, issues: 8, commits: 7, prs: 7, branches: 7 }

// Appends one section to a column: its heading (with the full count), its rows and, when it is
// long and not in `expanded`, a {kind: "more", key, count} row that opens the rest.
function section(column, key, rows, expanded, extra) {
  if (rows.length === 0) return
  column.push(heading(key, rows.length, extra))
  var limit = SECTION_ROWS[key] || rows.length
  // One row too many is shown: "+1 more" would take as much room.
  var whole = rows.length <= limit + 1 || (isObject(expanded) && expanded[key] === true)
  for (var i = 0; i < (whole ? rows.length : limit); i++) column.push(rows[i])
  if (whole) return
  var more = row("more", "more:" + key, "", { key: key, count: rows.length - limit })
  more.action = "expand"
  column.push(more)
}

// The code view's three columns as row lists (a heading before each non-empty section), left
// to right:
//   status:   headings "questions", "next", "status", then
//             {kind: "line", section: "status"|"questions"|"next", text, mine} (mine: a step
//             marked "(you)", the mark taken off)
//   sessions: headings "sessions", "commits", then {kind: "session", title, lastActive, prUrl},
//             {kind: "commit", subject, when, branch} (branch "" on the current one)
//   work:     headings "issues" (with sort), "prs", "branches", then {kind: "issue", number,
//             title, updated, comments}, {kind: "pr", number, title, updated},
//             {kind: "branch", name, when, worktree, current}
// Long sections end in {kind: "more", key, count} unless expanded[key] is true.
// Every row also has {id, selectable, action, url}: headings are not selectable (action "");
// action is "open-url" (run urlCommand(url)) for a row with a GitHub URL, "expand" for a "more"
// row and "none" for every other row. Ids are stable across a rewrite of the file
// ("s:<lastActive>:<title>", "i:<n>", "pr:<n>", "c:<when>:<subject>", "b:<name>",
// "st:<section>:<text>", repeats get "#2", "#3"…), so columnMove(…, "stay") keeps the selection
// when the view redraws. A wiki detail (the missing-map fallback) gives
// status: {kind: "log", date, title}, sessions: {kind: "file", path, modified}, work: [].
// Not a detail -> three empty lists.
function codeColumns(detail, expanded) {
  var out = { sessions: [], status: [], work: [] }
  if (!isObject(detail)) return out
  if (detail.kind === "wiki") {
    out.status = objects(detail.log).map(function (l) { return row("log", "l:" + l.date + ":" + l.title, "", { date: l.date, title: l.title }) })
    out.sessions = objects(detail.files).map(function (f) { return row("file", "f:" + f.path, "", { path: f.path, modified: f.modified }) })
    uniqueRows(out.sessions)
    uniqueRows(out.status)
    return out
  }
  var status = isObject(detail.status) ? detail.status : {}
  var lines = function (name, values) {
    return texts(values).map(function (t) {
      var step = name === "next" ? Board.stepText(t) : { text: t, mine: false }
      return row("line", "st:" + name + ":" + step.text, "", { section: name, text: step.text, mine: step.mine })
    })
  }
  section(out.status, "questions", lines("questions", status.questions), expanded)
  section(out.status, "next", lines("next", status.next), expanded)
  section(out.status, "status", lines("status", status.lines), expanded)

  var branches = objects(detail.branches)
  var current = branches.filter(function (b) { return b.current }).map(function (b) { return b.name })
  section(out.sessions, "sessions", objects(detail.sessions).map(function (s) {
    return row("session", "s:" + s.lastActive + ":" + s.title, githubUrl(s.prUrl), { title: s.title, lastActive: s.lastActive, prUrl: s.prUrl })
  }), expanded)
  section(out.sessions, "commits", objects(detail.commits).map(function (c) {
    return row("commit", "c:" + c.when + ":" + c.subject, githubUrl(c.url), { subject: c.subject, when: c.when, branch: current.indexOf(c.branch) >= 0 ? "" : c.branch })
  }), expanded)

  var issues = isObject(detail.issues) ? objects(detail.issues.items) : []
  section(out.work, "issues", issues.map(function (it) {
    return row("issue", "i:" + it.number, githubUrl(it.url), { number: it.number, title: it.title, updated: it.updated, comments: it.comments })
  }), expanded, { sort: issues.length ? detail.issues.sort : "" })
  section(out.work, "prs", objects(detail.prs).map(function (p) {
    return row("pr", "pr:" + p.number, githubUrl(p.url), { number: p.number, title: p.title, updated: p.updated })
  }), expanded)
  section(out.work, "branches", branches.map(function (b) {
    return row("branch", "b:" + b.name, githubUrl(b.url), { name: b.name, when: b.when, worktree: b.worktree, current: b.current })
  }), expanded)
  uniqueRows(out.sessions)
  uniqueRows(out.status)
  uniqueRows(out.work)
  return out
}

// Left to right, as drawn.
var COLUMNS = ["status", "sessions", "work"]

function hasRows(columns, name) {
  return selectableAt(list(columns[name]), 0, 1) >= 0
}

function selection(columns, name, at) {
  return { column: name, id: columns[name][at].id, index: at }
}

// Selection in the code view: sel is {column: "status"|"sessions"|"work", id, index} (index is
// the row's position, used as a fallback when its id is gone). dir:
//   "up" / "down"     the previous / next selectable row in the column, staying at the ends;
//   "left" / "right"  the nearest column that way with a selectable row (no wrap), landing on
//                     the selectable row nearest the same index;
//   "next" / "prev"   as right / left but wrapping (Tab / Shift+Tab);
//   "stay"            re-find sel after a redraw: same id, else the nearest row to sel.index in
//                     the same column, else the first column with rows.
// No selectable row anywhere -> {column: "status", id: "", index: -1}. Bad sel -> the first
// selectable row.
function columnMove(columns, sel, dir) {
  var none = { column: "status", id: "", index: -1 }
  if (!isObject(columns)) return none
  var start = -1
  for (var f = 0; f < COLUMNS.length && start < 0; f++) if (hasRows(columns, COLUMNS[f])) start = f
  if (start < 0) return none
  var col = isObject(sel) ? COLUMNS.indexOf(sel.column) : -1
  var rows = col >= 0 ? list(columns[COLUMNS[col]]) : []
  var at = col >= 0 ? indexOfId(rows, sel.id) : -1
  if (at < 0 && col >= 0 && hasRows(columns, COLUMNS[col])) {
    at = nearest(rows, typeof sel.index === "number" && isFinite(sel.index) ? sel.index : 0)
  }
  if (at < 0) return selection(columns, COLUMNS[start], selectableAt(list(columns[COLUMNS[start]]), 0, 1))
  if (dir === "up" || dir === "down") {
    var to = dir === "down" ? selectableAt(rows, at + 1, 1) : selectableAt(rows, at - 1, -1)
    return selection(columns, COLUMNS[col], to < 0 ? at : to)
  }
  var step = dir === "right" || dir === "next" ? 1 : dir === "left" || dir === "prev" ? -1 : 0
  var wrap = dir === "next" || dir === "prev"
  if (step !== 0) {
    for (var k = 1; k < COLUMNS.length; k++) {
      var c = col + step * k
      if (wrap) c = (c + COLUMNS.length) % COLUMNS.length
      if (c < 0 || c >= COLUMNS.length) break
      if (hasRows(columns, COLUMNS[c])) return selection(columns, COLUMNS[c], nearest(list(columns[COLUMNS[c]]), at))
    }
  }
  return selection(columns, COLUMNS[col], at)
}

// ---- commands -------------------------------------------------------------------------------

// Opening a project or a page names it only: the collector takes the command itself from
// config.toml, so nothing written in the data files can choose what runs.

function validSlug(slug) {
  return typeof slug === "string" && /^[a-z0-9][a-z0-9-]*$/.test(slug)
}

// The argv that opens a project, or null for a malformed slug.
function openCommand(slug) {
  return validSlug(slug) ? ["glance-collect", "open", slug] : null
}

// The argv that opens a page of a vault, or null for a malformed slug or a file that fails
// safePageFile.
function noteCommand(slug, file) {
  return validSlug(slug) && safePageFile(file) ? ["glance-collect", "open-note", slug, file] : null
}

// ["xdg-open", url] for an https://github.com/ URL without spaces or control characters,
// else null.
function urlCommand(url) {
  if (typeof url !== "string" || url.indexOf(GITHUB) !== 0 || /[\s\u0000-\u001f\u007f]/.test(url)) return null
  return ["xdg-open", url]
}

// ---- text -----------------------------------------------------------------------------------

// A translated template with %1…%9 replaced by values[0…8] in one pass, so text put in (a page
// or project name holding "%2") is never read as a placeholder. Use it, not chained .arg(),
// when more than one value goes in. A placeholder without a value stays as it is.
function fillText(template, values) {
  var list = Array.isArray(values) ? values : []
  return String(template === null || template === undefined ? "" : template).replace(/%([1-9])/g, function (m, n) {
    var i = Number(n) - 1
    return i < list.length ? String(list[i]) : m
  })
}
