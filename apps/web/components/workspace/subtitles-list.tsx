"use client"

import { useEffect, useRef } from "react"
import { CaptionsOffIcon } from "lucide-react"

import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import type { SubtitleLine } from "@/lib/api"
import { timecode } from "@/lib/format"
import { activeAt } from "@/lib/points"
import { cn } from "@/lib/utils"

/** The whole clip's subtitles, following the video. Read-only for now. */
export function SubtitlesList({
  lines,
  loading,
  enabled,
  time,
  onSeek,
}: {
  lines: SubtitleLine[]
  loading: boolean
  enabled: boolean
  time: number
  onSeek: (t: number) => void
}) {
  const list = useRef<HTMLOListElement>(null)
  const active = activeAt(lines, time)[0]

  useEffect(() => {
    if (!active) return
    list.current?.querySelector(`[data-index="${active.index}"]`)?.scrollIntoView({ block: "nearest" })
  }, [active])

  if (!enabled) {
    return (
      <Empty className="flex-1 border-0">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <CaptionsOffIcon />
          </EmptyMedia>
          <EmptyTitle>Pas de sous-titres</EmptyTitle>
          <EmptyDescription>L&apos;analyse Sous-titres n&apos;a pas été choisie pour ce projet.</EmptyDescription>
        </EmptyHeader>
      </Empty>
    )
  }

  if (loading) {
    return (
      <div className="flex flex-col gap-2 p-3">
        {Array.from({ length: 6 }, (_, i) => (
          <Skeleton key={i} className="h-12" />
        ))}
      </div>
    )
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <p className="border-b px-3 py-2 text-xs text-muted-foreground">
        Générés par l&apos;IA, en lecture seule pour l&apos;instant. {lines.length} lignes.
      </p>
      <ol ref={list} className="flex min-h-0 flex-1 flex-col overflow-y-auto p-1.5">
        {lines.map((ln) => (
          <li key={ln.index} data-index={ln.index}>
            <button
              type="button"
              onClick={() => onSeek(ln.start)}
              aria-current={ln === active ? "true" : undefined}
              className={cn(
                "flex w-full gap-3 rounded-md px-2.5 py-2 text-left outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring",
                ln === active && "bg-accent"
              )}
            >
              <span className="tabular w-10 shrink-0 pt-px text-xs text-muted-foreground">{timecode(ln.start)}</span>
              <span className="flex min-w-0 flex-col gap-1">
                <span className="text-sm whitespace-pre-line">{ln.fr}</span>
                <span lang="ar" dir="rtl" className="text-xs text-muted-foreground">
                  {ln.darija}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ol>
    </div>
  )
}
