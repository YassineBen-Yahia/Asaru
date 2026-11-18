"use client"

import Link from "next/link"
import { useState } from "react"
import {
  BookCheckIcon,
  CircleAlertIcon,
  LinkIcon,
  LockIcon,
  MousePointerClickIcon,
  PlayIcon,
  ShoppingCartIcon,
  TriangleAlertIcon,
} from "lucide-react"

import { SoundBadges, SoundPlayer } from "@/components/library/sound-badges"
import { PointStatusLabel, PointTypeTag } from "@/components/points/point-badges"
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
import { Field, FieldContent, FieldDescription, FieldError, FieldLabel, FieldTitle } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Separator } from "@/components/ui/separator"
import { Spinner } from "@/components/ui/spinner"
import { Switch } from "@/components/ui/switch"
import { Textarea } from "@/components/ui/textarea"
import type { Decision, LibrarySound, Point, SensPoint, SonPoint } from "@/lib/api"
import { scriptProps, timecode } from "@/lib/format"
import { NOTE_AUTHOR_LABELS, POINT_TYPE_LABELS } from "@/lib/labels"
import { pointTitle, smeText } from "@/lib/points"
import { useBuyLicence, useMe, useProjectLicences } from "@/lib/queries"
import { isSoundLocked, priceLabel } from "@/lib/pricing"
import { cn } from "@/lib/utils"

const NOTE_SHORT_MAX = 80
const SME_MAX = 42 // one line, like at publication (settings.yaml → subtitles.max_chars_per_line)

export interface InspectorActions {
  decide: (decision: Decision, proposal?: Record<string, unknown>) => void
  /** `active` switches the SME on or off; `texte` rewrites it for this project ("" = the creator's text). */
  setSme: (change: { active?: boolean; texte?: string }, onSuccess?: () => void) => void
  pending: boolean
  playPassage: () => void
  select: (id: string) => void
}

export function PointInspector({
  projectId,
  point,
  points,
  library,
  editing,
  onEditingChange,
  actions,
}: {
  projectId: string
  point: Point | null
  points: Point[]
  library: Record<string, LibrarySound>
  editing: boolean
  onEditingChange: (editing: boolean) => void
  actions: InspectorActions
}) {
  if (!point) {
    return (
      <Empty className="flex-1 border-0">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <MousePointerClickIcon />
          </EmptyMedia>
          <EmptyTitle>Aucun point sélectionné</EmptyTitle>
          <EmptyDescription>Choisissez un point dans la liste ou sur la ligne de temps.</EmptyDescription>
        </EmptyHeader>
      </Empty>
    )
  }

  return (
    <PointPanel
      key={point.id}
      projectId={projectId}
      point={point}
      points={points}
      library={library}
      editing={editing}
      onEditingChange={onEditingChange}
      actions={actions}
    />
  )
}

