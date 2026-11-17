"use client"

import { useCallback, useEffect, useRef, useState } from "react"

/**
 * Owns the <video> element of the workspace: current time (smooth while playing, via rAF),
 * play state and seeking. One instance per workspace, shared by stage, timeline and lists.
 */
export function useVideoClock() {
  const ref = useRef<HTMLVideoElement | null>(null)
  const [time, setTime] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [duration, setDuration] = useState(0)

  useEffect(() => {
    if (!playing) return
    let frame = 0
    const tick = () => {
      if (ref.current) setTime(ref.current.currentTime)
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [playing])

  const seek = useCallback((t: number) => {
    const v = ref.current
    if (!v) return
    const clamped = Math.max(0, Math.min(t, v.duration || t))
    v.currentTime = clamped
    setTime(clamped)
  }, [])

  const toggle = useCallback(() => {
    const v = ref.current
    if (!v) return
    if (v.paused) void v.play()
    else v.pause()
  }, [])

  /** Plays [start, end] once, then pauses: "listen to this passage". */
  const playRange = useCallback((start: number, end: number) => {
    const v = ref.current
    if (!v) return
    v.currentTime = start
    setTime(start)
    const stop = () => {
      if (v.currentTime >= end) {
        v.pause()
        v.removeEventListener("timeupdate", stop)
      }
    }
    v.addEventListener("timeupdate", stop)
    v.addEventListener("pause", () => v.removeEventListener("timeupdate", stop), { once: true })
    void v.play()
  }, [])

  const bind = {
    ref,
    onPlay: () => setPlaying(true),
    onPause: () => setPlaying(false),
    onEnded: () => setPlaying(false),
    onSeeked: (e: React.SyntheticEvent<HTMLVideoElement>) => setTime(e.currentTarget.currentTime),
    onTimeUpdate: (e: React.SyntheticEvent<HTMLVideoElement>) => !playing && setTime(e.currentTarget.currentTime),
    onLoadedMetadata: (e: React.SyntheticEvent<HTMLVideoElement>) => setDuration(e.currentTarget.duration),
  }

  return { bind, time, playing, duration, seek, toggle, playRange }
}

export type VideoClock = ReturnType<typeof useVideoClock>
