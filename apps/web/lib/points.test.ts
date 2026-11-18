import assert from "node:assert/strict"
import { test } from "node:test"

import type { LibrarySound, Point, SonPoint } from "./api.ts"
import {
  activeSorted,
  defaultDraft,
  draftRange,
  initialPick,
  keepTypedOnBlur,
  layersAt,
  laneTypes,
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

test("a drag past a film end with a fractional duration stays inside it", () => {
  assert.deepEqual(draftRange(9, 30, 12.345), { start: 9, end: 12.345 })
  assert.equal(rangeError(9, 12.345, 12.345), null)
})

test("the default draft near a fractional film end is placeable", () => {
  const draft = defaultDraft(10, 12.345)
  assert.equal(draft.end, 12.345)
  assert.equal(rangeError(draft.start, draft.end, 12.345), null)
})

test("typed range fields are kept on blur while the pair is invalid", () => {
  assert.equal(keepTypedOnBlur("5", "3", 10), true) // moving later: the start was typed first
  assert.equal(keepTypedOnBlur("5", "8", 10), false)
  assert.equal(keepTypedOnBlur("", "8", 10), true)
})

test("both lanes are always there: a sound or a note can be added by hand in any project", () => {
  assert.deepEqual(laneTypes(), ["son", "sens"])
})

test("a note written by hand reads as added by the user, like a sound", () => {
  const note = { ...son({ source_module: "manuel" }), type: "sens" } as unknown as Point
  assert.equal(pointOrigin(note), "manuel")
  assert.equal(pointOrigin({ ...note, source_module: "culture" } as Point), "ia")
})

const lib = (statut: "publie" | "retire") => ({ a: { id: "a", statut } as LibrarySound })

test("an undecided point whose AI sound was withdrawn starts with nothing selected", () => {
  assert.equal(initialPick(son(), lib("retire")), null)
  assert.equal(initialPick(son(), lib("publie")), "a")
})

test("a placed point keeps its withdrawn sound selected", () => {
  assert.equal(initialPick(son({ status: "approuve" }), lib("retire")), "a")
})

test("activeSorted finds the line on screen in a sorted list, and none in a gap", () => {
  const lines = [
    { start: 0, end: 2 },
    { start: 3, end: 5 },
    { start: 5, end: 8 },
  ]
  assert.equal(activeSorted(lines, 1), lines[0])
  assert.equal(activeSorted(lines, 2.5), undefined)
  assert.equal(activeSorted(lines, 5), lines[2]) // the end is exclusive: 5 belongs to the next one
  assert.equal(activeSorted(lines, 9), undefined)
  assert.equal(activeSorted([], 1), undefined)
})

test("two overlapping sounds with the same SME show it once", () => {
  const library = { a: { id: "a", sme_fr: "[Marché]" } } as unknown as Record<string, LibrarySound>
  const kept = [son({ id: "pp_1", status: "approuve" }), son({ id: "pp_2", status: "approuve" })]
  assert.deepEqual(layersAt(1.5, [], kept, library).sme, ["[Marché]"])
})