function PointPanel({
  projectId,
  point,
  points,
  library,
  editing,
  onEditingChange,
  actions,
}: {
  projectId: string
  point: Point
  points: Point[]
  library: Record<string, LibrarySound>
  editing: boolean
  onEditingChange: (editing: boolean) => void
  actions: InspectorActions
}) {
  const title = pointTitle(point)
  const linked = point.linked_to.map((id) => points.find((p) => p.id === id)).filter((p): p is Point => !!p)
  // Sound to place: the AI's choice until the user picks another candidate.
  const chosen = point.type === "son" ? point.proposal.chosen : null
  const [pick, setPick] = useState<string | null>(chosen)
  const changed = pick !== chosen
  const creditsSons = useMe().data?.credits_sons
  // A sound already placed here keeps its place (its licence may already be paid); only a new choice is gated.
  const placedHere = point.type === "son" && (point.status === "approuve" || point.status === "reecrit")
  const isLocked = (id: string | null) =>
    !!id && !(placedHere && id === chosen && !changed) && isSoundLocked(library[id], creditsSons)
  const pickedLocked = isLocked(pick)

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto p-4">
        <div className="flex flex-col gap-2">
          <div className="flex items-center gap-2">
            <PointTypeTag type={point.type} />
            <Button variant="ghost" size="xs" className="tabular -ml-1 text-muted-foreground" onClick={actions.playPassage}>
              <PlayIcon data-icon="inline-start" />
              {timecode(point.start, true)} – {timecode(point.end, true)}
            </Button>
            <span className="ml-auto">
              <PointStatusLabel status={point.status} />
            </span>
          </div>
          <h2 className="text-left text-lg leading-snug font-semibold" {...scriptProps(title)}>
            {title}
          </h2>
          {point.nature === "humain" && (
            <p className="text-xs text-muted-foreground">Proposition réécrite par vous.</p>
          )}
        </div>

        <section aria-labelledby="risk-heading" className="flex flex-col gap-1">
          <h3 id="risk-heading" className="text-xs font-medium text-muted-foreground">
            Ce qui se perdrait
          </h3>
          <p className="text-sm">{point.risk}</p>
        </section>

        <Separator />

        {point.type === "son" ? (
          <SonDetail
            projectId={projectId}
            point={point}
            library={library}
            pick={pick}
            onPick={setPick}
            isLocked={isLocked}
            actions={actions}
          />
        ) : (
          <SensDetail
            point={point}
            editing={editing}
            onEditingChange={onEditingChange}
            actions={actions}
          />
        )}

        {linked.length > 0 && (
          <>
            <Separator />
            <section className="flex flex-col gap-2">
              <h3 className="text-xs font-medium text-muted-foreground">Points liés</h3>
              <div className="flex flex-wrap gap-1.5">
                {linked.map((l) => (
                  <Button key={l.id} variant="outline" size="xs" onClick={() => actions.select(l.id)}>
                    <LinkIcon data-icon="inline-start" />
                    {POINT_TYPE_LABELS[l.type]} : {pointTitle(l)}
                  </Button>
                ))}
              </div>
            </section>
          </>
        )}
      </div>

      {point.type === "son" && (
        <DecisionBar
          status={point.status}
          pending={actions.pending}
          acceptLabel={changed ? "Placer ce son" : "Placer le son"}
          acceptDisabled={!pick || pickedLocked}
          onAccept={() => (changed ? actions.decide("reecrit", { chosen: pick }) : actions.decide("approuve"))}
          rejectLabel="Ne rien placer"
          onReject={() => actions.decide("rejete")}
        />
      )}
      {point.type === "sens" && !editing && (
        <DecisionBar
          status={point.status}
          pending={actions.pending}
          acceptLabel="Accepter"
          onAccept={() => actions.decide("approuve")}
          onReject={() => actions.decide("rejete")}
          rejectLabel="Rejeter"
          extra={
            <Button
              variant="outline"
              data-decision="edit"
              aria-keyshortcuts="E"
              title="Réécrire (E)"
              onClick={() => onEditingChange(true)}
              disabled={actions.pending}
            >
              Réécrire
            </Button>
          }
        />
      )}
    </div>
  )
}

/* ---------------------------------------------------------------------------------------------- */

function SonDetail({
  projectId,
  point,
  library,
  pick,
  onPick,
  isLocked,
  actions,
}: {
  projectId: string
  point: SonPoint
  library: Record<string, LibrarySound>
  pick: string | null
  onPick: (id: string) => void
  isLocked: (id: string | null) => boolean
  actions: InspectorActions
}) {
  const { candidates } = point.proposal
  const pickedSound = pick ? library[pick] : undefined

  return (
    <>
      <section className="flex flex-col gap-2">
        <h3 className="text-xs font-medium text-muted-foreground">
          Sons proposés{candidates.length > 1 ? `, du plus au moins pertinent` : ""}
        </h3>
        {candidates.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Aucun son de la bibliothèque ne correspond à ce moment. Vous pouvez ne rien placer.
          </p>
        ) : (
          <RadioGroup value={pick ?? ""} onValueChange={onPick} aria-label="Son à placer">
            {candidates.map((c) => (
              <SoundChoice
                key={c.library_id}
                id={c.library_id}
                sound={library[c.library_id]}
                locked={isLocked(c.library_id)}
                projectId={projectId}
              />
            ))}
          </RadioGroup>
        )}
      </section>

      {pickedSound && (
        <section className="flex flex-col gap-2">
          <h3 className="text-xs font-medium text-muted-foreground">Accessibilité</h3>
          <Field orientation="horizontal">
            <FieldContent>
              <FieldLabel htmlFor="sme-switch">Sous-titre SME</FieldLabel>
              <FieldDescription>Ajouté à la couche SME quand le son est placé.</FieldDescription>
            </FieldContent>
            <Switch
              id="sme-switch"
              checked={point.proposal.sme_actif !== false}
              disabled={actions.pending}
              onCheckedChange={(active) => actions.setSme({ active })}
            />
          </Field>
          <SmeText
            current={smeText(point, library) ?? pickedSound.sme_fr}
            creator={pickedSound.sme_fr}
            rewritten={!!point.proposal.sme_texte}
            pending={actions.pending}
            onSave={actions.setSme}
          />
        </section>
      )}

      {(pickedSound?.note || pickedSound?.glossary_ref) && (
        <section className="flex flex-col gap-2">
          <h3 className="text-xs font-medium text-muted-foreground">Note culturelle</h3>
          <p className="text-sm text-muted-foreground">
            Ce son est accompagné d&apos;une note culturelle,{" "}
            {pickedSound.note ? NOTE_AUTHOR_LABELS[pickedSound.note.redigee_par] : "tirée du dictionnaire culturel"}.
            Elle est ajoutée aux points quand vous placez le son : vous pouvez la rejeter et garder le son. Si le
            son n&apos;est pas placé, la note est retirée.
          </p>
        </section>
      )}
    </>
  )
}

