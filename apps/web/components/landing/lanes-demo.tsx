"use client"

import { useEffect, useRef } from "react"

import { timecode } from "@/lib/format"
import { cn } from "@/lib/utils"

const CLIP_SECONDS = 96

interface DemoClip {
  start: number
  end: number
  label: string
  /** shown in the readout while the playhead is inside */
  detail?: string
}

const LANES: { name: string; tone: "line" | "son" | "sens"; clips: DemoClip[] }[] = [
  {
    name: "Sous-titres",
    tone: "line",
    clips: [
      { start: 3, end: 12, label: "Tu es rentré tard hier ?" },
      { start: 14, end: 24, label: "Le marché fermait." },
      { start: 30, end: 41, label: "Merci pour ton travail." },
      { start: 58, end: 70, label: "On ira ensemble demain." },
      { start: 74, end: 88, label: "Après la prière." },
    ],
  },
  {
    name: "Son",
    tone: "son",
    clips: [
      { start: 10, end: 34, label: "Ambiance des marchés", detail: "[Brouhaha du marché]" },
      { start: 62, end: 90, label: "Adhan à Tunis", detail: "[Appel à la prière au loin]" },
    ],
  },
  {
    name: "Sens",
    tone: "sens",
    clips: [{ start: 30, end: 41, label: "Ya3tik essaha", detail: "« Que Dieu te donne la santé » : merci pour l'effort fourni." }],
  },
]

const TONE = {
  line: "bg-foreground/[0.07] text-foreground/80 ring-foreground/10 data-[on]:bg-foreground/15 data-[on]:text-foreground",
  son: "bg-son-soft text-son ring-son/25 data-[on]:bg-son data-[on]:text-[var(--background)]",
  sens: "bg-sens-soft text-sens ring-sens/25 data-[on]:bg-sens data-[on]:text-[var(--background)]",
}

/**
 * The editor's three lanes, with a playhead that advances as the page scrolls past: what the viewer abroad gets at
 * each moment is spelled out under the lanes. No React render per frame: the scroll handler writes to the DOM.
 */
export function LanesDemo() {
  const root = useRef<HTMLDivElement>(null)
  const head = useRef<HTMLDivElement>(null)
  const readout = useRef<HTMLSpanElement>(null)
  const now = useRef<HTMLSpanElement>(null)

  useEffect(() => {
    const el = root.current
    if (!el) return
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false
    const clips = Array.from(el.querySelectorAll<HTMLElement>("[data-start]"))
    let raf = 0

    const place = (progress: number) => {
      const t = progress * CLIP_SECONDS
      if (head.current) head.current.style.left = `${progress * 100}%`
      if (readout.current) readout.current.textContent = timecode(t)
      const live: string[] = []
      for (const c of clips) {
        const on = t >= Number(c.dataset.start) && t <= Number(c.dataset.end)
        c.toggleAttribute("data-on", on)
        if (on && c.dataset.detail) live.push(c.dataset.detail)
      }
      if (now.current) now.current.textContent = live.join("  ·  ") || "Le film, tel quel."
    }

    if (reduce) {
      place(0.36)
      return
    }
    const update = () => {
      raf = 0
      const r = el.getBoundingClientRect()
      const vh = window.innerHeight
      // 0 when the demo enters at the bottom of the screen, 1 when it leaves at the top
      const progress = Math.min(1, Math.max(0, (vh - r.top) / (vh + r.height)))
      place(0.04 + progress * 0.92)
    }
    const onScroll = () => {
      if (!raf) raf = requestAnimationFrame(update)
    }
    update()
    window.addEventListener("scroll", onScroll, { passive: true })
    window.addEventListener("resize", onScroll)
    return () => {
      cancelAnimationFrame(raf)
      window.removeEventListener("scroll", onScroll)
      window.removeEventListener("resize", onScroll)
    }
  }, [])

  return (
    <div ref={root} className="flex flex-col gap-4" aria-label="Exemple : les trois pistes de l'éditeur" role="img">
      <div className="relative flex flex-col gap-2">
        {LANES.map((lane) => (
          <div key={lane.name} className="grid grid-cols-[5.5rem_1fr] items-center gap-3">
            <span className="text-xs text-muted-foreground">{lane.name}</span>
            <div className="relative h-9 rounded-md bg-muted/60">
              {lane.clips.map((c) => (
                <span
                  key={c.start}
                  data-start={c.start}
                  data-end={c.end}
                  data-detail={c.detail ?? c.label}
                  className={cn(
                    "absolute inset-y-1 flex items-center overflow-hidden rounded-[5px] px-2 text-[11px] font-medium whitespace-nowrap ring-1 transition-colors duration-200 ring-inset",
                    TONE[lane.tone]
                  )}
                  style={{ left: `${(c.start / CLIP_SECONDS) * 100}%`, width: `${((c.end - c.start) / CLIP_SECONDS) * 100}%` }}
                >
                  <span className={cn("truncate", lane.tone === "line" && "max-md:hidden")}>{c.label}</span>
                </span>
              ))}
            </div>
          </div>
        ))}
        <div className="pointer-events-none absolute inset-y-[-6px] right-0 left-[calc(5.5rem+0.75rem)]">
          <div ref={head} className="absolute inset-y-0 w-0.5 -translate-x-1/2 rounded-full bg-primary" style={{ left: "36%" }}>
            <span className="absolute -top-1.5 left-1/2 size-2.5 -translate-x-1/2 rotate-45 rounded-[2px] bg-primary" />
          </div>
        </div>
      </div>
      <p className="grid grid-cols-[5.5rem_1fr] items-baseline gap-3 text-sm">
        <span ref={readout} className="font-mono text-xs text-muted-foreground tabular-nums">
          00:34
        </span>
        <span ref={now} className="text-foreground">
          Le film, tel quel.
        </span>
      </p>
    </div>
  )
}
