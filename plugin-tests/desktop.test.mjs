import { test } from "node:test"
import assert from "node:assert/strict"
import fs from "node:fs"
import vm from "node:vm"
import path from "node:path"
import { fileURLToPath } from "node:url"

const here = path.dirname(fileURLToPath(import.meta.url))
const source = fs
  .readFileSync(path.join(here, "..", "plugin", "Desktop.js"), "utf8")
  .replace(/^\s*\.pragma library\s*$/m, "")
const ctx = vm.createContext({})
vm.runInContext(source + "\n;this.__api = { otherOverlay: otherOverlay, moveCommand: moveCommand, placement: placement, clientPid: clientPid, startedWith: startedWith }", ctx)
const { otherOverlay, moveCommand, placement, clientPid, startedWith } = ctx.__api
const plain = (x) => JSON.parse(JSON.stringify(x))

const layer = (namespace, w, h) => ({ namespace, w, h, x: 0, y: 0 })
const layers = (top) => JSON.stringify({
  "DP-2": { levels: { 0: [layer("omarchy-background", 2560, 1440)], 2: [layer("omarchy-bar", 2560, 26)], 3: top } },
})

test("otherOverlay: nothing full-screen on top means free", () => {
  assert.equal(otherOverlay(layers([layer("omarchy-notifications", 579, 1440)]), "omarchy-glance"), false)
  assert.equal(otherOverlay(layers([]), "omarchy-glance"), false)
})

test("otherOverlay: another full-screen overlay is seen, our own is not", () => {
  assert.equal(otherOverlay(layers([layer("omarchy-birdseye", 2560, 1440)]), "omarchy-glance"), true)
  assert.equal(otherOverlay(layers([layer("omarchy-glance", 2560, 1440)]), "omarchy-glance"), false)
})

test("otherOverlay: a full-screen layer below the overlay level does not count", () => {
  const data = JSON.stringify({ A: { levels: { 0: [layer("bg", 100, 100)], 2: [layer("dock", 100, 100)], 3: [] } } })
  assert.equal(otherOverlay(data, "omarchy-glance"), false)
})

test("otherOverlay: an overlay on a second monitor counts", () => {
  const data = JSON.stringify({
    A: { levels: { 0: [layer("bg", 100, 100)], 3: [] } },
    B: { levels: { 0: [layer("bg", 300, 200)], 3: [layer("omarchy-menu", 300, 200)] } },
  })
  assert.equal(otherOverlay(data, "omarchy-glance"), true)
})

test("otherOverlay: broken or odd input reads as free", () => {
  for (const bad of ["", "not json", "[]", "null", "{\"A\":null}", "{\"A\":{\"levels\":{\"3\":\"x\"}}}", "{\"A\":{\"levels\":{\"3\":[null,5]}}}"])
    assert.equal(otherOverlay(bad, "omarchy-glance"), false)
})

test("moveCommand: an address from an event, with or without 0x", () => {
  assert.equal(moveCommand("558decd75580", 16), 'hl.dsp.window.move({ workspace = 16, window = "address:0x558decd75580" })')
  assert.equal(moveCommand("0x558DECD75580", "3"), 'hl.dsp.window.move({ workspace = 3, window = "address:0x558DECD75580" })')
})

test("moveCommand: no address moves the focused window", () => {
  assert.equal(moveCommand("", 4), "hl.dsp.window.move({ workspace = 4 })")
})

test("moveCommand: nothing but hex and whole numbers gets through", () => {
  for (const address of ['1" }) os.execute("x") --', "zz", "0x", "12 34", "0x" + "a".repeat(17)])
    assert.equal(moveCommand(address, 4), "")
  for (const id of [0, -1, 1.5, "4 })", "", null, undefined, true, NaN, 1e9])
    assert.equal(moveCommand("abc", id), "")
})

const NONE = { done: false, command: "", check: "", urgent: "" }
const place = (name, data, urgent = "", id = 16) => plain(placement(name, data, id, "16", urgent))

test("placement: a new window on the same workspace changes nothing", () => {
  assert.deepEqual(place("openwindow", "abc,16,foot,title, with commas"), NONE)
})

test("placement: a new window elsewhere is checked, not moved", () => {
  assert.deepEqual(place("openwindow", "abc,2,foot,t"), { ...NONE, check: "0xabc" })
})

test("placement: switching workspace yourself moves nothing", () => {
  assert.deepEqual(place("workspacev2", "17,17"), NONE)
})

test("placement: a window that asked for attention and took you away is brought back", () => {
  const step = place("urgent", "abc")
  assert.deepEqual(step, { ...NONE, urgent: "0xabc" })
  assert.deepEqual(place("workspacev2", "17,17", step.urgent),
    { done: true, command: 'hl.dsp.window.move({ workspace = 16, window = "address:0xabc" })', check: "", urgent: "" })
  assert.deepEqual(place("workspacev2", "16,16", step.urgent), { ...NONE, urgent: "0xabc" })
})

test("placement: other events and odd data keep watching, a bad target ends it", () => {
  assert.deepEqual(place("activewindowv2", "abc"), NONE)
  assert.deepEqual(place("openwindow", "abc"), NONE)
  assert.deepEqual(place("openwindow", 'x" }) evil(),2,c,t'), NONE)
  assert.deepEqual(place("urgent", 'x" })'), NONE)
  assert.deepEqual(place("workspacev2", "special,x", "0xabc"), { ...NONE, urgent: "0xabc" })
  assert.equal(place("openwindow", "abc,2,c,t", "", 0).done, true)
})

test("clientPid: the process of one window, 0 when unknown", () => {
  const json = JSON.stringify([{ address: "0xabc", pid: 42 }, { address: "0xdef", pid: "7; rm" }, null])
  assert.equal(clientPid(json, "0xabc"), 42)
  assert.equal(clientPid(json, "0xdef"), 0)
  assert.equal(clientPid(json, "0x1"), 0)
  assert.equal(clientPid("nope", "0xabc"), 0)
})

test("startedWith: only a process no older than the launch belongs to it", () => {
  assert.equal(startedWith("    0\n", 800), true)
  assert.equal(startedWith("2\n", 2100), true)
  assert.equal(startedWith("3\n", 900), false)
  assert.equal(startedWith("90210\n", 2000), false)
  for (const bad of ["", "x", "-1"]) assert.equal(startedWith(bad, 2000), false)
})
