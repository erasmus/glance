import { test } from "node:test"
import assert from "node:assert/strict"
import fs from "node:fs"
import vm from "node:vm"
import path from "node:path"
import { fileURLToPath } from "node:url"

// Detail.js is a QML `.pragma library` that pulls in Board.js with `.import "Board.js" as
// Board`. Here Board.js runs in its own context, and that context (whose globals are Board.js's
// top-level names) is handed to Detail.js as `Board`, as the QML engine does.
const here = path.dirname(fileURLToPath(import.meta.url))
const pluginDir = path.join(here, "..", "plugin")
const PRAGMA = /^\s*\.pragma library\s*$/m
const IMPORT = /^\s*\.import\s+"Board\.js"\s+as\s+Board\s*$/m
function source(name) {
  return fs.readFileSync(path.join(pluginDir, name), "utf8")
}
const detailSource = source("Detail.js")
const boardCtx = vm.createContext({})
vm.runInContext(source("Board.js").replace(PRAGMA, ""), boardCtx)
const ctx = vm.createContext({ Board: boardCtx })
vm.runInContext(detailSource.replace(PRAGMA, "").replace(IMPORT, ""), ctx)
const {
  parseDetail, detailFromBoard, mapLayout, mapNeighbor, recentPages, areaRows, rowMove,
  codeColumns, columnMove, noteCommand, openCommand, urlCommand, safePageFile, fillText,
} = ctx
const { parseBoard } = boardCtx
const plain = (x) => JSON.parse(JSON.stringify(x))
const MARKUP = '<img src="https://example.invalid/x"><b>x</b>'
const fixture = (name) => fs.readFileSync(path.join(here, "..", "tests", "fixtures", name), "utf8")

