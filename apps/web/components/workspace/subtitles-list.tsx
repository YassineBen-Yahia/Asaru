"use client"

import { useEffect, useRef, useState } from "react"
import { CaptionsOffIcon, PencilIcon, PlusIcon, Trash2Icon } from "lucide-react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { LineEditor } from "@/components/workspace/line-editor"
import type { SubtitleLine } from "@/lib/api"
import { timecode } from "@/lib/format"
import { activeSorted } from "@/lib/points"
import type { useSubtitleEdits } from "@/lib/queries"
import { cn } from "@/lib/utils"
import { useClockValue, type VideoClock } from "@/hooks/use-video-clock"
import { spanAt } from "@/lib/subtitle-span"

type Editing = { kind: "line"; index: number } | { kind: "new"; start: number; end: number }

/** The whole clip's subtitles, following the video. The text of each line can be rewritten, lines added or deleted;
 * their times are set on the timeline. */
export function SubtitlesList({
  lines,
  loading,
  enabled,
  clock,
  duration,
  selectedIndex,
  onSelectLine,
  onDelete,
  editRequest,
  edits,
}: {
  lines: SubtitleLine[]
  loading: boolean
  enabled: boolean
  clock: Pick<VideoClock, "getTime" | "subscribe">
  duration: number
  selectedIndex: number | null
  /** The user picked a line: the workspace selects it and moves the playhead there. */
  onSelectLine: (line: SubtitleLine) => void
  onDelete: (line: SubtitleLine) => void
  /** Asks the list to open a line's editor (double-click on its clip in the timeline). */
  editRequest: { index: number; nonce: number } | null
  edits: ReturnType<typeof useSubtitleEdits>
}) {
  const list = useRef<HTMLOListElement>(null)
  // Only the index of the line on screen is subscribed to: the list re-renders when it changes, not every frame.
  const activeIndex = useClockValue(clock, (t) => activeSorted(lines, t)?.index ?? -1)
  const active = lines.find((ln) => ln.index === activeIndex)
  const [editing, setEditing] = useState<Editing | null>(null)

  // A double-click on a clip of the timeline opens that line's editor here.
  const [seenRequest, setSeenRequest] = useState(editRequest)
  if (editRequest !== seenRequest) {
    setSeenRequest(editRequest)
    if (editRequest) setEditing({ kind: "line", index: editRequest.index })
  }

  useEffect(() => {
    if (!active || editing) return
    list.current?.querySelector(`[data-index="${active.index}"]`)?.scrollIntoView({ block: "nearest" })
  }, [active, editing])

  useEffect(() => {
    if (editRequest) list.current?.querySelector(`[data-index="${editRequest.index}"]`)?.scrollIntoView({ block: "nearest" })
  }, [editRequest])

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

  const busy = edits.edit.isPending || edits.add.isPending || edits.remove.isPending
  const startNewLine = () => {
    const span = spanAt(lines, clock.getTime(), duration)
    if (span) setEditing({ kind: "new", ...span })
    else toast.error("Pas de place pour une ligne ici : déplacez la tête de lecture.")
  }
  const draftBefore = editing?.kind === "new" ? lines.find((ln) => ln.start > editing.start)?.index : undefined

  const draftRow = editing?.kind === "new" && (
    <LineEditor
      initial=""
      label={`Nouvelle ligne à ${timecode(editing.start)}`}
      pending={edits.add.isPending}
      onCancel={() => setEditing(null)}
      onSave={(fr) =>
        edits.add.mutate({ fr, start: editing.start, end: editing.end }, { onSuccess: () => setEditing(null) })
      }
    />
  )

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center justify-between gap-2 border-b px-3 py-2">
        <p className="text-xs text-muted-foreground">Générés par l&apos;IA, modifiables. {lines.length} lignes.</p>
        <Button
          variant="outline"
          size="xs"
          disabled={!!editing || busy}
          onClick={startNewLine}
        >
          <PlusIcon data-icon="inline-start" />
          Ajouter une ligne
        </Button>
      </div>
      <ol ref={list} className="flex min-h-0 flex-1 flex-col overflow-y-auto p-1.5">
        {lines.map((ln) => (
          <li
            key={ln.index}
            data-index={ln.index}
            // A long film has thousands of lines: the browser skips the layout of the ones out of view.
            className="group relative [contain-intrinsic-size:auto_3.5rem] [content-visibility:auto]"
          >
            {draftBefore === ln.index && <div className="pb-1.5">{draftRow}</div>}
            {editing?.kind === "line" && editing.index === ln.index ? (
              <LineEditor
                initial={ln.fr}
                label={`Ligne de ${timecode(ln.start)}`}
                pending={edits.edit.isPending}
                onCancel={() => setEditing(null)}
                onSave={(fr) =>
                  fr === ln.fr
                    ? setEditing(null)
                    : edits.edit.mutate({ index: ln.index, fr }, { onSuccess: () => setEditing(null) })
                }
              />
            ) : (
              <>
                <button
                  type="button"
                  onClick={() => onSelectLine(ln)}
                  aria-current={ln === active ? "true" : undefined}
                  aria-pressed={ln.index === selectedIndex}
                  className={cn(
                    "flex w-full gap-3 rounded-md px-2.5 py-2 pr-16 text-left outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring",
                    ln === active && "bg-accent",
                    ln.index === selectedIndex && "ring-2 ring-ring"
                  )}
                >
                  <span className="tabular w-10 shrink-0 pt-px text-xs text-muted-foreground">{timecode(ln.start)}</span>
                  <span className="flex min-w-0 flex-col gap-1">
                    <span className="text-sm whitespace-pre-line">{ln.fr}</span>
                    {ln.darija && (
                      <span lang="ar" dir="rtl" className="text-xs text-muted-foreground">
                        {ln.darija}
                      </span>
                    )}
                    {ln.nature === "humain" && (
                      <span className="text-[11px] text-muted-foreground">Écrit par vous</span>
                    )}
                  </span>
                </button>
                <div className="absolute top-1.5 right-1.5 flex gap-0.5 opacity-0 transition-opacity group-focus-within:opacity-100 group-hover:opacity-100 [@media(hover:none)]:opacity-100">
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    aria-label={`Modifier la ligne de ${timecode(ln.start)}`}
                    disabled={!!editing || busy}
                    onClick={() => setEditing({ kind: "line", index: ln.index })}
                  >
                    <PencilIcon />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    aria-label={`Supprimer la ligne de ${timecode(ln.start)}`}
                    disabled={!!editing || busy}
                    onClick={() => onDelete(ln)}
                  >
                    <Trash2Icon />
                  </Button>
                </div>
              </>
            )}
          </li>
        ))}
        {editing?.kind === "new" && draftBefore === undefined && <li>{draftRow}</li>}
      </ol>
    </div>
  )
}
