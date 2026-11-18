"use client"

import { useImperativeHandle, useMemo, useRef, useState } from "react"
import {
  LocateFixedIcon,
  MagnetIcon,
  Maximize2Icon,
  PlusIcon,
  Redo2Icon,
  RepeatIcon,
  ScanSearchIcon,
  Undo2Icon,
  ZoomInIcon,
  ZoomOutIcon,
} from "lucide-react"

import { Button } from "@/components/ui/button"
import { Kbd } from "@/components/ui/kbd"
import { Toggle } from "@/components/ui/toggle"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { Overview } from "@/components/workspace/timeline/overview"
import { Playhead } from "@/components/workspace/timeline/playhead"
import { RulerTicks } from "@/components/workspace/timeline/ruler"
import { ClipDensity, type DensityItem } from "@/components/workspace/timeline/density"
import { FilmWaveform } from "@/components/workspace/timeline/waveforms"
import { LABEL_W, useTimelineView, type TimelineView } from "@/components/workspace/timeline/use-timeline-view"
import { DraftClip, LineClip, PointClip } from "@/components/workspace/timeline/clips"
import type { VideoClock } from "@/hooks/use-video-clock"
import type { LibrarySound, Point, PointType, SubtitleLine } from "@/lib/api"
import {
  MIN_SOUND_S,
  MIN_SUBTITLE_S,
  applyDrag,
  neighbourLimits,
  nudge,
  sameRange,
  sortedTargets,
  type DragLimits,
  type DragMode,
  type DragResult,
  type Range,
} from "@/lib/clip-drag"
import { timecode } from "@/lib/format"
import { POINT_TYPE_LABELS } from "@/lib/labels"
import { KEPT, MIN_DRAG_S, draftRange, packRows, selectionKey, type Draft, type DraftType, type Selection } from "@/lib/points"
import { gapAround } from "@/lib/subtitle-span"
import type { SoundWave } from "@/lib/sound-mixer"
import { MAX_PPS } from "@/lib/timeline-view"
import type { Peaks } from "@/lib/waveform"
import { cn } from "@/lib/utils"

export type ClipRef = NonNullable<Selection>

/** What a drag can hold: a clip of the film, or the element being added. */
type DragTarget = ClipRef | { kind: "draft" }

const RULER_H = 24

/** Where a pointer went down: the ruler or a lane with nothing to draw (scrub), or a lane that draws an element. */
type LaneKind = "ruler" | "scrub" | DraftType
const SUB_LANE_H = 38
const FILM_LANE_H = 44
/** Narrower than this, a clip is painted on the lane's canvas instead of being mounted as a button. */
const MIN_CLIP_PX = 7
const ROW_H = 30
const LANE_PAD = 4
/** Distance, in pixels, at which a dragged edge snaps to a target. */
const SNAP_PX = 8
/** The edge zone of a clip (trim handle) and how close to the scroller's edge a drag starts scrolling. */
const AUTOSCROLL_EDGE_PX = 48

interface DragState {
  clip: DragTarget
  /** Points that follow the dragged one (a sound's notes). */
  follow: string[]
  range: Range
  snap: number | null
  pointer: { x: number; y: number }
}

/** What the workspace can ask of the timeline (its hotkeys): zoom is the timeline's own state. */
export interface TimelineHandle {
  zoomIn: () => void
  zoomOut: () => void
  fit: () => void
  zoomToRange: (start: number, end: number) => void
}

