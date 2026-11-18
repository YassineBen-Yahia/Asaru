"use client"

import { useState } from "react"

import { Field, FieldError, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { keepTypedOnBlur, parseSeconds, rangeError } from "@/lib/points"

/**
 * Start and end of a sound, in seconds. What is typed stays as typed until the field loses focus; every valid
 * pair is sent to `onChange` at once, so the draft on the timeline follows.
 */
export function RangeFields({
  start,
  end,
  duration,
  onChange,
  disabled,
}: {
  start: number
  end: number
  duration: number
  onChange: (range: { start: number; end: number }) => void
  disabled?: boolean
}) {
  const [typed, setTyped] = useState<{ start: string; end: string } | null>(
    null
  )
  const shown = typed ?? { start: String(start), end: String(end) }
  const error = typed
    ? rangeError(parseSeconds(typed.start), parseSeconds(typed.end), duration)
    : null

  function edit(field: "start" | "end", value: string) {
    const next = { ...shown, [field]: value }
    setTyped(next)
    const [s, e] = [parseSeconds(next.start), parseSeconds(next.end)]
    if (rangeError(s, e, duration) === null) onChange({ start: s, end: e })
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="grid grid-cols-2 gap-3">
        {(["start", "end"] as const).map((field) => (
          <Field key={field} data-invalid={!!error || undefined}>
            <FieldLabel htmlFor={`range-${field}`}>
              {field === "start" ? "Début (s)" : "Fin (s)"}
            </FieldLabel>
            <Input
              id={`range-${field}`}
              type="number"
              inputMode="decimal"
              step={0.1}
              min={0}
              value={shown[field]}
              disabled={disabled}
              aria-invalid={!!error || undefined}
              onChange={(e) => edit(field, e.target.value)}
              // Keep what was typed while the pair is not placeable yet, so the new start and the new end can
              // be typed in either order.
              onBlur={() =>
                typed &&
                !keepTypedOnBlur(typed.start, typed.end, duration) &&
                setTyped(null)
              }
              className="tabular"
            />
          </Field>
        ))}
      </div>
      {error && <FieldError>{error}</FieldError>}
    </div>
  )
}
