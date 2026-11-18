import assert from "node:assert/strict"
import { test } from "node:test"

import type { Point, SonPoint } from "./api.ts"
import {
  defaultDraft,
  draftRange,
  pointOrigin,
  pointTitle,
  rangeError,
} from "./points.ts"

const son = (
  over: Partial<Omit<SonPoint, "proposal">> & {
    proposal?: Record<string, unknown>
  } = {}
): SonPoint =>
  ({
    id: "pp_001",
    project_id: "p",
    type: "son",
    start: 1,
    end: 2,
    risk: "",
    nature: "ia",
    status: "a_valider",
    linked_to: [],
    source_module: "foley",
    ...over,
    proposal: {
      query: "pas",
      candidates: [],
      chosen: "a",
      gain_db: -6,
      ...over.proposal,
    },
  }) as SonPoint

test("an AI-detected sound point comes from the AI", () => {
  assert.equal(pointOrigin(son()), "ia")
})

test("a sound added by hand comes from the user", () => {
  assert.equal(
    pointOrigin(
      son({ source_module: "manuel", nature: "humain", status: "approuve" })
    ),
    "manuel"
  )
})

test("an AI point rewritten with another sound is the user's choice", () => {
  const rewritten = son({
    nature: "humain",
    status: "reecrit",
    proposal: {
      chosen: "b",
      proposition_ia: {
        query: "pas",
        candidates: [],
        chosen: "a",
        gain_db: -6,
      },
    },
  })
  assert.equal(pointOrigin(rewritten), "choix_humain")
})

test("a cultural note is never a sound origin", () => {
  const note = {
    ...son(),
    type: "sens",
    proposal: { term: "x", note_short: "y" },
  } as unknown as Point
  assert.equal(pointOrigin(note), "ia")
})

test("a manual point without label or query is titled after its author", () => {
  const manual = son({
    source_module: "manuel",
    nature: "humain",
    proposal: { query: "", label: undefined },
  })
  assert.equal(pointTitle(manual), "Son ajouté par vous")
})

test("a drag from right to left gives a sorted range", () => {
  assert.deepEqual(draftRange(8, 3, 10), { start: 3, end: 8 })
})

test("a drag past the film start is clamped to 0", () => {
  assert.deepEqual(draftRange(2, -5, 10), { start: 0, end: 2 })
})

test("a drag past the film end is clamped to the duration", () => {
  assert.deepEqual(draftRange(9, 30, 10), { start: 9, end: 10 })
})

test("a range is rounded to the hundredth of a second", () => {
  assert.deepEqual(draftRange(1.234, 4.567, 10), { start: 1.23, end: 4.57 })
})

test("rangeError refuses what the API refuses", () => {
  assert.ok(rangeError(3, 1, 10))
  assert.ok(rangeError(2, 2, 10))
  assert.ok(rangeError(-1, 2, 10))
  assert.ok(rangeError(1, 99, 10))
  assert.ok(rangeError(1, 1.05, 10))
  assert.equal(rangeError(1, 3, 10), null)
  assert.equal(rangeError(1, 3, 0), null) // unknown duration: no upper bound
})

test("the default draft lasts 5 s from the playhead", () => {
  assert.deepEqual(defaultDraft(2, 60), { start: 2, end: 7 })
})

test("the default draft is clamped to the film end", () => {
  assert.deepEqual(defaultDraft(8, 10), { start: 8, end: 10 })
})

test("a default draft at the very end moves back to stay audible", () => {
  assert.deepEqual(defaultDraft(10, 10), { start: 5, end: 10 })
})
