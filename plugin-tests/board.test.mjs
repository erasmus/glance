import { test } from "node:test"
import assert from "node:assert/strict"
import fs from "node:fs"
import vm from "node:vm"
import path from "node:path"
import { fileURLToPath } from "node:url"

const here = path.dirname(fileURLToPath(import.meta.url))
const source = fs
  .readFileSync(path.join(here, "..", "plugin", "Board.js"), "utf8")
  .replace(/^\s*\.pragma library\s*$/m, "")
const ctx = vm.createContext({})
vm.runInContext(
  source + "\n;this.__api = { parseBoard: parseBoard, ageText: ageText, signalParts: signalParts, boxLayout: boxLayout, boxItems: boxItems, largeBoxes: largeBoxes, waiting: waiting, waitingTotal: waitingTotal, latest: latest, queueRows: queueRows, stepText: stepText, neighbor: neighbor, colorIndexFor: colorIndexFor, projectColors: projectColors, keepSignals: keepSignals, prNumber: prNumber, tildePath: tildePath, withPinned: withPinned, withoutProject: withoutProject, slugSet: slugSet, freshness: freshness, readable: readable, contrast: contrast, typeScale: typeScale }",
  ctx,
)
const { parseBoard, ageText, signalParts, boxLayout, boxItems, largeBoxes, waiting, waitingTotal, latest, queueRows, stepText, neighbor, colorIndexFor, projectColors, keepSignals, prNumber, tildePath, withPinned, withoutProject, slugSet, freshness, readable, contrast, typeScale } = ctx.__api
const plain = (x) => JSON.parse(JSON.stringify(x))

function project(over) {
  return Object.assign(
    {
      slug: "orbit", name: "Orbit", path: "/home/u/orbit",
      pinned: false, last_activity: "2026-12-13T09:12:00+01:00",
      blocks: [], signals: {},
    },
    over || {},
  )
}
const board = (projects) => JSON.stringify({ version: 1, generated: "2026-12-13T10:40:00+01:00", projects })
const MARKUP = '<img src="https://example.invalid/x"><b>x</b>'

test("parseBoard: invalid input gives empty board", () => {
  for (const t of ["", "{", "null", "[]", "42", '"x"', undefined, null]) {
    assert.deepEqual(plain(parseBoard(t)), { projects: [], setup: false, generated: "", windowDays: 14, hidden: 0, warnings: [] })
  }
})

test("parseBoard: valid project round trip", () => {
  const b = plain(parseBoard(board([project()])))
  assert.equal(b.generated, "2026-12-13T10:40:00+01:00")
  assert.equal(b.projects.length, 1)
  assert.deepEqual(b.projects[0], {
    slug: "orbit", name: "Orbit", path: "/home/u/orbit", pinned: false, weight: 0,
    activity: { sessionsWeek: 0, commitsWeek: 0, changesWeek: -1, days: [0, 0, 0, 0, 0, 0, 0] },
    lastActivity: "2026-12-13T09:12:00+01:00",
    blocks: [], signals: {}, color: "",
  })
})

test("parseBoard: null last_activity becomes empty string, pinned boolean", () => {
  const p = plain(parseBoard(board([project({ last_activity: null, pinned: 1 })]))).projects[0]
  assert.equal(p.lastActivity, "")
  assert.equal(p.pinned, true)
})

test("parseBoard: at most 9 projects", () => {
  const ps = []
  for (let i = 0; i < 11; i++) ps.push(project({ slug: "p" + i }))
  assert.equal(parseBoard(board(ps)).projects.length, 9)
})

test("parseBoard: drops invalid projects", () => {
  const ps = [
    project({ slug: 4 }),
    project({ name: null }),
    project({ path: undefined }),
    null, 7, "x",
    project({ slug: "ok" }),
  ]
  const b = parseBoard(board(ps))
  assert.equal(b.projects.length, 1)
  assert.equal(b.projects[0].slug, "ok")
})

test("parseBoard: blocks may end up empty and project is kept", () => {
  const b = plain(parseBoard(board([project({ blocks: [{ kind: "nope" }, { kind: "sessions", items: [] }, null, 3] })])))
  assert.deepEqual(b.projects[0].blocks, [])
  const c = plain(parseBoard(board([project({ blocks: "x" })])))
  assert.deepEqual(c.projects[0].blocks, [])
})

test("parseBoard: sessions normalised and capped at 5", () => {
  const items = []
  for (let i = 0; i < 8; i++) items.push({ title: "t" + i, last_active: "2026-12-13T09:00:00Z", pr_url: null })
  items.splice(1, 0, null, "str")
  items[0].pr_url = "https://github.com/a/b/pull/1"
  items[3].pr_url = "http://github.com/a/b/pull/1"
  items[4].pr_url = "javascript:alert(1)"
  const blk = plain(parseBoard(board([project({ blocks: [{ kind: "sessions", items }] })]))).projects[0].blocks[0]
  assert.equal(blk.kind, "sessions")
  assert.equal(blk.items.length, 5)
  assert.deepEqual(blk.items[0], { title: "t0", lastActive: "2026-12-13T09:00:00Z", prUrl: "https://github.com/a/b/pull/1" })
  assert.equal(blk.items[1].prUrl, "")
  assert.equal(blk.items[2].prUrl, "")
  assert.equal(blk.items[3].prUrl, "")
  assert.equal(blk.items[4].prUrl, "")
})

test("parseBoard: status normalised, lists capped at 5, null entries skipped", () => {
  const blk = plain(
    parseBoard(board([project({ blocks: [{
      kind: "status", updated: "2026-12-13", stale: 1, status: "going",
      questions: ["a", null, "b", "c", "d", "e", undefined, "f"], next: ["1", "2", "3", "4", "5", "6"],
    }] })])),
  ).projects[0].blocks[0]
  assert.deepEqual(blk, {
    kind: "status", updated: "2026-12-13", stale: true, status: "going",
    questions: ["a", "b", "c", "d", "e"], next: ["1", "2", "3", "4", "5"],
  })
})

