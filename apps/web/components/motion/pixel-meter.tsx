"use client"

// Inspired by React Bits « Pixel Card » (reactbits.dev): pixels that appear when the card is hovered. Here they rise
// from the bottom like a level meter, in Asaru's colours (teal, then Son blue, saffron at the peaks), higher for a
// bigger pack. Canvas 2D, drawn only while it moves; static under reduced motion.

import { useEffect, useRef } from "react"

import { meterHeights } from "@/lib/pixel-meter"
import { cn } from "@/lib/utils"

const CELL = 6
const GAP = 3

export function PixelMeter({
  level,
  active,
  seed = 1,
  className,
}: {
  /** How full the meter gets when active (0–1). */
  level: number
  active: boolean
  seed?: number
  className?: string
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const state = useRef({ reveal: 0, velocity: 0, target: 0, raf: 0, last: 0, draw: () => {}, kick: () => {} })

  useEffect(() => {
    const canvas = canvasRef.current
    const ctx = canvas?.getContext("2d")
    if (!canvas || !ctx) return
    const s = state.current
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false
    let cols = 0
    let rows = 0
    let heights: number[] = []
    let colors = ["#2E6F6A", "#2D5D8E", "#94600F"]

    const readColors = () => {
      const css = getComputedStyle(canvas)
      colors = ["--primary", "--son", "--sens"].map((v, i) => css.getPropertyValue(v).trim() || colors[i])
    }

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      const { width, height } = canvas.getBoundingClientRect()
      canvas.width = Math.max(1, Math.round(width * dpr))
      canvas.height = Math.max(1, Math.round(height * dpr))
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      cols = Math.floor((width + GAP) / (CELL + GAP))
      rows = Math.floor((height + GAP) / (CELL + GAP))
      heights = meterHeights(cols, level, seed)
      readColors()
      s.draw()
    }

    s.draw = () => {
      const { width, height } = canvas.getBoundingClientRect()
      ctx.clearRect(0, 0, width, height)
      const x0 = (width - (cols * (CELL + GAP) - GAP)) / 2
      for (let c = 0; c < cols; c++) {
        // Columns light up left to right, a little behind each other.
        const local = Math.min(1, Math.max(0, s.reveal * 1.35 - (c / Math.max(1, cols)) * 0.35))
        const eased = 1 - Math.pow(1 - local, 3)
        const lit = Math.round(heights[c] * rows * eased)
        for (let r = 0; r < rows; r++) {
          const on = r < lit
          const y = height - (r + 1) * (CELL + GAP) + GAP
          const band = r / Math.max(1, rows)
          ctx.globalAlpha = on ? 0.22 + 0.18 * (r === lit - 1 ? 1 : 0) : 0.045
          ctx.fillStyle = on ? colors[band > 0.78 ? 2 : band > 0.5 ? 1 : 0] : colors[0]
          ctx.fillRect(x0 + c * (CELL + GAP), y, CELL, CELL)
        }
      }
      ctx.globalAlpha = 1
    }

    const frame = (now: number) => {
      s.raf = 0
      const dt = Math.min(0.05, (now - s.last) / 1000)
      s.last = now
      if (reduce) {
        s.reveal = s.target
        s.velocity = 0
      } else {
        const omega = (Math.PI * 2) / (s.target > s.reveal ? 0.55 : 0.4)
        s.velocity += (-omega * omega * (s.reveal - s.target) - 2 * 0.9 * omega * s.velocity) * dt
        s.reveal += s.velocity * dt
      }
      s.draw()
      if (Math.abs(s.reveal - s.target) > 0.002 || Math.abs(s.velocity) > 0.002) s.raf = requestAnimationFrame(frame)
      else {
        s.reveal = s.target
        s.draw()
      }
    }
    s.kick = () => {
      if (s.raf) return
      s.last = performance.now()
      s.raf = requestAnimationFrame(frame)
    }

    const ro = new ResizeObserver(resize)
    ro.observe(canvas)
    // The theme switch changes the colours: redraw then.
    const mo = new MutationObserver(() => {
      readColors()
      s.draw()
    })
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] })
    resize()
    return () => {
      ro.disconnect()
      mo.disconnect()
      cancelAnimationFrame(s.raf)
      s.raf = 0
    }
  }, [level, seed])

  useEffect(() => {
    state.current.target = active ? 1 : 0
    state.current.kick()
  }, [active])

  return <canvas ref={canvasRef} aria-hidden className={cn("pointer-events-none absolute inset-0 size-full", className)} />
}
