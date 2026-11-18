"use client"

import { useEffect, useRef } from "react"

import type { SoundWave } from "@/lib/sound-mixer"
import { barHeight, barsFor, type Peaks } from "@/lib/waveform"

/** Paints bars of a waveform, centred on the middle line, in the text colour of the canvas. */
function paint(canvas: HTMLCanvasElement, bars: Float32Array, width: number, height: number, alpha = 0.85) {
  const ratio = window.devicePixelRatio || 1
  canvas.width = Math.max(1, Math.round(width * ratio))
  canvas.height = Math.max(1, Math.round(height * ratio))
  const ctx = canvas.getContext("2d")
  if (!ctx) return
  ctx.scale(ratio, ratio)
  ctx.fillStyle = getComputedStyle(canvas).color
  ctx.globalAlpha = alpha
  const column = width / bars.length
  const mid = height / 2
  for (let i = 0; i < bars.length; i++) {
    const h = Math.max(1, barHeight(bars[i]) * (height - 2))
    ctx.fillRect(i * column, mid - h / 2, Math.max(1, column - 0.2), h)
  }
}

/**
 * The waveform of a sound inside its clip. It is drawn for the clip's length: a sound shorter than the clip ends
 * where the drawing does (the rest is hatched, as the export ends it too), a longer one is cut at the clip's end.
 */
export function ClipWaveform({ wave, length, width, height }: { wave: SoundWave; length: number; width: number; height: number }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  // A clip can be thousands of pixels wide when zoomed in: a bar per two pixels, 1600 pixels at most, stretched by CSS.
  const drawn = Math.min(Math.max(1, Math.round(width)), 1600)
  const soundShare = Math.min(1, wave.duration / Math.max(length, 0.001))

  useEffect(() => {
    const c = canvas.current
    if (!c) return
    const bars = barsFor(wave, 0, length, Math.max(1, Math.round(drawn / 2)))
    paint(c, bars, drawn, height)
  }, [wave, length, drawn, height])

  return (
    <>
      <canvas ref={canvas} aria-hidden className="pointer-events-none absolute inset-0 size-full" />
      {soundShare < 1 && (
        <span
          aria-hidden
          className="pointer-events-none absolute inset-y-0 right-0 bg-[repeating-linear-gradient(135deg,transparent_0_3px,rgb(0_0_0/0.12)_3px_4px)]"
          style={{ width: `${(1 - soundShare) * 100}%` }}
        />
      )}
    </>
  )
}

/**
 * The film's own audio, drawn for the window of the timeline that is rendered (not for the whole film, which can be
 * hours long): the canvas sits at the window's position and is redrawn only when the window or the zoom changes.
 */
export function FilmWaveform({
  wave,
  pps,
  from,
  to,
  duration,
  height,
}: {
  wave: Peaks
  pps: number
  /** The rendered window, in track pixels. */
  from: number
  to: number
  duration: number
  height: number
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const width = Math.max(1, Math.round(Math.min(to, duration * pps) - from))

  useEffect(() => {
    const c = canvas.current
    if (!c) return
    const bars = barsFor(wave, from / pps, (from + width) / pps, Math.max(1, Math.round(width / 2)))
    paint(c, bars, width, height, 0.7)
  }, [wave, pps, from, width, height])

  return (
    <canvas
      ref={canvas}
      aria-hidden
      className="pointer-events-none absolute top-0 text-muted-foreground"
      style={{ left: from, width, height }}
    />
  )
}