test("parseBoard: 6 questions cut to 5", () => {
  const q = ["1", "2", "3", "4", "5", "6"]
  const blk = parseBoard(board([project({ blocks: [{ kind: "status", status: "", questions: q, next: [] }] })])).projects[0].blocks[0]
  assert.equal(blk.questions.length, 5)
})

test("parseBoard: status dropped only when everything empty", () => {
  const drop = parseBoard(board([project({ blocks: [{ kind: "status", status: "", questions: [], next: [] }] })]))
  assert.equal(drop.projects[0].blocks.length, 0)
  const keepQ = parseBoard(board([project({ blocks: [{ kind: "status", questions: ["q"] }] })]))
  assert.equal(keepQ.projects[0].blocks.length, 1)
  const keepN = parseBoard(board([project({ blocks: [{ kind: "status", next: ["n"] }] })]))
  assert.equal(keepN.projects[0].blocks.length, 1)
  const keepS = parseBoard(board([project({ blocks: [{ kind: "status", status: "s" }] })]))
  assert.equal(keepS.projects[0].blocks[0].stale, false)
})

test("parseBoard: log capped at 3, files capped at 3 with label rule", () => {
  const li = [1, 2, 3, 4, 5].map((i) => ({ date: "2026-12-1" + i, title: "L" + i }))
  const fi = [1, 2, 3, 4].map((i) => ({ path: "f" + i, modified: "m" + i }))
  const bl = plain(parseBoard(board([project({ blocks: [
    { kind: "log", items: li },
    { kind: "files", label: "opened", items: fi },
    { kind: "files", label: "weird", items: fi },
    { kind: "files", items: [null] },
  ] })]))).projects[0].blocks
  assert.equal(bl.length, 3)
  assert.deepEqual(bl[0], { kind: "log", items: li.slice(0, 3) })
  assert.equal(bl[1].label, "opened")
  assert.equal(bl[1].items.length, 3)
  assert.deepEqual(bl[1].items[0], { path: "f1", modified: "m1" })
  assert.equal(bl[2].label, "changed")
})

test("parseBoard: numbers and objects coerce to strings, no throw", () => {
  const b = plain(parseBoard(board([project({ blocks: [
    { kind: "sessions", items: [{ title: 42, last_active: { a: 1 }, pr_url: 5 }, { title: null }] },
    { kind: "status", status: 7, questions: [{ x: 1 }, 5] },
  ] })])))
  const s = b.projects[0].blocks[0].items
  assert.equal(s[0].title, "42")
  assert.equal(s[0].lastActive, '{"a":1}')
  assert.equal(s[0].prUrl, "")
  assert.equal(s[1].title, "")
  const st = b.projects[0].blocks[1]
  assert.equal(st.status, "7")
  assert.deepEqual(st.questions, ['{"x":1}', "5"])
})

test("parseBoard: markup-shaped strings come out unchanged", () => {
  const b = parseBoard(board([project({
    name: MARKUP,
    blocks: [
      { kind: "sessions", items: [{ title: MARKUP }] },
      { kind: "status", status: "", questions: [MARKUP] },
    ],
  })]))
  const p = b.projects[0]
  assert.equal(p.name, MARKUP)
  assert.equal(p.blocks[0].items[0].title, MARKUP)
  assert.equal(p.blocks[1].questions[0], MARKUP)
})

test("parseBoard: signals normalised", () => {
  const sig = plain(parseBoard(board([project({ signals: {
    git: { dirty: 1, worktrees: 6, subject: "x" },
    github: { issues: 41, prs: -3, labels: { P0: 3, P1: "x", P2: 5 }, old: false, fetched: "z" },
    wiki: { inbox: 1 },
  } })])).projects[0].signals)
  assert.deepEqual(sig, {
    git: { dirty: true, worktrees: 6, subject: "x", lastCommit: "" },
    github: { issues: 41, prs: 0, labels: { P0: 3, P1: 0, P2: 5 }, old: false, fetched: "z" },
    wiki: { inbox: 1 },
  })
})

test("parseBoard: malformed signals parts are absent", () => {
  for (const s of [null, "x", [], 3]) {
    assert.deepEqual(plain(parseBoard(board([project({ signals: s })])).projects[0].signals), {})
  }
  const sig = plain(parseBoard(board([project({ signals: { git: "x", github: null, wiki: [] } })])).projects[0].signals)
  assert.deepEqual(sig, {})
  const inf = plain(parseBoard(board([project({ signals: { wiki: { inbox: "NaN" } } })])).projects[0].signals)
  assert.deepEqual(inf, { wiki: { inbox: 0 } })
})

const NOW = Date.parse("2026-12-13T12:00:00Z")
test("ageText", () => {
  const at = (ms) => plain(ageText(new Date(NOW - ms).toISOString(), NOW))
  assert.deepEqual(at(30 * 1000), { key: "age.now", n: 0 })
  assert.deepEqual(at(59 * 1000), { key: "age.now", n: 0 })
  assert.deepEqual(at(60 * 1000), { key: "age.minutes", n: 1 })
  assert.deepEqual(at(5 * 60 * 1000), { key: "age.minutes", n: 5 })
  assert.deepEqual(at(59 * 60 * 1000 + 59000), { key: "age.minutes", n: 59 })
  assert.deepEqual(at(60 * 60 * 1000), { key: "age.hours", n: 1 })
  assert.deepEqual(at(3 * 3600 * 1000), { key: "age.hours", n: 3 })
  assert.deepEqual(at(23 * 3600 * 1000 + 3599000), { key: "age.hours", n: 23 })
  assert.deepEqual(at(24 * 3600 * 1000), { key: "age.days", n: 1 })
  assert.deepEqual(at(2 * 86400 * 1000), { key: "age.days", n: 2 })
})

test("ageText: future, invalid, empty", () => {
  assert.deepEqual(plain(ageText(new Date(NOW + 60000).toISOString(), NOW)), { key: "age.now", n: 0 })
  for (const v of ["", "garbage", null, undefined]) {
    assert.deepEqual(plain(ageText(v, NOW)), { key: "", n: 0 })
  }
})

