"use client"

import { useEffect, useRef, useState } from "react"
import { PauseIcon, PlayIcon, TriangleAlertIcon } from "lucide-react"

import { ElasticSlider } from "@/components/motion/elastic-slider"
import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { timecode } from "@/lib/format"
import { cn } from "@/lib/utils"

/**
 * One sound, played in the page's own style: play/pause, an elastic position slider and the time. Starting a player
 * pauses the others, so two previews never play over each other.
 */
export function AudioPlayer({
  src,
  label,
  preload = "none",
  className,
}: {
  src: string
  /** What is played, for screen readers: « Écouter … ». */
  label: string
  preload?: "none" | "metadata"
  className?: string
}) {
  const audio = useRef<HTMLAudioElement>(null)
  const [playing, setPlaying] = useState(false)
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  const [time, setTime] = useState(0)
  const [length, setLength] = useState(0)
  const seeking = useRef(false)
  // A click on the bar before the sound is loaded: where to go once its length is known (0–1).
  const pending = useRef<number | null>(null)

  // A new source starts from scratch (the element reloads it by itself).
  const [shownSrc, setShownSrc] = useState(src)
  if (src !== shownSrc) {
    setShownSrc(src)
    setPlaying(false)
    setFailed(false)
    setTime(0)
    setLength(0)
  }

  // A click waiting for the old source's length means nothing for the new one.
  useEffect(() => {
    pending.current = null
  }, [src])

  useEffect(() => {
    const el = audio.current
    if (!el) return
    const others = (e: Event) => {
      if (e.target !== el) el.pause()
    }
    document.addEventListener("play", others, true)
    return () => document.removeEventListener("play", others, true)
  }, [])

  async function toggle() {
    const el = audio.current
    if (!el) return
    if (!el.paused) return el.pause()
    setLoading(true)
    try {
      await el.play()
    } catch {
      // The error event says what happened; an aborted play (another one started) is not an error.
    } finally {
      setLoading(false)
    }
  }

  /** Jump to a fraction of the sound; if it is not loaded yet, load it and jump when its length arrives. */
  function seekTo(fraction: number) {
    const el = audio.current
    if (!el) return
    const known = Number.isFinite(el.duration) && el.duration > 0 ? el.duration : 0
    if (known) {
      el.currentTime = fraction * known
      setTime(el.currentTime)
      return
    }
    pending.current = fraction
    el.preload = "metadata"
    el.load()
  }

  if (failed) {
    return (
      <span className={cn("flex h-8 items-center gap-2 text-xs text-muted-foreground", className)}>
        <TriangleAlertIcon className="size-3.5 shrink-0" aria-hidden />
        Lecture impossible pour le moment.
      </span>
    )
  }

  return (
    <div className={cn("flex h-8 min-w-48 items-center gap-2", className)}>
      <audio
        ref={audio}
        src={src}
        preload={preload}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onError={() => setFailed(true)}
        onLoadedMetadata={(e) => {
          const el = e.currentTarget
          const known = Number.isFinite(el.duration) ? el.duration : 0
          setLength(known)
          if (known && pending.current !== null) {
            el.currentTime = pending.current * known
            setTime(el.currentTime)
            pending.current = null
          }
        }}
        onTimeUpdate={(e) => !seeking.current && setTime(e.currentTarget.currentTime)}
      />
      <Button
        type="button"
        size="icon-sm"
        variant="secondary"
        className="rounded-full"
        aria-label={playing ? `Mettre en pause : ${label}` : `Écouter : ${label}`}
        onClick={toggle}
      >
        {loading ? <Spinner /> : playing ? <PauseIcon className="fill-current" /> : <PlayIcon className="fill-current" />}
      </Button>
      {/* A fraction of the sound, so the bar answers before its length is known (nothing loads until it is used). */}
      <ElasticSlider
        value={length ? Math.min(1, time / length) : 0}
        max={1}
        ariaLabel={`Position dans « ${label} »`}
        valueText={(v) => (length ? `${timecode(v * length)} sur ${timecode(length)}` : "Pas encore chargé")}
        onChange={(v) => {
          seeking.current = true
          if (length) setTime(v * length)
        }}
        onChangeEnd={(v) => {
          seeking.current = false
          seekTo(v)
        }}
      />
      {/* fixed width: a label that grows as the time fills in would narrow the bar under the cursor mid-drag */}
      <span className="w-[5.5rem] shrink-0 text-right font-mono text-[11px] text-muted-foreground tabular-nums">
        {timecode(time)}
        {length > 0 && <span className="opacity-60"> / {timecode(length)}</span>}
      </span>
    </div>
  )
}
