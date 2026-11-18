// Same limits as the generator (settings.yaml → subtitles); the API is the one that enforces them.
export const MAX_LINES = 2
export const MAX_CHARS = 42

/** A subtitle above this many characters per second is hard to read (a hint, never a rule). */
export const MAX_READING_CPS = 20

export const cleanText = (text: string) =>
  text
    .split("\n")
    .map((r) => r.trim().replace(/\s+/g, " "))
    .filter(Boolean)

/** What is wrong with a subtitle text, in French, or null. */
export function textProblem(text: string): string | null {
  const rows = cleanText(text)
  if (rows.length === 0) return "Écrivez le sous-titre, ou supprimez la ligne."
  if (rows.length > MAX_LINES) return `Un sous-titre tient sur ${MAX_LINES} lignes au plus.`
  if (rows.some((r) => r.length > MAX_CHARS)) return `Chaque ligne doit faire ${MAX_CHARS} caractères au plus.`
  return null
}

/** Characters per second of a subtitle (spaces count, line breaks do not). */
export function readingSpeed(text: string, start: number, end: number): number {
  const chars = cleanText(text).join(" ").length
  return end > start ? chars / (end - start) : Infinity
}