test("signalParts: order and zero omission", () => {
  const parts = plain(signalParts({
    git: { dirty: true, worktrees: 6 },
    github: { issues: 41, prs: 3, labels: { P0: 3, P1: 0, P2: 5 }, old: false },
    wiki: { inbox: 1 },
  }))
  assert.deepEqual(parts, [
    { key: "signal.label", n: 3, label: "P0" },
    { key: "signal.label", n: 5, label: "P2" },
    { key: "signal.issues", n: 41 },
    { key: "signal.prs", n: 3 },
    { key: "signal.worktrees", n: 6 },
    { key: "signal.uncommitted", n: 1 },
    { key: "signal.inbox", n: 1 },
  ])
})

test("signalParts: worktrees only above 1, empty and missing parts", () => {
  assert.deepEqual(plain(signalParts({ git: { dirty: false, worktrees: 1 } })), [])
  assert.deepEqual(plain(signalParts({})), [])
  assert.deepEqual(plain(signalParts(null)), [])
  assert.deepEqual(plain(signalParts({ git: { dirty: false, worktrees: 2 } })), [{ key: "signal.worktrees", n: 2 }])
  assert.deepEqual(plain(signalParts({ wiki: { inbox: 0 } })), [])
})

// ---- boxes (look.md section 1) ----

const boxes = (n) => plain(boxLayout(n, 1480, 300, 120, 24))

test("boxLayout: four large boxes two by two, then slim ones filling their rows", () => {
  const b = boxes(7)
  assert.deepEqual(b.rects.slice(0, 4), [
    { x: 0, y: 0, w: 728, h: 300, large: true }, { x: 752, y: 0, w: 728, h: 300, large: true },
    { x: 0, y: 324, w: 728, h: 300, large: true }, { x: 752, y: 324, w: 728, h: 300, large: true },
  ])
  assert.deepEqual(b.rects.slice(4).map((r) => [r.y, r.h, r.large]), [[648, 120, false], [648, 120, false], [648, 120, false]])
  assert.equal(b.height, 768)
})

test("boxLayout: every count is inside, without overlap, and each row fills the width", () => {
  const perRow = { 1: [1], 2: [2], 3: [2, 1], 4: [2, 2], 5: [2, 2, 1], 6: [2, 2, 2], 7: [2, 2, 3], 8: [2, 2, 2, 2], 9: [2, 2, 3, 2] }
  for (const n of Object.keys(perRow).map(Number)) {
    const b = boxes(n)
    assert.equal(b.rects.length, n)
    const rows = [...new Set(b.rects.map((r) => r.y))].map((y) => b.rects.filter((r) => r.y === y))
    assert.deepEqual(rows.map((r) => r.length), perRow[n], "count " + n)
    for (const row of rows) {
      for (let i = 1; i < row.length; i++) assert.equal(row[i].x - row[i - 1].x - row[i - 1].w, 24)
      if (n > 1) assert.deepEqual([row[0].x, row.at(-1).x + row.at(-1).w], [0, 1480])
    }
    assert.equal(b.height, Math.max(...b.rects.map((r) => r.y + r.h)))
  }
})

test("boxLayout: one project is one centred box; bad counts give nothing; more than nine give nine", () => {
  const r = boxes(1).rects[0]
  assert.ok(r.w < 1480 && r.large)
  assert.equal(r.x, Math.floor((1480 - r.w) / 2))
  for (const n of [0, -1, NaN, "3", undefined]) assert.deepEqual(boxes(n), { rects: [], height: 0 })
  assert.equal(boxes(40).rects.length, 9)
})

test("largeBoxes: fewer large boxes when nine projects would not fit a low screen", () => {
  assert.equal(largeBoxes(9, 2000, 230, 95, 24), 4)
  assert.equal(largeBoxes(9, 600, 230, 95, 24), 2)
  assert.equal(largeBoxes(9, 480, 230, 95, 24), 0)
  for (const room of [600, 480]) {
    const large = largeBoxes(9, room, 230, 95, 24)
    const layout = plain(boxLayout(9, 1200, 230, 95, 24, large))
    assert.equal(layout.rects.length, 9)
    assert.ok(layout.height <= room)
    assert.equal(layout.rects.filter((r) => r.large).length, large)
  }
})

test("boxItems: three waiting lines, fewer when the screen is too low, at least one", () => {
  // large box = 200 + 30 per line; slim 120; gap 24
  assert.equal(boxItems(7, 2000, 200, 30, 120, 24), 3)
  assert.equal(boxItems(7, 2 * 290 + 120 + 48, 200, 30, 120, 24), 3)
  assert.equal(boxItems(7, 2 * 290 + 120 + 47, 200, 30, 120, 24), 2)
  assert.equal(boxItems(7, 10, 200, 30, 120, 24), 1)
})

test("neighbor: over the boxes, large to slim and back", () => {
  const rects = boxes(7).rects
  const go = (i, d) => neighbor(rects, i, d)
  assert.equal(go(0, "right"), 1)
  assert.equal(go(0, "down"), 2)
  assert.equal(go(2, "down"), 4)
  assert.equal(go(3, "down"), 5)
  assert.equal(go(6, "up"), 3)
  assert.equal(go(4, "right"), 5)
  assert.equal(go(0, "up"), 0)
  assert.equal(go(6, "right"), 6)
})

test("neighbor: bad input leaves the index unchanged", () => {
  const rects = boxes(3).rects
  assert.equal(neighbor(rects, 1, "sideways"), 1)
  assert.equal(neighbor([], 0, "left"), 0)
  assert.equal(neighbor(rects, 9, "left"), 9)
})

// ---- waiting, latest and the queue ----

const withStatus = (slug, questions, next, over) => project(Object.assign({
  slug, name: slug, blocks: [{ kind: "status", updated: "", stale: false, status: "s", questions, next }],
}, over || {}))
const parsed = (list) => parseBoard(board(list)).projects

test("stepText: the (you) mark is read and taken off", () => {
  assert.deepEqual(plain(stepText("(you) Play it")), { text: "Play it", mine: true })
  assert.deepEqual(plain(stepText("(You): Play it")), { text: "Play it", mine: true })
  assert.deepEqual(plain(stepText("Ask (you) first")), { text: "Ask (you) first", mine: false })
  assert.deepEqual(plain(stepText("(young) people")), { text: "(young) people", mine: false })
  assert.deepEqual(plain(stepText("(you)")), { text: "(you)", mine: false })
})

