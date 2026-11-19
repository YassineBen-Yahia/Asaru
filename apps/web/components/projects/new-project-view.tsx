"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useRef, useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { CloudIcon, CoinsIcon, FilmIcon, FlaskConicalIcon, HardDriveIcon, UploadIcon } from "lucide-react"

import { PageHeader } from "@/components/app-shell/page-header"
import { CallChip } from "@/components/motion/call-chip"
import { VideoDropZone } from "@/components/projects/video-drop-zone"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
  FieldLegend,
  FieldSet,
  FieldTitle,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { ApiError, createProject, type AnalysisQuote, type ModuleId, type SystemInfo } from "@/lib/api"
import { formatCredits, MODULE_LABELS } from "@/lib/labels"
import { dataFlow } from "@/lib/privacy"
import { keys, useAnalysisQuote, useSystem } from "@/lib/queries"

// Fallback when the server can't be reached yet: the same (lack of) dependencies the API reports.
const DEFAULT_MODULES: SystemInfo["modules"] = [
  { id: "subtitles", requires: [] },
  { id: "culture", requires: [] },
  { id: "foley", requires: [] },
]

type Errors = Partial<Record<"video" | "rights", string>>

export function NewProjectView() {
  const router = useRouter()
  const qc = useQueryClient()
  const system = useSystem()
  const modules = system.data?.modules ?? DEFAULT_MODULES

  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState("")
  const [selected, setSelected] = useState<Set<ModuleId>>(new Set())
  const [rights, setRights] = useState(false)
  const [errors, setErrors] = useState<Errors>({})
  const [progress, setProgress] = useState<number | null>(null)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const abort = useRef<AbortController | null>(null)
  // The browser reads the clip's length; the API prices the analysis from it before anything is sent.
  const [clip, setClip] = useState<{ file: File; seconds: number | null } | null>(null)
  const seconds = clip && clip.file === file ? clip.seconds : null
  const lengthRead = clip !== null && clip.file === file
  const quote = useAnalysisQuote(seconds, [...selected])
  // A cost the API gave back with a 409 (clip length unreadable, or a price moved): shown, then confirmed.
  const [confirm, setConfirm] = useState<{ total: number; solde: number } | null>(null)
  const cost = quote.data
    ? { total: quote.data.quote.total, solde: quote.data.solde }
    : seconds === null && confirm
      ? confirm
      : null
  const short = cost !== null && cost.solde < cost.total

  const uploading = progress !== null
  // A module is locked on while another selected module needs it (none today: Sens and Sous-titres are siblings).
  const requiredBy = (id: ModuleId) =>
    modules.filter((m) => selected.has(m.id) && m.requires.includes(id)).map((m) => m.id)

  function toggle(id: ModuleId, on: boolean) {
    const next = new Set(selected)
    if (on) {
      next.add(id)
      for (const dep of modules.find((m) => m.id === id)?.requires ?? []) next.add(dep)
    } else {
      next.delete(id)
    }
    setSelected(next)
    setConfirm(null)
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    const found: Errors = {}
    if (!file) found.video = "Choisissez le clip à importer."
    if (!rights) found.rights = "Confirmez que vous avez les droits sur ce clip."
    setErrors(found)
    if (Object.keys(found).length || !file) return

    setSubmitError(null)
    setProgress(0)
    abort.current = new AbortController()
    try {
      const created = await createProject(
        {
          video: file,
          title: title || file.name.replace(/\.[^.]+$/, ""),
          modules: [...selected],
          rightsDeclared: rights,
          // 0 when the length is unreadable: the API answers 409 with the real cost, shown before a second try.
          coutAccepte: cost?.total ?? 0,
        },
        setProgress,
        abort.current.signal
      )
      qc.setQueryData(keys.project(created.project.id), created)
      qc.invalidateQueries({ queryKey: keys.projects })
      router.push(`/projets/${created.project.id}`)
    } catch (err) {
      setProgress(null)
      if (err instanceof DOMException && err.name === "AbortError") return
      if (err instanceof ApiError && err.status === 409 && isQuoteBody(err.devis)) {
        // Nothing was created or debited: show the real cost and let the user decide.
        setConfirm({ total: err.devis.total, solde: err.devis.solde })
        qc.invalidateQueries({ queryKey: ["analysis-quote"] })
        setSubmitError(null)
        return
      }
      setSubmitError(err instanceof Error ? err.message : "L'import a échoué.")
    }
  }

  return (
    <>
      <PageHeader crumbs={[{ label: "Projets", href: "/projets" }, { label: "Nouveau projet" }]} />
      <div className="flex-1 overflow-y-auto">
        <form onSubmit={submit} noValidate className="mx-auto flex max-w-2xl flex-col gap-8 px-6 py-10">
          <div className="flex flex-col gap-1">
            <h1 className="text-2xl font-semibold tracking-tight">Nouveau projet</h1>
            <p className="text-sm text-muted-foreground">
              Asaru ne modifie jamais votre clip. Importez-le tel quel et travaillez à la main, ou demandez à
              l&apos;IA de vous faire des propositions, maintenant ou plus tard. Vous gardez le dernier mot.
            </p>
          </div>

          <FieldGroup>
            <Field data-invalid={!!errors.video || undefined}>
              <FieldTitle>Clip vidéo</FieldTitle>
              <VideoDropZone
                file={file}
                disabled={uploading}
                invalid={!!errors.video}
                describedBy={errors.video ? "video-error" : undefined}
                onDuration={(f, s) => setClip({ file: f, seconds: s })}
                onFile={(f) => {
                  setFile(f)
                  setConfirm(null)
                  setErrors((e) => ({ ...e, video: undefined }))
                  if (!title) setTitle(f.name.replace(/\.[^.]+$/, ""))
                }}
              />
              {errors.video && <FieldError id="video-error">{errors.video}</FieldError>}
            </Field>

            <Field>
              <FieldLabel htmlFor="title">Titre de travail</FieldLabel>
              <Input
                id="title"
                value={title}
                maxLength={200}
                disabled={uploading}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="La médina, un vendredi"
              />
            </Field>

            <FieldSet>
              <FieldLegend variant="label">Propositions de l&apos;IA (facultatif)</FieldLegend>
              <FieldDescription>
                Sans rien cocher, l&apos;import est gratuit. Chaque proposition de l&apos;IA attendra votre décision :
                accepter, réécrire ou rejeter.
              </FieldDescription>
              <FieldGroup className="gap-2">
                {modules.map(({ id }) => {
                  const lockedBy = requiredBy(id)
                  const checked = selected.has(id)
                  return (
                    <FieldLabel key={id} htmlFor={`module-${id}`}>
                      <Field orientation="horizontal" data-disabled={uploading || lockedBy.length > 0 || undefined}>
                        <Checkbox
                          id={`module-${id}`}
                          checked={checked}
                          disabled={uploading || lockedBy.length > 0}
                          onCheckedChange={(v) => toggle(id, v === true)}
                        />
                        <FieldContent>
                          <FieldTitle>{MODULE_LABELS[id].title}</FieldTitle>
                          <FieldDescription>
                            {MODULE_LABELS[id].description}
                            {lockedBy.length > 0 &&
                              ` Requis par ${lockedBy.map((m) => MODULE_LABELS[m].title).join(" et ")}.`}
                          </FieldDescription>
                        </FieldContent>
                      </Field>
                    </FieldLabel>
                  )
                })}
              </FieldGroup>
            </FieldSet>

            <Field orientation="horizontal" data-invalid={!!errors.rights || undefined}>
              <Checkbox
                id="rights"
                checked={rights}
                disabled={uploading}
                aria-invalid={!!errors.rights || undefined}
                onCheckedChange={(v) => {
                  setRights(v === true)
                  setErrors((e) => ({ ...e, rights: undefined }))
                }}
              />
              <FieldContent>
                <FieldLabel htmlFor="rights">Je déclare avoir les droits sur ce clip</FieldLabel>
                <FieldDescription>
                  Vous avez le droit de le faire traiter. Il reste privé et ne sert jamais à entraîner une IA.
                </FieldDescription>
                {errors.rights && <FieldError>{errors.rights}</FieldError>}
              </FieldContent>
            </Field>
          </FieldGroup>

          {file && selected.size > 0 && (
            <CostSummary
              quote={quote.data?.quote ?? null}
              pending={quote.isFetching && !quote.data}
              unreadable={lengthRead && seconds === null}
              confirm={confirm}
              solde={cost?.solde ?? null}
            />
          )}

          {submitError && (
            <Alert variant="destructive">
              <AlertTitle>L&apos;import a échoué</AlertTitle>
              <AlertDescription>{submitError}</AlertDescription>
            </Alert>
          )}

          <div className="flex flex-col gap-3 border-t pt-6">
            {uploading ? (
              <div className="flex flex-wrap items-center gap-3">
                <div className="flex min-w-0 flex-1 flex-col gap-2">
                  <CallChip
                    icon={UploadIcon}
                    name="Envoi du clip"
                    detail={file?.name}
                    status={progress < 1 ? "running" : "done"}
                    progress={progress}
                    className="w-full"
                  />
                  {progress >= 1 && (
                    <CallChip
                      icon={FilmIcon}
                      name="Préparation du projet"
                      status="running"
                      expectedMs={6_000}
                      className="w-full"
                    />
                  )}
                </div>
                {progress < 1 && (
                  <Button type="button" variant="outline" onClick={() => abort.current?.abort()}>
                    Annuler
                  </Button>
                )}
              </div>
            ) : (
              <div className="flex items-center justify-between gap-4">
                <ProcessingNote system={system.data} modules={[...selected]} />
                <Button type="submit" className="shrink-0" disabled={short}>
                  {selected.size === 0
                    ? "Importer"
                    : cost
                      ? `Importer et analyser (${formatCredits(cost.total)})`
                      : "Importer et analyser"}
                </Button>
              </div>
            )}
          </div>
        </form>
      </div>
    </>
  )
}

