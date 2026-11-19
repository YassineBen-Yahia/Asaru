"use client"

import { useState } from "react"
import { fr } from "react-day-picker/locale"
import { CalendarIcon, XIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Calendar } from "@/components/ui/calendar"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { addMonths, fromDay, toDay, todayDay } from "@/lib/day"
import { publicationDay } from "@/lib/format"
import { cn } from "@/lib/utils"

export interface DatePreset {
  label: string
  /** Months from today. */
  months: number
}

/**
 * A French date field: a button that reads « 18 novembre 2026 » and opens a calendar. The value is the API's
 * "YYYY-MM-DD"; days outside `min`/`max` (same format) cannot be picked. Month and year menus reach far dates fast.
 */
export function DatePicker({
  id,
  value,
  onChange,
  min,
  max,
  presets,
  placeholder = "Choisir une date",
  disabled,
  clearable = false,
  className,
  "aria-invalid": invalid,
}: {
  id?: string
  value: string
  onChange: (day: string) => void
  min?: string
  max?: string
  presets?: DatePreset[]
  placeholder?: string
  disabled?: boolean
  clearable?: boolean
  className?: string
  "aria-invalid"?: boolean
}) {
  const [open, setOpen] = useState(false)
  const selected = fromDay(value)
  const lower = min ? fromDay(min) : undefined
  const upper = max ? fromDay(max) : undefined
  const thisYear = new Date().getFullYear()
  const allowed = (day: string) => (!min || day >= min) && (!max || day <= max)

  function pick(day: string) {
    onChange(day)
    setOpen(false)
  }

  return (
    <div className={cn("flex items-center gap-1", className)}>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button
            id={id}
            type="button"
            variant="outline"
            disabled={disabled}
            aria-invalid={invalid || undefined}
            aria-haspopup="dialog"
            className={cn("min-w-52 justify-start font-normal", !selected && "text-muted-foreground")}
          >
            <CalendarIcon data-icon="inline-start" />
            {selected ? publicationDay(value) : placeholder}
          </Button>
        </PopoverTrigger>
        <PopoverContent className="w-auto p-0" align="start">
          <Calendar
            mode="single"
            locale={fr}
            weekStartsOn={1}
            captionLayout="dropdown"
            selected={selected}
            defaultMonth={selected ?? lower ?? upper}
            startMonth={lower ?? new Date(thisYear - 5, 0)}
            endMonth={upper ?? new Date(thisYear + 5, 11)}
            disabled={[...(lower ? [{ before: lower }] : []), ...(upper ? [{ after: upper }] : [])]}
            onSelect={(d) => d && pick(toDay(d))}
            className="[--cell-size:--spacing(9)]"
            autoFocus
          />
          {presets && presets.length > 0 && (
            <div className="flex flex-wrap gap-1.5 border-t p-2">
              {presets.map((p) => {
                const day = addMonths(todayDay(), p.months)
                return (
                  <Button
                    key={p.label}
                    type="button"
                    size="xs"
                    variant="secondary"
                    disabled={!allowed(day)}
                    onClick={() => pick(day)}
                  >
                    {p.label}
                  </Button>
                )
              })}
            </div>
          )}
        </PopoverContent>
      </Popover>
      {clearable && selected && !disabled && (
        <Button type="button" variant="ghost" size="icon-sm" aria-label="Effacer la date" onClick={() => onChange("")}>
          <XIcon />
        </Button>
      )}
    </div>
  )
}
