import assert from "node:assert/strict"
import { test } from "node:test"

import { EditHistory, HISTORY_LIMIT, type Command } from "./edit-history.ts"

function counter() {
  const log: string[] = []
  const cmd = (name: string, fail?: "run" | "revert"): Command => ({
    label: name,
    run: async () => {
      if (fail === "run") throw new Error("no")
      log.push(`run ${name}`)
    },
    revert: async () => {
      if (fail === "revert") throw new Error("no")
      log.push(`revert ${name}`)
    },
  })
  return { log, cmd }
}

test("undo reverts the last edit, redo does it again", async () => {
  const { log, cmd } = counter()
  const h = new EditHistory()
  h.push(cmd("a"))
  h.push(cmd("b"))
  assert.equal(h.undoLabel, "b")
  assert.equal(await h.undo(), true)
  assert.equal(h.redoLabel, "b")
  assert.equal(await h.redo(), true)
  assert.deepEqual(log, ["revert b", "run b"])
  assert.equal(h.canRedo, false)
})

test("a new edit forgets what could have been redone", async () => {
  const { cmd } = counter()
  const h = new EditHistory()
  h.push(cmd("a"))
  await h.undo()
  assert.equal(h.canRedo, true)
  h.push(cmd("b"))
  assert.equal(h.canRedo, false)
})

test("a command that fails is dropped and the older ones stay reachable", async () => {
  const { log, cmd } = counter()
  const h = new EditHistory()
  h.push(cmd("a"))
  h.push(cmd("b", "revert"))
  assert.equal(await h.undo(), false)
  assert.equal(h.undoLabel, "a")
  assert.equal(h.canRedo, false)
  assert.equal(await h.undo(), true)
  assert.deepEqual(log, ["revert a"])
})

test("nothing to undo or redo is not an error", async () => {
  const h = new EditHistory()
  assert.equal(await h.undo(), false)
  assert.equal(await h.redo(), false)
})

test("only the last edits are kept", async () => {
  const { log, cmd } = counter()
  const h = new EditHistory()
  for (let i = 0; i < HISTORY_LIMIT + 5; i++) h.push(cmd(String(i)))
  assert.equal(h.undoLabel, String(HISTORY_LIMIT + 4))
  let undone = 0
  while (h.canUndo) {
    assert.equal(await h.undo(), true)
    undone++
  }
  assert.equal(undone, HISTORY_LIMIT)
  assert.equal(log.at(-1), "revert 5") // the 5 oldest were forgotten
})

test("listeners are told about every change", async () => {
  const { cmd } = counter()
  const h = new EditHistory()
  let calls = 0
  const off = h.subscribe(() => calls++)
  h.push(cmd("a"))
  await h.undo()
  assert.ok(calls >= 3)
  off()
  const before = calls
  h.push(cmd("b"))
  assert.equal(calls, before)
})