test("waiting: open questions, then marked steps, then the inbox; other steps do not count", () => {
  const [p] = parsed([withStatus("a", ["Q1", "Q2"], ["Do", "(you) Try"], { signals: { wiki: { inbox: 2 } } })])
  assert.deepEqual(plain(waiting(p)), [
    { kind: "question", text: "Q1", n: 0 }, { kind: "question", text: "Q2", n: 0 },
    { kind: "step", text: "Try", n: 0 }, { kind: "inbox", text: "", n: 2 },
  ])
  assert.deepEqual(plain(waiting(parsed([project()])[0])), [])
  assert.deepEqual(plain(waiting(null)), [])
  assert.equal(waitingTotal(parsed([withStatus("a", ["Q"], []), withStatus("b", [], ["(you) x", "y"])])), 2)
})

test("latest: the newer of the last session and the last commit", () => {
  const session = { kind: "sessions", items: [{ title: "Session", last_active: "2026-12-13T10:00:00+01:00", pr_url: "https://github.com/a/b/pull/7" }] }
  const git = (when) => ({ git: { dirty: false, worktrees: 1, subject: "Add form (#12)", last_commit: when } })
  const of = (over) => plain(latest(parsed([project(over)])[0]))
  assert.deepEqual(of({ blocks: [session], signals: git("2026-12-13T08:30:00Z") }), { title: "Session", when: "2026-12-13T10:00:00+01:00", pr: "#7" })
  assert.deepEqual(of({ blocks: [session], signals: git("2026-12-13T09:30:00Z") }), { title: "Add form", when: "2026-12-13T09:30:00Z", pr: "#12" })
  assert.deepEqual(of({ signals: git("2026-12-13T09:30:00Z") }).title, "Add form")
  assert.deepEqual(of({ blocks: [{ kind: "log", items: [{ date: "2026-12-12", title: "Ingest" }] }], last_activity: "2026-12-12T20:00:00+01:00" }),
    { title: "Ingest", when: "2026-12-12T20:00:00+01:00", pr: "" })
  assert.deepEqual(of({}), { title: "", when: "", pr: "" })
  assert.deepEqual(plain(latest(null)), { title: "", when: "", pr: "" })
})

test("queueRows: one item per project in turn, questions apart from things to do", () => {
  const rows = plain(queueRows(parsed([
    withStatus("a", ["A1", "A2", "A3"], ["(you) Da", "skip"]), withStatus("b", ["B1"], []), withStatus("c", ["C1", "C2"], ["(you) Dc"]),
  ])))
  assert.deepEqual(rows.map((r) => r.kind === "heading" ? "#" + r.key + r.count : r.rank + r.text), [
    "#decide6", "0A1", "1B1", "2C1", "0A2", "2C2", "0A3", "#do2", "0Da", "2Dc"])
  assert.ok(rows.every((r) => r.selectable === (r.kind !== "heading")))
  assert.equal(rows[1].slug, "a")
  assert.equal(new Set(rows.map((r) => r.id)).size, rows.length)
})

test("queueRows: repeated questions keep their own ids; empty groups have no heading; nothing gives []", () => {
  const rows = plain(queueRows(parsed([withStatus("a", ["Same", "Same"], [])])))
  assert.equal(new Set(rows.map((r) => r.id)).size, 3)
  assert.deepEqual(rows.map((r) => r.key || "").filter(Boolean), ["decide"])
  assert.deepEqual(plain(queueRows(parsed([project()]))), [])
  assert.deepEqual(plain(queueRows(null)), [])
})

test("neighbor: non-overlapping candidates score by centre offset", () => {
  // two tiles to the right: one lined up, one far below; lined up wins
  const rects = [
    { x: 0, y: 0, w: 100, h: 100 },
    { x: 120, y: 300, w: 100, h: 100 },
    { x: 120, y: 0, w: 100, h: 100 },
  ]
  assert.equal(neighbor(rects, 0, "right"), 2)
})

test("colorIndexFor: stable, in range, spread", () => {
  const slugs = ["sealab", "atlas", "comet", "fernway", "grove"]
  const got = slugs.map((s) => colorIndexFor(s, 6))
  assert.deepEqual(got, [3, 0, 1, 3, 0]) // FNV-1a 32-bit % 6
  assert.deepEqual(slugs.map((s) => colorIndexFor(s, 6)), got)
  for (const s of slugs) for (const n of [1, 2, 6, 10]) {
    const i = colorIndexFor(s, n)
    assert.ok(Number.isInteger(i) && i >= 0 && i < n)
  }
  assert.ok(new Set(got).size >= 3)
  assert.equal(colorIndexFor("", 6), 2166136261 % 6)
  assert.equal(colorIndexFor("a", 6), 0xe40c292c % 6) // known FNV-1a("a")
  assert.equal(colorIndexFor("x", 0), 0)
  assert.equal(colorIndexFor("x", NaN), 0)
  assert.equal(colorIndexFor(null, 6), 2166136261 % 6)
})

test("parseBoard: weight and activity normalised", () => {
  const b = plain(parseBoard(JSON.stringify({ version: 1, projects: [
    project({ weight: 41.5, activity: { sessions_week: 14, commits_week: 23, changes_week: 4, days: [0, 1, 2, 3, 4, 5, 6] } }),
  ] })))
  assert.equal(b.projects[0].weight, 41.5)
  assert.deepEqual(b.projects[0].activity, { sessionsWeek: 14, commitsWeek: 23, changesWeek: 4, days: [0, 1, 2, 3, 4, 5, 6] })
})

test("parseBoard: missing activity and weight", () => {
  const p = plain(parseBoard(JSON.stringify({ version: 1, projects: [project()] }))).projects[0]
  assert.equal(p.weight, 0)
  assert.deepEqual(p.activity, { sessionsWeek: 0, commitsWeek: 0, changesWeek: -1, days: [0, 0, 0, 0, 0, 0, 0] })
  const q = plain(parseBoard(JSON.stringify({ version: 1, projects: [project({ activity: "x", weight: null })] }))).projects[0]
  assert.equal(q.weight, 0)
  assert.deepEqual(q.activity.days, [0, 0, 0, 0, 0, 0, 0])
})

