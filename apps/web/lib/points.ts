import type { LibrarySound, Point, PointStatus, PointType, SonPoint, SubtitleLine } from "@/lib/api"

export type TypeFilter = "tous" | PointType
export type StatusFilter = "tous" | "a_traiter" | "traites" | "rejetes"

export const KEPT: PointStatus[] = ["approuve", "reecrit"]

/** Length of the draft range opened by the « Ajouter un son » button, in seconds (to confirm with the team). */
export const DEFAULT_DRAFT_S = 5

/** Who is behind a point: the AI found it, the user added it, or the user swapped the AI's sound for another. */
export type PointOrigin = "ia" | "manuel" | "choix_humain"

export function pointOrigin(p: Point): PointOrigin {
  if (p.type !== "son") return "ia"
  if (p.source_module === "manuel") return "manuel"
  return p.nature === "humain" && p.proposal.proposition_ia ? "choix_humain" : "ia"
}

export function pointTitle(p: Point): string {
  if (p.type === "sens") return p.proposal.term
  return p.proposal.label || p.proposal.query || "Son ajouté par vous"
}

export function pointSubtitle(p: Point, library?: Record<string, LibrarySound>): string {
  if (p.type === "sens") return p.proposal.note_short
  const chosen = p.proposal.chosen ? library?.[p.proposal.chosen] : undefined
  if (!p.proposal.chosen) return "Aucun son trouvé dans la bibliothèque"
  return chosen ? chosen.titre : p.proposal.chosen
}

export function matchesFilters(p: Point, type: TypeFilter, status: StatusFilter) {
  if (type !== "tous" && p.type !== type) return false
  if (status === "a_traiter") return p.status === "a_valider"
  if (status === "traites") return KEPT.includes(p.status)
  if (status === "rejetes") return p.status === "rejete"
  return true
}

export function byTime(a: Point, b: Point) {
  return a.start - b.start || a.end - b.end || a.id.localeCompare(b.id)
}

export function activeAt<T extends { start: number; end: number }>(items: T[], t: number): T[] {
  return items.filter((i) => i.start <= t && t < i.end)
}

/** The SME of a placed sound: the text rewritten for this project, else the creator's. */
export function smeText(p: SonPoint, library: Record<string, LibrarySound>): string | undefined {
  return p.proposal.sme_texte || (p.proposal.chosen ? library[p.proposal.chosen]?.sme_fr : undefined)
}

/** What a spectator would see at time t with the layers switched on (accepted decisions only). */
export function layersAt(
  t: number,
  lines: SubtitleLine[],
  points: Point[],
  library: Record<string, LibrarySound>
) {
  const kept = points.filter((p) => KEPT.includes(p.status))
  const subtitle = activeAt(lines, t)[0]?.fr ?? null
  const sme = activeAt(kept, t)
    .filter((p) => p.type === "son" && p.proposal.sme_actif !== false && p.proposal.chosen)
    .map((p) => (p.type === "son" && p.proposal.chosen ? smeText(p, library) : undefined))
    .filter((s): s is string => !!s)
  const notes = activeAt(kept, t).flatMap((p) => (p.type === "sens" ? [p.proposal.note_short] : []))
  return { subtitle, sme, notes }
}

/** Greedy row packing so overlapping markers in one timeline lane stay visible. */
export function packRows<T extends { start: number; end: number }>(items: T[]): { item: T; row: number }[] {
  const rowEnds: number[] = []
  return [...items]
    .sort((a, b) => a.start - b.start)
    .map((item) => {
      let row = rowEnds.findIndex((end) => end <= item.start)
      if (row === -1) {
        row = rowEnds.length
        rowEnds.push(item.end)
      } else {
        rowEnds[row] = item.end
      }
      return { item, row }
    })
}