function isQuoteBody(devis: unknown): devis is { total: number; solde: number } {
  const d = devis as { total?: unknown; solde?: unknown } | null
  return typeof d?.total === "number" && typeof d?.solde === "number"
}

/** What the analysis will cost, before anything is sent (credits are only debited when it is launched). */
function CostSummary({
  quote,
  pending,
  unreadable,
  confirm,
  solde,
}: {
  quote: AnalysisQuote | null
  pending: boolean
  unreadable: boolean
  confirm: { total: number; solde: number } | null
  solde: number | null
}) {
  const total = quote?.total ?? confirm?.total ?? null
  const short = total !== null && solde !== null && solde < total
  const remaining = total !== null && solde !== null ? solde - total : null
  const share = total !== null && solde && solde > 0 ? (100 * total) / solde : null

  return (
    <section aria-label="Coût de l'analyse" className="flex flex-col gap-2 rounded-lg border bg-card p-4 text-sm">
      <h2 className="flex items-center gap-2 font-medium">
        <CoinsIcon className="size-4 text-muted-foreground" aria-hidden />
        Coût de l&apos;analyse
      </h2>
      {quote ? (
        <>
          <ul className="flex flex-col gap-0.5 text-muted-foreground">
            {Object.entries(quote.detail).map(([id, amount]) => (
              <li key={id} className="flex justify-between gap-4">
                <span>{MODULE_LABELS[id as ModuleId]?.title ?? id}</span>
                <span className="tabular">{formatCredits(amount)}</span>
              </li>
            ))}
          </ul>
          <p className="flex justify-between gap-4 border-t pt-2 font-medium">
            <span>Total ({quote.minutes} min entamée{quote.minutes > 1 ? "s" : ""})</span>
            <span className="tabular">{formatCredits(quote.total)}</span>
          </p>
        </>
      ) : confirm ? (
        <p>
          L&apos;analyse coûte <strong className="tabular">{formatCredits(confirm.total)}</strong>.{" "}
          {short ? "" : "Cliquez de nouveau pour la lancer à ce prix."}
        </p>
      ) : unreadable ? (
        <p className="text-muted-foreground">
          Votre navigateur ne peut pas lire la durée de ce clip. Le coût s&apos;affichera après l&apos;envoi, et rien
          ne sera débité avant votre confirmation.
        </p>
      ) : pending ? (
        <p className="text-muted-foreground">Calcul du coût…</p>
      ) : (
        <p className="text-muted-foreground">Choisissez au moins une analyse pour voir son coût.</p>
      )}
      {solde !== null && (
        <div className="text-xs text-muted-foreground">
          <p>
            Votre solde : <span className="tabular">{formatCredits(solde)}</span>. Après cette analyse : {" "}
            <span className="tabular">{formatCredits(remaining ?? solde)}</span>
            {share !== null && ` (${share.toFixed(1)} % de votre solde actuel)`}.
          </p>
          <p>Le montant est accepté avant lancement et remboursé si l&apos;analyse échoue.</p>
        </div>
      )}
      {short && (
        <p className="text-sm text-destructive">
          Il vous manque {formatCredits((total ?? 0) - (solde ?? 0))}.{" "}
          <Link href="/credits" className="font-medium underline underline-offset-4">
            Obtenir des crédits
          </Link>
        </p>
      )}
    </section>
  )
}

/** Says where the clip's audio will go before anything is sent: the user decides knowing it. */
function ProcessingNote({ system, modules }: { system?: SystemInfo; modules: ModuleId[] }) {
  if (!system) return <span />
  if (modules.length === 0) {
    return (
      <p className="flex items-start gap-2 text-xs text-muted-foreground">
        <HardDriveIcon className="mt-px size-3.5 shrink-0" aria-hidden />
        Sans analyse, votre clip ne quitte pas Asaru.
      </p>
    )
  }
  const flow = system.fake_mode ? null : dataFlow(system, modules)
  const [Icon, text] = flow
    ? [flow.cloud ? CloudIcon : HardDriveIcon, flow.text]
    : [FlaskConicalIcon, "Mode simulé : les propositions sont des exemples préparés, aucune IA n'est appelée."]
  return (
    <p className="flex items-start gap-2 text-xs text-muted-foreground">
      <Icon className="mt-px size-3.5 shrink-0" aria-hidden />
      {text}
    </p>
  )
}
