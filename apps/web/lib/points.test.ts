import assert from "node:assert/strict"
import { test } from "node:test"

import type { Point, SonPoint } from "./api.ts"
import { pointOrigin, pointTitle } from "./points.ts"

const son = (over: Partial<Omit<SonPoint, "proposal">> & { proposal?: Record<string, unknown> } = {}): SonPoint =>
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
    proposal: { query: "pas", candidates: [], chosen: "a", gain_db: -6, ...over.proposal },
  }) as SonPoint

test("an AI-detected sound point comes from the AI", () => {
  assert.equal(pointOrigin(son()), "ia")
})

test("a sound added by hand comes from the user", () => {
  assert.equal(pointOrigin(son({ source_module: "manuel", nature: "humain", status: "approuve" })), "manuel")
})

test("an AI point rewritten with another sound is the user's choice", () => {
  const rewritten = son({
    nature: "humain",
    status: "reecrit",
    proposal: { chosen: "b", proposition_ia: { query: "pas", candidates: [], chosen: "a", gain_db: -6 } },
  })
  assert.equal(pointOrigin(rewritten), "choix_humain")
})

test("a cultural note is never a sound origin", () => {
  const note = { ...son(), type: "sens", proposal: { term: "x", note_short: "y" } } as unknown as Point
  assert.equal(pointOrigin(note), "ia")
})

test("a manual point without label or query is titled after its author", () => {
  const manual = son({ source_module: "manuel", nature: "humain", proposal: { query: "", label: undefined } })
  assert.equal(pointTitle(manual), "Son ajouté par vous")
})
