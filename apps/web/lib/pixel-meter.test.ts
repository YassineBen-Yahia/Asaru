import assert from "node:assert/strict"
import { test } from "node:test"

import { meterHeights } from "./pixel-meter.ts"

test("meterHeights gives one height per column, each between 0 and 1", () => {
  const h = meterHeights(12, 0.5, 1)
  assert.equal(h.length, 12)
  for (const v of h) assert.ok(v >= 0 && v <= 1, `out of range: ${v}`)
})

test("meterHeights is the same for the same seed, different for another", () => {
  assert.deepEqual(meterHeights(16, 0.6, 7), meterHeights(16, 0.6, 7))
  assert.notDeepEqual(meterHeights(16, 0.6, 7), meterHeights(16, 0.6, 8))
})

test("meterHeights averages close to the requested level", () => {
  for (const level of [0.2, 0.5, 0.9]) {
    const h = meterHeights(24, level, 3)
    const mean = h.reduce((a, b) => a + b, 0) / h.length
    assert.ok(Math.abs(mean - level) < 0.15, `level ${level}, mean ${mean}`)
  }
})
