"use client"

import { useEffect, useMemo, useRef, useState } from "react"
import { PlusIcon } from "lucide-react"

import { Button } from "@/components/ui/button"

import type { VideoClock } from "@/hooks/use-video-clock"
import type { Point, PointType, SubtitleLine } from "@/lib/api"
import { timecode } from "@/lib/format"
import { POINT_STATUS_LABELS, POINT_TYPE_LABELS } from "@/lib/labels"
import { KEPT, MIN_DRAG_S, activeAt, draftRange, packRows, pointTitle } from "@/lib/points"
import { cn } from "@/lib/utils"

const TICK_STEPS = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1200, 1800]
const MIN_TICK_PX = 72
const LANE_PX = 30

const MARKER: Record<PointType, { pending: string; kept: string }> = {
  son: { pending: "border border-son bg-son-soft", kept: "border border-son bg-son" },
  sens: { pending: "border border-sens bg-sens-soft", kept: "border border-sens bg-sens" },
}

function markerClass(p: Point) {
  if (p.status === "rejete") return "border border-dashed border-muted-foreground/60 bg-transparent"
  return KEPT.includes(p.status) ? MARKER[p.type].kept : MARKER[p.type].pending
}

/**
 * The film as a strip: subtitles, Son and Sens lanes on one time axis.
 * Hollow = to decide, filled = accepted, dashed = rejected. Drag anywhere to scrub, except on the Son lane,
 * where a drag draws the range of a new sound (a short drag only seeks).
 */
