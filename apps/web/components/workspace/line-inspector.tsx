"use client"

import { useState } from "react"
import { PlayIcon, Trash2Icon } from "lucide-react"

import { LineEditor } from "@/components/workspace/line-editor"
import { RangeFields } from "@/components/workspace/range-fields"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Separator } from "@/components/ui/separator"
import type { SubtitleLine } from "@/lib/api"
import { scriptProps, timecode } from "@/lib/format"
import { MAX_READING_CPS, readingSpeed } from "@/lib/subtitle-text"

type Range = { start: number; end: number }

/** A subtitle line picked on the timeline or in the list: its text, its exact times, delete. */
export function LineInspector({
  line,
  duration,
  pending,
  onText,
  onRange,
  onDelete,
  onPlay,
}: {
  line: SubtitleLine
  duration: number
  pending: boolean
  onText: (fr: string) => void
  onRange: (range: Range) => void
  onDelete: () => void
  onPlay: () => void
}) {
  const [editing, setEditing] = useState(false)
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto p-4">
        <div className="flex flex-col gap-2">
          <div className="flex items-center gap-2">
            <Badge variant="outline">Sous-titre</Badge>
            <Button variant="ghost" size="xs" className="tabular -ml-1 text-muted-foreground" onClick={onPlay}>
              <PlayIcon data-icon="inline-start" />
              {timecode(line.start, true)} – {timecode(line.end, true)}
            </Button>
            <span className="ml-auto text-xs text-muted-foreground">
              {line.nature === "humain" ? "Écrit par vous" : "Généré par l'IA"}
            </span>
          </div>
        </div>

        <section className="flex flex-col gap-2" aria-labelledby="line-text-heading">
          <h3 id="line-text-heading" className="text-xs font-medium text-muted-foreground">
            Texte
          </h3>
          {editing ? (
            <LineEditor
              key={line.fr}
              initial={line.fr}
              label={`Ligne de ${timecode(line.start)}`}
              pending={pending}
              onCancel={() => setEditing(false)}
              onSave={(fr) => {
                setEditing(false)
                if (fr !== line.fr) onText(fr)
              }}
            />
          ) : (
            <>
              <p className="text-base leading-snug whitespace-pre-line">{line.fr}</p>
              {line.darija && (
                <p className="text-xs text-muted-foreground" lang="ar" dir="rtl" {...scriptProps(line.darija)}>
                  {line.darija}
                </p>
              )}
              <div>
                <Button size="sm" variant="outline" disabled={pending} onClick={() => setEditing(true)}>
                  Modifier le texte
                </Button>
              </div>
            </>
          )}
          {readingSpeed(line.fr, line.start, line.end) > MAX_READING_CPS && (
            <p className="text-xs text-destructive">
              Lecture rapide : plus de {MAX_READING_CPS} caractères par seconde. Allongez la ligne sur la frise ou
              raccourcissez le texte.
            </p>
          )}
        </section>

        <Separator />

        <MomentFields key={`${line.index}-${line.start}-${line.end}`} line={line} duration={duration} pending={pending} onRange={onRange} />

        <Separator />

        <div>
          <Button size="sm" variant="ghost" disabled={pending} onClick={onDelete}>
            <Trash2Icon data-icon="inline-start" />
            Supprimer la ligne
          </Button>
        </div>
      </div>
    </div>
  )
}

function MomentFields({
  line,
  duration,
  pending,
  onRange,
}: {
  line: SubtitleLine
  duration: number
  pending: boolean
  onRange: (range: Range) => void
}) {
  const [range, setRange] = useState({ start: line.start, end: line.end })
  const changed = range.start !== line.start || range.end !== line.end
  const original = line.start_ia !== null && line.end_ia !== null ? ([line.start_ia, line.end_ia] as const) : null
  const moved = !!original && (Math.abs(original[0] - line.start) > 0.0005 || Math.abs(original[1] - line.end) > 0.0005)
  return (
    <section className="flex flex-col gap-3" aria-labelledby="line-moment-heading">
      <h3 id="line-moment-heading" className="text-xs font-medium text-muted-foreground">
        Moment du sous-titre
      </h3>
      <RangeFields start={range.start} end={range.end} duration={duration} onChange={setRange} disabled={pending} />
      {moved && original && (
        <p className="text-xs text-muted-foreground">
          Vous avez ajusté l&apos;horaire généré ({timecode(original[0], true)} – {timecode(original[1], true)}).
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="outline" disabled={!changed || pending} onClick={() => onRange(range)}>
          Modifier le moment
        </Button>
        {moved && original && (
          <Button size="sm" variant="ghost" disabled={pending} onClick={() => onRange({ start: original[0], end: original[1] })}>
            Remettre l&apos;horaire généré
          </Button>
        )}
      </div>
    </section>
  )
}

/** A subtitle being added: the range (from the lane or the playhead) and its text. */
export function NewLinePanel({
  draft,
  duration,
  pending,
  onChange,
  onCancel,
  onSave,
}: {
  draft: Range
  duration: number
  pending: boolean
  onChange: (range: Range) => void
  onCancel: () => void
  onSave: (fr: string) => void
}) {
  return (
    <div className="flex min-h-0 flex-1 flex-col" onKeyDown={(e) => e.key === "Escape" && !pending && onCancel()}>
      <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto p-4">
        <div className="flex flex-col gap-2">
          <div className="flex items-center gap-2">
            <Badge variant="outline">Sous-titre</Badge>
            <span className="text-xs font-medium">Ajouté par vous</span>
          </div>
          <h2 className="text-left text-lg leading-snug font-semibold">Nouvelle ligne</h2>
          <p className="text-sm text-muted-foreground">Écrivez le texte, puis ajustez le moment ici ou sur la frise.</p>
        </div>
        <RangeFields start={draft.start} end={draft.end} duration={duration} onChange={onChange} disabled={pending} />
        <LineEditor
          initial=""
          label={`Nouvelle ligne à ${timecode(draft.start)}`}
          pending={pending}
          submitLabel="Ajouter le sous-titre"
          onCancel={onCancel}
          onSave={onSave}
        />
      </div>
    </div>
  )
}
