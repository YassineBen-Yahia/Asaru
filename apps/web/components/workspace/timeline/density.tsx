"use client"

import { memo, useEffect, useRef } from "react"

export interface DensityItem {
  start: number
  end: number
  top: number
  height: number
  /** Accepted (strong) or still to decide (faint). */
  strong: boolean
}

/**
 * The clips too small to be drawn as buttons at this zoom (a few pixels wide), painted on one canvas for the rendered
 * window: a long film zoomed out shows the shape of its lanes without mounting thousands of elements.
 */
export const ClipDensity = memo(function ClipDensity({
  items,
  pps,
  from,
  to,
  height,
  color,
}: {
  items: DensityItem[]
  pps: number
  /** The rendered window, in track pixels. */
  from: number
  to: number
  height: number
  /** A CSS variable of the theme, e.g. `--son`. */
  color: string
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const width = Math.max(1, Math.round(to - from))

  useEffect(() => {
    const c = canvas.current
    if (!c) return
    const ratio = window.devicePixelRatio || 1
    c.width = Math.round(width * ratio)
    c.height = Math.round(height * ratio)
    const ctx = c.getContext("2d")
    if (!ctx) return
    ctx.scale(ratio, ratio)
    ctx.fillStyle = getComputedStyle(c).getPropertyValue(color).trim() || "gray"
    for (const strong of [false, true]) {
      ctx.globalAlpha = strong ? 0.9 : 0.4
      for (const it of items) {
        if (it.strong !== strong) continue
        ctx.fillRect(it.start * pps - from, it.top, Math.max(1, (it.end - it.start) * pps), it.height)
      }
    }
  }, [items, pps, from, width, height, color])

  return <canvas ref={canvas} aria-hidden className="pointer-events-none absolute top-0" style={{ left: from, width, height }} />
})
