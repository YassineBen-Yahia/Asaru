/**
 * The maths of the timeline's zoom and scroll, with no DOM: the scale is `pps` (pixels per second), the track is
 * `duration * pps` pixels wide, and a native scroll container moves it. Everything here works in "track pixels"
 * (0 = start of the film), so the lane labels pinned on the left never enter the calculations.
 */

/** Closest zoom: a 25 fps frame is about 16 px wide. */
export const MAX_PPS = 400

/** Smallest gap between two ruler labels, in pixels. */
export const MIN_TICK_PX = 84

export const TICK_STEPS = [0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600]

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi)

/** The scale at which the whole film fits the viewport (the farthest zoom). */
export function fitPps(duration: number, viewportWidth: number): number {
  return duration > 0 && viewportWidth > 0 ? viewportWidth / duration : MAX_PPS
}

export function clampPps(pps: number, duration: number, viewportWidth: number): number {
  const fit = fitPps(duration, viewportWidth)
  return clamp(pps, fit, Math.max(MAX_PPS, fit))
}

export function clampScroll(scrollLeft: number, contentWidth: number, viewportWidth: number): number {
  return clamp(scrollLeft, 0, Math.max(0, contentWidth - viewportWidth))
}

export interface View {
  pps: number
  scrollLeft: number
}

export interface Bounds {
  duration: number
  /** Width of the visible part of the track (the viewport without the pinned labels). */
  width: number
}

/** Zooms by `factor` keeping the time under `anchorX` (a pixel of the viewport) under it. */
export function zoomAround(view: View, factor: number, anchorX: number, bounds: Bounds): View {
  const pps = clampPps(view.pps * factor, bounds.duration, bounds.width)
  const anchorTime = (view.scrollLeft + anchorX) / view.pps
  return { pps, scrollLeft: clampScroll(anchorTime * pps - anchorX, bounds.duration * pps, bounds.width) }
}

/** A view that shows [start, end] with a little air around it. */
export function viewFor(start: number, end: number, bounds: Bounds, margin = 0.08): View {
  const span = Math.max(end - start, 0.5)
  const pad = span * margin
  const pps = clampPps(bounds.width / (span + 2 * pad), bounds.duration, bounds.width)
  return { pps, scrollLeft: clampScroll((start - pad) * pps, bounds.duration * pps, bounds.width) }
}

/** The time range on screen, in seconds, widened by `overscan` viewports on each side. */
export function visibleRange(scrollLeft: number, width: number, pps: number, overscan = 0): { start: number; end: number } {
  const pad = width * overscan
  return { start: Math.max(0, (scrollLeft - pad) / pps), end: (scrollLeft + width + pad) / pps }
}

/**
 * Whether the rendered window (in pixels) no longer covers what is on screen enough to keep drawing from it. The
 * timeline draws clips for a window wider than the screen and only redraws when the screen nears its edge, so a
 * scroll or a follow-playhead step does not re-render the clips every frame.
 */
export function needsNewWindow(
  window: { from: number; to: number } | null,
  scrollLeft: number,
  width: number,
  contentWidth: number
): boolean {
  if (!window) return true
  const slack = width * 0.25
  const nearLeft = window.from > 0 && scrollLeft - slack < window.from
  const nearRight = window.to < contentWidth && scrollLeft + width + slack > window.to
  return nearLeft || nearRight || window.to > contentWidth
}

/** The window (in pixels) to draw around the screen: 60% of a viewport on each side (more than the 25% slack). */
export function windowAround(scrollLeft: number, width: number, contentWidth: number): { from: number; to: number } {
  return { from: Math.max(0, scrollLeft - 0.6 * width), to: Math.min(contentWidth, scrollLeft + 1.6 * width) }
}

/** The ruler step for a scale: the smallest one that leaves `MIN_TICK_PX` between two labels. */
export function tickStep(pps: number): number {
  return TICK_STEPS.find((s) => s * pps >= MIN_TICK_PX) ?? TICK_STEPS[TICK_STEPS.length - 1]
}

/** How many minor ticks each ruler step is cut into. */
const SUBDIVISIONS: Record<number, number> = {
  0.1: 1, 0.2: 2, 0.5: 5, 1: 5, 2: 4, 5: 5, 10: 5, 15: 3, 30: 3, 60: 6, 120: 4, 300: 5, 600: 5, 900: 3, 1800: 3, 3600: 6,
}

/** Ruler ticks (seconds) between two times at the step of the scale; minor ticks only when they are 10 px apart. */
export function rulerTicks(start: number, end: number, pps: number, duration: number): { time: number; major: boolean }[] {
  const step = tickStep(pps)
  const cut = SUBDIVISIONS[step] ?? 1
  const minor = (step / cut) * pps >= 10 ? step / cut : step
  const out: { time: number; major: boolean }[] = []
  const first = Math.floor(Math.max(0, start) / minor)
  const last = Math.ceil(Math.min(duration, end) / minor)
  for (let i = first; i <= last; i++) {
    const time = Math.round(i * minor * 1000) / 1000
    if (time > duration) break
    out.push({ time, major: Math.abs(time / step - Math.round(time / step)) < 1e-6 })
  }
  return out
}
