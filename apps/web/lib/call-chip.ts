// Pure helpers of the processing chip (components/motion/call-chip.tsx), tested by node --test.

export type ChipStatus = "idle" | "running" | "done" | "error"

export const CHIP_WORDS: Record<ChipStatus, string> = {
  idle: "en attente",
  running: "en cours",
  done: "terminé",
  error: "échec",
}

const decimal = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })

/** 850 → "850 ms", 12 400 → "12,4 s", 65 000 → "1 min 05 s". */
export function formatElapsed(ms: number): string {
  const t = Math.max(0, ms)
  if (t < 10_000) return `${Math.round(t)} ms`
  if (t < 60_000) return `${decimal.format(Math.floor(t / 100) / 10)} s`
  const total = Math.floor(t / 1000)
  return `${Math.floor(total / 60)} min ${String(total % 60).padStart(2, "0")} s`
}

/** A fill fraction between 0 and 1; anything unknown (NaN) is no fill. */
export function clampFraction(x: number): number {
  if (!Number.isFinite(x)) return x === Infinity ? 1 : 0
  return Math.min(1, Math.max(0, x))
}
