import { test } from "node:test"
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import vm from "node:vm"

const source = readFileSync(new URL("../plugin/Setup.js", import.meta.url), "utf8").replace(/^\.pragma library$/m, "")
const ctx = vm.createContext({})
vm.runInContext(source + "\n;this.__api = { parseCandidates, begin, setCount, toggle, ticked, selectArgs, rows }", ctx)
const { parseCandidates, begin, setCount, toggle, ticked, selectArgs, rows } = ctx.__api
const plain = (v) => JSON.parse(JSON.stringify(v))

const list = (n, extra = {}) => JSON.stringify({
  max: 9, recommended: Math.min(9, n), count: Math.min(9, n), fill: false, github: true, searched: ["~/Work"], error: "",
  projects: Array.from({ length: n }, (_, i) => ({
    path: "/h/p " + i, shown: "~/p " + i, name: "p" + i, last_activity: null, selected: false, recommended: i < 9, added: false,
  })),
  ...extra,
})

test("a first run ticks the recommended folders", () => {
  const s = begin(parseCandidates(list(12)), null)
  assert.equal(s.count, 9)
  assert.equal(ticked(s).length, 9)
})

test("an existing board is what starts ticked", () => {
  const data = JSON.parse(list(12, { count: 2 }))
  data.projects[10].selected = data.projects[11].selected = true
  const s = begin(parseCandidates(JSON.stringify(data)), null)
  assert.deepEqual(plain(ticked(s)), ["/h/p 10", "/h/p 11"])
})

test("the count stays within 1 to 9 and untouched ticks follow it", () => {
  let s = begin(parseCandidates(list(12)), null)
  assert.equal(setCount(s, 40).count, 9)
  assert.equal(setCount(s, 0).count, 1)
  assert.equal(ticked(setCount(s, 6)).length, 6)
})

test("no more than the count can be ticked; hand-made ticks are trimmed from the bottom", () => {
  let s = setCount(begin(parseCandidates(list(12)), null), 2)
  assert.equal(ticked(toggle(s, "/h/p 5")).length, 2)
  assert.equal(toggle(s, "/h/p 5").full, true)
  s = toggle(toggle(s, "/h/p 0"), "/h/p 5")
  assert.deepEqual(plain(ticked(s)), ["/h/p 1", "/h/p 5"])
  assert.deepEqual(plain(ticked(setCount(s, 1))), ["/h/p 1"])
})

test("a reload keeps what was ticked and ticks an added folder", () => {
  let s = toggle(setCount(begin(parseCandidates(list(3)), null), 3), "/h/p 1")
  const data = JSON.parse(list(3))
  data.projects.push({ path: "/x/new", shown: "/x/new", name: "new", added: true })
  s = begin(parseCandidates(JSON.stringify(data)), s)
  assert.deepEqual(plain(ticked(s)), ["/h/p 0", "/h/p 2", "/x/new"])
})

test("the select command carries count, toggles and paths as arguments", () => {
  const s = setCount(begin(parseCandidates(list(3)), null), 2)
  assert.deepEqual(plain(selectArgs(s)), ["select", "2", "0", "1", "/h/p 0", "/h/p 1"])
})

test("bad output gives an empty, usable setup", () => {
  for (const raw of ["", "nope", "[]", "{\"projects\": 3}"]) {
    const s = begin(parseCandidates(raw), null)
    assert.deepEqual(plain(rows(s)), [])
    assert.equal(s.count, 5)
  }
})
