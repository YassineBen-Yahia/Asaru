"use client"

import { memo } from "react"

import { timecode } from "@/lib/format"
import { rulerTicks, tickStep } from "@/lib/timeline-view"

/** A label needs about this much room after its tick; one that would spill past the end is left out (it would make
 * the whole timeline overflow). */
const LABEL_ROOM_PX = 48

/** The time scale: ticks and labels for the rendered window only, finer as the user zooms in. */
export const RulerTicks = memo(function RulerTicks({
  pps,
  duration,
  from,
  to,
}: {
  pps: number
  duration: number
  /** Rendered window, in track pixels. */
  from: number
  to: number
}) {
  const precise = tickStep(pps) < 1
  const ticks = rulerTicks(from / pps, to / pps, pps, duration)
  return (
    <>
      {ticks.map(({ time, major }) => (
        <span
          key={time}
          aria-hidden
          className={
            major
              ? "tabular absolute top-0 flex h-full items-end pb-1 pl-1 text-[11px] text-muted-foreground before:absolute before:top-0 before:left-0 before:h-full before:w-px before:bg-muted-foreground/40"
              : "absolute bottom-0 h-1.5 w-px bg-border"
          }
          style={{ left: time * pps }}
        >
          {major && time * pps + LABEL_ROOM_PX <= duration * pps && timecode(time, precise)}
        </span>
      ))}
    </>
  )
})