test("Detail.js is a library that imports Board.js the QML way", () => {
  assert.match(detailSource, /^\.pragma library\n\.import "Board\.js" as Board\n/)
  const codeOnly = detailSource.replace(/\/\/.*$/gm, "")
  assert.doesNotMatch(codeOnly, /=>|`|\blet\b|\bconst\b|\.\.\./)
})

// ---- parseDetail ----------------------------------------------------------------------------

function common(over) {
  return Object.assign({
    version: 1, generated: "2026-12-15T10:00:00+01:00", slug: "app", kind: "code",
    name: "App", path: "/home/u/app", color: "blue", pinned: false,
    signals: {}, weight: 3.5, window_days: 14,
  }, over || {})
}
function code(over) {
  return common(Object.assign({
    sessions: [{ title: "Make the form", last_active: "2026-12-15T09:00:00+01:00", pr_url: "https://github.com/o/app/pull/3" }],
    status: { updated: "2026-12-14T09:00:00+01:00", stale: false, status: ["One.", "Two."], questions: ["Q?"], next: ["N"] },
    issues: { kind: "issues", sort: "recent", items: [{ number: 4, title: "Bug", updated: "2026-12-14T00:00:00Z", comments: 2, url: "https://github.com/o/app/issues/4" }] },
    prs: [{ number: 3, title: "Form", updated: "2026-12-14T00:00:00Z", url: "https://github.com/o/app/pull/3" }],
    commits: [{ subject: "Add form", when: "2026-12-14T08:00:00+01:00", branch: "main" }],
    branches: [{ name: "main", when: "2026-12-14T08:00:00+01:00", worktree: false, current: true }],
    activity: { days: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 2], sessions_week: 3, commits_week: 1 },
  }, over || {}))
}
function page(over) {
  return Object.assign({ label: "Page", file: "wiki/page.md", description: "About it", modified: "2026-12-14T10:00:00+00:00", group: "" }, over || {})
}
function area(over) {
  return Object.assign({ id: "tools", name: "Tools", section: "Areas", description: "Hands.", weight: 3, changed_week: 1, pages: [page()] }, over || {})
}
function wiki(over) {
  return common(Object.assign({
    kind: "wiki", slug: "vault", map_file: "Home.md", catalog_file: "index.md", missing: null,
    vault: "my vault",
    areas: [area()], log: [{ date: "2026-12-14", title: "Ingest" }],
    files: [{ path: "wiki/page.md", modified: "2026-12-14T10:00:00+00:00" }], inbox: 2,
    totals: [{ type: "Concepts", count: 12 }],
  }, over || {}))
}
const parse = (obj) => plain(parseDetail(JSON.stringify(obj)))

test("parseDetail: code round trip in overlay names", () => {
  assert.deepEqual(parse(code()), {
    version: 1, kind: "code", partial: false, generated: "2026-12-15T10:00:00+01:00", slug: "app",
    name: "App", path: "/home/u/app", color: "blue", pinned: false,
    signals: {}, weight: 3.5, windowDays: 14,
    sessions: [{ title: "Make the form", lastActive: "2026-12-15T09:00:00+01:00", prUrl: "https://github.com/o/app/pull/3" }],
    status: { updated: "2026-12-14T09:00:00+01:00", stale: false, lines: ["One.", "Two."], questions: ["Q?"], next: ["N"] },
    issues: { sort: "recent", items: [{ number: 4, title: "Bug", updated: "2026-12-14T00:00:00Z", comments: 2, url: "https://github.com/o/app/issues/4" }] },
    prs: [{ number: 3, title: "Form", updated: "2026-12-14T00:00:00Z", url: "https://github.com/o/app/pull/3" }],
    commits: [{ subject: "Add form", when: "2026-12-14T08:00:00+01:00", branch: "main", url: "" }],
    branches: [{ name: "main", when: "2026-12-14T08:00:00+01:00", worktree: false, current: true, url: "" }],
    activity: { days: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 2], sessionsWeek: 3, commitsWeek: 1 },
  })
})

test("parseDetail: wiki round trip in overlay names", () => {
  assert.deepEqual(parse(wiki()), {
    version: 1, kind: "wiki", partial: false, generated: "2026-12-15T10:00:00+01:00", slug: "vault",
    name: "App", path: "/home/u/app", color: "blue", pinned: false,
    signals: {}, weight: 3.5, windowDays: 14,
    mapFile: "Home.md", catalogFile: "index.md", missing: "", missingReason: "", vault: "my vault",
    areas: [{ id: "tools", name: "Tools", section: "Areas", description: "Hands.", weight: 3, changedWeek: 1,
      pages: [{ label: "Page", file: "wiki/page.md", description: "About it", modified: "2026-12-14T10:00:00+00:00", group: "" }] }],
    log: [{ date: "2026-12-14", title: "Ingest" }],
    files: [{ path: "wiki/page.md", modified: "2026-12-14T10:00:00+00:00" }], inbox: 2,
    totals: [{ type: "Concepts", count: 12 }],
  })
})

test("parseDetail: rejects non-strings, bad JSON, wrong version, bad kinds, oversize", () => {
  for (const t of [undefined, null, 42, {}, [], "", "{", "null", "[]", '"x"']) assert.equal(parseDetail(t), null)
  for (const v of [0, 2, "1", null]) assert.equal(parseDetail(JSON.stringify(code({ version: v }))), null)
  for (const k of ["board", "", null, 1, "Code"]) assert.equal(parseDetail(JSON.stringify(code({ kind: k }))), null)
  for (const bad of [{ slug: 3 }, { name: null }, { path: [] }]) {
    assert.equal(parseDetail(JSON.stringify(code(bad))), null)
  }
  const big = JSON.stringify(code({ name: "x".repeat(2000001) }))
  assert.equal(parseDetail(big), null)
  const justUnder = JSON.stringify(code())
  assert.ok(justUnder.length <= 2000000 && parseDetail(justUnder))
})

test("parseDetail: input of exactly 2 000 000 characters is read, one more is not", () => {
  const base = JSON.stringify(code({ name: "" }))
  const pad = 2000000 - base.length
  const exact = JSON.stringify(code({ name: "n".repeat(pad) }))
  assert.equal(exact.length, 2000000)
  assert.equal(parseDetail(exact).name.length, 200)
  assert.equal(parseDetail(exact + " "), null)
})

test("parseDetail: markup-shaped text passes through unchanged", () => {
  const d = parse(code({
    name: MARKUP,
    sessions: [{ title: MARKUP, last_active: "", pr_url: null }],
    status: { updated: "", stale: true, status: [MARKUP], questions: [], next: [] },
    commits: [{ subject: MARKUP, when: "", branch: MARKUP }],
  }))
  assert.equal(d.name, MARKUP)
  assert.equal(d.sessions[0].title, MARKUP)
  assert.equal(d.status.lines[0], MARKUP)
  assert.equal(d.commits[0].subject, MARKUP)
  assert.equal(d.commits[0].branch, MARKUP)
  const w = parse(wiki({ areas: [area({ name: MARKUP, pages: [page({ label: MARKUP, description: MARKUP })] })] }))
  assert.equal(w.areas[0].name, MARKUP)
  assert.equal(w.areas[0].pages[0].label, MARKUP)
})

test("parseDetail: caps texts at 200 and status lines, questions and steps at 400, lists at their contract caps", () => {
  const long = "y".repeat(900)
  const many = (n, make) => Array.from({ length: n }, (_, i) => make(i))
  const d = parse(code({
    name: long,
    sessions: many(30, (i) => ({ title: long, last_active: "t" + i, pr_url: "" })),
    status: { updated: "u", stale: false, status: many(30, () => long), questions: many(30, () => long), next: many(30, () => long) },
    issues: { sort: "comments", items: many(30, (i) => ({ number: i + 1, title: long, updated: "", comments: 0, url: "" })) },
    prs: many(30, (i) => ({ number: i + 1, title: long, updated: "", url: "" })),
    commits: many(30, (i) => ({ subject: long, when: "", branch: "" })),
    branches: many(30, (i) => ({ name: "b" + i, when: "", worktree: false, current: false })),
  }))
  assert.equal(d.name.length, 200)
  assert.equal(d.sessions.length, 20)
  assert.equal(d.sessions[0].title.length, 200)
  assert.equal(d.status.lines.length, 20)
  assert.equal(d.status.lines[0].length, 400)
  assert.equal(d.status.questions.length, 20)
  assert.equal(d.status.questions[0].length, 400)
  assert.equal(d.status.next.length, 20)
  assert.equal(d.issues.items.length, 20)
  assert.equal(d.issues.sort, "comments")
  assert.equal(d.prs.length, 20)
  assert.equal(d.commits.length, 15)
  assert.equal(d.branches.length, 20)
  const w = parse(wiki({
    areas: many(50, (i) => area({ id: "a" + i, pages: many(70, (j) => page({ file: `p${j}.md`, label: long.slice(0, 250) })) })),
    log: many(30, (i) => ({ date: "2026-12-01", title: long })),
    files: many(30, (i) => ({ path: "f" + i, modified: "" })),
    totals: many(60, (i) => ({ type: "t" + i, count: i + 1 })),
  }))
  assert.equal(w.areas.length, 40)
  assert.equal(w.areas[0].pages.length, 60)
  assert.equal(w.areas[0].pages[0].label.length, 200)
  assert.equal(w.log.length, 10)
  assert.equal(w.files.length, 20)
  assert.equal(w.totals.length, 40)
})

test("parseDetail: malformed list items are dropped, not the file", () => {
  const d = parse(code({
    sessions: [null, 3, "x", { title: 5 }, { title: "ok", last_active: "t" }],
    status: { updated: "u", stale: false, status: ["a", null, 4, ""], questions: "nope", next: [null] },
    issues: { sort: "weird", items: [{ number: 0, title: "x" }, { number: 1.5, title: "x" }, { number: 2, title: 7 }, null, { number: 9, title: "fine" }] },
    prs: [{ number: -1, title: "x" }, { number: 5 }, { number: 6, title: "ok", url: "https://github.com/o/a/pull/6" }],
    commits: [{ subject: null }, { subject: "s", when: 4, branch: null }],
    branches: [{ name: "" }, { name: 3 }, { name: "dev", when: "w", worktree: 1, current: 0 }],
  }))
  assert.deepEqual(d.sessions, [{ title: "ok", lastActive: "t", prUrl: "" }])
  assert.deepEqual(d.status.lines, ["a"])
  assert.deepEqual(d.status.questions, [])
  assert.deepEqual(d.status.next, [])
  assert.deepEqual(d.issues, { sort: "recent", items: [{ number: 9, title: "fine", updated: "", comments: 0, url: "" }] })
  assert.deepEqual(d.prs, [{ number: 6, title: "ok", updated: "", url: "https://github.com/o/a/pull/6" }])
  assert.deepEqual(d.commits, [{ subject: "s", when: "", branch: "", url: "" }])
  assert.deepEqual(d.branches, [{ name: "dev", when: "w", worktree: true, current: false, url: "" }])
})

test("parseDetail: status and issues may be null; an empty status is null; wrong shapes become empty", () => {
  let d = parse(code({ status: null, issues: null }))
  assert.equal(d.status, null)
  assert.equal(d.issues, null)
  d = parse(code({ status: { updated: "u", stale: false, status: [], questions: [], next: [] }, issues: { sort: "recent", items: [] } }))
  assert.equal(d.status, null)
  assert.deepEqual(d.issues, { sort: "recent", items: [] })
  d = parse(code({ sessions: "x", prs: null, commits: {}, branches: 3, status: "text", issues: [], activity: null }))
  assert.deepEqual([d.sessions, d.prs, d.commits, d.branches], [[], [], [], []])
  assert.equal(d.status, null)
  assert.equal(d.issues, null)
  assert.deepEqual(d.activity, { days: Array(14).fill(0), sessionsWeek: 0, commitsWeek: 0 })
})

test("parseDetail: activity days are window_days long, newest kept, non-numbers zero", () => {
  let d = parse(code({ window_days: 5, activity: { days: [9, 9, 1, "x", -2, 3, 4], sessions_week: "2", commits_week: -1 } }))
  assert.equal(d.windowDays, 5)
  assert.deepEqual(d.activity, { days: [1, 0, 0, 3, 4], sessionsWeek: 2, commitsWeek: 0 })
  d = parse(code({ window_days: 4, activity: { days: [1], sessions_week: 0, commits_week: 0 } }))
  assert.deepEqual(d.activity.days, [0, 0, 0, 1])
  for (const w of [0, -3, 1000, "14", null, 2.5]) {
    const e = parse(code({ window_days: w }))
    assert.equal(e.windowDays, w === 2.5 ? 2 : 14)
  }
})

test("parseDetail: only https://github.com/ URLs are kept", () => {
  const bad = ["http://github.com/o/a/pull/1", "https://github.com.evil.invalid/x", "javascript:alert(1)", "file:///etc/passwd", " https://github.com/o", 5]
  for (const url of bad) {
    const d = parse(code({
      sessions: [{ title: "t", last_active: "", pr_url: url }],
      issues: { sort: "recent", items: [{ number: 1, title: "t", url }] },
      prs: [{ number: 1, title: "t", url }],
    }))
    assert.equal(d.sessions[0].prUrl, "")
    assert.equal(d.issues.items[0].url, "")
    assert.equal(d.prs[0].url, "")
  }
})

test("safePageFile: vault-relative .md paths only", () => {
  for (const f of ["a.md", "wiki/a b&c.md", "x/y/z.MD", "wiki/..a.md", "wiki/a..md", "é/ü.md"]) assert.equal(safePageFile(f), true, f)
  for (const f of ["", "a", "a.txt", "/abs.md", "../x.md", "wiki/../../x.md", "wiki/..", "a/../b.md", "..", "a\u0000.md", "a\\..\\b.md", null, 3, ["a.md"]]) {
    assert.equal(safePageFile(f), false, String(f))
  }
})

test("parseDetail: pages with unsafe files are dropped; an area left without pages is dropped", () => {
  const w = parse(wiki({
    areas: [
      area({ id: "a", pages: [page({ file: "../../etc/passwd.md" }), page({ file: "/etc/x.md" }), page({ file: "ok.md" }), page({ file: "x.txt" }), page({ file: "a/../b.md" })] }),
      area({ id: "b", pages: [page({ file: "../b.md" })] }),
      area({ id: "c", pages: "x" }),
    ],
  }))
  assert.deepEqual(w.areas.map((a) => a.id), ["a"])
  assert.deepEqual(w.areas[0].pages.map((p) => p.file), ["ok.md"])
})

test("parseDetail: area ids must be non-empty strings and unique; weights numbers", () => {
  const w = parse(wiki({
    areas: [area({ id: "" }), area({ id: 3 }), area({ id: "x", weight: "7", changed_week: null }), area({ id: "x" }), null, area({ id: "y", name: 4 })],
  }))
  assert.deepEqual(w.areas.map((a) => a.id), ["x", "y"])
  assert.equal(w.areas[0].weight, 7)
  assert.equal(w.areas[0].changedWeek, 0)
  assert.equal(w.areas[1].name, "4")
})

test("parseDetail: missing_reason is empty or unreadable, and only with a missing map", () => {
  assert.equal(parse(wiki({ missing: "Home.md", missing_reason: "empty", areas: [] })).missingReason, "empty")
  assert.equal(parse(wiki({ missing: "Home.md", missing_reason: "unreadable", areas: [] })).missingReason, "unreadable")
  // An older collector (no reason) or an unknown one: the file could not be read.
  assert.equal(parse(wiki({ missing: "Home.md", areas: [] })).missingReason, "unreadable")
  assert.equal(parse(wiki({ missing: "Home.md", missing_reason: "<b>", areas: [] })).missingReason, "unreadable")
  assert.equal(parse(wiki({ missing: null, missing_reason: "empty" })).missingReason, "")
})

test("parseDetail: wiki missing, open_note, vault, inbox and totals are type-checked", () => {
  let w = parse(wiki({ missing: "Home.md", areas: [] }))
  assert.equal(w.missing, "Home.md")
  w = parse(wiki({ missing: 4, vault: null, inbox: "x", totals: [{ type: "A", count: 0 }, { type: 2, count: 3 }, { count: 1 }, null] }))
  assert.equal(w.missing, "")
  assert.equal(w.vault, "")
  assert.equal(w.inbox, 0)
  assert.deepEqual(w.totals, [{ type: "2", count: 3 }])
  w = parse(wiki({ open_note: ["a", 3] }))
})

test("parseDetail: signals are normalised as on the board", () => {
  const d = parse(code({ signals: { git: { dirty: 1, worktrees: 2 }, github: { issues: 3, prs: 1, labels: { P0: 2 }, old: false, fetched: "f" }, junk: 1 } }))
  assert.deepEqual(d.signals, { git: { dirty: true, worktrees: 2, subject: "", lastCommit: "" }, github: { issues: 3, prs: 1, labels: { P0: 2 }, old: false, fetched: "f" } })
})

// ---- detailFromBoard ------------------------------------------------------------------------

function boardProject(over) {
  return Object.assign({
    slug: "app", name: "App", path: "/home/u/app", pinned: true, weight: 4, color: "blue",
    last_activity: "2026-12-15T09:00:00+01:00",
    activity: { sessions_week: 2, commits_week: 1, days: [0, 0, 0, 0, 1, 0, 2] },
    signals: { git: { dirty: true, worktrees: 1 } },
    blocks: [
      { kind: "sessions", items: [{ title: "S", last_active: "2026-12-15T09:00:00+01:00", pr_url: "https://github.com/o/app/pull/2" }] },
      { kind: "status", updated: "2026-12-14T00:00:00+01:00", stale: false, status: "All good.", questions: ["Q"], next: ["N"] },
      { kind: "issues", sort: "comments", items: [{ number: 5, title: "I", updated: "", comments: 1, url: "https://github.com/o/app/issues/5" }] },
    ],
  }, over || {})
}
const fromBoard = (p) => {
  const b = parseBoard(JSON.stringify({ version: 1, generated: "g", projects: [p] }))
  return plain(detailFromBoard(b.projects[0]))
}

test("detailFromBoard: a code project gives a partial code detail", () => {
  assert.deepEqual(fromBoard(boardProject()), {
    version: 1, kind: "code", partial: true, generated: "", slug: "app", name: "App", path: "/home/u/app",
    color: "blue", pinned: true,
    signals: { git: { dirty: true, worktrees: 1, subject: "", lastCommit: "" } }, weight: 4, windowDays: 7,
    sessions: [{ title: "S", lastActive: "2026-12-15T09:00:00+01:00", prUrl: "https://github.com/o/app/pull/2" }],
    status: { updated: "2026-12-14T00:00:00+01:00", stale: false, lines: ["All good."], questions: ["Q"], next: ["N"] },
    issues: { sort: "comments", items: [{ number: 5, title: "I", updated: "", comments: 1, url: "https://github.com/o/app/issues/5" }] },
    prs: [], commits: [], branches: [],
    activity: { days: [0, 0, 0, 0, 1, 0, 2], sessionsWeek: 2, commitsWeek: 1 },
  })
})

test("detailFromBoard: without blocks the lists are empty and status/issues null", () => {
  const d = fromBoard(boardProject({ blocks: [] }))
  assert.deepEqual([d.sessions, d.status, d.issues], [[], null, null])
})

test("detailFromBoard: a vault gives a partial wiki detail with its log, files and inbox", () => {
  const d = fromBoard(boardProject({
    slug: "vault", signals: { wiki: { inbox: 3 } },
    activity: { sessions_week: 0, commits_week: 0, changes_week: 4, days: [0, 0, 0, 0, 0, 0, 1] },
    blocks: [
      { kind: "log", items: [{ date: "2026-12-14", title: "L" }] },
      { kind: "files", label: "changed", items: [{ path: "a.md", modified: "m" }] },
    ],
  }))
  assert.deepEqual(d, {
    version: 1, kind: "wiki", partial: true, generated: "", slug: "vault", name: "App", path: "/home/u/app",
    color: "blue", pinned: true,
    signals: { wiki: { inbox: 3 } }, weight: 4, windowDays: 7,
    mapFile: "", catalogFile: "", missing: "", missingReason: "", vault: "", areas: [],
    log: [{ date: "2026-12-14", title: "L" }], files: [{ path: "a.md", modified: "m" }], inbox: 3, totals: [],
  })
})

test("detailFromBoard: not a project gives null", () => {
  for (const p of [null, undefined, 3, "x", [], {}, { slug: "a" }]) assert.equal(detailFromBoard(p), null)
})

// ---- mapLayout ------------------------------------------------------------------------------

const SIZE_RANK = { l: 3, m: 2, s: 1 }

// Deterministic made-up weights: a long tail like a real vault (a few big areas, many small).
function areasOf(n, seed) {
  let x = seed * 7919 + 13
  const out = []
  for (let i = 0; i < n; i++) {
    x = (x * 1103515245 + 12345) % 2147483648
    out.push({ id: "a" + i, weight: 2 + (x % 34) })
  }
  return out.sort((a, b) => b.weight - a.weight)
}

function checkLayout(areas, cols, rows, label) {
  const layout = plain(mapLayout(areas, cols, rows))
  const grid = Array.from({ length: rows }, () => Array(cols).fill(null))
  assert.equal(layout.length, Math.min(areas.length, 40, cols * rows), label + " all placed")
  assert.deepEqual(layout.map((t) => t.id).sort(), areas.slice(0, layout.length).map((a) => a.id).sort(), label + " ids")
  for (const t of layout) {
    assert.ok(["l", "m", "s"].includes(t.size), label)
    assert.ok(Number.isInteger(t.col) && Number.isInteger(t.row) && t.colSpan >= 1 && t.rowSpan >= 1, label)
    assert.ok(t.col >= 1 && t.row >= 1 && t.col + t.colSpan - 1 <= cols && t.row + t.rowSpan - 1 <= rows, label + " inside grid " + JSON.stringify(t))
    for (let r = t.row; r < t.row + t.rowSpan; r++) {
      for (let c = t.col; c < t.col + t.colSpan; c++) {
        assert.equal(grid[r - 1][c - 1], null, label + " overlap at " + r + "," + c)
        grid[r - 1][c - 1] = t.id
      }
    }
  }
  // Sizes never grow as weight falls, and heavier areas come first in reading order.
  const weightOf = Object.fromEntries(areas.map((a) => [a.id, a.weight]))
  const order = areas.slice().sort((a, b) => b.weight - a.weight)
  const byId = Object.fromEntries(layout.map((t) => [t.id, t]))
  const placed = order.filter((a) => byId[a.id])
  for (let i = 1; i < placed.length; i++) {
    const prev = byId[placed[i - 1].id]
    const cur = byId[placed[i].id]
    assert.ok(SIZE_RANK[prev.size] >= SIZE_RANK[cur.size], label + " size order")
    if (weightOf[placed[i - 1].id] > weightOf[placed[i].id]) {
      assert.ok(prev.row < cur.row || (prev.row === cur.row && prev.col < cur.col), label + " reading order " + prev.id + " " + cur.id)
    }
  }
  const empty = grid.flat().filter((v) => v === null).length
  return { layout, empty }
}

test("mapLayout: every count from 1 to 40 on 12x8 is placed, inside, without overlap, fully covered", () => {
  for (let n = 1; n <= 40; n++) {
    for (const seed of [1, 2, 3]) {
      const { empty } = checkLayout(areasOf(n, seed), 12, 8, `n=${n} seed=${seed}`)
      assert.equal(empty, 0, `n=${n} seed=${seed} leaves ${empty} empty cells`)
    }
  }
})

test("mapLayout: equal weights, one huge area and the brief's counts 1, 5, 22, 40", () => {
  for (const n of [1, 5, 22, 40]) {
    const flat = Array.from({ length: n }, (_, i) => ({ id: "f" + i, weight: 5 }))
    assert.equal(checkLayout(flat, 12, 8, "flat " + n).empty, 0)
    const spike = Array.from({ length: n }, (_, i) => ({ id: "s" + i, weight: i === 0 ? 500 : 2 }))
    assert.equal(checkLayout(spike, 12, 8, "spike " + n).empty, 0)
  }
})

test("mapLayout: sizes come from weight terciles, largest third l", () => {
  const areas = Array.from({ length: 9 }, (_, i) => ({ id: "t" + i, weight: 90 - i * 10 }))
  const sizes = plain(mapLayout(areas, 48, 48)).map((t) => t.size)
  assert.deepEqual(sizes, ["l", "l", "l", "m", "m", "m", "s", "s", "s"])
  const tied = [{ id: "a", weight: 9 }, { id: "b", weight: 5 }, { id: "c", weight: 5 }, { id: "d", weight: 1 }]
  const ts = Object.fromEntries(plain(mapLayout(tied, 48, 48)).map((t) => [t.id, t.size]))
  assert.equal(ts.b, ts.c, "equal weights share a size")
})

test("mapLayout: the real case, 21 areas at 12x8, keeps large tiles", () => {
  const weights = [41, 37, 30, 26, 22, 19, 16, 14, 12, 11, 9, 8, 7, 6, 5, 5, 4, 3, 3, 2, 2]
  const areas = weights.map((w, i) => ({ id: "r" + i, weight: w }))
  const { layout, empty } = checkLayout(areas, 12, 8, "real")
  assert.equal(empty, 0)
  const count = (s) => layout.filter((t) => t.size === s).length
  assert.ok(count("l") >= 5, "at least five l tiles: " + count("l"))
  const first = layout.find((t) => t.id === "r0")
  assert.deepEqual([first.col, first.row], [1, 1])
  assert.ok(first.colSpan * first.rowSpan >= 8)
})

test("mapLayout: other grids, tiny grids and more areas than cells", () => {
  for (const [cols, rows] of [[12, 6], [8, 8], [6, 4], [3, 3], [1, 1], [2, 5], [16, 9]]) {
    for (const n of [1, 2, 7, 13, 40]) {
      checkLayout(areasOf(n, 5), cols, rows, `${cols}x${rows} n=${n}`)
    }
  }
})

test("mapLayout: deterministic, input order of equal weights kept, bad input", () => {
  const a = areasOf(23, 9)
  assert.deepEqual(plain(mapLayout(a, 12, 8)), plain(mapLayout(a.slice(), 12, 8)))
  checkLayout(a.slice().reverse(), 12, 8, "reversed input")
  for (const bad of [null, 3, "x", {}]) assert.deepEqual(plain(mapLayout(bad, 12, 8)), [])
  assert.deepEqual(plain(mapLayout(a, 0, 8)), [])
  assert.deepEqual(plain(mapLayout(a, 12, "8")), [])
  const messy = [null, { id: "" }, { id: 3 }, { id: "x", weight: "nan" }, { id: "x", weight: 4 }, { id: "y", weight: -1 }]
  assert.deepEqual(plain(mapLayout(messy, 12, 8)).map((t) => t.id).sort(), ["x", "y"])
})

test("mapLayout: at most 40 areas", () => {
  const many = Array.from({ length: 55 }, (_, i) => ({ id: "m" + i, weight: 100 - i }))
  const l = plain(mapLayout(many, 24, 24))
  assert.equal(l.length, 40)
  assert.ok(!l.some((t) => t.id === "m40"))
})

test("mapLayout: fast enough to run on a key press", () => {
  const a = areasOf(40, 4)
  const t0 = Date.now()
  for (let i = 0; i < 20; i++) mapLayout(a, 12, 8)
  assert.ok((Date.now() - t0) / 20 < 50, "under 50 ms per layout")
})

// ---- mapNeighbor ----------------------------------------------------------------------------

test("mapNeighbor: arrows move between tiles; edges and unknown ids", () => {
  const layout = [
    { id: "a", col: 1, row: 1, colSpan: 4, rowSpan: 2, size: "l" },
    { id: "b", col: 5, row: 1, colSpan: 4, rowSpan: 2, size: "l" },
    { id: "c", col: 1, row: 3, colSpan: 2, rowSpan: 1, size: "s" },
    { id: "d", col: 5, row: 3, colSpan: 2, rowSpan: 1, size: "s" },
  ]
  assert.equal(mapNeighbor(layout, "a", "right"), "b")
  assert.equal(mapNeighbor(layout, "b", "left"), "a")
  assert.equal(mapNeighbor(layout, "a", "down"), "c")
  assert.equal(mapNeighbor(layout, "b", "down"), "d")
  assert.equal(mapNeighbor(layout, "d", "up"), "b")
  assert.equal(mapNeighbor(layout, "a", "up"), "a")
  assert.equal(mapNeighbor(layout, "b", "right"), "b")
  assert.equal(mapNeighbor(layout, "a", "sideways"), "a")
  assert.equal(mapNeighbor(layout, "gone", "right"), "a")
  assert.equal(mapNeighbor([], "a", "right"), "")
  assert.equal(mapNeighbor(null, "a", "right"), "")
})

test("mapNeighbor: from every tile of a real layout each arrow lands on a tile", () => {
  const layout = plain(mapLayout(areasOf(21, 2), 12, 8))
  const ids = new Set(layout.map((t) => t.id))
  for (const t of layout) {
    for (const dir of ["up", "down", "left", "right"]) assert.ok(ids.has(mapNeighbor(layout, t.id, dir)))
  }
  // Walking right along the top row from the first tile reaches the top-right corner.
  let id = layout[0].id
  for (let i = 0; i < 12; i++) id = mapNeighbor(layout, id, "right")
  const end = layout.find((t) => t.id === id)
  assert.equal(end.col + end.colSpan - 1, 12)
})

// ---- areaRows / recentPages / rowMove ---------------------------------------------------------

test("areaRows: group headers where the group changes, pages in map order", () => {
  const a = parse(wiki({ areas: [area({ pages: [
    page({ file: "a.md", label: "A" }),
    page({ file: "b.md", label: "B", group: "Hubs" }),
    page({ file: "c.md", label: "C", group: "Hubs" }),
    page({ file: "d.md", label: "D", group: "Open" }),
    page({ file: "e.md", label: "E", group: "" }),
    page({ file: "f.md", label: "F", group: "Hubs" }),
  ] })] })).areas[0]
  const rows = plain(areaRows(a))
  assert.deepEqual(rows.map((r) => r.kind === "group" ? "#" + r.name : r.label), ["A", "#Hubs", "B", "C", "#Open", "D", "#", "E", "#Hubs", "F"])
  const pageRow = rows.find((r) => r.kind === "page" && r.label === "B")
  assert.deepEqual(pageRow, { kind: "page", id: "p:b.md", selectable: true, index: 1, label: "B", file: "b.md", description: "About it", modified: "2026-12-14T10:00:00+00:00", group: "Hubs" })
  const ids = rows.map((r) => r.id)
  assert.equal(new Set(ids).size, ids.length, "ids unique")
  assert.ok(rows.filter((r) => r.kind === "group").every((r) => r.selectable === false))
  for (const bad of [null, 3, {}, { pages: "x" }]) assert.deepEqual(plain(areaRows(bad)), [])
})

test("areaRows: a repeated page still gets its own id, so selection can move past it", () => {
  const rows = plain(areaRows({ pages: [{ label: "A", file: "a.md" }, { label: "A", file: "a.md" }, { label: "B", file: "b.md" }] }))
  assert.deepEqual(rows.map((r) => r.id), ["p:a.md", "p:a.md#2", "p:b.md"])
  assert.equal(rowMove(rows, rowMove(rows, "p:a.md", "down"), "down"), "p:b.md")
})

test("areaRows: markup labels stay text", () => {
  const rows = plain(areaRows({ pages: [{ label: MARKUP, file: "a.md", description: MARKUP, modified: "", group: MARKUP }] }))
  assert.equal(rows[0].name, MARKUP)
  assert.equal(rows[1].label, MARKUP)
})

test("recentPages: most recently modified first, ties in map order, unparsable dates last", () => {
  const a = { pages: [
    { label: "old", file: "o.md", modified: "2026-01-01T00:00:00+00:00" },
    { label: "bad", file: "b.md", modified: "" },
    { label: "new", file: "n.md", modified: "2026-12-14T00:00:00+00:00" },
    { label: "tie", file: "t.md", modified: "2026-12-14T01:00:00+01:00" },
  ] }
  assert.deepEqual(plain(recentPages(a)).map((p) => p.label), ["new", "tie", "old", "bad"])
  assert.deepEqual(plain(recentPages(null)), [])
})

test("rowMove: up/down skip headers and stop at the ends; stay re-finds the id", () => {
  const rows = plain(areaRows({ pages: [
    { label: "A", file: "a.md", group: "G" }, { label: "B", file: "b.md", group: "G" }, { label: "C", file: "c.md", group: "H" },
  ] }))
  assert.equal(rowMove(rows, "p:a.md", "down"), "p:b.md")
  assert.equal(rowMove(rows, "p:b.md", "down"), "p:c.md")
  assert.equal(rowMove(rows, "p:c.md", "down"), "p:c.md")
  assert.equal(rowMove(rows, "p:c.md", "up"), "p:b.md")
  assert.equal(rowMove(rows, "p:a.md", "up"), "p:a.md")
  assert.equal(rowMove(rows, "p:b.md", "stay"), "p:b.md")
  assert.equal(rowMove(rows, "gone", "down"), "p:a.md")
  assert.equal(rowMove([], "x", "down"), "")
  assert.equal(rowMove([{ kind: "group", id: "g", selectable: false }], "g", "down"), "")
})

// ---- codeColumns / columnMove -----------------------------------------------------------------

test("codeColumns: three columns with headings, rows tagged with their Enter action", () => {
  const cols = plain(codeColumns(parse(code({
    sessions: [
      { title: "With PR", last_active: "t1", pr_url: "https://github.com/o/app/pull/3" },
      { title: "Plain", last_active: "t2", pr_url: "" },
    ],
  }))))
  assert.deepEqual(cols.sessions.slice(0, 3), [
    { kind: "heading", id: "h:sessions", selectable: false, action: "", url: "", key: "sessions", count: 2 },
    { kind: "session", id: "s:t1:With PR", selectable: true, action: "open-url", url: "https://github.com/o/app/pull/3", title: "With PR", lastActive: "t1", prUrl: "https://github.com/o/app/pull/3" },
    { kind: "session", id: "s:t2:Plain", selectable: true, action: "none", url: "", title: "Plain", lastActive: "t2", prUrl: "" },
  ])
  assert.deepEqual(cols.sessions.slice(3), [
    { kind: "heading", id: "h:commits", selectable: false, action: "", url: "", key: "commits", count: 1 },
    { kind: "commit", id: "c:2026-12-14T08:00:00+01:00:Add form", selectable: true, action: "none", url: "", subject: "Add form", when: "2026-12-14T08:00:00+01:00", branch: "" },
  ])
  assert.deepEqual(cols.status.map((r) => [r.kind, r.key || r.section, r.text || ""]), [
    ["heading", "questions", ""], ["line", "questions", "Q?"],
    ["heading", "next", ""], ["line", "next", "N"],
    ["heading", "status", ""], ["line", "status", "One."], ["line", "status", "Two."],
  ])
  assert.ok(cols.status.filter((r) => r.kind === "line").every((r) => r.action === "none" && r.selectable))
  assert.deepEqual(cols.work.map((r) => r.kind === "heading" ? "#" + r.key + ":" + r.count : r.kind + ":" + r.action), [
    "#issues:1", "issue:open-url", "#prs:1", "pr:open-url", "#branches:1", "branch:none",
  ])
  const issueHeading = cols.work[0]
  assert.deepEqual(issueHeading, { kind: "heading", id: "h:issues", selectable: false, action: "", url: "", key: "issues", count: 1, sort: "recent" })
  assert.deepEqual(cols.work[1], { kind: "issue", id: "i:4", selectable: true, action: "open-url", url: "https://github.com/o/app/issues/4", number: 4, title: "Bug", updated: "2026-12-14T00:00:00Z", comments: 2 })
  assert.deepEqual(cols.work[3], { kind: "pr", id: "pr:3", selectable: true, action: "open-url", url: "https://github.com/o/app/pull/3", number: 3, title: "Form", updated: "2026-12-14T00:00:00Z" })
  assert.deepEqual(cols.work[5], { kind: "branch", id: "b:main", selectable: true, action: "none", url: "", name: "main", when: "2026-12-14T08:00:00+01:00", worktree: false, current: true })
})

test("codeColumns: issue and PR rows without a URL do nothing; empty sections have no heading", () => {
  const cols = plain(codeColumns(parse(code({
    status: null, issues: { sort: "recent", items: [{ number: 2, title: "x", url: "" }] }, prs: [], commits: [], branches: [],
  }))))
  assert.deepEqual(cols.status, [])
  assert.deepEqual(cols.work.map((r) => r.kind + ":" + r.action), ["heading:", "issue:none"])
})

test("codeColumns: ids are unique and stable when rows are added in front", () => {
  const twice = { title: "Same", last_active: "t", pr_url: "" }
  const before = plain(codeColumns(parse(code({ sessions: [twice, twice] })))).sessions.filter((r) => r.kind === "session").map((r) => r.id)
  assert.deepEqual(before, ["s:t:Same", "s:t:Same#2"])
  const one = { title: "Old", last_active: "t0", pr_url: "" }
  const a = plain(codeColumns(parse(code({ sessions: [one] })))).sessions
  const b = plain(codeColumns(parse(code({ sessions: [{ title: "New", last_active: "t9", pr_url: "" }, one] })))).sessions
  assert.equal(a[1].id, b[2].id)
  const st = plain(codeColumns(parse(code({ status: { updated: "", stale: false, status: ["x", "x"], questions: ["x"], next: [] } })))).status
  const ids = st.map((r) => r.id)
  assert.equal(new Set(ids).size, ids.length)
})

test("codeColumns: a wiki detail (missing map fallback) gives log and files, no work", () => {
  const cols = plain(codeColumns(parse(wiki({ missing: "Home.md", areas: [] }))))
  assert.deepEqual(cols.status, [{ kind: "log", id: "l:2026-12-14:Ingest", selectable: true, action: "none", url: "", date: "2026-12-14", title: "Ingest" }])
  assert.deepEqual(cols.sessions, [{ kind: "file", id: "f:wiki/page.md", selectable: true, action: "none", url: "", path: "wiki/page.md", modified: "2026-12-14T10:00:00+00:00" }])
  assert.deepEqual(cols.work, [])
  assert.deepEqual(plain(codeColumns(null)), { sessions: [], status: [], work: [] })
})

test("codeColumns: works on a partial detail from the board", () => {
  const b = parseBoard(JSON.stringify({ version: 1, generated: "g", projects: [boardProject()] }))
  const cols = plain(codeColumns(detailFromBoard(b.projects[0])))
  assert.deepEqual(cols.sessions.map((r) => r.kind), ["heading", "session"])
  assert.deepEqual(cols.status.filter((r) => r.kind === "line").map((r) => r.text), ["Q", "N", "All good."])
  assert.deepEqual(cols.work.map((r) => r.kind), ["heading", "issue"])
})

test("codeColumns: the (you) mark is taken off a step and kept as mine", () => {
  const cols = plain(codeColumns(parse(code({ status: { updated: "", stale: false, status: [], questions: ["(you) Q"], next: ["(you) Play it", "Build"] } }))))
  assert.deepEqual(cols.status.filter((r) => r.kind === "line").map((r) => [r.text, !!r.mine]), [["(you) Q", false], ["Play it", true], ["Build", false]])
})

test("codeColumns: a long section ends in a more row until it is expanded", () => {
  const commits = Array.from({ length: 12 }, (_, i) => ({ subject: "c" + i, when: "t" + i, branch: "main", url: "" }))
  const d = parse(code({ commits }))
  const short = plain(codeColumns(d)).sessions.filter((r) => r.kind === "commit" || r.kind === "more")
  assert.equal(short.length, 8)
  assert.deepEqual(short[7], { kind: "more", id: "more:commits", selectable: true, action: "expand", url: "", key: "commits", count: 5 })
  assert.equal(plain(codeColumns(d)).sessions.find((r) => r.key === "commits").count, 12, "the heading counts all")
  const all = plain(codeColumns(d, { commits: true })).sessions.filter((r) => r.kind === "commit" || r.kind === "more")
  assert.equal(all.length, 12)
  // One row too many is shown rather than hidden behind "+1 more".
  const eight = plain(codeColumns(parse(code({ commits: commits.slice(0, 8) })))).sessions
  assert.equal(eight.filter((r) => r.kind === "commit").length, 8)
  assert.ok(!eight.some((r) => r.kind === "more"))
})

test("codeColumns: a commit names its branch only when it is not the current one", () => {
  const cols = plain(codeColumns(parse(code({
    commits: [{ subject: "a", when: "1", branch: "main" }, { subject: "b", when: "2", branch: "fix" }],
    branches: [{ name: "main", when: "", current: true }, { name: "fix", when: "" }],
  }))))
  assert.deepEqual(cols.sessions.filter((r) => r.kind === "commit").map((r) => r.branch), ["", "fix"])
})

test("columnMove: up/down within, left/right/next/prev between columns, skipping empty ones", () => {
  const cols = plain(codeColumns(parse(code({
    sessions: [{ title: "A", last_active: "1" }, { title: "B", last_active: "2" }, { title: "C", last_active: "3" }],
  }))))
  let sel = plain(columnMove(cols, null, "stay"))
  assert.deepEqual(sel, { column: "status", id: "st:questions:Q?", index: 1 }, "starts on the first open question")
  assert.equal(plain(columnMove(cols, sel, "up")).id, sel.id, "headers are skipped; top stays")
  assert.equal(plain(columnMove(cols, sel, "down")).id, "st:next:N")
  assert.equal(plain(columnMove(cols, sel, "left")).column, "status", "left stops at the first column")
  assert.equal(plain(columnMove(cols, sel, "prev")).column, "work", "Shift+Tab wraps")
  sel = plain(columnMove(cols, sel, "right"))
  assert.deepEqual(sel, { column: "sessions", id: "s:1:A", index: 1 })
  sel = plain(columnMove(cols, sel, "right"))
  assert.equal(sel.column, "work")
  assert.equal(plain(columnMove(cols, sel, "right")).column, "work", "right stops at the last column")
  assert.equal(plain(columnMove(cols, sel, "next")).column, "status", "Tab wraps")
  const noSessions = plain(codeColumns(parse(code({ sessions: [], commits: [] }))))
  assert.equal(plain(columnMove(noSessions, { column: "status", id: "st:questions:Q?", index: 1 }, "right")).column, "work")
})

test("columnMove: stay keeps the id across a redraw, else the nearest row, else the first column with rows", () => {
  const list = (...names) => plain(codeColumns(parse(code({ commits: [], sessions: names.map((t) => ({ title: t, last_active: "1" })) }))))
  const sel = { column: "sessions", id: "s:1:B", index: 2 }
  assert.deepEqual(plain(columnMove(list("N", "A", "B"), sel, "stay")), { column: "sessions", id: "s:1:B", index: 3 })
  assert.deepEqual(plain(columnMove(list("Z"), sel, "stay")), { column: "sessions", id: "s:1:Z", index: 1 })
  assert.equal(plain(columnMove(list(), sel, "stay")).column, "status")
  const nothing = { sessions: [], status: [], work: [] }
  assert.deepEqual(plain(columnMove(nothing, sel, "down")), { column: "status", id: "", index: -1 })
  assert.deepEqual(plain(columnMove(null, sel, "down")), { column: "status", id: "", index: -1 })
})

test("columnMove: expanding a section lands on the first row it uncovered", () => {
  const commits = Array.from({ length: 12 }, (_, i) => ({ subject: "c" + i, when: "t" + i, branch: "main", url: "" }))
  const d = parse(code({ commits }))
  const before = plain(codeColumns(d)).sessions
  const at = before.findIndex((r) => r.kind === "more")
  const sel = plain(columnMove(codeColumns(d, { commits: true }), { column: "sessions", id: "more:commits", index: at }, "stay"))
  assert.equal(sel.id, "c:t7:c7")
})

// ---- noteCommand / urlCommand -----------------------------------------------------------------

test("openCommand and noteCommand name the project and page; the collector builds the command", () => {
  assert.deepEqual(plain(openCommand("orbit")), ["glance-collect", "open", "orbit"])
  assert.deepEqual(plain(noteCommand("notes", "wiki/a b.md")), ["glance-collect", "open-note", "notes", "wiki/a b.md"])
})

test("openCommand and noteCommand: null for a bad slug or unsafe file", () => {
  for (const slug of ["", "-x", "../a", "A", "a b", null, 3]) {
    assert.equal(openCommand(slug), null)
    assert.equal(noteCommand(slug, "a.md"), null)
  }
  for (const f of ["../x.md", "/abs.md", "a.txt", "", null, 3]) assert.equal(noteCommand("notes", f), null)
})

test("commit and branch rows open their GitHub page when they have one", () => {
  const cols = plain(codeColumns(parse(code({
    commits: [{ subject: "a", when: "", branch: "main", url: "https://github.com/o/app/commit/abc" }, { subject: "b", when: "", branch: "main", url: "https://evil.invalid/" }],
    branches: [{ name: "x", when: "", url: "https://github.com/o/app/tree/x" }],
  }))))
  const rows = cols.sessions.concat(cols.work).filter((r) => r.kind === "commit" || r.kind === "branch")
  assert.deepEqual(rows.map((r) => [r.action, r.url]), [
    ["open-url", "https://github.com/o/app/commit/abc"], ["none", ""], ["open-url", "https://github.com/o/app/tree/x"]])
})

test("urlCommand: only https://github.com/ URLs, as one argument", () => {
  assert.deepEqual(plain(urlCommand("https://github.com/o/a/pull/3")), ["xdg-open", "https://github.com/o/a/pull/3"])
  for (const u of ["http://github.com/x", "https://github.com.evil.invalid/", "https://gitlab.com/x", "file:///etc", "", null, 3, "https://github.com/o a", "https://github.com/o\nb"]) {
    assert.equal(urlCommand(u), null, String(u))
  }
})

// ---- golden fixtures from the collector ------------------------------------------------------

test("golden code detail from the collector keeps every field the code view reads", () => {
  const golden = fixture("detail.code.golden.json")
  const raw = JSON.parse(golden)
  const d = plain(parseDetail(golden))
  assert.equal(d.kind, "code")
  assert.equal(d.partial, false)
  for (const [k, rk] of [["generated", "generated"], ["slug", "slug"], ["name", "name"], ["path", "path"], ["color", "color"], ["pinned", "pinned"], ["weight", "weight"], ["windowDays", "window_days"]]) {
    assert.deepEqual(d[k], raw[rk], k)
  }
  assert.deepEqual(Object.keys(d.signals).sort(), Object.keys(raw.signals).sort())
  assert.deepEqual(d.sessions, raw.sessions.map((s) => ({ title: s.title, lastActive: s.last_active, prUrl: s.pr_url || "" })))
  assert.deepEqual(d.status, { updated: raw.status.updated, stale: raw.status.stale, lines: raw.status.status, questions: raw.status.questions, next: raw.status.next })
  assert.deepEqual(d.issues, { sort: raw.issues.sort, items: raw.issues.items })
  assert.deepEqual(d.prs, raw.prs)
  assert.deepEqual(d.commits, raw.commits)
  assert.deepEqual(d.branches, raw.branches)
  assert.deepEqual(d.activity, { days: raw.activity.days, sessionsWeek: raw.activity.sessions_week, commitsWeek: raw.activity.commits_week })
  assert.equal(d.activity.days.length, d.windowDays)
  // The fixture exercises every row kind and both Enter actions.
  const cols = codeColumns(parseDetail(golden))
  const kinds = new Set([...cols.sessions, ...cols.status, ...cols.work].map((r) => r.kind + ":" + r.action))
  for (const k of ["session:open-url", "session:none", "heading:", "line:none", "issue:open-url", "pr:open-url", "commit:none", "branch:none"]) {
    assert.ok(kinds.has(k), k)
  }
  assert.ok(d.branches.some((b) => b.worktree) && d.branches.some((b) => b.current))
  assert.ok(d.commits.some((c) => c.branch !== "main"))
})

test("golden wiki detail from the collector keeps every field the map and area views read", () => {
  const golden = fixture("detail.wiki.golden.json")
  const raw = JSON.parse(golden)
  const d = plain(parseDetail(golden))
  assert.equal(d.kind, "wiki")
  for (const [k, rk] of [["mapFile", "map_file"], ["catalogFile", "catalog_file"], ["vault", "vault"], ["log", "log"], ["files", "files"], ["inbox", "inbox"], ["totals", "totals"]]) {
    assert.deepEqual(d[k], raw[rk], k)
  }
  assert.equal(d.missing, raw.missing || "")
  assert.equal(d.missingReason, raw.missing_reason)
  assert.deepEqual(d.areas, raw.areas.map((a) => ({
    id: a.id, name: a.name, section: a.section, description: a.description, weight: a.weight, changedWeek: a.changed_week,
    pages: a.pages,
  })))
  assert.ok(d.areas.length >= 8)
  assert.ok(new Set(d.areas.map((a) => a.section)).size >= 2)
  assert.ok(d.areas.some((a) => a.changedWeek > 0))
  assert.ok(d.areas.some((a) => a.pages.some((p) => p.group !== "")))
  const layout = plain(mapLayout(d.areas, 12, 8))
  assert.equal(layout.length, d.areas.length)
  for (const a of d.areas) {
    const rows = plain(areaRows(a))
    assert.equal(rows.filter((r) => r.kind === "page").length, a.pages.length)
    for (const p of a.pages) {
      assert.deepEqual(plain(noteCommand(d.slug, p.file)), ["glance-collect", "open-note", d.slug, p.file])
    }
  }
})

// ---- Task 3 review follow-ups ---------------------------------------------------------------

test("parseDetail: a URL urlCommand would refuse is dropped, so no row is tagged open-url in vain", () => {
  const bad = ["https://github.com/o/a/pull/1 x", "https://github.com/o/a\tb", "https://github.com/o/a\u0000", "https://github.com/o/a\u007f",
    "https://github.com/" + "a".repeat(1982)]
  for (const url of bad) {
    const d = parse(code({
      sessions: [{ title: "t", last_active: "", pr_url: url }],
      issues: { sort: "recent", items: [{ number: 1, title: "t", url }] },
      prs: [{ number: 2, title: "t", url }],
    }))
    assert.equal(d.sessions[0].prUrl, "", JSON.stringify(url))
    assert.equal(d.issues.items[0].url, "")
    assert.equal(d.prs[0].url, "")
    const cols = plain(codeColumns(d))
    for (const r of cols.sessions.concat(cols.work)) assert.notEqual(r.action, "open-url")
  }
  const longest = "https://github.com/" + "a".repeat(1981)
  assert.equal(longest.length, 2000)
  assert.equal(parse(code({ prs: [{ number: 2, title: "t", url: longest }] })).prs[0].url, longest)
})

test("codeColumns: rows from a hand-made URL the parser never saw are tagged only when openable", () => {
  const cols = plain(codeColumns({ kind: "code", sessions: [{ title: "t", lastActive: "", prUrl: "https://github.com/o/a b" }] }))
  assert.equal(cols.sessions[1].action, "none")
  assert.equal(cols.sessions[1].url, "")
})

test("parseDetail: an area id or page file over 500 characters is dropped", () => {
  const longId = "x".repeat(501)
  const longFile = "a".repeat(497) + ".md"
  assert.equal(longFile.length, 500)
  const w = parse(wiki({
    areas: [
      area({ id: longId }),
      area({ id: "ok", pages: [page({ file: "b".repeat(498) + ".md" }), page({ file: longFile })] }),
      area({ id: "y".repeat(500) }),
    ],
  }))
  assert.deepEqual(w.areas.map((a) => a.id.length), [2, 500])
  assert.deepEqual(w.areas[0].pages.map((p) => p.file), [longFile])
})

test("codeColumns: null and non-object list items in hand-made input are skipped", () => {
  const cols = plain(codeColumns({
    kind: "code",
    sessions: [null, 3, { title: "A", lastActive: "1", prUrl: "" }],
    status: { lines: [null, "One"], questions: [5], next: ["N"] },
    issues: { sort: "recent", items: [null, { number: 4, title: "Bug", updated: "", comments: 0, url: "" }] },
    prs: [null], commits: [null, "x"], branches: [undefined, { name: "main", when: "", worktree: false, current: true }],
  }))
  assert.deepEqual(cols.sessions.filter((r) => r.kind === "session").map((r) => r.title), ["A"])
  assert.deepEqual(cols.status.map((r) => r.kind + ":" + (r.text || r.key)), ["heading:next", "line:N", "heading:status", "line:One"])
  assert.deepEqual(cols.work.map((r) => r.kind), ["heading", "issue", "heading", "branch"])
  const wikiCols = plain(codeColumns({ kind: "wiki", log: [null, { date: "2026-12-14", title: "L" }], files: [null, { path: "a.md", modified: "" }] }))
  assert.equal(wikiCols.sessions.length, 1)
  assert.equal(wikiCols.status.length, 1)
})

test("fillText: one pass, so a value holding %2 stays literal", () => {
  assert.equal(fillText("%1 › %2", ["a %2 b", "c %1"]), "a %2 b › c %1")
  assert.equal(fillText("%2 then %1", ["x", 3]), "3 then x")
  assert.equal(fillText("%1 and %3", ["x"]), "x and %3")
  assert.equal(fillText(null, ["x"]), "")
  assert.equal(fillText("%1", null), "%1")
})
