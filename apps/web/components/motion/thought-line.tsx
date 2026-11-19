"use client"

// Adapted from React Bits « Thought Line » (reactbits.dev): a one-line status that breathes while work runs, then
// settles into its result. Rewritten for Asaru with CSS animations (no `motion` dependency), the brand mark as glyph,
// French text, and a trace (the steps) that can be folded.

import { useEffect, useRef, useState } from "react"
import { ChevronDownIcon } from "lucide-react"

import { LogoMark } from "@/components/brand/logo"
import { formatElapsed } from "@/lib/call-chip"
import { cn } from "@/lib/utils"

export function ThoughtLine({
  label,
  doneLabel,
  working,
  failed = false,
  startedAt,
  children,
  className,
}: {
  label: string
  doneLabel: string
  working: boolean
  failed?: boolean
  /** When the work started (epoch ms): the clock counts from there, so a reload does not reset it. */
  startedAt?: number
  /** The trace (e.g. the analysis steps), shown under the line and foldable once the work is over. */
  children?: React.ReactNode
  className?: string
}) {
  const [open, setOpen] = useState(true)
  const timerRef = useRef<HTMLSpanElement>(null)

  // Live clock while working; the last value stays when the work ends.
  useEffect(() => {
    if (!working) return
    const out = timerRef.current
    const origin = startedAt ?? Date.now()
    const write = () => {
      if (out) out.textContent = formatElapsed(Date.now() - origin)
    }
    write()
    const id = window.setInterval(write, 100)
    return () => window.clearInterval(id)
  }, [working, startedAt])

  const text = working ? label : doneLabel
  const foldable = !!children && !working

  return (
    <div className={cn("flex flex-col gap-4", className)} data-working={working ? "" : undefined}>
      <button
        type="button"
        disabled={!foldable}
        aria-expanded={foldable ? open : undefined}
        onClick={() => setOpen((v) => !v)}
        className="group/line flex w-fit items-center gap-2.5 rounded-md text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50 disabled:cursor-default"
      >
        <LogoMark
          className={cn(
            "h-5 shrink-0",
            working && "animate-[thought-breathe_1.6s_cubic-bezier(0.77,0,0.175,1)_infinite] motion-reduce:animate-none",
            failed && "grayscale"
          )}
        />
        <span
          key={text}
          className={cn(
            "text-xl font-semibold tracking-tight motion-reduce:animate-none",
            working
              ? "animate-[thought-shimmer_1.8s_linear_infinite] bg-[linear-gradient(100deg,color-mix(in_oklch,var(--foreground)_45%,transparent)_30%,var(--foreground)_50%,color-mix(in_oklch,var(--foreground)_45%,transparent)_70%)] bg-size-[250%_100%] bg-clip-text text-transparent motion-reduce:bg-none motion-reduce:text-foreground"
              : "animate-[thought-settle_350ms_cubic-bezier(0.23,1,0.32,1)]"
          )}
        >
          {text}
        </span>
        <span
          ref={timerRef}
          aria-hidden
          className={cn("font-mono text-sm text-muted-foreground tabular-nums", !working && "opacity-70")}
        />
        {foldable && (
          <ChevronDownIcon
            aria-hidden
            className="size-4 text-muted-foreground transition-transform duration-200 group-aria-expanded/line:rotate-180"
          />
        )}
      </button>
      <span className="sr-only" role="status">
        {text}
      </span>
      {children && (
        <div
          className="grid transition-[grid-template-rows] duration-300 ease-[cubic-bezier(0.23,1,0.32,1)]"
          style={{ gridTemplateRows: open || working ? "1fr" : "0fr" }}
        >
          <div className="min-h-0 overflow-hidden">{children}</div>
        </div>
      )}
    </div>
  )
}
