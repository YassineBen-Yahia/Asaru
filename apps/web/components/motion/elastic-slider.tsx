"use client"

// Adapted from React Bits « Elastic Slider » (reactbits.dev): a slider that thickens under the cursor and stretches
// like rubber when pulled past either end, then springs back. Rewritten for Asaru: controlled only, theme tokens,
// no icons or value labels inside (the caller places them), French accessible text.

import { useEffect, useLayoutEffect, useRef, type KeyboardEvent, type PointerEvent } from "react"

import { cn } from "@/lib/utils"

const TAU = Math.PI * 2
const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v))
/** Pull past an end: the further you go, the less it gives. */
const rubber = (distance: number, limit: number) => 2 * (1 / (1 + Math.exp(-distance / limit)) - 0.5) * limit
const reduced = () =>
  typeof window !== "undefined" && (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false)

interface Motion {
  p: number // shown fill (0–1), springs toward `target`
  vp: number
  target: number
  s: number // stretch in px past an end
  vs: number
  side: number // 1 = end, -1 = start
  held: boolean
  a: number // hover/drag activity (0–1): the track thickens with it
  va: number
  goal: number
  dragging: boolean
  hovered: boolean
  focused: boolean
  raf: number
  last: number
  length: number
}

export function ElasticSlider({
  value,
  min = 0,
  max = 1,
  step = 0,
  onChange,
  onChangeEnd,
  ariaLabel,
  valueText,
  disabled = false,
  thickness = 4,
  activeThickness = 8,
  maxStretch = 18,
  className,
}: {
  value: number
  min?: number
  max?: number
  /** 0 = continuous. */
  step?: number
  onChange: (value: number) => void
  onChangeEnd?: (value: number) => void
  ariaLabel: string
  valueText?: (value: number) => string
  disabled?: boolean
  thickness?: number
  activeThickness?: number
  maxStretch?: number
  className?: string
}) {
  const hitRef = useRef<HTMLDivElement>(null)
  const trackRef = useRef<HTMLDivElement>(null)
  const rangeRef = useRef<HTMLDivElement>(null)
  const span = max - min || 1
  const current = clamp(value, min, max)
  const m = useRef<Motion>({
    p: (current - min) / span,
    vp: 0,
    target: (current - min) / span,
    s: 0,
    vs: 0,
    side: 1,
    held: false,
    a: 0,
    va: 0,
    goal: 0,
    dragging: false,
    hovered: false,
    focused: false,
    raf: 0,
    last: 0,
    length: 0,
  })
  const props = useRef({ min, max, span, step, thickness, activeThickness, maxStretch, onChange, onChangeEnd, current })
  useLayoutEffect(() => {
    // While a pointer holds the slider, the value being dragged is the truth: a render still carrying an earlier
    // value must not put it back before the release reads it.
    const held = m.current.dragging ? props.current.current : current
    props.current = { min, max, span, step, thickness, activeThickness, maxStretch, onChange, onChangeEnd, current: held }
  })

  const snap = (raw: number) => {
    const { min, max, step } = props.current
    let v = clamp(raw, min, max)
    if (step > 0) v = clamp(min + Math.round((v - min) / step) * step, min, max)
    return Number(v.toFixed(6))
  }

  const paint = () => {
    const s = m.current
    const { thickness, activeThickness } = props.current
    const track = trackRef.current
    const range = rangeRef.current
    if (!track || !range) return
    const thick = thickness + (activeThickness - thickness) * s.a
    track.style.height = `${thick.toFixed(2)}px`
    const length = Math.max(1, s.length)
    const along = 1 + s.s / length
    const across = 1 - 0.22 * clamp(s.s / Math.max(1, props.current.maxStretch), -1, 1)
    track.style.transformOrigin = s.side > 0 ? "0% 50%" : "100% 50%"
    track.style.transform = `scale(${along.toFixed(4)}, ${across.toFixed(4)})`
    const p = clamp(s.p, 0, 1)
    range.style.clipPath = `inset(0 ${((1 - p) * 100).toFixed(3)}% 0 0 round ${(thick / 2).toFixed(2)}px)`
  }

  const frame = (now: number) => {
    const s = m.current
    s.raf = 0
    const elapsed = clamp((now - s.last) / 1000, 0, 1 / 20)
    s.last = now
    if (reduced()) {
      s.p = s.target
      s.vp = 0
      if (!s.held) s.s = s.vs = 0
      s.a = s.goal
      s.va = 0
    } else {
      const steps = Math.max(1, Math.ceil(elapsed / (1 / 240)))
      const dt = elapsed / steps
      const fillOmega = TAU / (s.dragging ? 0.09 : 0.3)
      const fillZeta = s.dragging ? 1 : 0.86
      const stretchOmega = TAU / 0.42
      const activeOmega = TAU / 0.32
      for (let i = 0; i < steps; i++) {
        s.vp += (-fillOmega * fillOmega * (s.p - s.target) - 2 * fillZeta * fillOmega * s.vp) * dt
        s.p += s.vp * dt
        if (!s.held) {
          s.vs += (-stretchOmega * stretchOmega * s.s - 2 * 0.55 * stretchOmega * s.vs) * dt
          s.s += s.vs * dt
        }
        s.va += (-activeOmega * activeOmega * (s.a - s.goal) - 2 * 0.9 * activeOmega * s.va) * dt
        s.a += s.va * dt
      }
    }
    const settled =
      Math.abs(s.p - s.target) < 0.0004 &&
      Math.abs(s.vp) < 0.002 &&
      (s.held || (Math.abs(s.s) < 0.05 && Math.abs(s.vs) < 0.5)) &&
      Math.abs(s.a - s.goal) < 0.002 &&
      Math.abs(s.va) < 0.005
    if (settled) {
      s.p = s.target
      s.vp = 0
      s.a = s.goal
      s.va = 0
      if (!s.held) s.s = s.vs = 0
    }
    paint()
    if (!settled || s.dragging) s.raf = requestAnimationFrame(frame)
  }

  const kick = () => {
    const s = m.current
    if (s.raf) return
    s.last = performance.now()
    s.raf = requestAnimationFrame(frame)
  }

  const refreshGoal = () => {
    const s = m.current
    s.goal = s.hovered || s.dragging || s.focused ? 1 : 0
    kick()
  }

  const commit = (next: number) => {
    const { min, span } = props.current
    m.current.target = (next - min) / span
    kick()
    if (next !== props.current.current) {
      props.current.current = next
      props.current.onChange(next)
    }
  }

  /** A nudge against an end that cannot move: a small elastic bump says so. */
  const bump = (side: number) => {
    const s = m.current
    if (s.held || Math.abs(s.s) > 2) return
    s.side = side
    s.vs = props.current.maxStretch * 5.5
    kick()
  }

  // An outside change (another control, playback) moves the fill too.
  useLayoutEffect(() => {
    const s = m.current
    if (!s.dragging) s.target = (current - min) / span
    kick()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current, min, span])

  useLayoutEffect(() => {
    const hit = hitRef.current
    if (!hit) return
    const measure = () => {
      m.current.length = hit.clientWidth
      paint()
    }
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(hit)
    return () => ro.disconnect()
  }, [])

  useEffect(() => {
    const s = m.current
    return () => {
      // A cancelled frame must not leave its id behind: `kick` would think the loop still runs (React remounts in dev).
      cancelAnimationFrame(s.raf)
      s.raf = 0
    }
  }, [])

  const along = (e: PointerEvent<HTMLDivElement>) => {
    const rect = hitRef.current?.getBoundingClientRect()
    return rect ? e.clientX - rect.left : 0
  }

  const follow = (e: PointerEvent<HTMLDivElement>) => {
    const s = m.current
    const { min, span, maxStretch } = props.current
    const length = Math.max(1, s.length)
    const fraction = along(e) / length
    const over = fraction < 0 ? -fraction * length : fraction > 1 ? (fraction - 1) * length : 0
    if (over > 0 && maxStretch > 0) {
      s.held = true
      s.side = fraction < 0 ? -1 : 1
      s.s = rubber(over, maxStretch)
      s.vs = 0
    } else {
      s.held = false
    }
    commit(snap(min + clamp(fraction, 0, 1) * span))
  }

  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    if (disabled || e.button !== 0) return
    e.currentTarget.setPointerCapture(e.pointerId)
    m.current.dragging = true
    refreshGoal()
    follow(e)
  }

  const release = () => {
    const s = m.current
    if (!s.dragging) return
    s.dragging = false
    s.held = false
    refreshGoal()
    props.current.onChangeEnd?.(props.current.current)
  }

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (disabled) return
    const { min, max, span, step } = props.current
    const unit = step || span / 100
    const large = Math.max(unit, span / 10)
    const now = props.current.current
    const keys: Record<string, number> = {
      ArrowRight: now + unit,
      ArrowUp: now + unit,
      ArrowLeft: now - unit,
      ArrowDown: now - unit,
      PageUp: now + large,
      PageDown: now - large,
      Home: min,
      End: max,
    }
    if (!(e.key in keys)) return
    e.preventDefault()
    const wanted = keys[e.key]
    const next = snap(wanted)
    if (next === now) {
      if (wanted !== now) bump(wanted > now ? 1 : -1)
      return
    }
    commit(next)
    props.current.onChangeEnd?.(next)
  }

  return (
    <div
      ref={hitRef}
      role="slider"
      tabIndex={disabled ? -1 : 0}
      aria-label={ariaLabel}
      aria-valuemin={min}
      aria-valuemax={max}
      aria-valuenow={current}
      aria-valuetext={valueText?.(current)}
      aria-disabled={disabled || undefined}
      data-disabled={disabled ? "" : undefined}
      onPointerEnter={() => {
        m.current.hovered = true
        refreshGoal()
      }}
      onPointerLeave={() => {
        m.current.hovered = false
        refreshGoal()
      }}
      onPointerDown={onPointerDown}
      onPointerMove={(e) => m.current.dragging && follow(e)}
      onPointerUp={release}
      onPointerCancel={release}
      onLostPointerCapture={release}
      onKeyDown={onKeyDown}
      onFocus={(e) => {
        m.current.focused = e.currentTarget.matches(":focus-visible")
        refreshGoal()
      }}
      onBlur={() => {
        m.current.focused = false
        refreshGoal()
      }}
      className={cn(
        "group/slider relative flex h-6 min-w-0 flex-1 cursor-grab touch-none items-center rounded-full outline-none select-none active:cursor-grabbing",
        "focus-visible:ring-3 focus-visible:ring-ring/50 data-[disabled]:pointer-events-none data-[disabled]:opacity-45",
        className
      )}
    >
      <div
        ref={trackRef}
        className="relative w-full overflow-hidden rounded-full bg-foreground/15 will-change-transform"
        style={{ height: thickness }}
      >
        {/* painted by the animation loop (clip-path), never by React, so a re-render cannot snap it */}
        <div ref={rangeRef} className="absolute inset-0 bg-primary [clip-path:inset(0_100%_0_0)]" />
      </div>
    </div>
  )
}
