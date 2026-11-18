"use client"

import { useEffect, useRef, useState } from "react"

import type { Point, SubtitleLine } from "@/lib/api"
import { KEPT } from "@/lib/points"
import { LABEL_W } from "@/components/workspace/timeline/use-timeline-view"

const HEIGHT = 22

/**
 * The whole film in one strip, with the part on screen outlined: click or drag to move there, drag an edge of the
 * outline to zoom. The clips are painted on a canvas (a long film has thousands of them), the outline is a div.
 */
export function Overview({
  scroller,
  duration,
  pps,
  viewport,
  lines,
  points,
  onZoomToRange,
  onScrollTo,
}: {
  scroller: HTMLDivElement | null
  duration: number
  pps: number
  viewport: number
  lines: SubtitleLine[]
  points: Point[]
  onZoomToRange: (start: number, end: number) => void
  onScrollTo: (left: number) => void
}) {
  const box = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const [width, setWidth] = useState(0)
  const [scrollLeft, setScrollLeft] = useState(0)

  useEffect(() => {
    const el = box.current
    if (!el) return
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  // Follow the scroller's position, at most once per frame.
  useEffect(() => {
    const el = scroller
    if (!el) return
    let frame = 0
    const read = () => {
      frame = 0
      setScrollLeft(el.scrollLeft)
    }
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(read)
    }
    read()
    el.addEventListener("scroll", onScroll, { passive: true })
    return () => {
      el.removeEventListener("scroll", onScroll)
      if (frame) cancelAnimationFrame(frame)
    }
  }, [scroller, pps])

  useEffect(() => {
    const c = canvas.current
    if (!c || !width || !duration) return
    const ratio = window.devicePixelRatio || 1
    c.width = Math.round(width * ratio)
    c.height = Math.round(HEIGHT * ratio)
    const ctx = c.getContext("2d")
    if (!ctx) return
    ctx.scale(ratio, ratio)
    const css = getComputedStyle(c)
    const color = (name: string) => css.getPropertyValue(name).trim() || "gray"
    const x = (t: number) => (t / duration) * width
    const rect = (start: number, end: number, y: number, h: number) =>
      ctx.fillRect(x(start), y, Math.max(1, x(end) - x(start)), h)

    ctx.globalAlpha = 0.45
    ctx.fillStyle = color("--muted-foreground")
    for (const ln of lines) rect(ln.start, ln.end, 3, 5)
    ctx.globalAlpha = 1
    for (const type of ["son", "sens"] as const) {
      ctx.fillStyle = color(type === "son" ? "--son" : "--sens")
      for (const p of points) {
        if (p.type !== type || p.status === "rejete") continue
        ctx.globalAlpha = KEPT.includes(p.status) ? 1 : 0.45
        rect(p.start, p.end, type === "son" ? 10 : 16, 5)
      }
    }
  }, [width, duration, lines, points])

  const timeAt = (clientX: number) => {
    const rect = box.current!.getBoundingClientRect()
    return Math.min(Math.max((clientX - rect.left) / rect.width, 0), 1) * duration
  }
  const visibleStart = pps ? scrollLeft / pps : 0
  const visibleEnd = pps ? Math.min(duration, (scrollLeft + viewport) / pps) : duration
  const left = duration ? (visibleStart / duration) * 100 : 0
  const size = duration ? ((visibleEnd - visibleStart) / duration) * 100 : 100

  /** Drag the outline (pan) or one of its edges (zoom); a click outside re-centres the view there. */
  function startDrag(e: React.PointerEvent, mode: "pan" | "left" | "right") {
    e.preventDefault()
    e.stopPropagation()
    const target = e.currentTarget as HTMLElement
    target.setPointerCapture(e.pointerId)
    const grab = timeAt(e.clientX)
    const start0 = visibleStart
    const end0 = visibleEnd
    const move = (m: PointerEvent) => {
      const t = timeAt(m.clientX)
      if (mode === "pan") {
        const shift = t - grab
        onScrollTo(Math.max(0, (start0 + shift) * pps))
      } else if (mode === "left") onZoomToRange(Math.min(t, end0 - 0.5), end0)
      else onZoomToRange(start0, Math.max(t, start0 + 0.5))
    }
    const up = () => {
      target.removeEventListener("pointermove", move)
      target.removeEventListener("pointerup", up)
    }
    target.addEventListener("pointermove", move)
    target.addEventListener("pointerup", up)
  }

  return (
    <div className="flex shrink-0 border-b bg-muted/30 select-none" style={{ height: HEIGHT }}>
      <div className="flex shrink-0 items-center border-r px-3 text-[11px] text-muted-foreground" style={{ width: LABEL_W }}>
        Aperçu
      </div>
      <div
        ref={box}
        className="relative min-w-0 flex-1 cursor-pointer"
        onPointerDown={(e) => {
          if (!pps) return
          const t = timeAt(e.clientX)
          onScrollTo(Math.max(0, (t - (visibleEnd - visibleStart) / 2) * pps))
        }}
      >
        <canvas ref={canvas} className="absolute inset-0 size-full" aria-hidden />
        <div
          className="absolute inset-y-0 cursor-grab touch-none rounded-[3px] border border-primary bg-primary/10 active:cursor-grabbing"
          style={{ left: `${left}%`, width: `${Math.max(size, 0.4)}%` }}
          onPointerDown={(e) => startDrag(e, "pan")}
          title="Faites glisser pour naviguer, tirez un bord pour zoomer"
        >
          <span className="absolute inset-y-0 -left-1 w-2 cursor-ew-resize" onPointerDown={(e) => startDrag(e, "left")} />
          <span className="absolute inset-y-0 -right-1 w-2 cursor-ew-resize" onPointerDown={(e) => startDrag(e, "right")} />
        </div>
      </div>
    </div>
  )
}
