import assert from "node:assert/strict"
import { test } from "node:test"

import {
  MAX_PPS,
  clampPps,
  clampScroll,
  fitPps,
  needsNewWindow,
  rulerTicks,
  tickStep,
  viewFor,
  visibleRange,
  windowAround,
  zoomAround,
} from "./timeline-view.ts"

const bounds = { duration: 7200, width: 1000 }

test("fitPps fits the whole film, clampPps never goes farther out than that", () => {
  assert.equal(fitPps(7200, 1000), 1000 / 7200)
  assert.equal(clampPps(0.0001, 7200, 1000), 1000 / 7200)
  assert.equal(clampPps(10_000, 7200, 1000), MAX_PPS)
})

test("a film shorter than the screen can still be 'fitted' past the usual maximum", () => {
  // 1 s film on 1000 px: fit = 1000 px/s, above MAX_PPS: fit wins, zoom range collapses to it.
  assert.equal(clampPps(50, 1, 1000), 1000)
})

test("zoomAround keeps the time under the cursor under the cursor", () => {
  const view = { pps: 10, scrollLeft: 2000 }
  const anchorX = 300
  const timeBefore = (view.scrollLeft + anchorX) / view.pps
  const next = zoomAround(view, 4, anchorX, bounds)
  assert.equal(next.pps, 40)
  assert.ok(Math.abs((next.scrollLeft + anchorX) / next.pps - timeBefore) < 1e-9)
})

test("zoomAround stops at the fit scale and at the maximum", () => {
  const out = zoomAround({ pps: 2, scrollLeft: 0 }, 0.0001, 500, bounds)
  assert.equal(out.pps, fitPps(7200, 1000))
  assert.equal(out.scrollLeft, 0)
  assert.equal(zoomAround({ pps: 300, scrollLeft: 0 }, 10, 0, bounds).pps, MAX_PPS)
})

test("clampScroll keeps the track inside the viewport", () => {
  assert.equal(clampScroll(-5, 5000, 1000), 0)
  assert.equal(clampScroll(9999, 5000, 1000), 4000)
  assert.equal(clampScroll(10, 500, 1000), 0)
})

test("viewFor frames a range with some air and stays inside the film", () => {
  const v = viewFor(100, 110, bounds)
  const { start, end } = visibleRange(v.scrollLeft, bounds.width, v.pps)
  assert.ok(start <= 100 && end >= 110)
  assert.ok(end - start < 20)
  const edge = viewFor(0, 5, bounds)
  assert.equal(edge.scrollLeft, 0)
})

test("visibleRange widens by the overscan and never goes before 0", () => {
  assert.deepEqual(visibleRange(0, 1000, 10, 1), { start: 0, end: 200 })
  assert.deepEqual(visibleRange(5000, 1000, 10, 0), { start: 500, end: 600 })
})

test("the rendered window is only renewed when the screen nears its edge", () => {
  const content = 100_000
  const w = windowAround(10_000, 1000, content)
  assert.deepEqual(w, { from: 9400, to: 11_600 })
  assert.equal(needsNewWindow(w, 10_000, 1000, content), false)
  assert.equal(needsNewWindow(w, 10_100, 1000, content), false) // still inside the slack
  assert.equal(needsNewWindow(w, 10_900, 1000, content), true)
  assert.equal(needsNewWindow(w, 9500, 1000, content), true)
  assert.equal(needsNewWindow(null, 0, 1000, content), true)
})

test("a window that already touches the ends of the track needs no renewal there", () => {
  const w = windowAround(0, 1000, 2500)
  assert.deepEqual(w, { from: 0, to: 1600 })
  assert.equal(needsNewWindow(w, 0, 1000, 2500), false)
  const end = windowAround(1500, 1000, 2500)
  assert.equal(needsNewWindow(end, 1500, 1000, 2500), false)
})

test("the ruler step leaves room for labels at every scale", () => {
  for (const pps of [0.05, 0.5, 2, 10, 80, 400]) {
    assert.ok(tickStep(pps) * pps >= 84 || tickStep(pps) === 3600)
  }
  assert.equal(tickStep(400), 0.5)
})

test("rulerTicks marks the step's multiples as major and stays inside the film", () => {
  const ticks = rulerTicks(0, 30, 10, 20)
  assert.ok(ticks.every((t) => t.time >= 0 && t.time <= 20))
  const majors = ticks.filter((t) => t.major).map((t) => t.time)
  assert.deepEqual(majors, [0, 10, 20])
  assert.ok(ticks.length > majors.length)
})
