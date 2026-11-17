"use client"

import { useRouter } from "next/navigation"
import { useRef, useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { CloudIcon, FlaskConicalIcon, HardDriveIcon } from "lucide-react"

import { PageHeader } from "@/components/app-shell/page-header"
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
import { Progress } from "@/components/ui/progress"
import { createProject, type ModuleId, type SystemInfo } from "@/lib/api"
import { MODULE_LABELS } from "@/lib/labels"
import { keys, useSystem } from "@/lib/queries"

// Fallback when the server can't be reached yet: the same dependency the API reports.
const DEFAULT_MODULES: SystemInfo["modules"] = [
  { id: "subtitles", requires: [] },
  { id: "culture", requires: ["subtitles"] },
  { id: "foley", requires: [] },
]

type Errors = Partial<Record<"video" | "modules" | "rights", string>>

export function NewProjectView() {
  const router = useRouter()
  const qc = useQueryClient()
  const system = useSystem()
  const modules = system.data?.modules ?? DEFAULT_MODULES

  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState("")
  const [selected, setSelected] = useState<Set<ModuleId>>(new Set(["subtitles", "culture", "foley"]))
  const [rights, setRights] = useState(false)
  const [errors, setErrors] = useState<Errors>({})
  const [progress, setProgress] = useState<number | null>(null)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const abort = useRef<AbortController | null>(null)

  const uploading = progress !== null
  // A module is locked on while another selected module needs it (Sens reads the subtitles).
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
    setErrors((e) => ({ ...e, modules: undefined }))
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    const found: Errors = {}
    if (!file) found.video = "Choisissez le clip à analyser."
    if (selected.size === 0) found.modules = "Choisissez au moins une analyse."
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
          coutAccepte: 0, // replaced by the cost shown on the form (next change): the API answers 409 with the real one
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
      setSubmitError(err instanceof Error ? err.message : "L'import a échoué.")
    }
  }

  return (
    <>
      <PageHeader crumbs={[{ label: "Projets", href: "/projets" }, { label: "Nouveau projet" }]} />
      <div className="flex-1 overflow-y-auto">
        <form onSubmit={submit} noValidate className="mx-auto flex max-w-2xl flex-col gap-8 px-6 py-10">
          <div className="flex flex-col gap-1">
            <h1 className="text-xl font-semibold tracking-tight">Nouveau projet</h1>
            <p className="text-sm text-muted-foreground">
              Asaru lit le clip une seule fois et ne le modifie jamais. Tout ce qu&apos;il propose reste une
              couche séparée que vous acceptez ou refusez.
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
                onFile={(f) => {
                  setFile(f)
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

            <FieldSet data-invalid={!!errors.modules || undefined}>
              <FieldLegend variant="label">Analyses</FieldLegend>
              <FieldDescription>Vous pourrez accepter, réécrire ou rejeter chaque proposition.</FieldDescription>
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
              {errors.modules && <FieldError>{errors.modules}</FieldError>}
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
                  Vous êtes autorisé·e à le faire traiter. Il reste privé et ne sert jamais à entraîner un modèle.
                </FieldDescription>
                {errors.rights && <FieldError>{errors.rights}</FieldError>}
              </FieldContent>
            </Field>
          </FieldGroup>

          {submitError && (
            <Alert variant="destructive">
              <AlertTitle>L&apos;import a échoué</AlertTitle>
              <AlertDescription>{submitError}</AlertDescription>
            </Alert>
          )}

          <div className="flex flex-col gap-3 border-t pt-6">
            {uploading ? (
              <div className="flex items-center gap-4">
                <div className="flex flex-1 flex-col gap-1.5">
                  <div className="flex justify-between text-sm">
                    <span>{progress < 1 ? "Envoi du clip…" : "Préparation du projet…"}</span>
                    <span className="tabular text-muted-foreground">{Math.round(progress * 100)} %</span>
                  </div>
                  <Progress value={progress * 100} aria-label="Envoi du clip" />
                </div>
                {progress < 1 && (
                  <Button type="button" variant="outline" onClick={() => abort.current?.abort()}>
                    Annuler
                  </Button>
                )}
              </div>
            ) : (
              <div className="flex items-center justify-between gap-4">
                <ProcessingNote system={system.data} />
                <Button type="submit" className="shrink-0">
                  Importer et analyser
                </Button>
              </div>
            )}
          </div>
        </form>
      </div>
    </>
  )
}

/** Says where the clip's audio will go before anything is sent: the user decides knowing it. */
function ProcessingNote({ system }: { system?: SystemInfo }) {
  if (!system) return <span />
  const [Icon, text] = system.fake_mode
    ? [FlaskConicalIcon, "Mode simulé : aucun modèle n'est appelé, les réponses sont figées."]
    : system.cloud_allowed && [system.providers.asr, system.providers.llm].includes("groq")
      ? [CloudIcon, "La bande-son et la transcription sont envoyées au fournisseur cloud configuré (Groq)."]
      : [HardDriveIcon, "Tout le traitement reste sur ce poste."]
  return (
    <p className="flex items-start gap-2 text-xs text-muted-foreground">
      <Icon className="mt-px size-3.5 shrink-0" aria-hidden />
      {text}
    </p>
  )
}