/** The SME text of the sound for this project: the creator's, or the user's own rewrite (kept in this project only). */
function SmeText({
  current,
  creator,
  rewritten,
  pending,
  onSave,
}: {
  current: string
  creator: string
  rewritten: boolean
  pending: boolean
  onSave: InspectorActions["setSme"]
}) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(current)
  const trimmed = text.trim().replace(/\s+/g, " ")
  const error = !trimmed
    ? "Écrivez le SME, ou rétablissez le texte du créateur."
    : !(trimmed.startsWith("[") && trimmed.endsWith("]")) || trimmed.length < 3
      ? "Le SME s'écrit entre crochets, par exemple « [Brouhaha du souk] »."
      : trimmed.length > SME_MAX
        ? `Le SME tient sur une ligne : ${SME_MAX} caractères au plus (il en fait ${trimmed.length}).`
        : null

  if (editing) {
    return (
      <form
        className="flex flex-col gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          if (error || pending) return
          if (trimmed === current) return setEditing(false)
          onSave({ texte: trimmed === creator ? "" : trimmed }, () => setEditing(false))
        }}
      >
        <Field data-invalid={!!error || undefined}>
          <FieldLabel htmlFor="sme-text">Texte du SME</FieldLabel>
          <Input
            id="sme-text"
            autoFocus
            value={text}
            aria-invalid={!!error || undefined}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => e.key === "Escape" && setEditing(false)}
          />
          <FieldDescription>Pour ce projet seulement : le son de la bibliothèque ne change pas.</FieldDescription>
          {error && <FieldError>{error}</FieldError>}
        </Field>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" size="sm" onClick={() => setEditing(false)}>
            Annuler
          </Button>
          <Button type="submit" size="sm" disabled={!!error || pending}>
            Enregistrer
          </Button>
        </div>
      </form>
    )
  }

  return (
    <div className="flex flex-col gap-1.5">
      <p className="font-mono text-sm">{current}</p>
      <p className="text-xs text-muted-foreground">
        {rewritten ? "Réécrit par vous pour ce projet." : "Écrit par le créateur du son."}
      </p>
      <div className="flex flex-wrap gap-1.5">
        <Button
          variant="outline"
          size="xs"
          disabled={pending}
          onClick={() => {
            setText(current)
            setEditing(true)
          }}
        >
          Modifier le SME
        </Button>
        {rewritten && (
          <Button variant="ghost" size="xs" disabled={pending} onClick={() => onSave({ texte: "" })}>
            Rétablir le texte du créateur
          </Button>
        )}
      </div>
    </div>
  )
}