test("parseBoard: days padding, truncation, junk, negatives", () => {
  const days = (d) => plain(parseBoard(JSON.stringify({ version: 1, projects: [project({ activity: { days: d } })] }))).projects[0].activity.days
  assert.deepEqual(days([1, 2, 3]), [0, 0, 0, 0, 1, 2, 3])
  assert.deepEqual(days([]), [0, 0, 0, 0, 0, 0, 0])
  assert.deepEqual(days([9, 8, 1, 2, 3, 4, 5, 6, 7]), [1, 2, 3, 4, 5, 6, 7])
  assert.deepEqual(days([1, "x", null, { a: 1 }, [2], -5, true]), [1, 0, 0, 0, 0, 0, 0])
  assert.deepEqual(days([-1, -2, 3, 4, 5, 6, 7]), [0, 0, 3, 4, 5, 6, 7])
  assert.deepEqual(days("nope"), [0, 0, 0, 0, 0, 0, 0])
  assert.deepEqual(days({ length: 7 }), [0, 0, 0, 0, 0, 0, 0])
})

test("parseBoard: changes_week present vs absent, bad counts, weight string", () => {
  const act = (a, w) => plain(parseBoard(JSON.stringify({ version: 1, projects: [project({ activity: a, weight: w })] }))).projects[0]
  assert.equal(act({ changes_week: 0 }).activity.changesWeek, 0)
  assert.equal(act({ changes_week: 7 }).activity.changesWeek, 7)
  assert.equal(act({ sessions_week: 1 }).activity.changesWeek, -1)
  assert.equal(act({ changes_week: "junk" }).activity.changesWeek, 0)
  assert.equal(act({ changes_week: -3 }).activity.changesWeek, 0)
  const a = act({ sessions_week: -2, commits_week: "x" })
  assert.equal(a.activity.sessionsWeek, 0)
  assert.equal(a.activity.commitsWeek, 0)
  assert.equal(act({}, "12.5").weight, 12.5)
  assert.equal(act({}, "heavy").weight, 0)
  assert.equal(act({}, -4).weight, 0)
  assert.equal(act({}, 1e999).weight, 0)
})

test("parseBoard: order is preserved, not re-sorted by weight", () => {
  const b = plain(parseBoard(JSON.stringify({ version: 1, projects: [
    project({ slug: "a", weight: 1 }), project({ slug: "b", weight: 9 }),
  ] })))
  assert.deepEqual(b.projects.map((p) => p.slug), ["a", "b"])
})

test("parseBoard: color passes through when it is a palette key name, else empty", () => {
  const cases = [
    ["blue", "blue"], ["bright_cyan", "bright_cyan"], ["abcdefghijklmnopqrst", "abcdefghijklmnopqrst"],
    ["abcdefghijklmnopqrstu", ""], ["Blue", ""], ["#ff0000", ""], ["bright-cyan", ""], ["", ""],
    [3, ""], [null, ""], [["blue"], ""], [{ name: "blue" }, ""], ["blue;red", ""], [MARKUP, ""],
  ]
  for (const [raw, want] of cases) {
    assert.equal(parseBoard(board([project({ color: raw })])).projects[0].color, want, String(raw))
  }
  assert.equal(parseBoard(board([project()])).projects[0].color, "")
})

// ---- overlay helpers ----

const ALL = { blue: 1, magenta: 1, green: 1, bright_cyan: 1, orange: 1, bright_magenta: 1, yellow: 1, red: 1 }
const P = (slug, color) => ({ slug, color: color || "" })

test("projectColors: config colour wins when the palette has it", () => {
  const got = plain(projectColors([P("sealab", "blue"), P("atlas", "magenta"), P("comet", "orange")], ALL))
  assert.deepEqual(got, ["blue", "magenta", "orange"])
})

test("projectColors: hash rule, next free on collision, in weight order", () => {
  // colorIndexFor: sealab 3 (bright_cyan), fernway 3, atlas 0 (blue), grove 0, comet 1
  const got = plain(projectColors([P("sealab"), P("fernway"), P("atlas"), P("grove"), P("comet")], ALL))
  assert.deepEqual(got, ["bright_cyan", "orange", "blue", "magenta", "green"])
})

test("projectColors: overrides are claimed before the rule picks", () => {
  // atlas's rule colour is blue, but sealab asked for blue
  const got = plain(projectColors([P("atlas"), P("sealab", "blue")], ALL))
  assert.deepEqual(got, ["magenta", "blue"])
})

test("projectColors: reserved, unknown or missing names fall back to the rule", () => {
  const got = plain(projectColors([P("atlas", "yellow"), P("comet", "red"), P("fernway", "teal")], ALL))
  assert.deepEqual(got, ["blue", "magenta", "bright_cyan"])
  const partial = { green: 1 }
  assert.deepEqual(plain(projectColors([P("atlas", "blue"), P("comet")], partial)), ["green", "green"])
  assert.deepEqual(plain(projectColors([P("atlas")], {})), [""])
  assert.deepEqual(plain(projectColors(null, ALL)), [])
})

test("keepSignals: drops by rank until it fits, rank 0 last and whole items from the end", () => {
  const items = [{ drop: 0, w: 50 }, { drop: 4, w: 50 }, { drop: 3, w: 50 }, { drop: 2, w: 50 }, { drop: 0, w: 50 }, { drop: 1, w: 50 }]
  const w = items.map((i) => i.w)
  assert.deepEqual(plain(keepSignals(items, w, 10, 1000)), [0, 1, 2, 3, 4, 5])
  assert.deepEqual(plain(keepSignals(items, w, 10, 290)), [0, 1, 2, 3, 4]) // 6*50+5*10=350 -> drop trailing
  assert.deepEqual(plain(keepSignals(items, w, 10, 230)), [0, 1, 2, 4]) // then worktrees
  assert.deepEqual(plain(keepSignals(items, w, 10, 110)), [0, 4])
  // Still too wide with only never-drop items left: whole items go from the end.
  assert.deepEqual(plain(keepSignals(items, w, 10, 100)), [0])
  assert.deepEqual(plain(keepSignals(items, w, 10, 40)), [])
  assert.deepEqual(plain(keepSignals(items, w, 10, -5)), []) // no room yet: terminates
  assert.deepEqual(plain(keepSignals([], [], 10, -5)), [])
  assert.deepEqual(plain(keepSignals([], [], 10, 0)), [])
})

