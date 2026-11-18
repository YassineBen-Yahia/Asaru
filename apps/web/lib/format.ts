const dateFormat = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short", year: "numeric" })
const timeFormat = new Intl.DateTimeFormat("fr-FR", { hour: "2-digit", minute: "2-digit" })

/** 75.4 -> "01:15", 3725 -> "1:02:05". Tenths when `precise`, e.g. "01:15.4". */
export function timecode(seconds: number, precise = false): string {
  const s = Math.max(0, seconds)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = Math.floor(s % 60)
  const base = h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}`
    : `${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}`
  return precise ? `${base}.${Math.floor((s % 1) * 10)}` : base
}

export function duration(seconds: number | null | undefined): string {
  if (seconds == null) return "—"
  if (seconds < 1) return "moins d'une seconde"
  if (seconds < 60) return `${Math.round(seconds)} s`
  const m = Math.floor(seconds / 60)
  const s = Math.round(seconds % 60)
  return s ? `${m} min ${s} s` : `${m} min`
}

export function date(iso: string): string {
  const d = new Date(iso)
  const today = new Date()
  if (d.toDateString() === today.toDateString()) return `Aujourd'hui, ${timeFormat.format(d)}`
  return dateFormat.format(d)
}

const dayFormat = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })

/** A publication date ("2026-12-01") or an ISO instant, as a long French date; always read in UTC. */
export function publicationDay(iso: string): string {
  return dayFormat.format(new Date(iso.length === 10 ? `${iso}T00:00:00Z` : iso))
}

const monthFormat = new Intl.DateTimeFormat("fr-FR", { month: "long", year: "numeric", timeZone: "UTC" })

/** "2026-11" -> "novembre 2026". */
export function monthLabel(yyyyMm: string): string {
  return monthFormat.format(new Date(`${yyyyMm}-01T00:00:00Z`))
}

export function bytes(n: number): string {
  if (n < 1024) return `${n} o`
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(0)} Ko`
  if (n < 1024 ** 3) return `${(n / 1024 ** 2).toFixed(1).replace(".", ",")} Mo`
  return `${(n / 1024 ** 3).toFixed(2).replace(".", ",")} Go`
}

const ARABIC = /[؀-ۿ]/

/** Props for text that may be darija in Arabic script: correct font, direction and language. */
export function scriptProps(text: string): { lang?: string; dir?: "rtl" | "auto" } {
  return ARABIC.test(text) ? { lang: "ar", dir: "rtl" } : { dir: "auto" }
}
