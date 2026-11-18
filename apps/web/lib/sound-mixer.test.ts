import assert from "node:assert/strict"
import { test } from "node:test"

import { clipKey, dbToGain, fadeFor, planClip, planSchedule, type MixClip } from "./sound-mixer.ts"

const clip = (over: Partial<MixClip> = {}): MixClip => ({ id: "pp_1", url: "u", start: 10, end: 14, gainDb: 0, ...over })
const near = (a: number, b: number) => assert.ok(Math.abs(a - b) < 1e-9, `${a} ≠ ${b}`)

test("the fade is the one of the export: a third of the clip, 0.3 s at most", () => {
  near(fadeFor(4), 0.3)
  near(fadeFor(0.6), 0.2)
  near(fadeFor(0.1), 0.1 / 3)
})

test("a clip that has not begun starts later, from the beginning of the sound", () => {
  const p = planClip(clip(), 7)!
  near(p.when, 3)
  near(p.offset, 0)
  near(p.length, 4)
  near(p.startGain, 1)
  near(p.fadeFrom, 4 - 0.3)
})

test("a clip already running starts at once, in the middle of the sound", () => {
  const p = planClip(clip(), 12)!
  near(p.when, 0)
  near(p.offset, 2)
  near(p.length, 2)
  near(p.fadeFrom, 4 - 0.3 - 2)
  near(p.startGain, 1)
})

test("joining inside the fade-out starts at the matching level", () => {
  // clip 10-14, fade 13.7-14: at 13.85 the level is half
  const p = planClip(clip(), 13.85)!
  near(p.fadeFrom, 0)
  near(p.length, 0.15)
  near(p.startGain, 0.5)
})

test("a clip that is over is not planned; the window cuts what starts too late", () => {
  assert.equal(planClip(clip(), 14), null)
  assert.equal(planClip(clip(), 20), null)
  const clips = [clip({ id: "a", start: 1, end: 2 }), clip({ id: "b", start: 20, end: 22 }), clip({ id: "c", start: 100, end: 101 })]
  assert.deepEqual(planSchedule(clips, 5, 30).map((p) => p.id), ["b"])
  assert.deepEqual(planSchedule(clips, 0, 30).map((p) => p.id), ["a", "b"])
})

test("a clip is never shorter than 0.1 s, like in the export", () => {
  const p = planClip(clip({ start: 5, end: 5.01 }), 0)!
  near(p.length, 0.1)
})

test("gain follows gain_db", () => {
  near(dbToGain(0), 1)
  near(dbToGain(-6.020599913279624), 0.5)
  near(planClip(clip({ gainDb: -20 }), 0)!.gain, 0.1)
})

test("an edit changes the clip's key, so what was scheduled is replaced", () => {
  const a = clip()
  assert.notEqual(clipKey(a), clipKey(clip({ end: 15 })))
  assert.notEqual(clipKey(a), clipKey(clip({ start: 11 })))
  assert.notEqual(clipKey(a), clipKey(clip({ url: "v" })))
  assert.equal(clipKey(a), clipKey(clip()))
})
