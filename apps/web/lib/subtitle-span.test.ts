import assert from "node:assert/strict"
import { test } from "node:test"

import { gapAround, spanAt } from "./subtitle-span.ts"

const lines = [
  { start: 0, end: 2 },
  { start: 3, end: 5 },
  { start: 5.1, end: 8 },
]

test("a free spot gets two seconds, or what is left before the next line", () => {
  assert.deepEqual(spanAt(lines, 2.2, 100), { start: 2.2, end: 3 })
  assert.deepEqual(spanAt(lines, 20, 100), { start: 20, end: 22 })
})

test("on a line, the new one goes right after it", () => {
  assert.deepEqual(spanAt(lines, 1, 100), { start: 2, end: 3 })
})

test("it never runs past the film", () => {
  assert.deepEqual(spanAt(lines, 99, 100), { start: 99, end: 100 })
})

test("null when the room is shorter than the minimum length", () => {
  assert.equal(spanAt(lines, 5, 100), null) // on the line at 3-5 → starts at 5, next line at 5.1
  assert.equal(spanAt(lines, 99.9, 100), null)
})

test("gapAround is the free space between the neighbours of a time", () => {
  assert.deepEqual(gapAround(lines, 2.5, 100), { lo: 2, hi: 3 })
  assert.deepEqual(gapAround(lines, 20, 100), { lo: 8, hi: 100 })
  assert.deepEqual(gapAround(lines, 0.5, 100).lo, 0)
  assert.deepEqual(gapAround([], 5, 60), { lo: 0, hi: 60 })
})
