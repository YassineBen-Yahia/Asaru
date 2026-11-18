/**
 * The rules of dragging a clip on the timeline, with no DOM: move the whole clip or trim one edge, keep it inside
 * its limits (the film, a minimum length, the neighbours for subtitles) and snap to the nearest target.
 * The API stays the judge: these rules only make the preview agree with it.
 */

export type DragMode = "move" | "trim-start" | "trim-end"

export interface Range {
  start: number
  end: number
}

export interface DragLimits {
  /** Shortest length of the clip, in seconds. */
  min: number
  /** The clip can't start before this time. */
  lo: number
  /** The clip can't end after this time. */
  hi: number
}

/** Shortest sound and subtitle, as the API checks them (`manual.MIN_LENGTH_S`, `subtitles.MIN_LENGTH_S`). */
export const MIN_SOUND_S = 0.1
export const MIN_SUBTITLE_S = 0.2

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi)
const ms = (t: number) => Math.round(t * 1000) / 1000

/** The target (from a sorted list) closest to `t` within `dist`, or null. */
export function nearestTarget(sorted: number[], t: number, dist: number): number | null {
  if (!sorted.length || dist <= 0) return null
  let lo = 0
  let hi = sorted.length - 1
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (sorted[mid] < t) lo = mid + 1
    else hi = mid
  }
  let best: number | null = null
  for (const i of [lo - 1, lo]) {
    const c = sorted[i]
    if (c !== undefined && Math.abs(c - t) <= dist && (best === null || Math.abs(c - t) < Math.abs(best - t))) best = c
  }
  return best
}

/** The sorted, de-duplicated snap targets of a set of edges. */
export function sortedTargets(times: number[]): number[] {
  return [...new Set(times.map(ms))].sort((a, b) => a - b)
}

export interface DragResult {
  range: Range
  /** The target the dragged edge landed on, to draw the guide line, or null. */
  snap: number | null
}

/** The range of a clip after dragging by `delta` seconds. `targets` (sorted) with `dist` turns snapping on. */
export function applyDrag(
  orig: Range,
  mode: DragMode,
  delta: number,
  limits: DragLimits,
  targets: number[] = [],
  dist = 0
): DragResult {
  const { min, lo, hi } = limits
  // A clip already outside its limits (data older than a rule) must not be pushed by the clamp.
  const floor = Math.min(lo, orig.start)
  const ceil = Math.max(hi, orig.end)

  if (mode === "trim-start") {
    let start = orig.start + delta
    const hit = nearestTarget(targets, start, dist)
    if (hit !== null) start = hit
    start = clamp(start, floor, orig.end - min)
    return { range: { start: ms(start), end: orig.end }, snap: hit !== null && ms(start) === ms(hit) ? hit : null }
  }
  if (mode === "trim-end") {
    let end = orig.end + delta
    const hit = nearestTarget(targets, end, dist)
    if (hit !== null) end = hit
    end = clamp(end, orig.start + min, ceil)
    return { range: { start: orig.start, end: ms(end) }, snap: hit !== null && ms(end) === ms(hit) ? hit : null }
  }

  const length = orig.end - orig.start
  let start = orig.start + delta
  // Either edge may snap: the one that is closer to a target wins.
  const hitStart = nearestTarget(targets, start, dist)
  const hitEnd = nearestTarget(targets, start + length, dist)
  let hit: number | null = null
  if (hitStart !== null && (hitEnd === null || Math.abs(hitStart - start) <= Math.abs(hitEnd - (start + length)))) {
    start = hitStart
    hit = hitStart
  } else if (hitEnd !== null) {
    start = hitEnd - length
    hit = hitEnd
  }
  start = clamp(start, floor, ceil - length)
  const range = { start: ms(start), end: ms(start + length) }
  return { range, snap: hit !== null && (range.start === ms(hit) || range.end === ms(hit)) ? hit : null }
}

/** Where a subtitle may go: between its neighbours (sorted by start) and inside the film. */
export function neighbourLimits(
  sorted: { start: number; end: number }[],
  position: number,
  duration: number,
  min = MIN_SUBTITLE_S
): DragLimits {
  const prev = sorted[position - 1]
  const next = sorted[position + 1]
  return { min, lo: prev ? prev.end : 0, hi: next ? next.start : duration }
}

export function sameRange(a: Range, b: Range): boolean {
  return Math.abs(a.start - b.start) < 0.0005 && Math.abs(a.end - b.end) < 0.0005
}

/** A keyboard nudge: moves the clip, or its end only, kept inside the limits. */
export function nudge(orig: Range, by: number, edge: "both" | "end", limits: DragLimits): Range {
  return applyDrag(orig, edge === "end" ? "trim-end" : "move", by, limits).range
}
