import type { LibrarySound, Point, PointStatus, PointType, SonPoint, SubtitleLine } from "@/lib/api"

export type TypeFilter = "tous" | PointType
export type StatusFilter = "tous" | "a_traiter" | "traites" | "rejetes"

export const KEPT: PointStatus[] = ["approuve", "reecrit"]

/** Length of the draft range opened by the « Ajouter un son » button, in seconds (to confirm with the team). */
export const DEFAULT_DRAFT_S = 5

/** A drag shorter than this on the Son lane is a plain seek, not a new sound. */
export const MIN_DRAG_S = 0.5

/** The range between two times of a drag: sorted, kept inside the film, rounded to the hundredth of a second. */
export function draftRange(anchor: number, current: number, total: number): { start: number; end: number } {
  // Round first, then clamp: rounding up past a fractional film end would give a range the API refuses.
  const clamp = (t: number) => Math.min(Math.max(Math.round(t * 100) / 100, 0), total)
  const [a, b] = [clamp(anchor), clamp(current)]
  return { start: Math.min(a, b), end: Math.max(a, b) }
}

/** A number of seconds as typed (a comma is accepted); NaN when blank or not a number. */
export function parseSeconds(v: string): number {
  return v.trim() === "" ? NaN : Number(v.replace(",", "."))
}

/** Whether range fields keep what was typed when focus leaves: yes while the pair is not placeable yet, so the
 * user can type the new start and the new end in either order. */
export function keepTypedOnBlur(start: string, end: string, total: number): boolean {
  return rangeError(parseSeconds(start), parseSeconds(end), total) !== null
}

/** The timeline lanes: Son is always there (a sound can be added by hand anywhere); Sens when a culture analysis
 * ran, or as soon as a cultural note exists (a manual sound can bring one). */
export function laneTypes(modules: string[], points: Point[]): PointType[] {
  const sens = modules.includes("culture") || modules.includes("foley") || points.some((p) => p.type === "sens")
  return sens ? ["son", "sens"] : ["son"]
}

/** The sound selected when a point opens: the AI's pick, unless it was withdrawn and is not placed here (it cannot
 * be placed, and the picker hides it). */
export function initialPick(point: SonPoint, library: Record<string, LibrarySound>): string | null {
  const chosen = point.proposal.chosen
  if (!chosen) return null
  return library[chosen]?.statut === "retire" && !KEPT.includes(point.status) ? null : chosen
}

/** Why a range cannot hold a sound (same rules as the API), or null. `total` 0 = film length unknown. */
export function rangeError(start: number, end: number, total: number): string | null {
  if (!Number.isFinite(start) || !Number.isFinite(end)) return "Indiquez le début et la fin, en secondes."
  if (start < 0) return "Le début ne peut pas être avant le début du film."
  if (end - start < 0.1) return "Le son doit durer au moins 0,1 s : la fin doit suivre le début."
  if (total > 0 && end > total) return `La fin dépasse la fin du film (${total.toFixed(1)} s).`
  return null
}

/** The range opened by « Ajouter un son »: `DEFAULT_DRAFT_S` from the playhead, kept inside the film. */
export function defaultDraft(time: number, total: number): { start: number; end: number } {
  const range = draftRange(time, time + DEFAULT_DRAFT_S, total)
  return range.end - range.start < 0.1 ? draftRange(total - DEFAULT_DRAFT_S, total, total) : range
}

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
