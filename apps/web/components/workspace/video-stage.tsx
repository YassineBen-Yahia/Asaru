"use client"

import { useEffect, useRef, useState } from "react"
import {
  AudioLinesIcon,
  CaptionsIcon,
  CheckIcon,
  EarIcon,
  InfoIcon,
  PauseIcon,
  PlayIcon,
  Volume2Icon,
  VolumeXIcon,
} from "lucide-react"

import { ElasticSlider } from "@/components/motion/elastic-slider"
import { Button } from "@/components/ui/button"
import { Kbd } from "@/components/ui/kbd"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { useClockValue, type VideoClock } from "@/hooks/use-video-clock"
import type { LibrarySound, Point, SubtitleLine } from "@/lib/api"
import { timecode } from "@/lib/format"
import { layersAt } from "@/lib/points"

export type Layer = "subtitles" | "sme" | "notes"

/** Listening levels of the editor only: they never reach the export. */
export interface Volumes {
  film: number
  filmMuted: boolean
  sounds: number
  soundsMuted: boolean
}

const LAYERS: { value: Layer; label: string; hint: string; icon: typeof CaptionsIcon }[] = [
  { value: "subtitles", label: "Sous-titres", hint: "Afficher les sous-titres français", icon: CaptionsIcon },
  { value: "sme", label: "SME", hint: "Afficher les sous-titres pour sourds et malentendants des sons placés", icon: EarIcon },
  { value: "notes", label: "Notes", hint: "Afficher les notes culturelles acceptées", icon: InfoIcon },
]

/** Fits a box of the given aspect ratio inside the element, so overlays sit on the picture itself. */
function useContainedBox(ratio: number) {
  const ref = useRef<HTMLDivElement>(null)
  const [box, setBox] = useState({ width: 0, height: 0 })
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const observer = new ResizeObserver(([entry]) => {
      const { width: W, height: H } = entry.contentRect
      setBox(W / H > ratio ? { width: H * ratio, height: H } : { width: W, height: W / ratio })
    })
    observer.observe(el)
    return () => observer.disconnect()
  }, [ratio])
  return { ref, box }
}