function SoundChoice({
  id,
  sound,
  locked,
  projectId,
}: {
  id: string
  sound?: LibrarySound
  locked: boolean
  projectId: string
}) {
  const inputId = `sound-${id}`
  const licensed = useProjectLicences(projectId).data?.sons.includes(id) ?? false
  // A paying sound that is neither the user's own nor already licensed in this project can be bought here.
  const buyable =
    !!sound &&
    sound.file_available &&
    sound.statut !== "retire" &&
    sound.prix_detail.total > 0 &&
    !sound.est_a_moi &&
    !licensed
  return (
    <div className="flex flex-col gap-1.5">
      <FieldLabel htmlFor={inputId}>
        <Field orientation="horizontal">
          <RadioGroupItem value={id} id={inputId} />
          <FieldContent>
            <FieldTitle>{sound?.titre ?? id}</FieldTitle>
            {sound ? (
              <FieldDescription className="flex flex-col gap-1.5">
                <SoundBadges sound={sound} />
                <span>
                  {sound.auteur ? `Par ${sound.auteur}` : "Créateur à compléter"}
                  {sound.lieu ? `, ${sound.lieu}` : ""}
                </span>
                <span className="tabular">
                  {sound.prix_detail.total === 0
                    ? "Gratuit"
                    : licensed
                      ? "Licence achetée pour ce projet"
                      : `${priceLabel(sound.prix_detail)}, débités à l'export du kit`}
                </span>
                {locked && (
                  <span className="flex items-start gap-1.5 text-destructive">
                    <LockIcon className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                    Son payant : il se paie avec des crédits achetés, pas avec les crédits offerts à
                    l&apos;inscription.{" "}
                    <Link href="/credits" className="font-medium underline underline-offset-4">
                      Acheter des crédits
                    </Link>
                  </span>
                )}
                {sound.statut === "retire" && (
                  <span className="flex items-start gap-1.5 text-destructive">
                    <TriangleAlertIcon className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                    Retiré de la bibliothèque par son créateur : il ne peut plus être placé, sauf s&apos;il
                    l&apos;était déjà ici.
                  </span>
                )}
                {!sound.file_available && (
                  <span className="flex items-start gap-1.5 text-destructive">
                    <TriangleAlertIcon className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                    Fichier audio absent de la bibliothèque : ce son ne pourra pas être placé à l&apos;export.
                  </span>
                )}
                {sound.voix_identifiables == null && (
                  <span className="flex items-start gap-1.5">
                    <CircleAlertIcon className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                    Voix identifiables : non vérifié.
                  </span>
                )}
              </FieldDescription>
            ) : (
              <FieldDescription>Ce son n&apos;est plus dans la bibliothèque.</FieldDescription>
            )}
          </FieldContent>
        </Field>
      </FieldLabel>
      {/* Outside the radio label, so playing a sound never picks it. */}
      {sound?.file_available && <SoundPlayer sound={sound} projectId={projectId} licensed={licensed} />}
      {sound && buyable && <BuyLicence projectId={projectId} sound={sound} locked={locked} />}
    </div>
  )
}

