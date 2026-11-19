import assert from "node:assert/strict"
import { test } from "node:test"

import type { Point } from "./api.ts"
import { aiMomentAt, aiRange, overlapRatio } from "./ai-moments.ts"

const point = (over: Record<string, unknown> = {}): Point =>
  ({
    id: "pp_010",
    project_id: "p",
    type: "son",
    start: 10,
    end: 20,
    risk: "",
    nature: "ia",
    status: "rejete",
    linked_to: [],
    source_module: "foley",
    proposal: { query: "", candidates: [], chosen: null, gain_db: -6 },
    ...over,
  }) as Point

test("overlap is a share of the shorter range", () => {
  assert.equal(overlapRatio([10, 20], [12, 18]), 1)
  assert.equal(overlapRatio([10, 20], [18, 23]), 2 / 5)
  assert.equal(overlapRatio([10, 20], [20, 25]), 0)
  assert.equal(overlapRatio([10, 20], [30, 40]), 0)
})

test("a rejected AI sound still marks its moment", () => {
  assert.equal(aiMomentAt([point()], "son", 10, 20)?.id, "pp_010")
})

test("a slight overlap is not enough (25 % of the shorter range)", () => {
  assert.equal(aiMomentAt([point()], "son", 19, 24), null) // 1 s of 5 s
  assert.equal(aiMomentAt([point()], "son", 18, 23)?.id, "pp_010") // 2 s of 5 s
})

test("only the AI's proposals of the same kind count", () => {
  assert.equal(aiMomentAt([point()], "sens", 10, 20), null)
  assert.equal(aiMomentAt([point({ source_module: "manuel" })], "son", 10, 20), null)
  assert.equal(aiMomentAt([point({ source_module: "regle_de_lien", type: "sens" })], "sens", 10, 20), null)
})

test("the range the AI proposed counts, not where the user dragged the proposal", () => {
  const moved = point({ start: 60, end: 70, proposal: { intervalle_ia: [10, 20] } })
  assert.deepEqual(aiRange(moved), [10, 20])
  assert.equal(aiMomentAt([moved], "son", 10, 20)?.id, "pp_010")
  assert.equal(aiMomentAt([moved], "son", 60, 70), null)
})

test("the most overlapped proposal wins", () => {
  const near = point({ id: "pp_011", start: 14, end: 24 })
  assert.equal(aiMomentAt([point(), near], "son", 15, 24)?.id, "pp_011")
})
