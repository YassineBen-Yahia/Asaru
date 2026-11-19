"use client"

import { useMemo, useState } from "react"
import { PlayIcon } from "lucide-react"

import { PointTypeTag } from "@/components/points/point-badges"
import { AiMomentNotice } from "@/components/workspace/ai-moment-notice"
import { RangeFields } from "@/components/workspace/range-fields"
import { Button } from "@/components/ui/button"
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { aiMomentAt } from "@/lib/ai-moments"
import type { ManualNoteIn, Point } from "@/lib/api"
import { timecode } from "@/lib/format"
import { NOTE_SHORT_MAX } from "@/lib/labels"
import { rangeError } from "@/lib/points"
import { cn } from "@/lib/utils"

const TERM_MAX = 80
const LONG_MAX = 1000

/**
 * A cultural note the user writes by hand: the range comes from a drag on the Sens lane or from the playhead, the
 * words from the user. « Ajouter la note » is the decision: the note is created already placed, signed by its author.
 */
export function NewNotePanel({
  draft,
  duration,
  points,
  pending,
  onChange,
  onPlay,
  onCancel,
  onSave,
}: {
  draft: { start: number; end: number }
  duration: number
  points: Point[]
  pending: boolean
  onChange: (range: { start: number; end: number }) => void
  onPlay: () => void
  onCancel: () => void
  onSave: (note: Pick<ManualNoteIn, "term" | "note_short" | "note_long">) => void
}) {
  const [term, setTerm] = useState("")
  const [short, setShort] = useState("")
  const [long, setLong] = useState("")
  const tooLong = short.trim().length > NOTE_SHORT_MAX
  const rangeOk = rangeError(draft.start, draft.end, duration) === null
  const ready = term.trim() !== "" && short.trim() !== "" && !tooLong && rangeOk
  const aiMoment = useMemo(
    () => (rangeOk ? aiMomentAt(points, "sens", draft.start, draft.end) : null),
    [points, rangeOk, draft.start, draft.end]
  )

  function submit() {
    if (!ready || pending) return
    onSave({ term: term.trim(), note_short: short.trim(), note_long: long.trim() })
  }

  return (
    <form
      noValidate // the range fields are number inputs with a 0.1 step: the browser would block a range like 26.29
      className="flex min-h-0 flex-1 flex-col"
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape" && !pending) onCancel()
        else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) submit()
      }}
    >
      <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto p-4">
        <div className="flex flex-col gap-2">
          <div className="flex items-center gap-2">
            <PointTypeTag type="sens" />
            <span className="text-xs font-medium">Ajoutée par vous</span>
            <Button variant="ghost" size="xs" className="tabular ml-auto text-muted-foreground" onClick={onPlay} type="button">
              <PlayIcon data-icon="inline-start" />
              {timecode(draft.start, true)} – {timecode(draft.end, true)}
            </Button>
          </div>
          <h2 className="text-left text-lg leading-snug font-semibold">Nouvelle note culturelle</h2>
          <p className="text-sm text-muted-foreground">
            Expliquez ce qu&apos;un public étranger risque de manquer. Le passeport indiquera que vous avez écrit
            cette note.
          </p>
        </div>

        <RangeFields start={draft.start} end={draft.end} duration={duration} onChange={onChange} disabled={pending} />

        {aiMoment && <AiMomentNotice what="note" />}

        <Field>
          <FieldLabel htmlFor="new-note-term">Expression expliquée</FieldLabel>
          <Input
            id="new-note-term"
            autoFocus
            value={term}
            maxLength={TERM_MAX}
            placeholder="Ex. : khouya"
            onChange={(e) => setTerm(e.target.value)}
          />
          <FieldDescription>Le mot ou l&apos;expression du dialogue.</FieldDescription>
        </Field>

        <Field data-invalid={tooLong || undefined}>
          <div className="flex items-baseline justify-between">
            <FieldLabel htmlFor="new-note-short">Note courte</FieldLabel>
            <span className={cn("tabular text-xs text-muted-foreground", tooLong && "text-destructive")}>
              {short.trim().length} / {NOTE_SHORT_MAX}
            </span>
          </div>
          <Textarea
            id="new-note-short"
            rows={2}
            value={short}
            aria-invalid={tooLong || undefined}
            placeholder="Ex. : « Mon frère » : adresse familière entre amis."
            onChange={(e) => setShort(e.target.value)}
          />
          <FieldDescription>Affichée sous le sous-titre, signée comme une note de l&apos;auteur·rice.</FieldDescription>
          {tooLong && <FieldError>La note courte ne doit pas dépasser {NOTE_SHORT_MAX} caractères.</FieldError>}
        </Field>

        <Field>
          <FieldLabel htmlFor="new-note-long">Note longue (facultatif)</FieldLabel>
          <Textarea id="new-note-long" rows={4} value={long} maxLength={LONG_MAX} onChange={(e) => setLong(e.target.value)} />
        </Field>
      </div>

      <div className="flex shrink-0 gap-2 border-t bg-background p-3">
        <Button type="submit" className="flex-1" disabled={!ready || pending}>
          {pending && <Spinner data-icon="inline-start" />}
          Ajouter la note
        </Button>
        <Button type="button" variant="outline" disabled={pending} onClick={onCancel}>
          Annuler
        </Button>
      </div>
    </form>
  )
}
