"use client"

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react"

import type { VideoClock } from "@/hooks/use-video-clock"
import {
  clampPps,
  clampScroll,
  fitPps,
  needsNewWindow,
  viewFor,
  windowAround,
  zoomAround,
  type View,
} from "@/lib/timeline-view"

/** Width of the lane labels pinned on the left of the scroller. */
export const LABEL_W = 112

/** How much one zoom button press (or `+`/`-` key) scales, and how fast a wheel notch zooms. */
const ZOOM_STEP = 1.6
const WHEEL_ZOOM = 0.0025

/**
 * Zoom, scroll and playhead-follow of the timeline. The track is `duration * pps` pixels wide inside a native
 * scroll container; only the clips of a window around the screen are drawn (`win`), renewed when the screen nears
 * its edge. The playhead itself is moved by the timeline without React (see `playhead.tsx`).
 */
export function useTimelineView({ clock, duration }: { clock: VideoClock; duration: number }) {
  const scroller = useRef<HTMLDivElement | null>(null)
  const [scrollerEl, setScrollerEl] = useState<HTMLDivElement | null>(null)
  /** Callback ref for the scroll container: the effects below run again once it is mounted. */
  const scrollerRef = useCallback((node: HTMLDivElement | null) => {
    scroller.current = node
    setScrollerEl(node)
  }, [])
  const [viewport, setViewport] = useState(0) // visible width of the track (the scroller minus the labels)
  const [pps, setPps] = useState(0) // pixels per second, 0 until measured
  const [win, setWin] = useState<{ from: number; to: number } | null>(null)
  const [followPref, setFollowPref] = useState(true)

  const fitted = useRef(true) // at the farthest zoom: keep fitting when the window is resized
  const pending = useRef<number | null>(null) // scrollLeft to apply once the new width is rendered
  const ignoreScrollUntil = useRef(0) // scroll events caused by us, not by the user
  const followPaused = useRef(false) // the user scrolled by hand while playing
  const scrubbing = useRef(false) // set by the timeline while the user drags the playhead
  const setScrubbing = useCallback((on: boolean) => {
    scrubbing.current = on
  }, [])
  const latest = useRef({ pps, viewport, duration, followPref, playing: clock.playing })
  // A layout effect, declared before the others, so the effects below already see the new scale.
  useLayoutEffect(() => {
    latest.current = { pps, viewport, duration, followPref, playing: clock.playing }
  })

  const contentWidth = duration * pps

  const syncWindow = useCallback(() => {
    const el = scroller.current
    const { viewport: w, duration: d, pps: p } = latest.current
    if (!el || !w || !p) return
    setWin((cur) => (needsNewWindow(cur, el.scrollLeft, w, d * p) ? windowAround(el.scrollLeft, w, d * p) : cur))
  }, [])

  const scrollTo = useCallback((left: number) => {
    const el = scroller.current
    if (!el) return
    const { viewport: w, duration: d, pps: p } = latest.current
    ignoreScrollUntil.current = performance.now() + 150
    el.scrollLeft = clampScroll(left, d * p, w)
  }, [])

  // Measure the scroller.
  useEffect(() => {
    const el = scrollerEl
    if (!el) return
    const observer = new ResizeObserver(() => setViewport(Math.max(0, el.clientWidth - LABEL_W)))
    observer.observe(el)
    return () => observer.disconnect()
  }, [scrollerEl])

  // First scale: the whole film. Afterwards keep fitting while at the farthest zoom, otherwise only clamp.
  useEffect(() => {
    if (!viewport || !duration) return
    setPps((cur) => (cur === 0 || fitted.current ? fitPps(duration, viewport) : clampPps(cur, duration, viewport)))
  }, [viewport, duration])

  // Apply the scroll that goes with a zoom once the track has its new width.
  useLayoutEffect(() => {
    if (pending.current !== null) {
      scrollTo(pending.current)
      pending.current = null
    }
    syncWindow()
  }, [pps, viewport, scrollTo, syncWindow])

  const apply = useCallback(
    (v: View) => {
      const { viewport: w, duration: d, pps: current } = latest.current
      fitted.current = v.pps <= fitPps(d, w) * 1.0005
      if (v.pps === current) {
        scrollTo(v.scrollLeft)
        syncWindow()
        return
      }
      pending.current = v.scrollLeft
      setPps(v.pps)
    },
    [scrollTo, syncWindow]
  )

  const bounds = useCallback(() => ({ duration: latest.current.duration, width: latest.current.viewport }), [])

  /** Zooms in (factor > 1) or out around a pixel of the viewport; by default around the playhead if visible. */
  const zoomBy = useCallback(
    (factor: number, anchorX?: number) => {
      const el = scroller.current
      const { pps: p } = latest.current
      if (!el || !p) return
      let anchor = anchorX
      if (anchor === undefined) {
        const playheadX = clock.getTime() * p - el.scrollLeft
        anchor = playheadX >= 0 && playheadX <= latest.current.viewport ? playheadX : latest.current.viewport / 2
      }
      apply(zoomAround({ pps: p, scrollLeft: el.scrollLeft }, factor, anchor, bounds()))
    },
    [apply, bounds, clock]
  )

  const zoomIn = useCallback(() => zoomBy(ZOOM_STEP), [zoomBy])
  const zoomOut = useCallback(() => zoomBy(1 / ZOOM_STEP), [zoomBy])
  const fit = useCallback(() => apply({ pps: fitPps(latest.current.duration, latest.current.viewport), scrollLeft: 0 }), [apply])
  const zoomToRange = useCallback((start: number, end: number) => apply(viewFor(start, end, bounds())), [apply, bounds])
  /** Sets the scale directly (the zoom slider), keeping the playhead or the centre where it is. */
  const setScale = useCallback(
    (next: number) => {
      const p = latest.current.pps
      if (p) zoomBy(clampPps(next, latest.current.duration, latest.current.viewport) / p)
    },
    [zoomBy]
  )

  // Wheel: Ctrl/⌘ (and trackpad pinch) zooms around the cursor; otherwise it pans, unless the lanes themselves
  // overflow vertically (then the plain wheel scrolls them and Shift pans).
  useEffect(() => {
    const el = scrollerEl
    if (!el) return
    const onWheel = (e: WheelEvent) => {
      if (e.ctrlKey || e.metaKey) {
        e.preventDefault()
        const anchorX = e.clientX - el.getBoundingClientRect().left - LABEL_W
        zoomBy(Math.exp(-e.deltaY * WHEEL_ZOOM * (e.deltaMode === 1 ? 16 : 1)), Math.max(0, anchorX))
        return
      }
      const horizontal = Math.abs(e.deltaX) > Math.abs(e.deltaY)
      if (horizontal) return // trackpad swipe: native
      const lanesOverflow = el.scrollHeight > el.clientHeight + 1
      if (e.shiftKey || !lanesOverflow) {
        e.preventDefault()
        el.scrollLeft += (e.deltaMode === 1 ? 16 : 1) * (e.deltaY || e.deltaX)
      }
    }
    el.addEventListener("wheel", onWheel, { passive: false })
    return () => el.removeEventListener("wheel", onWheel)
  }, [scrollerEl, zoomBy])

  // Middle-button drag pans (the hand tool of every editor).
  useEffect(() => {
    const el = scrollerEl
    if (!el) return
    const onDown = (e: PointerEvent) => {
      if (e.button !== 1) return
      e.preventDefault()
      const startX = e.clientX
      const startLeft = el.scrollLeft
      const move = (m: PointerEvent) => {
        el.scrollLeft = startLeft - (m.clientX - startX)
      }
      const up = () => {
        window.removeEventListener("pointermove", move)
        window.removeEventListener("pointerup", up)
      }
      window.addEventListener("pointermove", move)
      window.addEventListener("pointerup", up)
    }
    el.addEventListener("pointerdown", onDown)
    return () => el.removeEventListener("pointerdown", onDown)
  }, [scrollerEl])

  // The playhead leaving the screen: follow it while playing (page by page), bring it back after a seek.
  useEffect(
    () =>
      clock.subscribe(() => {
        const el = scroller.current
        const { pps: p, viewport: w, followPref: pref, playing } = latest.current
        if (!el || !p || !w) return
        const x = clock.getTime() * p
        const left = el.scrollLeft
        if (playing) {
          if (pref && !followPaused.current && (x > left + w * 0.97 || x < left)) scrollTo(x - w * 0.1)
        } else if (!scrubbing.current && (x < left || x > left + w)) {
          scrollTo(x - w / 2)
        }
      }),
    [clock, scrollTo]
  )

  // Pressing play brings the follow back after a manual scroll.
  useEffect(() => {
    if (clock.playing) followPaused.current = false
  }, [clock.playing])

  const onScroll = useCallback(() => {
    if (performance.now() > ignoreScrollUntil.current && latest.current.playing) followPaused.current = true
    syncWindow()
  }, [syncWindow])

  return {
    scrollerRef,
    scrollerEl,
    pps,
    viewport,
    contentWidth,
    win,
    followPref,
    setFollowPref,
    setScrubbing,
    onScroll,
    zoomBy,
    zoomIn,
    zoomOut,
    fit,
    zoomToRange,
    setScale,
    scrollTo,
  }
}

export type TimelineView = ReturnType<typeof useTimelineView>
