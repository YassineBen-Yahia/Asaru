import assert from "node:assert/strict"
import { test } from "node:test"

import { barHeight, barsFor, peaksFromChannels } from "./waveform.ts"

test("peaksFromChannels keeps the loudest sample of every channel in each bucket", () => {
  const left = new Float32Array(200)
  const right = new Float32Array(200)
  left[10] = 0.5
  right[120] = -1 // the other channel, in the second bucket
  const peaks = peaksFromChannels([left, right], 1000, 10) // buckets of 100 samples
  assert.deepEqual([...peaks], [128, 255])
})

test("a partial last bucket is kept", () => {
  const peaks = peaksFromChannels([new Float32Array(250).fill(0.2)], 1000, 10)
  assert.equal(peaks.length, 3)
})

test("no channel, no peak", () => {
  assert.equal(peaksFromChannels([], 1000, 10).length, 0)
})

test("barsFor takes the loudest peak of each slice", () => {
  const wave = { peaks: Uint8Array.from([0, 255, 0, 51, 0, 0, 0, 0, 102, 0]), perSecond: 10 }
  // 1 s in two bars: [0, 0.5 s) and [0.5 s, 1 s)
  const bars = barsFor(wave, 0, 1, 2)
  assert.deepEqual([...bars].map((b) => Math.round(b * 255)), [255, 102])
})

test("barsFor past the end of the sound is silence, and a reversed range is empty", () => {
  const wave = { peaks: Uint8Array.from([255, 255]), perSecond: 10 }
  assert.deepEqual([...barsFor(wave, 0.2, 0.6, 2)], [0, 0])
  assert.equal(barsFor(wave, 1, 1, 4).every((b) => b === 0), true)
})

test("barsFor with more bars than peaks repeats the peak instead of leaving holes", () => {
  const wave = { peaks: Uint8Array.from([255]), perSecond: 1 }
  const bars = barsFor(wave, 0, 1, 4)
  assert.deepEqual([...bars], [1, 1, 1, 1])
})

test("barHeight lifts quiet parts and keeps the ends", () => {
  assert.equal(barHeight(0), 0)
  assert.equal(barHeight(1), 1)
  assert.ok(barHeight(0.25) === 0.5)
})
