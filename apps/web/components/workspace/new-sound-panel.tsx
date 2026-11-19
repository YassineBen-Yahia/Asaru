"use client"

import { useMemo, useState } from "react"
import { PlayIcon } from "lucide-react"

import { PointTypeTag } from "@/components/points/point-badges"
import { AiMomentNotice } from "@/components/workspace/ai-moment-notice"
import { RangeFields } from "@/components/workspace/range-fields"
import { DecisionBar } from "@/components/workspace/point-inspector"
import { SoundPicker } from "@/components/workspace/sound-picker"
import { Button } from "@/components/ui/button"
import { Separator } from "@/components/ui/separator"
import { aiMomentAt } from "@/lib/ai-moments"
import type { LibrarySound, Point } from "@/lib/api"
import { timecode } from "@/lib/format"
import { rangeError } from "@/lib/points"
import { isSoundLocked } from "@/lib/pricing"
import { useAddSound, useMe } from "@/lib/queries"

/**
 * A sound the user adds by hand: the range comes from a drag on the Son lane or from the playhead, the sound from
 * the whole library. « Placer ce son » is the decision: the sound is created already placed.
 */
export function NewSoundPanel({
  projectId,
  draft,
  duration,
  points,
  sounds,
  onChange,
  onPlay,
  onCancel,
  onPlaced,
}: {
  projectId: string
  draft: { start: number; end: number }
  duration: number
  points: Point[]
  sounds: LibrarySound[]
  onChange: (range: { start: number; end: number }) => void
  onPlay: () => void
  onCancel: () => void
  onPlaced: (pointId: string) => void
}) {
  const [pick, setPick] = useState<string | null>(null)
  const add = useAddSound(projectId)
  const creditsSons = useMe().data?.credits_sons
  const library = useMemo(
    () => Object.fromEntries(sounds.map((s) => [s.id, s])),
    [sounds]
  )
  const isLocked = (id: string | null) =>
    !!id && isSoundLocked(library[id], creditsSons)
  const invalid = rangeError(draft.start, draft.end, duration) !== null
  const aiMoment = useMemo(
    () => (invalid ? null : aiMomentAt(points, "son", draft.start, draft.end)),
    [points, invalid, draft.start, draft.end]
  )

  return (
    <div
      className="flex min-h-0 flex-1 flex-col"
      onKeyDown={(e) => e.key === "Escape" && !add.isPending && onCancel()}
    >
      <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto p-4">
        <div className="flex flex-col gap-2">
          <div className="flex items-center gap-2">
            <PointTypeTag type="son" />
            <span className="text-xs font-medium">Ajouté par vous</span>
            <Button
              variant="ghost"
              size="xs"
              className="ml-auto text-muted-foreground tabular"
              onClick={onPlay}
            >
              <PlayIcon data-icon="inline-start" />
              {timecode(draft.start, true)} – {timecode(draft.end, true)}
            </Button>
          </div>
          <h2 className="text-left text-lg leading-snug font-semibold">
            Nouveau son
          </h2>
          <p className="text-sm text-muted-foreground">
            Choisissez le moment, puis le son. Le passeport indiquera que vous
            l&apos;avez ajouté vous-même.
          </p>
        </div>

        <RangeFields
          start={draft.start}
          end={draft.end}
          duration={duration}
          onChange={onChange}
          disabled={add.isPending}
        />

        {aiMoment && <AiMomentNotice what="son" />}

        <Separator />

        <SoundPicker
          projectId={projectId}
          sounds={sounds}
          candidateIds={[]}
          value={pick}
          onChange={setPick}
          keepId={null}
          isLocked={isLocked}
        />
      </div>

      <DecisionBar
        status="a_valider"
        pending={add.isPending}
        acceptLabel="Placer ce son"
        acceptDisabled={!pick || isLocked(pick) || invalid}
        onAccept={() =>
          pick &&
          add.mutate(
            { start: draft.start, end: draft.end, chosen: pick },
            { onSuccess: (out) => onPlaced(out.point.id) }
          )
        }
        rejectLabel="Annuler"
        onReject={onCancel}
      />
    </div>
  )
}
