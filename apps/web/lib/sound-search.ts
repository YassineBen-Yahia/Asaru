// Pure search helpers for the sound library (no React, no "@/" imports: Node runs the tests directly).
import type { LibrarySound } from "./api.ts"

/** Lower-case, accents removed: « fête » matches « fete ». */
export function fold(text: string): string {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
}

/** Where a word may be found, and how much a hit there is worth. */
function fieldsOf(s: LibrarySound): [weight: number, text: string][] {
  const field = (
    weight: number,
    value: string | null | undefined
  ): [number, string] => [weight, fold(value ?? "")]
  return [
    field(4, s.titre),
    field(3, s.tags.join(" ")),
    field(2, s.lieu),
    field(1, s.description),
    field(1, s.contexte),
    field(1, s.auteur),
    field(1, s.sme_fr),
  ]
}

/** Typos allowed in a word: none when short, 1 from 5 letters, 2 from 9. */
function tolerance(word: string): number {
  return word.length >= 9 ? 2 : word.length >= 5 ? 1 : 0
}

function distance(a: string, b: string): number {
  let prev = Array.from({ length: b.length + 1 }, (_, j) => j)
  for (let i = 1; i <= a.length; i++) {
    const row = [i]
    for (let j = 1; j <= b.length; j++) {
      row[j] = Math.min(
        prev[j] + 1,
        row[j - 1] + 1,
        prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)
      )
    }
    prev = row
  }
  return prev[b.length]
}

/** What a word is worth in one sound: the best field weight, halved for a fuzzy hit; 0 = no match. */
function wordScore(word: string, fields: [number, string][]): number {
  const allowed = tolerance(word)
  let best = 0
  for (const [weight, text] of fields) {
    if (text.includes(word)) best = Math.max(best, weight)
    else if (allowed > 0 && best < weight / 2) {
      const close = text
        .split(/[^\p{L}\p{N}]+/u)
        .some(
          (token) =>
            Math.abs(token.length - word.length) <= allowed &&
            distance(token, word) <= allowed
        )
      if (close) best = Math.max(best, weight / 2)
    }
  }
  return best
}

/** Sounds matching every word of the query, best first (ties keep the input order). A blank query keeps all. */
export function searchSounds(
  sounds: LibrarySound[],
  query: string
): LibrarySound[] {
  const words = fold(query).split(/\s+/).filter(Boolean)
  if (words.length === 0) return [...sounds]
  const scored = sounds.flatMap((sound, index) => {
    const fields = fieldsOf(sound)
    const scores = words.map((w) => wordScore(w, fields))
    return scores.every((s) => s > 0)
      ? [{ sound, index, total: scores.reduce((a, b) => a + b, 0) }]
      : []
  })
  return scored
    .sort((a, b) => b.total - a.total || a.index - b.index)
    .map((r) => r.sound)
}

export type PriceFilter = "tous" | "gratuits" | "payants"

export interface PickerOptions {
  query: string
  price: PriceFilter
  mine: boolean
  /** The sounds the AI suggested for this point, in its order. */
  candidateIds: string[]
  /** A sound already placed here: it stays listed even if its creator withdrew it. */
  keepId: string | null
}

/**
 * What the picker lists. Blank query: the AI's candidates first, then the rest by title. With a query: one
 * list, best match first. Withdrawn sounds are hidden unless `keepId`.
 */
export function pickerResults(
  sounds: LibrarySound[],
  opts: PickerOptions
): { suggested: LibrarySound[]; others: LibrarySound[] } {
  const visible = sounds.filter(
    (s) =>
      (s.statut === "publie" || s.id === opts.keepId) &&
      (opts.price === "tous" ||
        (opts.price === "gratuits") === (s.prix_detail.total === 0)) &&
      (!opts.mine || s.est_a_moi)
  )
  if (opts.query.trim())
    return { suggested: [], others: searchSounds(visible, opts.query) }
  const suggested = opts.candidateIds.flatMap(
    (id) => visible.find((s) => s.id === id) ?? []
  )
  const others = visible
    .filter((s) => !suggested.includes(s))
    .sort((a, b) => a.titre.localeCompare(b.titre, "fr"))
  return { suggested, others }
}
