import assert from "node:assert/strict"
import { test } from "node:test"

import { CHIP_WORDS, clampFraction, formatElapsed } from "./call-chip.ts"

test("formatElapsed shows milliseconds under ten seconds", () => {
  assert.equal(formatElapsed(850), "850 ms")
  assert.equal(formatElapsed(0), "0 ms")
})

test("formatElapsed shows French decimal seconds under a minute", () => {
  assert.equal(formatElapsed(12_400), "12,4 s")
})

test("formatElapsed shows minutes and padded seconds from one minute", () => {
  assert.equal(formatElapsed(65_000), "1 min 05 s")
})

test("clampFraction keeps a fill between 0 and 1, NaN counting as nothing", () => {
  assert.equal(clampFraction(Number.NaN), 0)
  assert.equal(clampFraction(1.4), 1)
  assert.equal(clampFraction(-0.2), 0)
  assert.equal(clampFraction(0.35), 0.35)
})

test("every status has a French word", () => {
  assert.equal(CHIP_WORDS.error, "échec")
  assert.equal(CHIP_WORDS.running, "en cours")
  assert.equal(CHIP_WORDS.done, "terminé")
  assert.equal(CHIP_WORDS.idle, "en attente")
})