test("prNumber, tildePath", () => {
  assert.equal(prNumber("https://github.com/a/b/pull/1068"), "#1068")
  assert.equal(prNumber("https://github.com/a/b/issues/3"), "")
  assert.equal(prNumber(""), "")
  assert.equal(prNumber(null), "")
  assert.equal(tildePath("/home/u/code/x", "/home/u"), "~/code/x")
  assert.equal(tildePath("/home/u", "/home/u"), "~")
  assert.equal(tildePath("/home/uu/x", "/home/u"), "/home/uu/x")
  assert.equal(tildePath("/srv/x", ""), "/srv/x")
})

// ---- fix round 1: bounded untrusted text ----

test("parseBoard: at most 3 labels, names capped at 12 characters", () => {
  const labels = { P0: 1, "a-very-long-label-name": 2, P2: 3, P3: 4, P4: 5 }
  const gh = plain(parseBoard(board([project({ signals: { github: { issues: 1, labels } } })]))).projects[0].signals.github
  assert.deepEqual(Object.keys(gh.labels), ["P0", "a-very-long…", "P2"])
  assert.ok(Object.keys(gh.labels).every((k) => k.length <= 12))
  assert.deepEqual(Object.values(gh.labels), [1, 2, 3])
})

test("parseBoard: labels that cap to the same name are kept once", () => {
  const labels = { "abcdefghijklmnopq": 1, "abcdefghijklmnopz": 2 }
  const gh = plain(parseBoard(board([project({ signals: { github: { labels } } })]))).projects[0].signals.github
  assert.deepEqual(gh.labels, { "abcdefghijk…": 1 })
})

test("signalParts: caps labels and their names even on raw signals", () => {
  const parts = plain(signalParts({ github: { labels: { a: 1, b: 1, c: 1, d: 1, "0123456789abcdef": 1 } } }))
  assert.deepEqual(parts.map((p) => p.label), ["a", "b", "c"])
  const long = plain(signalParts({ github: { labels: { "0123456789abcdef": 2 } } }))
  assert.deepEqual(long, [{ key: "signal.label", n: 2, label: "0123456789a…" }])
})

test("parseBoard: log date kept only as YYYY-MM-DD", () => {
  const items = ["2026-12-13", "2026-12-13T10:00", "12-13", "<b>2026</b>", 20261213, "x".repeat(200)]
    .map((date) => ({ date, title: "t" }))
  const bl = plain(parseBoard(board([project({ blocks: [{ kind: "log", items: items.slice(0, 3) }, { kind: "log", items: items.slice(3) }] })]))).projects[0].blocks
  assert.deepEqual(bl[0].items.map((i) => i.date), ["2026-12-13", "", ""])
  assert.deepEqual(bl[1].items.map((i) => i.date), ["", "", ""])
})

test("prNumber: digits only, at most 6", () => {
  assert.equal(prNumber("https://github.com/a/b/pull/123456"), "#123456")
  assert.equal(prNumber("https://github.com/a/b/pull/1234567"), "")
  assert.equal(prNumber("https://github.com/a/b/pull/12a"), "")
  assert.equal(prNumber("https://github.com/a/b/pull/12/files"), "#12")
})

test("parseBoard: only version 1 is read", () => {
  const ok = JSON.parse(board([project()]))
  for (const v of [2, 0, "1", null, undefined]) {
    const t = JSON.stringify(Object.assign({}, ok, { version: v }))
    assert.deepEqual(plain(parseBoard(t)), { projects: [], setup: false, generated: "", windowDays: 14, hidden: 0, warnings: [] })
  }
  assert.equal(parseBoard(JSON.stringify(ok)).projects.length, 1)
})

test("parseBoard: input over 1 000 000 characters is refused", () => {
  const text = board([project()])
  const padded = text + " ".repeat(1000000 - text.length)
  assert.equal(padded.length, 1000000)
  assert.equal(parseBoard(padded).projects.length, 1)
  assert.deepEqual(plain(parseBoard(padded + " ")), { projects: [], setup: false, generated: "", windowDays: 14, hidden: 0, warnings: [] })
})

test("parseBoard: displayed strings capped, status at 400 and the rest at 200", () => {
  const long = "w ".repeat(400)
  const p = parseBoard(board([project({
    name: long,
    blocks: [
      { kind: "sessions", items: [{ title: long, last_active: long }] },
      { kind: "status", status: long, updated: long, questions: [long], next: [long] },
      { kind: "log", items: [{ date: "2026-12-13", title: long }] },
      { kind: "files", items: [{ path: long, modified: long }] },
    ],
    signals: { github: { issues: 1, fetched: long } },
  })])).projects[0]
  assert.equal(p.name.length, 200)
  const [sessions, status, log, files] = p.blocks
  assert.equal(sessions.items[0].title.length, 200)
  assert.equal(sessions.items[0].lastActive.length, 200)
  assert.equal(status.status.length, 400)
  assert.equal(status.updated.length, 200)
  assert.equal(status.questions[0].length, 200)
  assert.equal(status.next[0].length, 200)
  assert.equal(log.items[0].title.length, 200)
  assert.equal(files.items[0].path.length, 200)
  assert.equal(files.items[0].modified.length, 200)
  assert.equal(p.signals.github.fetched.length, 200)
})

test("parseBoard: a cap never leaves half a surrogate pair", () => {
  const name = "a".repeat(199) + "\u{1F600}"
  const p = parseBoard(board([project({ name })])).projects[0]
  assert.equal(p.name, "a".repeat(199))
})

test("parseBoard: windowDays from window_days, else 14", () => {
  const withDays = (v) => {
    const data = JSON.parse(board([]))
    if (v !== undefined) data.window_days = v
    return parseBoard(JSON.stringify(data)).windowDays
  }
  assert.equal(withDays(30), 30)
  assert.equal(withDays(1), 1)
  assert.equal(withDays(7.9), 7)
  for (const v of [undefined, 0, -3, "x", null, true, {}, 1e9]) assert.equal(withDays(v), 14)
})