/** Buys the licence of a paying sound for this project, to hear it without the tag. Asks first: it spends credits. */
function BuyLicence({ projectId, sound, locked }: { projectId: string; sound: LibrarySound; locked: boolean }) {
  const [open, setOpen] = useState(false)
  const buy = useBuyLicence(projectId)
  return (
    <>
      <div className="flex flex-col items-start gap-1">
        <Button variant="outline" size="xs" disabled={locked || buy.isPending} onClick={() => setOpen(true)}>
          {buy.isPending ? <Spinner data-icon="inline-start" /> : <ShoppingCartIcon data-icon="inline-start" />}
          Acheter la licence, {priceLabel(sound.prix_detail)}
        </Button>
        <span className="text-[11px] text-muted-foreground">
          Pour l&apos;écouter sans marque sonore. L&apos;export ne la facture pas une seconde fois.
        </span>
      </div>
      <AlertDialog open={open} onOpenChange={setOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Acheter la licence de « {sound.titre} » ?</AlertDialogTitle>
            <AlertDialogDescription>
              {priceLabel(sound.prix_detail)} seront débités maintenant, pour ce projet uniquement. Le son
              s&apos;écoute ensuite sans marque sonore, et l&apos;export du kit ne le facture plus. L&apos;achat ne se
              rembourse pas, même si vous ne placez pas ce son.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Annuler</AlertDialogCancel>
            <AlertDialogAction
              disabled={buy.isPending}
              onClick={(e) => {
                e.preventDefault()
                buy.mutate(sound.id, { onSuccess: () => setOpen(false) })
              }}
            >
              Acheter la licence
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}

/* ---------------------------------------------------------------------------------------------- */

function SensDetail({
  point,
  editing,
  onEditingChange,
  actions,
}: {
  point: SensPoint
  editing: boolean
  onEditingChange: (editing: boolean) => void
  actions: InspectorActions
}) {
  const p = point.proposal
  const [short, setShort] = useState(p.note_short)
  const [long, setLong] = useState(p.note_long)
  const [showOriginal, setShowOriginal] = useState(false)
  const tooLong = short.length > NOTE_SHORT_MAX
  const empty = short.trim().length === 0

  const fromSound = p.note_source === "fiche_du_son" && p.redigee_par && (
    <p className="text-xs text-muted-foreground">Note jointe au son placé : {NOTE_AUTHOR_LABELS[p.redigee_par]}.</p>
  )
  const source = p.in_glossary ? (
    <p className="flex items-start gap-2 text-xs text-muted-foreground">
      <BookCheckIcon className="mt-px size-3.5 shrink-0" aria-hidden />
      <span>
        Rédigée à partir du dictionnaire culturel
        {p.glossary_statut !== "valide" && ", entrée encore en brouillon (non relue par un locuteur tunisien)"}.
      </span>
    </p>
  ) : (
    <p className="flex items-start gap-2 rounded-md bg-sens-soft px-2.5 py-2 text-xs text-sens">
      <TriangleAlertIcon className="mt-px size-3.5 shrink-0" aria-hidden />
      <span>
        <strong className="font-semibold">Non vérifié.</strong> Cette référence n&apos;est pas dans le
        dictionnaire culturel : contrôlez la note vous-même.
      </span>
    </p>
  )

  if (editing) {
    return (
      <form
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (tooLong || empty) return
          actions.decide("reecrit", { note_short: short.trim(), note_long: long.trim() })
          onEditingChange(false)
        }}
      >
        <Field data-invalid={tooLong || empty || undefined}>
          <div className="flex items-baseline justify-between">
            <FieldLabel htmlFor="note-short">Note courte</FieldLabel>
            <span className={cn("tabular text-xs text-muted-foreground", tooLong && "text-destructive")}>
              {short.length} / {NOTE_SHORT_MAX}
            </span>
          </div>
          <Textarea
            id="note-short"
            autoFocus
            rows={2}
            value={short}
            aria-invalid={tooLong || empty || undefined}
            onChange={(e) => setShort(e.target.value)}
          />
          <FieldDescription>Affichée sous le sous-titre, signée comme une note de l&apos;auteur·rice.</FieldDescription>
          {tooLong && <FieldError>La note courte ne doit pas dépasser {NOTE_SHORT_MAX} caractères.</FieldError>}
          {empty && <FieldError>Écrivez une note courte, ou rejetez le point.</FieldError>}
        </Field>
        <Field>
          <FieldLabel htmlFor="note-long">Note longue</FieldLabel>
          <Textarea id="note-long" rows={5} value={long} onChange={(e) => setLong(e.target.value)} />
        </Field>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={() => onEditingChange(false)}>
            Annuler
          </Button>
          <Button type="submit" disabled={tooLong || empty || actions.pending}>
            Enregistrer la note
          </Button>
        </div>
      </form>
    )
  }

  return (
    <section className="flex flex-col gap-3">
      <h3 className="text-xs font-medium text-muted-foreground">
        {point.nature === "humain" ? "Votre note" : "Brouillon de note"}
      </h3>
      <blockquote className="border-l-2 border-sens pl-3 text-base leading-snug">{p.note_short}</blockquote>
      <p className="text-sm leading-relaxed text-muted-foreground">{p.note_long}</p>
      {fromSound}
      {source}
      {p.proposition_ia && (
        <div className="flex flex-col gap-2">
          <Button
            variant="link"
            size="xs"
            className="self-start px-0"
            aria-expanded={showOriginal}
            onClick={() => setShowOriginal((v) => !v)}
          >
            {showOriginal ? "Masquer" : "Voir"} la proposition initiale de l&apos;IA
          </Button>
          {showOriginal && (
            <div className="rounded-md border border-dashed p-3 text-sm text-muted-foreground">
              <p>{p.proposition_ia.note_short}</p>
              <p className="mt-2 text-xs">{p.proposition_ia.note_long}</p>
            </div>
          )}
        </div>
      )}
    </section>
  )
}

/* ---------------------------------------------------------------------------------------------- */

function DecisionBar({
  status,
  pending,
  acceptLabel,
  acceptDisabled,
  onAccept,
  rejectLabel,
  onReject,
  extra,
}: {
  status: Point["status"]
  pending: boolean
  acceptLabel: string
  acceptDisabled?: boolean
  onAccept: () => void
  rejectLabel: string
  onReject: () => void
  extra?: React.ReactNode
}) {
  const accepted = status === "approuve" || status === "reecrit"
  return (
    <div className="flex shrink-0 gap-2 border-t bg-background p-3">
      <Button
        data-decision="accept"
        aria-keyshortcuts="A"
        title={`${acceptLabel} (A)`}
        onClick={onAccept}
        disabled={pending || acceptDisabled}
        aria-pressed={accepted}
        className="flex-1"
      >
        {pending && <Spinner data-icon="inline-start" />}
        {acceptLabel}
      </Button>
      {extra}
      <Button
        variant="outline"
        data-decision="reject"
        aria-keyshortcuts="R"
        title={`${rejectLabel} (R)`}
        onClick={onReject}
        disabled={pending}
        aria-pressed={status === "rejete"}
      >
        {rejectLabel}
      </Button>
    </div>
  )
}
