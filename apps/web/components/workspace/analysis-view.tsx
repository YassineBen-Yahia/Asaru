"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useState } from "react"
import { CircleCheckIcon, CircleDashedIcon, CircleXIcon, RotateCwIcon } from "lucide-react"

import { PageHeader } from "@/components/app-shell/page-header"
import { DeleteProjectDialog } from "@/components/projects/delete-project-dialog"
import { ProjectStatusBadge } from "@/components/projects/project-status"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Progress } from "@/components/ui/progress"
import { Spinner } from "@/components/ui/spinner"
import type { Job, Project, ProjectStats } from "@/lib/api"
import { duration } from "@/lib/format"
import { formatCredits, STEP_LABELS } from "@/lib/labels"
import { useAnalysisQuote, useRetryAnalysis } from "@/lib/queries"
import { cn } from "@/lib/utils"

/** Live view of the pipeline (fed by the SSE stream through the project query). */
export function AnalysisView({ project, stats }: { project: Project; stats: ProjectStats }) {
  const router = useRouter()
  const [deleting, setDeleting] = useState(false)
  const retry = useRetryAnalysis(project.id)
  const failed = project.status === "echec"
  // A relaunch is charged again: the cost is shown on the button, and checked by the API on click.
  const relaunch = useAnalysisQuote(failed ? project.duration_s : null, project.modules_selected)
  const cost = relaunch.data?.quote.total ?? null
  const affordable = relaunch.data?.suffisant ?? true
  const failedJob = project.jobs.find((j) => j.status === "echec")
  const title = project.title || project.source_video

  return (
    <>
      <PageHeader crumbs={[{ label: "Projets", href: "/projets" }, { label: title }]}>
        <ProjectStatusBadge status={project.status} />
      </PageHeader>
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-lg flex-col gap-6 px-6 py-12">
          <div className="flex flex-col gap-1">
            <h1 className="text-xl font-semibold tracking-tight">
              {failed ? "L'analyse n'a pas abouti" : "Analyse du clip"}
            </h1>
            <p className="text-sm text-muted-foreground">
              {failed
                ? "Le clip importé est conservé : corrigez la cause ci-dessous, puis relancez l'analyse."
                : "Le film est lu une seule fois. Vous pouvez quitter cette page, l'analyse continue."}
            </p>
          </div>

          {!failed && (
            <div className="flex flex-col gap-2">
              <Progress
                value={(stats.jobs_done / Math.max(1, stats.jobs_total)) * 100}
                aria-label="Avancement de l'analyse"
              />
              <p className="tabular text-xs text-muted-foreground">
                {stats.jobs_done} étape{stats.jobs_done > 1 ? "s" : ""} sur {stats.jobs_total}
              </p>
            </div>
          )}

          <ol className="flex flex-col" aria-label="Étapes de l'analyse">
            {project.jobs.map((job) => (
              <Step key={job.module} job={job} />
            ))}
          </ol>

          {failed && (
            <>
              <Alert variant="destructive">
                <AlertTitle>
                  Échec à l&apos;étape « {STEP_LABELS[failedJob?.module ?? ""] ?? failedJob?.module} »
                </AlertTitle>
                <AlertDescription className="break-words">{failedJob?.error ?? "Erreur inconnue."}</AlertDescription>
              </Alert>
              <p className="text-sm text-muted-foreground">
                Les crédits de cette analyse sont remboursés automatiquement. Relancer l&apos;analyse les débite de
                nouveau{cost !== null && <> ({formatCredits(cost)})</>}.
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
              <div className="flex gap-2">
                <Button
                  disabled={retry.isPending || cost === null || !affordable}
                  onClick={() => cost !== null && retry.mutate({ cost })}
                >
                  {retry.isPending ? <Spinner data-icon="inline-start" /> : <RotateCwIcon data-icon="inline-start" />}
                  Relancer l&apos;analyse{cost !== null && ` (${formatCredits(cost)})`}
                </Button>
                <Button variant="outline" onClick={() => setDeleting(true)}>
                  Supprimer ce projet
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

function Step({ job }: { job: Job }) {
  const running = job.status === "en_cours"
  return (
    <li
      aria-current={running ? "step" : undefined}
      className={cn(
        "flex items-center gap-3 border-b py-3 text-sm last:border-0",
        job.status === "en_attente" && "text-muted-foreground"
      )}
    >
      {job.status === "termine" && <CircleCheckIcon className="size-4 shrink-0 text-primary" aria-label="Terminé" />}
      {running && <Spinner className="size-4 shrink-0 text-primary" aria-label="En cours" />}
      {job.status === "en_attente" && <CircleDashedIcon className="size-4 shrink-0" aria-label="En attente" />}
      {job.status === "echec" && <CircleXIcon className="size-4 shrink-0 text-destructive" aria-label="Échec" />}
      <span className={cn("flex-1", running && "font-medium")}>{STEP_LABELS[job.module] ?? job.module}</span>
      <span className="tabular text-xs text-muted-foreground">
        {job.status === "termine" &&
          (job.n_points > 0 ? `${job.n_points} point${job.n_points > 1 ? "s" : ""}, ` : "") +
            duration(job.duration_s)}
        {running && "en cours"}
      </span>
    </li>
  )
}