export interface TimelineProps {
  ref?: React.Ref<TimelineHandle>
  clock: VideoClock
  duration: number
  lines: SubtitleLine[]
  points: Point[]
  library: Record<string, LibrarySound>
  /** Placed sounds that play as the tagged preview (paying, no licence yet). */
  previewIds: Set<string>
  /** Waveforms of the placed sounds, by point id, and of the film's own audio (null: none to draw). */
  waves: Map<string, SoundWave>
  filmWave: Peaks | null
  types: PointType[]
  hasSubtitles: boolean
  selection: Selection
  onSelect: (clip: ClipRef) => void
  /** The element being added (not confirmed yet): drawn on its lane, moved and trimmed like a clip. */
  draft: Draft | null
  /** A drag on the Subtitles, Son or Sens lane drew a new element. */
  onDraftCreate: (type: DraftType, range: Range) => void
  onDraftChange: (range: Range) => void
  /** A click on empty space of a lane gives up the element being added. */
  onDraftDiscard: () => void
  /** The « + » of a lane: add at the playhead. */
  onAddAtPlayhead: (type: DraftType) => void
  /** Double-click on the subtitles lane. */
  onAddLineAt: (time: number) => void
  onEditLine: (index: number) => void
  /** A clip was moved or trimmed: the new range, to save. */
  onCommit: (clip: ClipRef, range: Range) => void
  snap: boolean
  onSnapChange: (on: boolean) => void
  /** Loop on the selected clip. */
  loop: { active: boolean; available: boolean; toggle: () => void }
  history: { canUndo: boolean; canRedo: boolean; undo: () => void; redo: () => void; undoLabel?: string; redoLabel?: string }
}

/**
 * The film as an editable strip: ruler, subtitles, Son and Sens lanes on one zoomable, scrollable time axis.
 * Drag a clip to move it, drag its edges to trim it; hollow = to decide, filled = accepted, dashed = rejected.
 * Drag on empty space to scrub (on the Son lane, to draw a new sound).
 */