test("parseBoard: github fetched passes through for the old-numbers age", () => {
  const fetched = "2026-12-13T10:00:00Z"
  const gh = parseBoard(board([project({ signals: { github: { issues: 2, old: true, fetched } } })]))
    .projects[0].signals.github
  assert.equal(gh.fetched, fetched)
  assert.deepEqual(plain(ageText(gh.fetched, Date.parse("2026-12-13T12:00:00Z"))), { key: "age.hours", n: 2 })
  const none = parseBoard(board([project({ signals: { github: { issues: 2 } } })])).projects[0].signals.github
  assert.equal(none.fetched, "")
  assert.deepEqual(plain(ageText(none.fetched, NOW)), { key: "", n: 0 })
})

const ISSUE = { number: 41, title: "Made-up issue", updated: "2026-12-13T08:00:00Z", comments: 3, url: "https://github.com/o/app/issues/41" }

test("parseBoard: issues block normalised", () => {
  const b = parseBoard(board([project({ blocks: [{ kind: "issues", sort: "comments", items: [ISSUE] }] })]))
  assert.deepEqual(plain(b.projects[0].blocks), [{ kind: "issues", sort: "comments", items: [ISSUE] }])
  const other = parseBoard(board([project({ blocks: [{ kind: "issues", sort: "bogus", items: [ISSUE] }] })]))
  assert.equal(other.projects[0].blocks[0].sort, "recent")
})

test("parseBoard: issues capped at 7, title at 200, malformed items dropped", () => {
  const items = [
    { ...ISSUE, number: 0 },
    { ...ISSUE, number: -2 },
    { ...ISSUE, number: 1.5 },
    { ...ISSUE, number: "3" },
    { ...ISSUE, number: true },
    { ...ISSUE, title: null },
    { ...ISSUE, title: 42 },
    null, "x", [],
    { ...ISSUE, number: 1, title: "t".repeat(500) },
    { ...ISSUE, number: 2, url: "https://evil.invalid/x" },
    { ...ISSUE, number: 3, url: "javascript:alert(1)" },
    { ...ISSUE, number: 4, comments: "lots", updated: 7 },
    { ...ISSUE, number: 5, comments: "4" },
    { ...ISSUE, number: 6, title: MARKUP },
    { ...ISSUE, number: 7 },
    { ...ISSUE, number: 8 },
    { ...ISSUE, number: 9 },
  ]
  const b = parseBoard(board([project({ blocks: [{ kind: "issues", sort: "recent", items }] })]))
  const got = plain(b.projects[0].blocks[0].items)
  assert.deepEqual(got.map((i) => i.number), [1, 2, 3, 4, 5, 6, 7])
  assert.equal(got[0].title.length, 200)
  assert.equal(got[1].url, "")
  assert.equal(got[2].url, "")
  assert.equal(got[3].comments, 0)
  assert.equal(got[3].updated, "")
  assert.equal(got[4].comments, 0)
  assert.equal(got[5].title, MARKUP)
  assert.equal(got[6].url, ISSUE.url)
})

test("parseBoard: issues block with no usable item is dropped", () => {
  for (const items of [[], [{ number: "1", title: "x" }], null, "x"]) {
    const b = parseBoard(board([project({ blocks: [{ kind: "issues", items }] })]))
    assert.deepEqual(plain(b.projects[0].blocks), [])
  }
})

test("withPinned: flips one project on a copy, order and the rest untouched", () => {
  const b = parseBoard(board([project({ slug: "a" }), project({ slug: "b", pinned: true })]))
  const before = JSON.stringify(b)
  const next = withPinned(b, "a", true)
  assert.equal(JSON.stringify(b), before)
  assert.deepEqual(plain(next.projects.map((p) => [p.slug, p.pinned])), [["a", true], ["b", true]])
  assert.equal(next.projects[1], b.projects[1])
  assert.equal(next.generated, b.generated)
  assert.equal(next.windowDays, b.windowDays)
  assert.deepEqual(plain(withPinned(next, "b", false).projects.map((p) => p.pinned)), [true, false])
  assert.deepEqual(plain(withPinned(b, "zz", true)), plain(b))
  for (const bad of [null, undefined, {}, { projects: "x" }]) {
    assert.deepEqual(plain(withPinned(bad, "a", true)), { projects: [], setup: false, generated: "", windowDays: 14, hidden: 0, warnings: [] })
  }
})

test("golden board.json from the collector keeps every field the overlay reads", () => {
  const golden = fs.readFileSync(path.join(here, "..", "tests", "fixtures", "board.golden.json"), "utf8")
  const raw = JSON.parse(golden)
  const b = parseBoard(golden)
  assert.equal(b.generated, raw.generated)
  assert.equal(b.windowDays, raw.window_days)
  assert.deepEqual(plain(b.projects.map((p) => p.slug)), raw.projects.map((p) => p.slug))
  for (let i = 0; i < raw.projects.length; i++) {
    const r = raw.projects[i]
    const p = b.projects[i]
    assert.equal(p.name, r.name)
    assert.equal(p.path, r.path)
    assert.equal(p.pinned, r.pinned)
    assert.equal(p.weight, r.weight)
    assert.equal(p.color, r.color)
    assert.equal(p.lastActivity, r.last_activity || "")
    assert.equal(p.activity.sessionsWeek, r.activity.sessions_week)
    assert.equal(p.activity.commitsWeek, r.activity.commits_week)
    assert.equal(p.activity.changesWeek, "changes_week" in r.activity ? r.activity.changes_week : -1)
    assert.deepEqual(plain(p.activity.days), r.activity.days)
    assert.deepEqual(plain(p.blocks.map((x) => x.kind)), r.blocks.map((x) => x.kind))
    for (let j = 0; j < r.blocks.length; j++) {
      const rb = r.blocks[j]
      const pb = p.blocks[j]
      if (rb.kind === "sessions") {
        assert.deepEqual(plain(pb.items), rb.items.map((it) => ({ title: it.title, lastActive: it.last_active, prUrl: it.pr_url || "" })))
      } else if (rb.kind === "status") {
        assert.deepEqual(plain(pb), { kind: "status", updated: rb.updated, stale: rb.stale, status: rb.status, questions: rb.questions, next: rb.next })
      } else if (rb.kind === "log") {
        assert.deepEqual(plain(pb.items), rb.items)
      } else if (rb.kind === "files") {
        assert.equal(pb.label, rb.label)
        assert.deepEqual(plain(pb.items), rb.items)
      } else if (rb.kind === "issues") {
        assert.equal(pb.sort, rb.sort)
        assert.deepEqual(plain(pb.items), rb.items)
      }
    }
    const rs = r.signals
    const ps = plain(p.signals)
    assert.deepEqual(Object.keys(ps).sort(), Object.keys(rs).sort())
    if (rs.git) assert.deepEqual(ps.git, { dirty: rs.git.dirty, worktrees: rs.git.worktrees, subject: rs.git.subject, lastCommit: rs.git.last_commit })
    if (rs.github) {
      assert.deepEqual(ps.github, { issues: rs.github.issues, prs: rs.github.prs, labels: rs.github.labels, old: rs.github.old, fetched: rs.github.fetched })
    }
    if (rs.wiki) assert.deepEqual(ps.wiki, rs.wiki)
  }
  const kinds = new Set(b.projects.flatMap((p) => p.blocks.map((x) => x.kind)))
  assert.deepEqual([...kinds].sort(), ["files", "issues", "log", "sessions", "status"])
})

