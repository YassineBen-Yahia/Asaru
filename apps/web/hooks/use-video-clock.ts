"use client"

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react"

type Listener = () => void

/**
 * Owns the <video> element of the workspace: play state, duration and seeking, shared by stage, timeline and lists.
 *
 * The current time is NOT React state: it lives in a tiny external store, fed every frame while playing. Only the
 * components that subscribe (`useClockValue`, the playhead, the follow-scroll) run on a tick, so a long film plays
 * without re-rendering the workspace 60 times a second.
 */
export function useVideoClock() {
  const ref = useRef<HTMLVideoElement | null>(null)
  const store = useRef<{ time: number; listeners: Set<Listener> }>({ time: 0, listeners: new Set() })
  const [playing, setPlaying] = useState(false)
  const [duration, setDuration] = useState(0)
  const playingRef = useRef(false)
  const loopRef = useRef<{ start: number; end: number } | null>(null)
  const [looping, setLooping] = useState(false)

  const publish = useCallback((t: number) => {
    const s = store.current
    if (s.time === t) return
    s.time = t
    s.listeners.forEach((fn) => fn())
  }, [])

  const getTime = useCallback(() => store.current.time, [])
  const subscribe = useCallback((fn: Listener) => {
    store.current.listeners.add(fn)
    return () => {
      store.current.listeners.delete(fn)
    }
  }, [])

  useEffect(() => {
    if (!playing) return
    let frame = 0
    const tick = () => {
      const v = ref.current
      if (v) {
        const loop = loopRef.current
        if (loop && v.currentTime >= loop.end) v.currentTime = loop.start
        publish(v.currentTime)
      }
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [playing, publish])

  const seek = useCallback(
    (t: number) => {
      const v = ref.current
      if (!v) return
      const clamped = Math.max(0, Math.min(t, v.duration || t))
      v.currentTime = clamped
      publish(clamped)
    },
    [publish]
  )

  const toggle = useCallback(() => {
    const v = ref.current
    if (!v) return
    if (v.paused) void v.play()
    else v.pause()
  }, [])

  /** Plays [start, end] once, then pauses: "listen to this passage". */
  const playRange = useCallback(
    (start: number, end: number) => {
      const v = ref.current
      if (!v) return
      v.currentTime = start
      publish(start)
      const stop = () => {
        if (v.currentTime >= end) {
          v.pause()
          v.removeEventListener("timeupdate", stop)
        }
      }
      v.addEventListener("timeupdate", stop)
      v.addEventListener("pause", () => v.removeEventListener("timeupdate", stop), { once: true })
      void v.play()
    },
    [publish]
  )

  /** Plays [start, end] again and again until the user pauses: "work on this clip". */
  const playLoop = useCallback(
    (start: number, end: number) => {
      const v = ref.current
      if (!v) return
      loopRef.current = { start, end }
      setLooping(true)
      v.currentTime = start
      publish(start)
      void v.play()
    },
    [publish]
  )

  const stopLoop = useCallback(() => {
    loopRef.current = null
    setLooping(false)
  }, [])

  const bind = {
    ref,
    onPlay: () => {
      playingRef.current = true
      setPlaying(true)
    },
    onPause: () => {
      playingRef.current = false
      setPlaying(false)
      stopLoop()
    },
    onEnded: () => {
      playingRef.current = false
      setPlaying(false)
    },
    onSeeked: (e: React.SyntheticEvent<HTMLVideoElement>) => publish(e.currentTarget.currentTime),
    onTimeUpdate: (e: React.SyntheticEvent<HTMLVideoElement>) => {
      if (!playingRef.current) publish(e.currentTarget.currentTime)
    },
    onLoadedMetadata: (e: React.SyntheticEvent<HTMLVideoElement>) => setDuration(e.currentTarget.duration),
  }

  return { bind, ref, getTime, subscribe, playing, looping, duration, seek, toggle, playRange, playLoop, stopLoop }
}

export type VideoClock = ReturnType<typeof useVideoClock>

/**
 * A value derived from the current time (the active subtitle index, a timecode string...). The component re-renders
 * only when the derived value changes. The selector must return a primitive (or a stable reference).
 */
export function useClockValue<T>(clock: Pick<VideoClock, "getTime" | "subscribe">, select: (t: number) => T): T {
  return useSyncExternalStore(
    clock.subscribe,
    () => select(clock.getTime()),
    () => select(0)
  )
}
