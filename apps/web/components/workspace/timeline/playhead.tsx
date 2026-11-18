"use client"

import { useLayoutEffect, useRef } from "react"

import type { VideoClock } from "@/hooks/use-video-clock"
import { LABEL_W } from "@/components/workspace/timeline/use-timeline-view"

/**
 * The line of the current time. It is moved straight on the DOM node from the clock store, so playing never
 * re-renders React. It sits above the lanes and the ruler but under the pinned lane labels.
 */
export function Playhead({ clock, pps }: { clock: Pick<VideoClock, "getTime" | "subscribe">; pps: number }) {
  const ref = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const place = () => {
      if (ref.current) ref.current.style.transform = `translateX(${LABEL_W + clock.getTime() * pps}px)`
    }
    place()
    return clock.subscribe(place)
  }, [clock, pps])

  return (
    <div ref={ref} aria-hidden className="pointer-events-none absolute inset-y-0 left-0 z-40 w-px bg-foreground will-change-transform">
      <span className="absolute top-0 -left-[5px] size-[11px] rotate-45 rounded-[2px] bg-foreground" />
    </div>
  )
}