export function VideoStage({
  src,
  clock,
  lines,
  points,
  library,
  layers,
  onLayersChange,
  volumes,
  onVolumesChange,
}: {
  src: string
  clock: VideoClock
  lines: SubtitleLine[]
  points: Point[]
  library: Record<string, LibrarySound>
  layers: Layer[]
  onLayersChange: (layers: Layer[]) => void
  volumes: Volumes
  onVolumesChange: (volumes: Volumes) => void
}) {
  const [ratio, setRatio] = useState(16 / 9)
  const { ref, box } = useContainedBox(ratio)
  // Re-renders only when what a spectator sees changes (a line appears or goes), not on every frame.
  const signature = useClockValue(clock, (t) => JSON.stringify(layersAt(t, lines, points, library)))
  const shown = JSON.parse(signature) as ReturnType<typeof layersAt>
  const timeText = useClockValue(clock, (t) => timecode(t, true))

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div ref={ref} className="flex min-h-0 flex-1 items-center justify-center bg-stage p-4">
        <div className="@container relative" style={{ width: box.width, height: box.height }}>
          <video
            {...clock.bind}
            onLoadedMetadata={(e) => {
              clock.bind.onLoadedMetadata(e)
              const v = e.currentTarget
              if (v.videoWidth && v.videoHeight) setRatio(v.videoWidth / v.videoHeight)
            }}
            src={src}
            preload="metadata"
            playsInline
            onClick={clock.toggle}
            className="size-full cursor-pointer rounded-sm bg-black object-contain"
          />
          {/* Layers are drawn over the film, never into it: the work itself is never modified. */}
          <div className="pointer-events-none absolute inset-0 flex flex-col justify-between p-[3cqw] text-center">
            <div className="flex items-start justify-between gap-4">
              <div className="flex max-w-[60%] flex-col items-start gap-1">
                {layers.includes("notes") &&
                  shown.notes.map((n) => (
                    <p
                      key={n}
                      className="rounded bg-black/70 px-[1cqw] py-[0.5cqw] text-left text-[max(11px,1.6cqw)] leading-snug text-white italic"
                    >
                      ℹ {n}
                    </p>
                  ))}
              </div>
            </div>
            <div className="flex flex-col items-center gap-[0.6cqw]">
              {layers.includes("sme") &&
                shown.sme.map((s) => (
                  <p key={s} className="rounded bg-black/70 px-[1cqw] text-[max(12px,2.4cqw)] leading-snug text-white">
                    {s}
                  </p>
                ))}
              {layers.includes("subtitles") && shown.subtitle && (
                <p className="rounded bg-black/70 px-[1cqw] text-[max(12px,2.6cqw)] leading-snug whitespace-pre-line text-white">
                  {shown.subtitle}
                </p>
              )}
            </div>
          </div>
        </div>
      </div>

      <div className="@container/bar flex h-11 shrink-0 items-center gap-3 border-t px-3">
        <Tooltip>
          <TooltipTrigger asChild>
            <Button variant="ghost" size="icon-sm" onClick={clock.toggle} aria-label={clock.playing ? "Pause" : "Lecture"}>
              {clock.playing ? <PauseIcon /> : <PlayIcon />}
            </Button>
          </TooltipTrigger>
          <TooltipContent>
            {clock.playing ? "Pause" : "Lecture"} <Kbd>Espace</Kbd>
          </TooltipContent>
        </Tooltip>
        <span className="tabular text-sm whitespace-nowrap">
          {timeText}
          <span className="text-muted-foreground"> / {timecode(clock.duration)}</span>
        </span>
        <div className="flex items-center gap-1" role="group" aria-label="Volumes d'écoute dans l'éditeur">
          <VolumeControl
            label="Film"
            hint="Pour l'écoute dans l'éditeur seulement : le film exporté garde son niveau d'origine."
            icon={Volume2Icon}
            value={volumes.film}
            muted={volumes.filmMuted}
            onChange={(film) => onVolumesChange({ ...volumes, film, filmMuted: false })}
            onMute={() => onVolumesChange({ ...volumes, filmMuted: !volumes.filmMuted })}
          />
          <VolumeControl
            label="Sons placés"
            hint="Pour l'écoute dans l'éditeur seulement."
            icon={AudioLinesIcon}
            value={volumes.sounds}
            muted={volumes.soundsMuted}
            onChange={(sounds) => onVolumesChange({ ...volumes, sounds, soundsMuted: false })}
            onMute={() => onVolumesChange({ ...volumes, soundsMuted: !volumes.soundsMuted })}
          />
        </div>
        <ToggleGroup
          type="multiple"
          size="sm"
          variant="outline"
          value={layers}
          onValueChange={(v) => onLayersChange(v as Layer[])}
          aria-label="Couches affichées"
          className="ml-auto"
        >
          {LAYERS.map(({ value, label, hint, icon: Icon }) => (
            <Tooltip key={value}>
              <TooltipTrigger asChild>
                <ToggleGroupItem
                  value={value}
                  aria-label={hint}
                  // Off: dashed and dimmed. On: solid brand fill and a check, so the state never rests on color alone.
                  className="gap-1.5 border-dashed text-muted-foreground aria-pressed:border-solid aria-pressed:border-primary aria-pressed:bg-primary aria-pressed:text-primary-foreground data-[state=on]:border-solid data-[state=on]:border-primary data-[state=on]:bg-primary data-[state=on]:text-primary-foreground data-[state=on]:hover:bg-primary/90 data-[state=on]:hover:text-primary-foreground"
                >
                  <Icon />
                  <span className="hidden @[40rem]/bar:inline">{label}</span>
                  <CheckIcon className="hidden group-data-[state=on]/toggle:block" aria-hidden />
                </ToggleGroupItem>
              </TooltipTrigger>
              <TooltipContent>{hint}</TooltipContent>
            </Tooltip>
          ))}
        </ToggleGroup>
      </div>
    </div>
  )
}

function VolumeControl({
  label,
  hint,
  icon: Icon,
  value,
  muted,
  onChange,
  onMute,
}: {
  label: string
  hint: string
  icon: typeof Volume2Icon
  value: number
  muted: boolean
  onChange: (v: number) => void
  onMute: () => void
}) {
  const Shown = muted ? VolumeXIcon : Icon
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={muted ? `Réactiver : ${label}` : `Couper : ${label}`}
            aria-pressed={muted}
            onClick={onMute}
          >
            <Shown />
          </Button>
          <ElasticSlider
            value={muted ? 0 : value}
            step={0.05}
            onChange={onChange}
            ariaLabel={`Volume : ${label}`}
            valueText={(v) => `${Math.round(v * 100)} %`}
            thickness={3}
            activeThickness={7}
            maxStretch={10}
            className="hidden w-16 flex-none @[46rem]/bar:flex"
          />
        </div>
      </TooltipTrigger>
      <TooltipContent className="max-w-60">
        <span className="font-medium">{label}</span>
        <span className="block text-[11px] opacity-80">{hint}</span>
      </TooltipContent>
    </Tooltip>
  )
}
