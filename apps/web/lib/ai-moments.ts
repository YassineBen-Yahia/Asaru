import type { Point, PointType } from "@/lib/api"

/**
 * Moments the AI spotted. A sound or a note the user adds by hand over one of them is still tied to the AI's proposal
 * in the passport (« moment signalé par l'IA »): the AI found the moment, the user chose the content. The editor says
 * so before the add, so it never comes as a surprise. Same rule as the API (`validation/provenance.py`): change both
 * together.
 */

/** Ranges are tied when they overlap by at least this share of the shorter one. */
export const MIN_OVERLAP = 0.25

/** The modules whose points are the AI's proposals, per kind of element. */
const AI_MODULE: Record<PointType, string> = { son: "foley", sens: "culture" }

/** The range the AI proposed (the user may have moved the point since). */
export function aiRange(p: Point): [number, number] {
  return p.proposal.intervalle_ia ?? [p.start, p.end]
}

/** Overlap of two ranges as a share of the shorter one (0 when they do not overlap). */
export function overlapRatio(a: [number, number], b: [number, number]): number {
  const inter = Math.min(a[1], b[1]) - Math.max(a[0], b[0])
  const shortest = Math.min(a[1] - a[0], b[1] - b[0])
  return inter > 0 && shortest > 0 ? inter / shortest : 0
}

/** The AI proposal of the same kind that a new element over [start, end] would be tied to (the most overlapped one,
 * whatever became of it: rejected, unanswered, kept, rewritten), or null. */
export function aiMomentAt(points: Point[], type: PointType, start: number, end: number): Point | null {
  let best: { ratio: number; point: Point } | null = null
  for (const p of points) {
    if (p.type !== type || p.source_module !== AI_MODULE[type]) continue
    const ratio = overlapRatio([start, end], aiRange(p))
    if (ratio >= MIN_OVERLAP && (!best || ratio > best.ratio)) best = { ratio, point: p }
  }
  return best ? best.point : null
}