export function Timeline({
  ref,
  clock,
  duration,
  lines,
  points,
  library,
  previewIds,
  waves,
  filmWave,
  types,
  hasSubtitles,
  selection,
  onSelect,
  draft,
  onDraftCreate,
  onDraftChange,
  onDraftDiscard,
  onAddAtPlayhead,
  onAddLineAt,
  onEditLine,
  onCommit,
  snap,
  onSnapChange,
  loop,
  history,
}: TimelineProps) {
  const view = useTimelineView({ clock, duration })
  const { pps, win, contentWidth, scrollerRef, onScroll } = view
  useImperativeHandle(
    ref,
    () => ({ zoomIn: view.zoomIn, zoomOut: view.zoomOut, fit: view.fit, zoomToRange: view.zoomToRange }),
    [view.zoomIn, view.zoomOut, view.fit, view.zoomToRange]
  )
  const trackOrigin = useRef<HTMLDivElement>(null)
  const dragging = useRef<{ kind: LaneKind; downX: number } | null>(null)
  const suppressClick = useRef(false) // the click that ends a drag must not select again
  const [ghost, setGhost] = useState<{ type: DraftType; anchor: number; current: number } | null>(null)
  const [drag, setDrag] = useState<DragState | null>(null)
  const total = Math.max(duration, 0.001)
  const selectedKey = selectionKey(selection)

  const sortedLines = useMemo(() => [...lines].sort((a, b) => a.start - b.start || a.index - b.index), [lines])
  const lanes = useMemo(
    () =>
      types.map((type) => {
        const packed = packRows(points.filter((p) => p.type === type))
        return { type, packed, rows: Math.max(1, ...packed.map((m) => m.row + 1)) }
      }),
    [points, types]
  )

  /** Time under a pointer, whatever the scroll. */
  function timeAt(clientX: number) {
    const rect = trackOrigin.current?.getBoundingClientRect()
    return rect && pps ? (clientX - rect.left) / pps : 0
  }
  const clampTime = (t: number) => Math.min(Math.max(t, 0), total)

  // ---- clips: limits and effective ranges while dragging ----

  function limitsFor(clip: DragTarget): DragLimits {
    if (clip.kind === "draft") {
      if (draft?.type !== "line") return { min: MIN_SOUND_S, lo: 0, hi: duration }
      // A subtitle being added stays in the free space between its neighbours.
      const { lo, hi } = gapAround(sortedLines, draft.start + 0.001, duration)
      return { min: MIN_SUBTITLE_S, lo, hi }
    }
    if (clip.kind === "point") return { min: MIN_SOUND_S, lo: 0, hi: duration }
    const position = sortedLines.findIndex((ln) => ln.index === clip.index)
    return neighbourLimits(sortedLines, position, duration)
  }

  function rangeOf(clip: DragTarget): Range | null {
    if (clip.kind === "draft") return draft && { start: draft.start, end: draft.end }
    if (clip.kind === "point") {
      const p = points.find((x) => x.id === clip.id)
      return p ? { start: p.start, end: p.end } : null
    }
    const ln = lines.find((x) => x.index === clip.index)
    return ln ? { start: ln.start, end: ln.end } : null
  }

  const shown = (clip: ClipRef, base: Range): Range => {
    if (!drag || drag.clip.kind === "draft") return base
    if (clip.kind === drag.clip.kind && selectionKey(clip) === selectionKey(drag.clip)) return drag.range
    if (clip.kind === "point" && drag.follow.includes(clip.id)) return drag.range
    return base
  }

  function startClipDrag(e: React.PointerEvent, clip: DragTarget, mode: DragMode, follow: string[]) {
    if (e.button !== 0 || !pps) return
    const orig = rangeOf(clip)
    if (!orig) return
    e.stopPropagation()
    const el = e.currentTarget as HTMLElement
    el.setPointerCapture(e.pointerId)
    const limits = limitsFor(clip)
    const skip = new Set([...(clip.kind === "point" ? [clip.id] : []), ...follow])
    const edges: number[] = [0, duration, clock.getTime()]
    for (const p of points) if (!skip.has(p.id)) edges.push(p.start, p.end)
    for (const ln of lines) if (!(clip.kind === "line" && ln.index === clip.index)) edges.push(ln.start, ln.end)
    const targets = sortedTargets(edges)

    const startTime = timeAt(e.clientX)
    const startX = e.clientX
    let active = false
    let last = { x: e.clientX, y: e.clientY, shift: e.shiftKey }
    let result: DragResult = { range: orig, snap: null }
    let frame = 0
    let cancelled = false

    const update = () => {
      const delta = timeAt(last.x) - startTime
      const snapOn = snap !== last.shift
      result = applyDrag(orig, mode, delta, limits, snapOn ? targets : [], SNAP_PX / pps)
      setDrag({ clip, follow, range: result.range, snap: result.snap, pointer: { x: last.x, y: last.y } })
    }
    // Near the edge of the scroller the view keeps scrolling, so a clip can be taken far away.
    const autoscroll = () => {
      const scroller = view.scrollerEl
      // Only a timeline that is zoomed in has anywhere to scroll to.
      if (scroller && active && scroller.scrollWidth > scroller.clientWidth + 1) {
        const rect = scroller.getBoundingClientRect()
        const left = rect.left + LABEL_W
        let speed = 0
        if (last.x < left + AUTOSCROLL_EDGE_PX) speed = -Math.min(1, (left + AUTOSCROLL_EDGE_PX - last.x) / AUTOSCROLL_EDGE_PX) * 18
        else if (last.x > rect.right - AUTOSCROLL_EDGE_PX)
          speed = Math.min(1, (last.x - (rect.right - AUTOSCROLL_EDGE_PX)) / AUTOSCROLL_EDGE_PX) * 18
        if (speed) {
          scroller.scrollLeft += speed
          update()
        }
      }
      frame = requestAnimationFrame(autoscroll)
    }
    frame = requestAnimationFrame(autoscroll)

    const finish = () => {
      cancelAnimationFrame(frame)
      el.removeEventListener("pointermove", onMove)
      el.removeEventListener("pointerup", onUp)
      el.removeEventListener("pointercancel", onCancel)
      window.removeEventListener("keydown", onKey, true)
    }
    const onMove = (m: PointerEvent) => {
      last = { x: m.clientX, y: m.clientY, shift: m.shiftKey }
      if (!active && Math.abs(m.clientX - startX) < 3) return
      active = true
      update()
    }
    const onUp = () => {
      finish()
      if (!active || cancelled) return
      suppressClick.current = true
      setTimeout(() => (suppressClick.current = false), 0)
      setDrag(null)
      if (sameRange(orig, result.range)) return
      if (clip.kind === "draft") onDraftChange(result.range)
      else onCommit(clip, result.range)
    }
    const onCancel = () => {
      finish()
      setDrag(null)
    }
    const onKey = (k: KeyboardEvent) => {
      if (k.key !== "Escape") return
      k.stopPropagation()
      cancelled = true
      finish()
      setDrag(null)
      suppressClick.current = true
      setTimeout(() => (suppressClick.current = false), 0)
    }
    el.addEventListener("pointermove", onMove)
    el.addEventListener("pointerup", onUp)
    el.addEventListener("pointercancel", onCancel)
    window.addEventListener("keydown", onKey, true)
  }

  function nudgeClip(clip: DragTarget, e: React.KeyboardEvent) {
    const dir = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0
    const orig = rangeOf(clip)
    if (!dir || !orig) return false
    const next = nudge(orig, dir * (e.shiftKey ? 1 : 0.1), e.altKey ? "end" : "both", limitsFor(clip))
    if (sameRange(orig, next)) return true
    if (clip.kind === "draft") onDraftChange(next)
    else onCommit(clip, next)
    return true
  }

  // ---- empty space: scrub (the ruler, the film), or draw a subtitle, a sound or a note on its own lane ----

  /** The range a drag has drawn so far; a subtitle stays in the free space around where the drag began. */
  function drawnRange(g: { type: DraftType; anchor: number; current: number }): Range {
    const r = draftRange(g.anchor, g.current, total)
    if (g.type !== "line") return r
    const { lo, hi } = gapAround(sortedLines, g.anchor, duration)
    return { start: Math.max(r.start, lo), end: Math.min(r.end, hi) }
  }

  function laneDown(e: React.PointerEvent, kind: LaneKind) {
    if (e.button !== 0 || (e.target as HTMLElement).closest("[data-clip]")) return
    e.currentTarget.setPointerCapture(e.pointerId)
    dragging.current = { kind, downX: e.clientX }
    const t = clampTime(timeAt(e.clientX))
    if (kind === "ruler" || kind === "scrub") {
      view.setScrubbing(true)
      clock.seek(t)
    } else setGhost({ type: kind, anchor: t, current: t })
  }
  function laneMove(e: React.PointerEvent) {
    const d = dragging.current
    if (!d || !e.currentTarget.hasPointerCapture(e.pointerId)) return
    if (d.kind === "ruler" || d.kind === "scrub") clock.seek(clampTime(timeAt(e.clientX)))
    else setGhost((g) => g && { ...g, current: clampTime(timeAt(e.clientX)) })
  }
  function laneUp(e: React.PointerEvent) {
    const d = dragging.current
    if (d && ghost && d.kind !== "ruler" && d.kind !== "scrub") {
      const range = drawnRange({ ...ghost, current: clampTime(timeAt(e.clientX)) })
      const min = d.kind === "line" ? MIN_SUBTITLE_S : MIN_DRAG_S
      if (range.end - range.start >= Math.max(min, MIN_DRAG_S)) onDraftCreate(d.kind, range)
      else {
        clock.seek(ghost.anchor)
        onDraftDiscard() // a plain click on empty space
      }
    } else if (d && d.kind === "scrub" && Math.abs(e.clientX - d.downX) < 4) onDraftDiscard()
    dragging.current = null
    view.setScrubbing(false)
    setGhost(null)
  }
  const cancelLaneDrag = () => {
    dragging.current = null
    view.setScrubbing(false)
    setGhost(null)
  }
  const laneBase = { onPointerMove: laneMove, onPointerUp: laneUp, onPointerCancel: cancelLaneDrag }
  const rulerProps = { ...laneBase, onPointerDown: (e: React.PointerEvent) => laneDown(e, "ruler") }
  const scrubProps = { ...laneBase, onPointerDown: (e: React.PointerEvent) => laneDown(e, "scrub") }
  const lineProps = { ...laneBase, onPointerDown: (e: React.PointerEvent) => laneDown(e, "line") }
  const sonProps = { ...laneBase, onPointerDown: (e: React.PointerEvent) => laneDown(e, "son") }
  const sensProps = { ...laneBase, onPointerDown: (e: React.PointerEvent) => laneDown(e, "sens") }

  // The element being added: while a drag draws it, the ghost; otherwise the draft itself (moved or trimmed live).
  const ghostRange = ghost ? drawnRange(ghost) : null
  const draftShown: Draft | null = draft && drag?.clip.kind === "draft" ? { ...draft, ...drag.range } : draft
  const selectedRange = selection ? rangeOf(selection) : null
  const fit = duration && view.viewport ? view.viewport / duration : MAX_PPS
  const maxScale = Math.max(MAX_PPS, fit)
  const zoomValue = pps && maxScale > fit ? Math.log(pps / fit) / Math.log(maxScale / fit) : 0

  // Only the clips in the rendered window are mounted; the dragged one always is.
  const from = win ? win.from / pps : 0
  const to = win ? win.to / pps : 0
  const inWindow = (r: Range, forced: boolean) => forced || (r.end >= from && r.start <= to)
  const draggedKey = drag && drag.clip.kind !== "draft" ? selectionKey(drag.clip) : null
  // A clip is a button only when it is wide enough to be grabbed (the selected and the dragged one always are).
  const asButton = (r: Range, key: string) => key === selectedKey || key === draggedKey || (r.end - r.start) * pps >= MIN_CLIP_PX

  const tinyLines: DensityItem[] = []
  if (win && pps > 0) {
    for (const ln of sortedLines) {
      const r = shown({ kind: "line", index: ln.index }, ln)
      if (r.end < from || r.start > to || asButton(r, `l${ln.index}`)) continue
      tinyLines.push({ start: r.start, end: r.end, top: 5, height: SUB_LANE_H - 10, strong: false })
    }
  }
  const tinyPoints = new Map<PointType, DensityItem[]>()
  for (const lane of lanes) {
    const items: DensityItem[] = []
    if (win && pps > 0) {
      for (const { item: p, row } of lane.packed) {
        if (p.status === "rejete") continue
        const r = shown({ kind: "point", id: p.id }, p)
        if (r.end < from || r.start > to || asButton(r, p.id)) continue
        items.push({ start: r.start, end: r.end, top: LANE_PAD + row * ROW_H, height: ROW_H - 4, strong: KEPT.includes(p.status) })
      }
    }
    tinyPoints.set(lane.type, items)
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-background select-none">
      <Toolbar
        view={view}
        snap={snap}
        onSnapChange={onSnapChange}
        loop={loop}
        history={history}
        zoomValue={zoomValue}
        onZoomValue={(v) => view.setScale(fit * (maxScale / fit) ** v)}
        canZoomToSelection={!!selectedRange}
        onZoomToSelection={() => selectedRange && view.zoomToRange(selectedRange.start, selectedRange.end)}
      />
      <Overview
        scroller={view.scrollerEl}
        duration={duration}
        pps={pps}
        viewport={view.viewport}
        lines={lines}
        points={points}
        onZoomToRange={view.zoomToRange}
        onScrollTo={view.scrollTo}
      />

      <div
        ref={scrollerRef}
        onScroll={onScroll}
        // The empty strip under the lanes (not the scrollbars) is empty space too: it gives up an element being added.
        onPointerDown={(e) => {
          const el = e.currentTarget
          const rect = el.getBoundingClientRect()
          if (e.target === el && e.clientX < rect.left + el.clientWidth && e.clientY < rect.top + el.clientHeight) {
            onDraftDiscard()
          }
        }}
        className="relative min-h-0 flex-1 overflow-auto"
      >
        <div className="relative overflow-x-clip" style={{ width: LABEL_W + contentWidth }}>
          {pps > 0 && <Playhead clock={clock} pps={pps} />}
          {drag?.snap != null && (
            <div
              aria-hidden
              className="pointer-events-none absolute inset-y-0 z-[35] w-px bg-primary"
              style={{ left: LABEL_W + drag.snap * pps }}
            />
          )}

          {/* ruler */}
          <div className="sticky top-0 z-30 flex border-b bg-background" style={{ height: RULER_H }}>
            <div className="sticky left-0 z-50 shrink-0 border-r bg-background" style={{ width: LABEL_W }} />
            <div
              ref={trackOrigin}
              role="slider"
              tabIndex={0}
              aria-label="Position dans le film"
              aria-valuemin={0}
              aria-valuemax={Math.round(total)}
              aria-valuenow={Math.round(clock.getTime())}
              className="relative shrink-0 cursor-ew-resize overflow-x-clip outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset"
              style={{ width: contentWidth }}
              {...rulerProps}
              onKeyDown={(e) => {
                const step = e.shiftKey ? 5 : 1
                if (e.key === "ArrowLeft") clock.seek(clock.getTime() - step)
                else if (e.key === "ArrowRight") clock.seek(clock.getTime() + step)
                else if (e.key === "Home") clock.seek(0)
                else if (e.key === "End") clock.seek(total)
                else return
                e.preventDefault()
              }}
            >
              {win && pps > 0 && <RulerTicks pps={pps} duration={duration} from={win.from} to={win.to} />}
            </div>
          </div>

          {hasSubtitles && (
            <Lane
              label="Sous-titres"
              height={SUB_LANE_H}
              width={contentWidth}
              action={
                <LaneButton label="Ajouter un sous-titre à la tête de lecture (ou faites glisser sur la ligne)" onClick={() => onAddAtPlayhead("line")}>
                  <PlusIcon />
                </LaneButton>
              }
              trackProps={{
                ...lineProps,
                onDoubleClick: (e) => {
                  if ((e.target as HTMLElement).closest("[data-clip]")) return
                  onAddLineAt(clampTime(timeAt(e.clientX)))
                },
              }}
            >
              {win && pps > 0 && tinyLines.length > 0 && (
                <ClipDensity items={tinyLines} pps={pps} from={win.from} to={win.to} height={SUB_LANE_H} color="--muted-foreground" />
              )}
              {ghostRange && ghost?.type === "line" && <DraftBox range={ghostRange} pps={pps} top={5} height={SUB_LANE_H - 10} tone="muted" />}
              {!ghost && draftShown?.type === "line" && (
                <DraftClip
                  type="line"
                  range={draftShown}
                  pps={pps}
                  top={5}
                  height={SUB_LANE_H - 10}
                  selected={false}
                  dragging={drag?.clip.kind === "draft"}
                  onGesture={(e, mode) => startClipDrag(e, { kind: "draft" }, mode, [])}
                  onClick={() => {}}
                  onKeyDown={(e) => nudgeClip({ kind: "draft" }, e)}
                />
              )}
              {pps > 0 &&
                sortedLines.map((ln) => {
                  const clip: ClipRef = { kind: "line", index: ln.index }
                  const range = shown(clip, { start: ln.start, end: ln.end })
                  if (!inWindow(range, draggedKey === selectionKey(clip)) || !asButton(range, `l${ln.index}`)) return null
                  return (
                    <LineClip
                      key={ln.index}
                      line={ln}
                      range={range}
                      pps={pps}
                      top={5}
                      height={SUB_LANE_H - 10}
                      selected={selectedKey === selectionKey(clip)}
                      dragging={draggedKey === selectionKey(clip)}
                      onGesture={(e, mode) => startClipDrag(e, clip, mode, [])}
                      onClick={() => {
                        if (!suppressClick.current) onSelect(clip)
                      }}
                      onDoubleClick={() => onEditLine(ln.index)}
                      onKeyDown={(e) => nudgeClip(clip, e)}
                    />
                  )
                })}
            </Lane>
          )}

          {lanes.map((lane) => (
            <Lane
              key={lane.type}
              label={POINT_TYPE_LABELS[lane.type]}
              tone={lane.type}
              height={lane.rows * ROW_H + 2 * LANE_PAD}
              width={contentWidth}
              action={
                <LaneButton
                  label={
                    lane.type === "son"
                      ? "Ajouter un son là où vous êtes (ou faites glisser sur la ligne Son)"
                      : "Ajouter une note culturelle là où vous êtes (ou faites glisser sur la ligne Sens)"
                  }
                  onClick={() => onAddAtPlayhead(lane.type)}
                >
                  <PlusIcon />
                </LaneButton>
              }
              trackProps={{ ...(lane.type === "son" ? sonProps : sensProps), "data-lane": lane.type }}
            >
              {win && pps > 0 && (tinyPoints.get(lane.type)?.length ?? 0) > 0 && (
                <ClipDensity
                  items={tinyPoints.get(lane.type)!}
                  pps={pps}
                  from={win.from}
                  to={win.to}
                  height={lane.rows * ROW_H + 2 * LANE_PAD}
                  color={lane.type === "son" ? "--son" : "--sens"}
                />
              )}
              {ghostRange && ghost?.type === lane.type && (
                <DraftBox range={ghostRange} pps={pps} top={LANE_PAD} height={ROW_H - 4} tone={lane.type} />
              )}
              {!ghost && draftShown?.type === lane.type && (
                <DraftClip
                  type={lane.type}
                  range={draftShown}
                  pps={pps}
                  top={LANE_PAD}
                  height={ROW_H - 4}
                  selected={false}
                  dragging={drag?.clip.kind === "draft"}
                  onGesture={(e, mode) => startClipDrag(e, { kind: "draft" }, mode, [])}
                  onClick={() => {}}
                  onKeyDown={(e) => nudgeClip({ kind: "draft" }, e)}
                />
              )}
              {pps > 0 &&
                lane.packed.map(({ item: p, row }) => {
                  const clip: ClipRef = { kind: "point", id: p.id }
                  const range = shown(clip, { start: p.start, end: p.end })
                  const isDragged = draggedKey === p.id
                  if (!inWindow(range, isDragged) || !asButton(range, p.id)) return null
                  // A note that came with a sound has no time of its own: it follows its sound.
                  const follows = p.type === "sens" && p.source_module === "regle_de_lien"
                  return (
                    <PointClip
                      key={p.id}
                      point={p}
                      range={range}
                      pps={pps}
                      top={LANE_PAD + row * ROW_H}
                      height={ROW_H - 4}
                      library={library}
                      preview={previewIds.has(p.id)}
                      wave={waves.get(p.id)}
                      selected={selectedKey === p.id}
                      dragging={isDragged}
                      draggable={!follows}
                      onGesture={(e, mode) => startClipDrag(e, clip, mode, p.type === "son" ? p.linked_to : [])}
                      onClick={() => {
                        if (!suppressClick.current) onSelect(clip)
                      }}
                      onKeyDown={(e) => nudgeClip(clip, e)}
                    />
                  )
                })}
            </Lane>
          ))}

          {filmWave && (
            <Lane label="Film" height={FILM_LANE_H} width={contentWidth} trackProps={scrubProps}>
              {win && pps > 0 && (
                <FilmWaveform wave={filmWave} pps={pps} from={win.from} to={win.to} duration={duration} height={FILM_LANE_H - 1} />
              )}
            </Lane>
          )}
        </div>
      </div>

      {drag && (
        <div
          role="status"
          className="tabular pointer-events-none fixed z-50 rounded-md bg-foreground px-2 py-1 text-xs text-background shadow-md"
          style={{ left: drag.pointer.x + 14, top: drag.pointer.y - 34 }}
        >
          {timecode(drag.range.start, true)} → {timecode(drag.range.end, true)}
          <span className="opacity-70"> · {(drag.range.end - drag.range.start).toFixed(1).replace(".", ",")} s</span>
        </div>
      )}
    </div>
  )
}

