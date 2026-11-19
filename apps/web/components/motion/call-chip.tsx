"use client"

// Adapted from React Bits « Call Chip » (reactbits.dev): a processing chip whose background fills while the work
// runs. Rewritten for Asaru: lucide icons, theme tokens, French words, and a real `progress` fraction (an upload)
// besides the estimated fill (`expectedMs`), and a server-measured `elapsedMs` besides the live clock.

import { useEffect, useLayoutEffect, useRef, useState } from "react"
import { CheckIcon, RotateCwIcon, type LucideIcon } from "lucide-react"

import { CHIP_WORDS, clampFraction, formatElapsed, type ChipStatus } from "@/lib/call-chip"
import { cn } from "@/lib/utils"

/** Where an estimated fill waits for the real end: never claim done before it is. */
const HOLD_AT = 0.9
const SHAKE = [0, -1, 1, -0.66, 0.66, -0.33, 0]

const reduceMotion = () =>
  typeof window !== "undefined" && (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false)

type Glyph = "tool" | "check" | "retry"
const glyphOf = (s: ChipStatus): Glyph => (s === "done" ? "check" : s === "error" ? "retry" : "tool")

export function CallChip({
  icon: Icon,
  name,
  detail,
  status,
  expectedMs = 4000,
  progress,
  elapsedMs,
  startedAt,
  showTimer = true,
  onRetry,
  className,
}: {
  icon: LucideIcon
  name: string
  detail?: string
  status: ChipStatus
  /** Estimated length of the work: the fill crawls to 90 % over it, then waits for the real end. */
  expectedMs?: number
  /** A known fraction (0–1), e.g. bytes sent: replaces the estimated fill. */
  progress?: number
  /** A duration measured elsewhere (the server): replaces the live clock. */
  elapsedMs?: number
  /** When the work started (epoch ms), so a reloaded page keeps counting from the real start. */
  startedAt?: number
  showTimer?: boolean
  onRetry?: () => void
  className?: string
}) {
  const rootRef = useRef<HTMLSpanElement>(null)
  const fillRef = useRef<HTMLSpanElement>(null)
  const timerRef = useRef<HTMLSpanElement>(null)
  const [glyphs, setGlyphs] = useState<{ cur: Glyph; prev: Glyph | null }>({ cur: glyphOf(status), prev: null })
  const determinate = progress !== undefined

  // The icon rolls (old one out upward, new one in from below) when the status changes its glyph.
  if (glyphOf(status) !== glyphs.cur) setGlyphs({ cur: glyphOf(status), prev: glyphs.cur })

  // Transitions only after the first paint: a chip that mounts already done does not replay its roll.
  useEffect(() => {
    rootRef.current?.setAttribute("data-mounted", "")
  }, [])

  // Fill: estimated (crawl to HOLD_AT over expectedMs) or determinate (follow `progress`).
  useLayoutEffect(() => {
    const fill = fillRef.current
    if (!fill) return
    const set = (f: number, transition: string) => {
      fill.style.transition = transition
      fill.style.transform = `scaleX(${f})`
    }
    if (status === "idle") return set(0, "none")
    if (status === "done") return set(1, "transform 220ms cubic-bezier(0.23, 1, 0.32, 1)")
    if (status === "error") {
      const live = new DOMMatrix(getComputedStyle(fill).transform).a
      set(Number.isFinite(live) ? live : 0, "none")
      if (!reduceMotion() && rootRef.current) {
        rootRef.current.animate(
          SHAKE.map((k) => ({ transform: `translateX(${k * 5}px)` })),
          { duration: 420, easing: "cubic-bezier(0.77, 0, 0.175, 1)" }
        )
      }
      return
    }
    if (determinate) return set(clampFraction(progress), "transform 200ms ease-out")
    // running, estimated: restart from 0, then crawl.
    set(0, "none")
    void fill.getBoundingClientRect()
    set(HOLD_AT, reduceMotion() ? "none" : `transform ${expectedMs}ms linear`)
  }, [status, determinate, progress, expectedMs])

  // Clock: a measured duration, or a live one while running.
  useEffect(() => {
    const out = timerRef.current
    if (!out) return
    if (elapsedMs !== undefined) {
      out.textContent = formatElapsed(elapsedMs)
      return
    }
    if (status !== "running") {
      if (status === "idle") out.textContent = "—"
      return
    }
    const origin = startedAt ?? Date.now()
    const write = () => (out.textContent = formatElapsed(Date.now() - origin))
    write()
    const id = window.setInterval(write, reduceMotion() ? 1000 : 100)
    return () => window.clearInterval(id)
  }, [status, elapsedMs, startedAt])

  const glyphState = (g: Glyph) => (g === glyphs.cur ? "in" : g === glyphs.prev ? "out" : undefined)
  const word = CHIP_WORDS[status]
  const percent = determinate && status === "running" ? ` ${Math.round(clampFraction(progress) * 100)} %` : ""

  return (
    <span
      ref={rootRef}
      role="status"
      aria-busy={status === "running" || undefined}
      data-status={status}
      className={cn(
        "group/chip relative isolate inline-flex h-8 max-w-full items-center gap-2 overflow-hidden rounded-lg border bg-card px-3 text-[13px] leading-none whitespace-nowrap text-foreground select-none",
        "data-[status=idle]:text-muted-foreground data-[status=error]:border-destructive/40",
        className
      )}
    >
      <span
        ref={fillRef}
        aria-hidden
        className="pointer-events-none absolute inset-0 -z-10 origin-left scale-x-0 bg-primary/10 group-data-[status=done]/chip:bg-primary/12 group-data-[status=error]/chip:bg-destructive/12"
      />
      <span aria-hidden className="relative size-4 shrink-0 overflow-hidden">
        {(["tool", "check", "retry"] as const).map((g) => (
          <span
            key={g}
            data-state={glyphState(g)}
            className={cn(
              "absolute inset-0 grid translate-y-[70%] place-items-center opacity-0 blur-[2px]",
              "data-[state=in]:translate-y-0 data-[state=in]:opacity-100 data-[state=in]:blur-none",
              "data-[state=out]:-translate-y-[70%]",
              "group-data-[mounted]/chip:transition-[opacity,transform,filter] group-data-[mounted]/chip:duration-200 group-data-[mounted]/chip:ease-[cubic-bezier(0.23,1,0.32,1)]",
              "motion-reduce:translate-y-0! motion-reduce:blur-none!",
              g === "check" && "text-primary",
              g === "retry" && "text-destructive"
            )}
          >
            {g === "tool" ? (
              <Icon className="size-4" strokeWidth={1.8} />
            ) : g === "check" ? (
              <CheckIcon className="size-4" strokeWidth={2.4} />
            ) : (
              <RotateCwIcon className="size-4" strokeWidth={2} />
            )}
          </span>
        ))}
      </span>
      <span className="truncate font-medium" aria-hidden>
        {name}
      </span>
      {detail && (
        <span className="truncate text-muted-foreground" aria-hidden>
          {detail}
        </span>
      )}
      {showTimer && (
        <span
          ref={timerRef}
          aria-hidden
          className="ml-auto min-w-[7ch] pl-2 text-right font-mono text-[12px] text-muted-foreground tabular-nums"
        >
          —
        </span>
      )}
      <span className="sr-only">
        {name}
        {detail ? `, ${detail}` : ""} : {word}
        {percent}
      </span>
      {status === "error" && onRetry && (
        <button
          type="button"
          onClick={onRetry}
          aria-label={`Réessayer : ${name}`}
          className="absolute inset-0 cursor-pointer rounded-[inherit] outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        />
      )}
    </span>
  )
}
