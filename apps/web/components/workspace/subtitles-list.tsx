"use client"

import { useEffect, useRef, useState } from "react"
import { CaptionsOffIcon, CircleAlertIcon, PencilIcon, PlusIcon, Trash2Icon } from "lucide-react"

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import type { SubtitleLine } from "@/lib/api"
import { timecode } from "@/lib/format"
import { activeAt } from "@/lib/points"
import type { useSubtitleEdits } from "@/lib/queries"
import { cn } from "@/lib/utils"

// Same limits as the generator (settings.yaml → subtitles); the API is the one that enforces them.
const MAX_LINES = 2
const MAX_CHARS = 42
const NEW_LINE_S = 2

const clean = (text: string) =>
  text
    .split("\n")
    .map((r) => r.trim().replace(/\s+/g, " "))
    .filter(Boolean)

/** What is wrong with a subtitle text, in French, or null. */
function problem(text: string): string | null {
  const rows = clean(text)
  if (rows.length === 0) return "Écrivez le sous-titre, ou supprimez la ligne."
  if (rows.length > MAX_LINES) return `Un sous-titre tient sur ${MAX_LINES} lignes au plus.`
  if (rows.some((r) => r.length > MAX_CHARS)) return `Chaque ligne doit faire ${MAX_CHARS} caractères au plus.`
  return null
}

/** Where a new line goes: at the playhead (after the line it is on), up to 2 s, without running into the next one. */
function newSpan(lines: SubtitleLine[], t: number, duration: number) {
  const here = activeAt(lines, t)[0]
  const start = here ? here.end : t
  const next = lines.find((ln) => ln.start > start)
  let end = Math.min(start + NEW_LINE_S, next ? next.start : Infinity, duration || Infinity)
  if (end - start < 0.5) end = start + 0.5
  return { start, end }
}

type Editing = { kind: "line"; index: number } | { kind: "new"; start: number; end: number }

/** The whole clip's subtitles, following the video. The text of each line can be rewritten, lines added or deleted
 * (their times are not editable yet). */
export function SubtitlesList({
  lines,
  loading,
  enabled,
  time,
  duration,
  onSeek,
  edits,
}: {
  lines: SubtitleLine[]
  loading: boolean
  enabled: boolean
  time: number
  duration: number
  onSeek: (t: number) => void
  edits: ReturnType<typeof useSubtitleEdits>
}) {
  const list = useRef<HTMLOListElement>(null)
  const active = activeAt(lines, time)[0]
  const [editing, setEditing] = useState<Editing | null>(null)
  const [toDelete, setToDelete] = useState<SubtitleLine | null>(null)

  useEffect(() => {
    if (!active || editing) return
    list.current?.querySelector(`[data-index="${active.index}"]`)?.scrollIntoView({ block: "nearest" })
  }, [active, editing])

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
          onClick={() => setEditing({ kind: "new", ...newSpan(lines, time, duration) })}
        >
          <PlusIcon data-icon="inline-start" />
          Ajouter une ligne
        </Button>
      </div>
      <ol ref={list} className="flex min-h-0 flex-1 flex-col overflow-y-auto p-1.5">
        {lines.map((ln) => (
          <li key={ln.index} data-index={ln.index} className="group relative">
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
                  onClick={() => onSeek(ln.start)}
                  aria-current={ln === active ? "true" : undefined}
                  className={cn(
                    "flex w-full gap-3 rounded-md px-2.5 py-2 pr-16 text-left outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring",
                    ln === active && "bg-accent"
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
                    {ln.verification_required && (
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-700 dark:text-amber-400">
                        <CircleAlertIcon className="size-3" aria-hidden="true" />
                        À vérifier : confiance ASR moyenne
                      </span>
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
                    onClick={() => setToDelete(ln)}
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

      <AlertDialog open={!!toDelete} onOpenChange={(open) => !open && setToDelete(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Supprimer cette ligne ?</AlertDialogTitle>
            <AlertDialogDescription className="whitespace-pre-line">« {toDelete?.fr} »</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Annuler</AlertDialogCancel>
            <AlertDialogAction onClick={() => toDelete && edits.remove.mutate(toDelete.index)}>
              Supprimer
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

function LineEditor({
  initial,
  label,
  pending,
  onSave,
  onCancel,
}: {
  initial: string
  label: string
  pending: boolean
  onSave: (text: string) => void
  onCancel: () => void
}) {
  const [text, setText] = useState(initial)
  const error = problem(text)
  // An empty box is the starting point of a new line: not worth an error before the user typed anything.
  const shownError = text.trim() === "" && initial === "" ? null : error

  function submit() {
    if (error || pending) return
    onSave(clean(text).join("\n"))
  }

  return (
    <form
      className="flex flex-col gap-2 rounded-md border bg-card p-2.5"
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <Textarea
        autoFocus
        rows={2}
        value={text}
        aria-label={label}
        aria-invalid={!!shownError || undefined}
        placeholder="Texte du sous-titre"
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Escape") onCancel()
          if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) submit()
        }}
      />
      <p className={cn("text-xs", shownError ? "text-destructive" : "text-muted-foreground")}>
        {shownError ?? `${label}. ${MAX_LINES} lignes de ${MAX_CHARS} caractères au plus. Les horaires ne changent pas.`}
      </p>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" size="sm" onClick={onCancel}>
          Annuler
        </Button>
        <Button type="submit" size="sm" disabled={!!error || pending}>
          {pending && <Spinner data-icon="inline-start" />}
          Enregistrer
        </Button>
      </div>
    </form>
  )
}