function Lane({
  label,
  tone,
  height,
  width,
  action,
  trackProps,
  children,
}: {
  label: string
  tone?: PointType
  height: number
  width: number
  action?: React.ReactNode
  trackProps?: React.HTMLAttributes<HTMLDivElement> & { "data-lane"?: string }
  children: React.ReactNode
}) {
  return (
    <div className="flex border-b" style={{ height }}>
      <div
        className="sticky left-0 z-50 flex shrink-0 items-center gap-1 border-r bg-background px-3 text-xs"
        style={{ width: LABEL_W }}
      >
        <span className={cn("font-medium", tone === "son" ? "text-son" : tone === "sens" ? "text-sens" : "text-muted-foreground")}>
          {label}
        </span>
        <span className="ml-auto">{action}</span>
      </div>
      <div className="relative shrink-0 cursor-ew-resize" style={{ width }} {...trackProps}>
        {children}
      </div>
    </div>
  )
}

function LaneButton({ label, onClick, children }: { label: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button variant="ghost" size="icon-xs" aria-label={label} onClick={onClick}>
          {children}
        </Button>
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}

function DraftBox({ range, pps, top, height, tone }: { range: Range; pps: number; top: number; height: number; tone: "son" | "sens" | "muted" }) {
  return (
    <span
      aria-hidden
      className={cn(
        "pointer-events-none absolute rounded-[3px] border border-dashed",
        tone === "son" && "border-son bg-son-soft/60",
        tone === "sens" && "border-sens bg-sens-soft/60",
        tone === "muted" && "border-muted-foreground bg-muted/60"
      )}
      style={{ left: range.start * pps, width: Math.max(2, (range.end - range.start) * pps), top, height }}
    />
  )
}

function Toolbar({
  view,
  snap,
  onSnapChange,
  loop,
  history,
  zoomValue,
  onZoomValue,
  canZoomToSelection,
  onZoomToSelection,
}: {
  view: TimelineView
  snap: boolean
  onSnapChange: (on: boolean) => void
  loop: TimelineProps["loop"]
  history: TimelineProps["history"]
  zoomValue: number
  onZoomValue: (v: number) => void
  canZoomToSelection: boolean
  onZoomToSelection: () => void
}) {
  return (
    <div className="@container/tb flex h-9 shrink-0 items-center gap-1 overflow-x-auto border-b px-2 [&>*]:shrink-0">
      <Tip label="Annuler" hint={history.undoLabel} keys={["Ctrl", "Z"]}>
        <Button variant="ghost" size="icon-sm" aria-label="Annuler" disabled={!history.canUndo} onClick={history.undo}>
          <Undo2Icon />
        </Button>
      </Tip>
      <Tip label="Rétablir" hint={history.redoLabel} keys={["Ctrl", "Maj", "Z"]}>
        <Button variant="ghost" size="icon-sm" aria-label="Rétablir" disabled={!history.canRedo} onClick={history.redo}>
          <Redo2Icon />
        </Button>
      </Tip>
      <span className="mx-1 h-4 w-px bg-border" />
      <Tip label="Aimanter aux bords et à la tête de lecture" hint="Maj pendant le glissement : inverse" >
        <Toggle size="sm" pressed={snap} onPressedChange={onSnapChange} aria-label="Aimantation">
          <MagnetIcon />
        </Toggle>
      </Tip>
      <Tip label="Lire en boucle le clip sélectionné" keys={["L"]}>
        <Toggle size="sm" pressed={loop.active} disabled={!loop.available && !loop.active} onPressedChange={loop.toggle} aria-label="Lire en boucle le clip sélectionné">
          <RepeatIcon />
        </Toggle>
      </Tip>
      <Tip label="Suivre la lecture" hint="La frise défile avec la tête de lecture">
        <Toggle size="sm" pressed={view.followPref} onPressedChange={view.setFollowPref} aria-label="Suivre la lecture">
          <LocateFixedIcon />
        </Toggle>
      </Tip>

      <div className="ml-auto flex items-center gap-1">
        <Tip label="Zoom arrière" keys={["-"]}>
          <Button variant="ghost" size="icon-sm" aria-label="Zoom arrière" onClick={view.zoomOut}>
            <ZoomOutIcon />
          </Button>
        </Tip>
        <input
          type="range"
          min={0}
          max={1}
          step={0.001}
          value={zoomValue}
          onChange={(e) => onZoomValue(Number(e.target.value))}
          aria-label="Niveau de zoom"
          className="hidden h-1 w-24 cursor-pointer accent-primary @[34rem]/tb:block"
        />
        <Tip label="Zoom avant" keys={["+"]}>
          <Button variant="ghost" size="icon-sm" aria-label="Zoom avant" onClick={view.zoomIn}>
            <ZoomInIcon />
          </Button>
        </Tip>
        <Tip label="Tout le film" keys={["\\"]}>
          <Button variant="ghost" size="icon-sm" aria-label="Ajuster au film entier" onClick={view.fit}>
            <Maximize2Icon />
          </Button>
        </Tip>
        <Tip label="Zoomer sur la sélection" keys={["Z"]}>
          <Button variant="ghost" size="icon-sm" aria-label="Zoomer sur la sélection" disabled={!canZoomToSelection} onClick={onZoomToSelection}>
            <ScanSearchIcon />
          </Button>
        </Tip>
      </div>
    </div>
  )
}

function Tip({ label, hint, keys, children }: { label: string; hint?: string; keys?: string[]; children: React.ReactNode }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>{children}</TooltipTrigger>
      <TooltipContent>
        <span className="flex items-center gap-1.5">
          {label}
          {keys?.map((k) => <Kbd key={k}>{k}</Kbd>)}
        </span>
        {hint && <span className="block text-[11px] opacity-70">{hint}</span>}
      </TooltipContent>
    </Tooltip>
  )
}
