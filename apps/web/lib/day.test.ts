import assert from "node:assert/strict"
import { test } from "node:test"

import { addMonths, fromDay, toDay } from "./day.ts"

test("a day survives the round trip through a calendar Date without shifting", () => {
  assert.equal(toDay(fromDay("2026-11-18")!), "2026-11-18")
  assert.equal(toDay(fromDay("2027-01-01")!), "2027-01-01")
})

test("fromDay refuses an impossible or empty day", () => {
  assert.equal(fromDay("2026-02-30"), undefined)
  assert.equal(fromDay(""), undefined)
  assert.equal(fromDay("18/11/2026"), undefined)
})

test("addMonths stays on the same day of the month", () => {
  assert.equal(addMonths("2026-11-18", 12), "2027-11-18")
  assert.equal(addMonths("2026-11-18", 3), "2027-02-18")
})

test("addMonths clamps to the last day of a shorter month", () => {
  assert.equal(addMonths("2026-01-31", 1), "2026-02-28")
  assert.equal(addMonths("2028-01-31", 1), "2028-02-29")
})
