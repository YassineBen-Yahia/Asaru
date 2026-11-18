import { MIN_SUBTITLE_S } from "./clip-drag.ts"

/** The length of a new subtitle, in seconds. */
export const NEW_LINE_S = 2

interface Span {
  start: number
  end: number
}

/** The free space between two subtitles around a time: from the end of the one before to the start of the next. */
export function gapAround(lines: Span[], t: number, duration: number): { lo: number; hi: number } {
  let lo = 0
  let hi = duration > 0 ? duration : Infinity
  for (const ln of lines) {
    if (ln.end <= t) lo = Math.max(lo, ln.end)
    else if (ln.start >= t) {
      hi = Math.min(hi, ln.start)
      break
    }
  }
  return { lo, hi }
}

/**
 * Where a new subtitle can go from a time: right there when it is free, after the line it falls on otherwise,
 * `NEW_LINE_S` long at most and never running into the next line or past the film. Null when no room is left.
 * `lines` are sorted by start.
 */
export function spanAt(lines: Span[], t: number, duration: number): Span | null {
  const here = lines.find((ln) => ln.start <= t && t < ln.end)
  const start = Math.round((here ? here.end : t) * 1000) / 1000
  const next = lines.find((ln) => ln.start >= start)
  const room = Math.min(next ? next.start : Infinity, duration > 0 ? duration : Infinity)
  const end = Math.round(Math.min(start + NEW_LINE_S, room) * 1000) / 1000
  return end - start >= MIN_SUBTITLE_S - 1e-9 ? { start, end } : null
}
