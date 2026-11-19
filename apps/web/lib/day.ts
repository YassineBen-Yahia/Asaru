// Calendar days as the API speaks them ("YYYY-MM-DD", read in UTC), and the local Date a calendar widget wants.

const DAY = /^(\d{4})-(\d{2})-(\d{2})$/
const pad = (n: number) => String(n).padStart(2, "0")

/** A calendar Date (local midnight) → "YYYY-MM-DD". */
export function toDay(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** "YYYY-MM-DD" → a local-midnight Date for a calendar widget; undefined for an empty or impossible day. */
export function fromDay(s: string): Date | undefined {
  const m = DAY.exec(s)
  if (!m) return undefined
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])]
  const date = new Date(y, mo - 1, d)
  return date.getFullYear() === y && date.getMonth() === mo - 1 && date.getDate() === d ? date : undefined
}

/** Today in UTC, the day the API compares against. */
export function todayDay(): string {
  return new Date().toISOString().slice(0, 10)
}

/** The same day `n` months later, clamped to the end of a shorter month (31 January + 1 → 28 or 29 February). */
export function addMonths(day: string, n: number): string {
  const d = fromDay(day)
  if (!d) return day
  const target = new Date(d.getFullYear(), d.getMonth() + n, 1)
  const last = new Date(target.getFullYear(), target.getMonth() + 1, 0).getDate()
  target.setDate(Math.min(d.getDate(), last))
  return toDay(target)
}
