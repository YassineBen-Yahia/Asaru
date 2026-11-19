// The pack cards' level meter (components/motion/pixel-meter.tsx): how high each column of pixels rises.

/** A small deterministic generator, so a card always draws the same skyline. */
function mulberry32(seed: number) {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/**
 * Target height (0–1 of the card) of each column: a level-meter skyline around `level`, a slow swell plus a little
 * noise, then shifted so the mean stays on `level`.
 */
export function meterHeights(columns: number, level: number, seed: number): number[] {
  const rand = mulberry32(seed)
  const phase = rand() * Math.PI * 2
  const raw = Array.from({ length: columns }, (_, i) => {
    const swell = Math.sin(phase + (i / Math.max(1, columns)) * Math.PI * 2.2) * 0.12
    return level + swell + (rand() - 0.5) * 0.16
  })
  const mean = raw.reduce((a, b) => a + b, 0) / Math.max(1, columns)
  return raw.map((v) => Math.min(1, Math.max(0, v - mean + level)))
}