// ---- review follow-ups ------------------------------------------------------------------------

test("a project or label named like an Object member is an ordinary name", () => {
  const set = slugSet([{ slug: "app" }, { slug: "toString" }], 5)
  assert.equal(!!set["constructor"], false)
  assert.equal(!!set["app"] && !!set["toString"], true)
  assert.equal(!!slugSet([{ slug: "a" }, { slug: "b" }], 1)["b"], false)
  const parts = plain(signalParts({ github: { issues: 0, prs: 0, labels: { constructor: 2 } } }))
  assert.deepEqual(parts, [{ key: "signal.label", n: 2, label: "constructor" }])
  assert.deepEqual(plain(projectColors([{ slug: "a", color: "constructor" }], { blue: "#0000ff" })), ["blue"])
})

test("parseBoard: commands in the file are ignored", () => {
  assert.equal("open" in parseBoard(board([project({ open: ["rm"] })])).projects[0], false)
})

test("parseBoard: hidden count and warnings are checked and capped", () => {
  const b = (over) => plain(parseBoard(JSON.stringify({ version: 1, projects: [], ...over })))
  assert.equal(b({ hidden: 2 }).hidden, 2)
  assert.equal(b({ hidden: "x" }).hidden, 0)
  assert.deepEqual(b({ warnings: ["a", 3, "", "x".repeat(900)] }).warnings, ["a", "x".repeat(200)])
  assert.deepEqual(b({ warnings: "a" }).warnings, [])
})

test("withoutProject: takes one project off a copy and counts it as hidden", () => {
  const b = parseBoard(board([project({ slug: "a" }), project({ slug: "b" })]))
  const next = withoutProject(b, "a")
  assert.deepEqual(plain(next.projects.map((p) => p.slug)), ["b"])
  assert.equal(next.hidden, 1)
  assert.equal(next.generated, b.generated)
  assert.equal(b.projects.length, 2)
  assert.deepEqual(plain(withoutProject(b, "zz")), plain(b))
})

const NOW_MS = Date.parse("2026-12-13T12:00:00Z")
const fresh = (over) => plain(freshness({ collecting: false, error: "", generated: "2026-12-13T11:59:30Z", warnings: [], nowMs: NOW_MS, ...over }))

test("freshness: nothing to say about fresh data", () => {
  assert.deepEqual(fresh(), { key: "", age: "", text: "" })
})

test("freshness: a failure wins, then a running refresh, then warnings, then age", () => {
  const old = "2026-12-13T09:00:00Z"
  assert.deepEqual(fresh({ error: "boom", collecting: true, warnings: ["w"], generated: old }), { key: "fresh.failed", age: old, text: "boom" })
  assert.equal(fresh({ collecting: true, warnings: ["w"], generated: old }).key, "fresh.refreshing")
  assert.deepEqual(fresh({ warnings: ["w", "v"], generated: old }), { key: "fresh.warning", age: "", text: "w" })
  assert.deepEqual(fresh({ generated: old }), { key: "fresh.updated", age: old, text: "" })
})

test("freshness: data counts as old from five minutes; an unreadable time says nothing", () => {
  assert.equal(fresh({ generated: "2026-12-13T11:55:01Z" }).key, "")
  assert.equal(fresh({ generated: "2026-12-13T11:55:00Z" }).key, "fresh.updated")
  assert.equal(fresh({ generated: "nope" }).key, "")
})

test("readable: a dim colour is moved toward the light one until it reads", () => {
  for (const [dim, light, bg] of [["#444b6a", "#c0caf5", "#1a1b26"], ["#cccccc", "#222222", "#ffffff"]]) {
    assert.ok(contrast(dim, bg) < 4.5)
    const out = readable(dim, light, bg, 4.5)
    assert.match(out, /^#[0-9a-f]{6}$/)
    assert.ok(contrast(out, bg) >= 4.5)
    assert.ok(contrast(out, bg) < contrast(light, bg))
  }
})

test("readable: keeps a colour that reads, and gives the light one when nothing does", () => {
  assert.equal(readable("#ffffff", "#ffffff", "#000000", 4.5), "#ffffff")
  assert.equal(readable("#111111", "#222222", "#000000", 4.5), "#222222")
  assert.equal(readable("bad", "#222222", "#000000", 4.5), "bad")
})

test("contrast: black on white is 21", () => {
  assert.equal(Math.round(contrast("#000000", "#ffffff") * 100) / 100, 21)
})

test("typeScale: whole at 1440 px and above, smaller below, never under 0.7", () => {
  assert.deepEqual([2160, 1440, 1080, 700, 0].map((h) => Math.round(typeScale(h) * 100) / 100), [1, 1, 0.75, 0.7, 1])
})
