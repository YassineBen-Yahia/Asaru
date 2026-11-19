"use client"

import { useEffect, useState } from "react"
import { BookCheckIcon, SparklesIcon, TriangleAlertIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import type { NoteRequest, NoteSuggestion, SoundNote } from "@/lib/api"
import { NOTE_AUTHOR_LABELS, NOTE_SHORT_MAX } from "@/lib/labels"
import { useSuggestNote } from "@/lib/queries"
import { cn } from "@/lib/utils"

type Draft = {
  term: string
  short: string
  long: string
  base: SoundNote | null
}

/** Who wrote the note once the creator has edited `base` (null: written from scratch). */
function authorAfterEdit(
  base: SoundNote | null,
  changed: boolean
): SoundNote["redigee_par"] {
  if (!base) return "createur"
  if (!changed) return base.redigee_par
  return base.redigee_par === "ia" || base.redigee_par === "ia_reecrite"
    ? "ia_reecrite"
    : "createur"
}

/**
 * Optional cultural note that comes with the sound. The AI (or the glossary) may propose one; the creator
 * keeps it, rewrites it or discards it. Nothing proposed is published without that decision: while a
 * proposal or an edit is open, `onUndecidedChange(true)` lets the form refuse to publish.
 */
export function SoundNoteField({
  value,
  onChange,
  request,
  disabled,
  invalid,
  onUndecidedChange,
}: {
  value: SoundNote | null
  onChange: (note: SoundNote | null) => void
  request: NoteRequest
  disabled?: boolean
  invalid?: boolean
  onUndecidedChange: (undecided: boolean) => void
}) {
  const suggest = useSuggestNote()
  const [suggestion, setSuggestion] = useState<NoteSuggestion | null>(null)
  const [draft, setDraft] = useState<Draft | null>(null)

  const undecided = draft !== null || suggestion?.note != null
  useEffect(() => onUndecidedChange(undecided), [undecided, onUndecidedChange])

  function ask() {
    setSuggestion(null)
    suggest.mutate(request, { onSuccess: setSuggestion })
  }

  function edit(base: SoundNote | null) {
    setDraft({
      term: base?.term ?? "",
      short: base?.note_short ?? "",
      long: base?.note_long ?? "",
      base,
    })
  }

  if (draft) {
    const tooLong = draft.short.trim().length > NOTE_SHORT_MAX
    const missing = !draft.term.trim() || !draft.short.trim()
    const changed =
      !draft.base ||
      draft.term.trim() !== draft.base.term ||
      draft.short.trim() !== draft.base.note_short ||
      draft.long.trim() !== draft.base.note_long
    const save = () => {
      if (tooLong || missing) return
      const base = draft.base
      onChange({
        term: draft.term.trim(),
        note_short: draft.short.trim(),
        note_long: draft.long.trim(),
        redigee_par: authorAfterEdit(base, changed),
        glossary_id: base?.glossary_id ?? null,
        in_glossary: !changed && !!base?.in_glossary,
        modele: base?.modele ?? null,
      })
      setDraft(null)
      setSuggestion(null)
    }
    return (
      <div className="flex flex-col gap-4 rounded-lg border p-4">
        <Field>
          <FieldLabel htmlFor="note-term">Référence expliquée</FieldLabel>
          <Input
            id="note-term"
            value={draft.term}
            maxLength={80}
            placeholder="zgharit"
            onChange={(e) => setDraft({ ...draft, term: e.target.value })}
          />
        </Field>
        <Field data-invalid={tooLong || undefined}>
          <div className="flex items-baseline justify-between">
            <FieldLabel htmlFor="note-short">Note courte</FieldLabel>
            <span
              className={cn(
                "text-xs text-muted-foreground tabular",
                tooLong && "text-destructive"
              )}
            >
              {draft.short.trim().length} / {NOTE_SHORT_MAX}
            </span>
          </div>
          <Textarea
            id="note-short"
            rows={2}
            value={draft.short}
            aria-invalid={tooLong || undefined}
            onChange={(e) => setDraft({ ...draft, short: e.target.value })}
          />
          <FieldDescription>
            Affichée avec le sous-titre quand le ou la cinéaste garde la note.
          </FieldDescription>
          {tooLong && (
            <FieldError>{NOTE_SHORT_MAX} caractères au plus.</FieldError>
          )}
        </Field>
        <Field>
          <FieldLabel htmlFor="note-long">Note longue (facultative)</FieldLabel>
          <Textarea
            id="note-long"
            rows={3}
            value={draft.long}
            onChange={(e) => setDraft({ ...draft, long: e.target.value })}
          />
        </Field>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={() => setDraft(null)}>
            Annuler
          </Button>
          <Button type="button" disabled={tooLong || missing} onClick={save}>
            Enregistrer la note
          </Button>
        </div>
      </div>
    )
  }

  if (value) {
    return (
      <div className="flex flex-col gap-2 rounded-lg border p-4">
        <NoteBody note={value} />
        <p className="text-xs text-muted-foreground">
          Note {NOTE_AUTHOR_LABELS[value.redigee_par]}.
        </p>
        <div className="flex gap-2">
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={disabled}
            onClick={() => edit(value)}
          >
            Modifier
          </Button>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            disabled={disabled}
            onClick={() => onChange(null)}
          >
            Retirer la note
          </Button>
        </div>
      </div>
    )
  }

  if (suggestion?.note) {
    const note = suggestion.note
    return (
      <div
        className={cn(
          "flex flex-col gap-3 rounded-lg border border-dashed p-4",
          invalid && "border-destructive"
        )}
      >
        <p className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
          {suggestion.source === "glossaire" ? (
            <>
              <BookCheckIcon className="size-3.5" aria-hidden />
              Proposée à partir du dictionnaire culturel
            </>
          ) : (
            <>
              <SparklesIcon className="size-3.5" aria-hidden />
              Proposée par l&apos;IA ({note.modele})
            </>
          )}
        </p>
        <NoteBody note={note} />
        {suggestion.avertissement && (
          <p className="flex items-start gap-2 rounded-md bg-sens-soft px-2.5 py-2 text-xs text-sens">
            <TriangleAlertIcon
              className="mt-px size-3.5 shrink-0"
              aria-hidden
            />
            {suggestion.avertissement}
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            size="sm"
            disabled={disabled}
            onClick={() => {
              onChange(note)
              setSuggestion(null)
            }}
          >
            Garder cette note
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={disabled}
            onClick={() => edit(note)}
          >
            Réécrire
          </Button>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            disabled={disabled}
            onClick={() => setSuggestion(null)}
          >
            Écarter
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={disabled || suggest.isPending || !request.titre.trim()}
          onClick={ask}
        >
          {suggest.isPending ? (
            <Spinner data-icon="inline-start" />
          ) : (
            <SparklesIcon data-icon="inline-start" />
          )}
          Proposer une note
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          disabled={disabled}
          onClick={() => edit(null)}
        >
          Écrire une note moi-même
        </Button>
      </div>
      {!request.titre.trim() && (
        <p className="text-xs text-muted-foreground">
          Donnez d&apos;abord un titre au son pour demander une note.
        </p>
      )}
      {suggestion?.source === "aucune" && (
        <p className="text-sm text-muted-foreground">
          Nous n&apos;avons repéré aucune référence culturelle à expliquer : ce
          son peut se passer de note.
        </p>
      )}
      {suggest.isError && (
        <p className="text-sm text-destructive">{suggest.error.message}</p>
      )}
    </div>
  )
}

function NoteBody({ note }: { note: SoundNote }) {
  return (
    <div className="flex flex-col gap-1.5">
      <p className="text-xs font-medium">{note.term}</p>
      <blockquote className="border-l-2 border-sens pl-3 text-sm leading-snug">
        {note.note_short}
      </blockquote>
      {note.note_long && (
        <p className="text-sm leading-relaxed text-muted-foreground">
          {note.note_long}
        </p>
      )}
    </div>
  )
}
