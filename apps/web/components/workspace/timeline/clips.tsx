"use client"

import { Link2Icon } from "lucide-react"

import { ClipWaveform } from "@/components/workspace/timeline/waveforms"

import type { LibrarySound, Point, PointType, SubtitleLine } from "@/lib/api"
import type { DragMode, Range } from "@/lib/clip-drag"
import { timecode } from "@/lib/format"
import { POINT_STATUS_LABELS, POINT_TYPE_LABELS } from "@/lib/labels"
import { KEPT, pointTitle } from "@/lib/points"
import type { SoundWave } from "@/lib/sound-mixer"
import { MAX_READING_CPS, readingSpeed } from "@/lib/subtitle-text"
import { cn } from "@/lib/utils"

const MARKER: Record<PointType, { pending: string; kept: string }> = {
  son: { pending: "border border-son bg-son-soft text-son", kept: "border border-son bg-son text-background" },
  sens: { pending: "border border-sens bg-sens-soft text-sens", kept: "border border-sens bg-sens text-background" },
}

function markerClass(p: Point) {
  if (p.status === "rejete") return "border border-dashed border-muted-foreground/60 bg-transparent text-muted-foreground"
  return KEPT.includes(p.status) ? MARKER[p.type].kept : MARKER[p.type].pending
}

interface ClipProps {
  range: Range
  pps: number
  top: number
  height: number
  selected: boolean
  /** Being dragged right now: no transition, raised above its neighbours. */
  dragging: boolean
  onGesture: (e: React.PointerEvent, mode: DragMode) => void
  onClick: () => void
  onKeyDown: (e: React.KeyboardEvent) => boolean
}

/** The pieces every clip shares: position, trim handles on both edges, move by the body, nudge by the arrows. */
function ClipFrame({
  range,
  pps,
  top,
  height,
  selected,
  dragging,
  draggable = true,
  className,
  label,
  title,
  onGesture,
  onClick,
  onDoubleClick,
  onKeyDown,
  children,
}: ClipProps & {
  draggable?: boolean
  className: string
  label: string
  title: string
  onDoubleClick?: () => void
  children: React.ReactNode
}) {
  const width = Math.max(6, (range.end - range.start) * pps)
  const handle = Math.min(8, width / 3)
  return (
    <button
      type="button"
      data-clip
      aria-label={label}
      aria-pressed={selected}
      title={title}
      onClick={onClick}
      onDoubleClick={onDoubleClick}
      onPointerDown={(e) => draggable && onGesture(e, "move")}
      onKeyDown={(e) => {
        if (onKeyDown(e) && draggable) e.preventDefault()
      }}
      className={cn(
        "absolute touch-none overflow-hidden rounded-[3px] text-left text-[11px] leading-none outline-none focus-visible:ring-2 focus-visible:ring-ring",
        draggable ? "cursor-grab active:cursor-grabbing" : "cursor-pointer",
        selected && "ring-2 ring-ring ring-offset-1 ring-offset-background",
        dragging ? "z-20 shadow-md" : "z-10",
        className
      )}
      style={{ left: range.start * pps, width, top, height }}
    >
      {children}
      {draggable && (
        <>
          <span
            aria-hidden
            className="absolute inset-y-0 left-0 cursor-ew-resize bg-foreground/0 hover:bg-foreground/25"
            style={{ width: handle }}
            onPointerDown={(e) => onGesture(e, "trim-start")}
          />
          <span
            aria-hidden
            className="absolute inset-y-0 right-0 cursor-ew-resize bg-foreground/0 hover:bg-foreground/25"
            style={{ width: handle }}
            onPointerDown={(e) => onGesture(e, "trim-end")}
          />
        </>
      )}
    </button>
  )
}

/** An element being added, not confirmed yet: drawn dashed, but moved and trimmed like any clip. */
export function DraftClip({ type, ...rest }: ClipProps & { type: "son" | "sens" | "line" }) {
  const name = type === "son" ? "Nouveau son" : type === "sens" ? "Nouvelle note" : "Nouveau sous-titre"
  return (
    <ClipFrame
      {...rest}
      label={`${name}, ${timecode(rest.range.start)} à ${timecode(rest.range.end)}, pas encore confirmé`}
      title={`${name} : pas encore confirmé. Faites-le glisser pour le placer, tirez ses bords pour régler la durée, Échap pour l'abandonner.`}
      className={cn(
        "border border-dashed",
        type === "son" && "border-son bg-son-soft/80 text-son",
        type === "sens" && "border-sens bg-sens-soft/80 text-sens",
        type === "line" && "border-muted-foreground bg-muted/80 text-foreground"
      )}
    >
      <span className="block truncate px-1.5 pt-[7px]">{name}</span>
    </ClipFrame>
  )
}

export function LineClip({
  line,
  onDoubleClick,
  ...rest
}: ClipProps & { line: SubtitleLine; onDoubleClick: () => void }) {
  const fast = readingSpeed(line.fr, rest.range.start, rest.range.end) > MAX_READING_CPS
  const flat = line.fr.replace(/\n/g, " ")
  return (
    <ClipFrame
      {...rest}
      onDoubleClick={onDoubleClick}
      label={`Sous-titre, ${flat}, ${timecode(rest.range.start)} à ${timecode(rest.range.end)}`}
      title={fast ? `${flat}\nLecture rapide : plus de ${MAX_READING_CPS} caractères par seconde` : flat}
      className={cn(
        "border bg-muted text-foreground hover:bg-accent",
        line.nature === "humain" && "border-l-2 border-l-primary",
        fast ? "border-destructive/60 bg-destructive/10 hover:bg-destructive/15" : "border-border"
      )}
    >
      <span className="block truncate px-1.5 pt-[7px]">{flat}</span>
    </ClipFrame>
  )
}

export function PointClip({
  point,
  library,
  draggable,
  preview,
  wave,
  ...rest
}: ClipProps & {
  point: Point
  library: Record<string, LibrarySound>
  draggable: boolean
  preview: boolean
  wave?: SoundWave
}) {
  void library
  const follows = point.type === "sens" && !draggable
  return (
    <ClipFrame
      {...rest}
      draggable={draggable}
      label={`${POINT_TYPE_LABELS[point.type]}, ${pointTitle(point)}, ${timecode(rest.range.start)} à ${timecode(rest.range.end)}, ${POINT_STATUS_LABELS[point.status]}`}
      title={`${pointTitle(point)} · ${POINT_STATUS_LABELS[point.status]}${follows ? " · suit son son" : ""}${preview ? " · écoute avec repères (licence non achetée)" : ""}`}
      className={markerClass(point)}
    >
      {wave && (
        <ClipWaveform
          wave={wave}
          length={Math.max(0.1, rest.range.end - rest.range.start)}
          width={Math.max(6, (rest.range.end - rest.range.start) * rest.pps)}
          height={rest.height}
        />
      )}
      <span
        className={cn(
          "relative flex items-center gap-1 px-1.5 pt-[7px]",
          // over a waveform the title sits on a chip, or it would be lost in the drawing
          wave && "mt-[3px] ml-1 w-fit max-w-[calc(100%-0.5rem)] rounded-sm bg-background/75 px-1 py-[3px] text-foreground"
        )}
      >
        {follows && <Link2Icon className="size-3 shrink-0" aria-hidden />}
        <span className="truncate">{pointTitle(point)}</span>
        {preview && (
          <span className="ml-auto shrink-0 rounded-sm bg-background/80 px-1 py-px text-[9px] text-foreground">aperçu</span>
        )}
      </span>
    </ClipFrame>
  )
}