export function PassageTimeline({
  clock,
  duration,
  lines,
  points,
  selectedId,
  onSelect,
  types,
  draft,
  onDraft,
  onAddAtPlayhead,
}: {
  clock: VideoClock
  duration: number
  lines: SubtitleLine[]
  points: Point[]
  selectedId: string | null
  onSelect: (p: Point) => void
  types: PointType[]
  /** The range of the sound being added, drawn dashed on the Son lane. */
  draft: { start: number; end: number } | null
  onDraft: (range: { start: number; end: number }) => void
  onAddAtPlayhead: () => void
}) {
  const track = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const [ghost, setGhost] = useState<{ anchor: number; current: number } | null>(null)
  const dragging = useRef<"scrub" | "son" | null>(null)
  const total = Math.max(duration, 0.001)

  useEffect(() => {
    const el = track.current
    if (!el) return
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  const ticks = useMemo(() => {
    if (!width) return []
    const step = TICK_STEPS.find((s) => (s / total) * width >= MIN_TICK_PX) ?? TICK_STEPS.at(-1)!
    // a label needs ~40px after its tick: drop the ones that would spill past the end
    return Array.from({ length: Math.floor(total / step) + 1 }, (_, i) => i * step).filter(
      (t) => ((total - t) / total) * width >= 40
    )
  }, [width, total])

  const lanes = useMemo(
    () =>
      types.map((type) => {
        const packed = packRows(points.filter((p) => p.type === type))
        return { type, packed, rows: Math.max(1, ...packed.map((m) => m.row + 1)) }
      }),
    [points, types]
  )

  const pct = (t: number) => `${(Math.min(Math.max(t, 0), total) / total) * 100}%`
  const activeLine = activeAt(lines, clock.time)[0]

  function timeAt(e: React.PointerEvent) {
    const rect = track.current!.getBoundingClientRect()
    return ((e.clientX - rect.left) / rect.width) * total
  }

  function finishDrag(e: React.PointerEvent) {
    if (dragging.current === "son" && ghost) {
      const range = draftRange(ghost.anchor, timeAt(e), total)
      if (range.end - range.start >= MIN_DRAG_S) onDraft(range)
      else clock.seek(ghost.anchor)
    }
    dragging.current = null
    setGhost(null)
  }

  const shownRange = ghost ? draftRange(ghost.anchor, ghost.current, total) : draft

  return (
    <div className="flex shrink-0 border-t bg-background select-none">
      {/* lane labels */}
      <div className="flex w-24 shrink-0 flex-col border-r text-xs text-muted-foreground">
        <div className="h-6 border-b" />
        <div className="flex items-center px-3" style={{ height: LANE_PX }}>
          Sous-titres
        </div>
        {lanes.map((l) => (
          <div key={l.type} className="flex items-center px-3 font-medium" style={{ height: LANE_PX }}>
            <span className={l.type === "son" ? "text-son" : "text-sens"}>{POINT_TYPE_LABELS[l.type]}</span>
            {l.type === "son" && (
              <Button
                variant="ghost"
                size="icon-xs"
                className="ml-auto"
                aria-label="Ajouter un son"
                title="Ajouter un son là où vous êtes (ou faites glisser sur la ligne Son)"
                onClick={onAddAtPlayhead}
              >
                <PlusIcon />
              </Button>
            )}
          </div>
        ))}
      </div>

      <div
        ref={track}
        role="slider"
        tabIndex={0}
        aria-label="Position dans le film"
        aria-valuemin={0}
        aria-valuemax={Math.round(total)}
        aria-valuenow={Math.round(clock.time)}
        aria-valuetext={timecode(clock.time)}
        className="relative min-w-0 flex-1 cursor-ew-resize outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset"
        onPointerDown={(e) => {
          if ((e.target as HTMLElement).closest("[data-marker]")) return
          e.currentTarget.setPointerCapture(e.pointerId)
          if ((e.target as HTMLElement).closest('[data-lane="son"]')) {
            dragging.current = "son"
            setGhost({ anchor: timeAt(e), current: timeAt(e) })
          } else {
            dragging.current = "scrub"
            clock.seek(timeAt(e))
          }
        }}
        onPointerMove={(e) => {
          if (!e.currentTarget.hasPointerCapture(e.pointerId)) return
          if (dragging.current === "son") setGhost((g) => g && { ...g, current: timeAt(e) })
          else clock.seek(timeAt(e))
        }}
        onPointerUp={finishDrag}
        onPointerCancel={() => {
          dragging.current = null
          setGhost(null)
        }}
        onKeyDown={(e) => {
          const step = e.shiftKey ? 5 : 1
          if (e.key === "ArrowLeft") clock.seek(clock.time - step)
          else if (e.key === "ArrowRight") clock.seek(clock.time + step)
          else if (e.key === "Home") clock.seek(0)
          else if (e.key === "End") clock.seek(total)
          else return
          e.preventDefault()
        }}
      >
        {/* ruler */}
        <div className="relative h-6 border-b">
          {ticks.map((t) => (
            <span
              key={t}
              className="tabular absolute top-0 flex h-full items-end pb-1 pl-1 text-[11px] text-muted-foreground before:absolute before:top-0 before:left-0 before:h-full before:w-px before:bg-border"
              style={{ left: pct(t) }}
            >
              {timecode(t)}
            </span>
          ))}
        </div>

        {/* subtitles lane: context only */}
        <div className="relative" style={{ height: LANE_PX }}>
          {lines.map((ln) => (
            <span
              key={ln.index}
              className={cn(
                "absolute top-1/2 h-2 -translate-y-1/2 rounded-full bg-muted-foreground/25",
                ln === activeLine && "bg-muted-foreground/60"
              )}
              style={{ left: pct(ln.start), width: `calc(${pct(ln.end)} - ${pct(ln.start)})` }}
            />
          ))}
        </div>

        {lanes.map((lane) => (
          <div key={lane.type} data-lane={lane.type} className="relative" style={{ height: LANE_PX }}>
            {lane.type === "son" && shownRange && (
              <span
                aria-hidden
                className="pointer-events-none absolute top-1 rounded-[3px] border border-dashed border-son bg-son-soft/60"
                style={{
                  left: pct(shownRange.start),
                  width: `calc(${pct(shownRange.end)} - ${pct(shownRange.start)})`,
                  height: LANE_PX - 8,
                }}
              />
            )}
            {lane.packed.map(({ item: p, row }) => {
              const h = (LANE_PX - 8) / lane.rows
              return (
                <button
                  key={p.id}
                  type="button"
                  data-marker
                  tabIndex={-1}
                  aria-label={`${POINT_TYPE_LABELS[p.type]}, ${pointTitle(p)}, ${timecode(p.start)} à ${timecode(p.end)}, ${POINT_STATUS_LABELS[p.status]}`}
                  title={`${pointTitle(p)} · ${POINT_STATUS_LABELS[p.status]}`}
                  onClick={() => onSelect(p)}
                  className={cn(
                    "absolute min-w-1.5 cursor-pointer rounded-[3px] transition-[box-shadow]",
                    markerClass(p),
                    p.id === selectedId && "ring-2 ring-ring ring-offset-1 ring-offset-background"
                  )}
                  style={{
                    left: pct(p.start),
                    width: `calc(${pct(p.end)} - ${pct(p.start)})`,
                    top: 4 + row * h,
                    height: Math.max(4, h - (lane.rows > 1 ? 2 : 0)),
                  }}
                />
              )
            })}
          </div>
        ))}

        {/* playhead */}
        <div className="pointer-events-none absolute inset-y-0 w-px bg-foreground" style={{ left: pct(clock.time) }}>
          <span className="absolute -top-px -left-[4px] size-[9px] rotate-45 rounded-[1px] bg-foreground" />
        </div>
      </div>
    </div>
  )
}
