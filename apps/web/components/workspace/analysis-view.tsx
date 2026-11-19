"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useState } from "react"
import {
  AudioLinesIcon,
  AudioWaveformIcon,
  BookOpenTextIcon,
  CaptionsIcon,
  FilmIcon,
  MusicIcon,
  RotateCwIcon,
  SparklesIcon,
  type LucideIcon,
} from "lucide-react"

import { PageHeader } from "@/components/app-shell/page-header"
import { CallChip } from "@/components/motion/call-chip"
import { ThoughtLine } from "@/components/motion/thought-line"
import { DeleteProjectDialog } from "@/components/projects/delete-project-dialog"
import { ProjectStatusBadge } from "@/components/projects/project-status"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import type { JobStatus, Project, ProjectStats } from "@/lib/api"
import type { ChipStatus } from "@/lib/call-chip"
import { formatCredits, STEP_LABELS } from "@/lib/labels"
import { useAnalysisQuote, useRetryAnalysis } from "@/lib/queries"

/** How long each step usually takes, from the clip's length: only feeds the estimated fill of its chip. */
function expectedMs(module: string, clip: number | null): number {
  const minutes = Math.max(0.5, (clip ?? 60) / 60)
  const perMinute: Record<string, number> = {
    prepare: 1_500,
    transcription: 12_000,
    subtitles: 15_000,
    culture: 10_000,
    sound_analysis: 2_000,
    foley: 2_000,
  }
  return Math.round(2_000 + (perMinute[module] ?? 6_000) * minutes)
}

const STEP_ICONS: Record<string, LucideIcon> = {
  prepare: FilmIcon,
  transcription: AudioWaveformIcon,
  subtitles: CaptionsIcon,
  culture: BookOpenTextIcon,
  sound_analysis: AudioLinesIcon,
  foley: MusicIcon,
}

const CHIP_STATUS: Record<JobStatus, ChipStatus> = {
  en_attente: "idle",
  en_cours: "running",
  termine: "done",
  echec: "error",
}

/** Live view of the analysis (fed by the server's event stream through the project query). */
export function AnalysisView({ project }: { project: Project; stats: ProjectStats }) {
  const router = useRouter()
  const [deleting, setDeleting] = useState(false)
  const retry = useRetryAnalysis(project.id)
  const failed = project.status === "echec"
  // A relaunch is charged again: the cost is shown on the button, and checked again on click.
  const relaunch = useAnalysisQuote(failed ? project.duration_s : null, project.modules_selected)
  const cost = relaunch.data?.quote.total ?? null
  const affordable = relaunch.data?.suffisant ?? true
  const failedJob = project.jobs.find((j) => j.status === "echec")
  const title = project.title || project.source_video
  const starts = project.jobs.map((j) => (j.started_at ? Date.parse(j.started_at) : NaN)).filter(Number.isFinite)
  const startedAt = starts.length > 0 ? Math.min(...starts) : undefined

  return (
    <>
      <PageHeader crumbs={[{ label: "Projets", href: "/projets" }, { label: title }]}>
        <ProjectStatusBadge status={project.status} />
      </PageHeader>
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-xl flex-col gap-8 px-6 py-14">
          <ThoughtLine
            label="Asaru analyse votre clip…"
            doneLabel="L'analyse s'est arrêtée"
            working={!failed}
            failed={failed}
            startedAt={startedAt}
          >
            <ol className="flex flex-col gap-2 pl-0.5" aria-label="Étapes de l'analyse">
              {project.jobs.map((job) => (
                <li key={job.module}>
                  <CallChip
                    icon={STEP_ICONS[job.module] ?? SparklesIcon}
                    name={STEP_LABELS[job.module] ?? job.module}
                    detail={
                      job.status === "termine" && job.n_points > 0
                        ? `${job.n_points} proposition${job.n_points > 1 ? "s" : ""}`
                        : undefined
                    }
                    status={CHIP_STATUS[job.status]}
                    expectedMs={expectedMs(job.module, project.duration_s)}
                    elapsedMs={job.status === "termine" && job.duration_s != null ? job.duration_s * 1000 : undefined}
                    startedAt={job.started_at ? Date.parse(job.started_at) : undefined}
                    className="w-full"
                  />
                </li>
              ))}
            </ol>
          </ThoughtLine>

          {!failed && (
            <p className="text-sm text-muted-foreground">
              Le film n&apos;est lu qu&apos;une fois. Vous pouvez fermer cette page : l&apos;analyse continue et vous
              retrouverez votre projet dans la liste.
            </p>
          )}

          {failed && (
            <>
              <Alert variant="destructive">
                <AlertTitle>
                  L&apos;étape « {STEP_LABELS[failedJob?.module ?? ""] ?? failedJob?.module} » n&apos;a pas abouti
                </AlertTitle>
                <AlertDescription className="break-words">
                  {failedJob?.error ?? "Une erreur inattendue est survenue."}
                </AlertDescription>
              </Alert>
              <p className="text-sm text-muted-foreground">
                Votre clip est conservé et les crédits de cette analyse vous ont été rendus. Vous pouvez la relancer
                {cost !== null && <> pour {formatCredits(cost)}</>}.
                {!affordable && (
                  <>
                    {" "}
                    Votre solde ne suffit pas :{" "}
                    <Link href="/credits" className="font-medium text-foreground underline underline-offset-4">
                      obtenir des crédits
                    </Link>
                    .
                  </>
                )}
              </p>
              <div className="flex flex-wrap gap-2">
                <Button
                  disabled={retry.isPending || cost === null || !affordable}
                  onClick={() => cost !== null && retry.mutate({ cost })}
                >
                  {retry.isPending ? <Spinner data-icon="inline-start" /> : <RotateCwIcon data-icon="inline-start" />}
                  Relancer l&apos;analyse
                </Button>
                <Button variant="outline" onClick={() => setDeleting(true)}>
                  Supprimer le projet
                </Button>
              </div>
              <DeleteProjectDialog
                projectId={project.id}
                title={title}
                open={deleting}
                onOpenChange={setDeleting}
                onDeleted={() => router.push("/projets")}
              />
            </>
          )}
        </div>
      </div>
    </>
  )
}
