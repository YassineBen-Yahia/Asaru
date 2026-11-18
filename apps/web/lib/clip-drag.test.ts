import assert from "node:assert/strict"
import { test } from "node:test"

import { MIN_SUBTITLE_S, applyDrag, neighbourLimits, nearestTarget, nudge, sameRange, sortedTargets } from "./clip-drag.ts"

const limits = { min: 0.1, lo: 0, hi: 100 }

test("moving keeps the length and stays inside the film", () => {
  const r = applyDrag({ start: 10, end: 14 }, "move", 5, limits).range
  assert.deepEqual(r, { start: 15, end: 19 })
  assert.deepEqual(applyDrag({ start: 10, end: 14 }, "move", -50, limits).range, { start: 0, end: 4 })
  assert.deepEqual(applyDrag({ start: 10, end: 14 }, "move", 500, limits).range, { start: 96, end: 100 })
})

test("trimming moves one edge and never crosses the other", () => {
  assert.deepEqual(applyDrag({ start: 10, end: 14 }, "trim-end", 3, limits).range, { start: 10, end: 17 })
  assert.deepEqual(applyDrag({ start: 10, end: 14 }, "trim-end", -9, limits).range, { start: 10, end: 10.1 })
  assert.deepEqual(applyDrag({ start: 10, end: 14 }, "trim-start", -3, limits).range, { start: 7, end: 14 })
  assert.deepEqual(applyDrag({ start: 10, end: 14 }, "trim-start", 9, limits).range, { start: 13.9, end: 14 })
  assert.deepEqual(applyDrag({ start: 10, end: 14 }, "trim-end", 999, limits).range, { start: 10, end: 100 })
})

test("neighbour limits stop a subtitle at the next one instead of pushing it", () => {
  const lines = [
    { start: 0, end: 2 },
    { start: 3, end: 5 },
    { start: 6, end: 8 },
  ]
  const lim = neighbourLimits(lines, 1, 10)
  assert.deepEqual(lim, { min: MIN_SUBTITLE_S, lo: 2, hi: 6 })
  assert.deepEqual(applyDrag(lines[1], "move", 4, lim).range, { start: 4, end: 6 })
  assert.deepEqual(applyDrag(lines[1], "trim-end", 4, lim).range, { start: 3, end: 6 })
  assert.deepEqual(applyDrag(lines[1], "trim-start", -4, lim).range, { start: 2, end: 5 })
  assert.deepEqual(neighbourLimits(lines, 0, 10), { min: MIN_SUBTITLE_S, lo: 0, hi: 3 })
  assert.deepEqual(neighbourLimits(lines, 2, 10), { min: MIN_SUBTITLE_S, lo: 5, hi: 10 })
})

test("a clip already overlapping its neighbour is not pushed by the limits", () => {
  const lim = neighbourLimits([{ start: 0, end: 4 }, { start: 3, end: 6 }], 1, 10)
  const r = applyDrag({ start: 3, end: 6 }, "trim-end", 1, lim).range
  assert.deepEqual(r, { start: 3, end: 7 })
  assert.deepEqual(applyDrag({ start: 3, end: 6 }, "move", 0, lim).range, { start: 3, end: 6 })
})

test("nearestTarget finds the closest target within the distance", () => {
  const t = sortedTargets([0, 5, 5, 12.5, 30])
  assert.deepEqual(t, [0, 5, 12.5, 30])
  assert.equal(nearestTarget(t, 5.2, 0.5), 5)
  assert.equal(nearestTarget(t, 12, 0.6), 12.5)
  assert.equal(nearestTarget(t, 8, 0.5), null)
  assert.equal(nearestTarget(t, 100, 0.5), null)
  assert.equal(nearestTarget([], 1, 5), null)
  assert.equal(nearestTarget(t, 5.2, 0), null)
})

test("trimming snaps to a target and reports it", () => {
  const targets = sortedTargets([20])
  const out = applyDrag({ start: 10, end: 14 }, "trim-end", 5.8, limits, targets, 0.5)
  assert.deepEqual(out.range, { start: 10, end: 20 })
  assert.equal(out.snap, 20)
  const far = applyDrag({ start: 10, end: 14 }, "trim-end", 3, limits, targets, 0.5)
  assert.equal(far.snap, null)
})

test("moving snaps by whichever edge is closer to a target", () => {
  const targets = sortedTargets([20, 50])
  // end would land at 19.8 → snaps the end to 20, the start follows
  const a = applyDrag({ start: 10, end: 14 }, "move", 5.8, limits, targets, 0.5)
  assert.deepEqual(a.range, { start: 16, end: 20 })
  assert.equal(a.snap, 20)
  // start would land at 50.2 → snaps the start to 50
  const b = applyDrag({ start: 10, end: 14 }, "move", 40.2, limits, targets, 0.5)
  assert.deepEqual(b.range, { start: 50, end: 54 })
  assert.equal(b.snap, 50)
})

test("a snap that the limits cancel is not reported", () => {
  const lim = { min: 0.1, lo: 0, hi: 18 }
  const out = applyDrag({ start: 10, end: 14 }, "trim-end", 5.8, lim, sortedTargets([20]), 0.5)
  assert.equal(out.range.end, 18)
  assert.equal(out.snap, null)
})

test("nudge moves a clip, or only its end, inside the limits", () => {
  assert.deepEqual(nudge({ start: 10, end: 14 }, 0.1, "both", limits), { start: 10.1, end: 14.1 })
  assert.deepEqual(nudge({ start: 10, end: 14 }, -1, "end", limits), { start: 10, end: 13 })
  assert.deepEqual(nudge({ start: 0, end: 4 }, -1, "both", limits), { start: 0, end: 4 })
})

test("sameRange tolerates rounding", () => {
  assert.equal(sameRange({ start: 1, end: 2 }, { start: 1.0001, end: 2 }), true)
  assert.equal(sameRange({ start: 1, end: 2 }, { start: 1.01, end: 2 }), false)
})
