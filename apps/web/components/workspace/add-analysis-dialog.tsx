"use client"

import Link from "next/link"
import { useState } from "react"
import { SparklesIcon } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Field, FieldContent, FieldDescription, FieldGroup, FieldLabel, FieldTitle } from "@/components/ui/field"
import { Spinner } from "@/components/ui/spinner"
import type { ModuleId, Project } from "@/lib/api"
import { formatCredits, MODULE_LABELS, STEP_LABELS } from "@/lib/labels"
import { useAnalysisQuote, useRetryAnalysis } from "@/lib/queries"

const MODULE_IDS: ModuleId[] = ["subtitles", "culture", "foley"]

/** The analyses this project has not had yet (a module already run is neither run nor paid again). */
export function pendingModules(project: Project): ModuleId[] {
  const done = new Set(project.jobs.filter((j) => j.status === "termine").map((j) => j.module))
  return MODULE_IDS.filter((id) => !done.has(id))
}

/** Adds AI analyses to a project that already exists: imported without analysis, or analysed in part. What is
 * already there (points, decisions, subtitles written by hand) is kept, the AI's proposals come beside it. */
export function AddAnalysisDialog({
  project,
  hasSubtitleLines,
  open,
  onOpenChange,
}: {
  project: Project
  /** Subtitles already exist: the Subtitles analysis would replace them, so it is not offered. */
  hasSubtitleLines: boolean
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const [selected, setSelected] = useState<Set<ModuleId>>(new Set())
  const run = useRetryAnalysis(project.id)
  const available = pendingModules(project)
  const chosen = available.filter((id) => selected.has(id) && !(id === "subtitles" && hasSubtitleLines))
  const quote = useAnalysisQuote(open ? project.duration_s : null, chosen)
  const total = quote.data?.quote.total ?? null
  const affordable = quote.data?.suffisant ?? true
  // The last attempt, when it failed: the project stays as it was and its credits were refunded.
  const lastFailure = project.jobs.find((j) => j.status === "echec")

  function toggle(id: ModuleId, on: boolean) {
    const next = new Set(selected)
    if (on) next.add(id)
    else next.delete(id)
    setSelected(next)
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Analyser avec l&apos;IA</DialogTitle>
          <DialogDescription>
            Ce que vous avez déjà fait est conservé : les propositions de l&apos;IA s&apos;ajoutent à côté, et vous
            les acceptez, réécrivez ou rejetez. Le clip n&apos;est jamais modifié.
          </DialogDescription>
        </DialogHeader>

        {lastFailure && (
          <Alert variant="destructive">
            <AlertTitle>
              La dernière analyse a échoué à l&apos;étape « {STEP_LABELS[lastFailure.module] ?? lastFailure.module} »
            </AlertTitle>
            <AlertDescription className="break-words">
              {lastFailure.error ?? "Une erreur inattendue est survenue."} Ses crédits vous ont été rendus et votre
              travail est intact.
            </AlertDescription>
          </Alert>
        )}

        {available.length === 0 ? (
          <p className="text-sm text-muted-foreground">Toutes les analyses ont déjà été lancées sur ce projet.</p>
        ) : (
          <FieldGroup className="gap-2">
            {available.map((id) => {
              const blocked = id === "subtitles" && hasSubtitleLines
              return (
                <FieldLabel key={id} htmlFor={`add-module-${id}`}>
                  <Field orientation="horizontal" data-disabled={blocked || run.isPending || undefined}>
                    <Checkbox
                      id={`add-module-${id}`}
                      checked={selected.has(id) && !blocked}
                      disabled={blocked || run.isPending}
                      onCheckedChange={(v) => toggle(id, v === true)}
                    />
                    <FieldContent>
                      <FieldTitle>{MODULE_LABELS[id].title}</FieldTitle>
                      <FieldDescription>
                        {blocked
                          ? "Ce projet a déjà des sous-titres : l'analyse les remplacerait."
                          : MODULE_LABELS[id].description}
                      </FieldDescription>
                    </FieldContent>
                  </Field>
                </FieldLabel>
              )
            })}
          </FieldGroup>
        )}

        {chosen.length > 0 && (
          <p className="text-sm text-muted-foreground">
            {total !== null ? (
              <>
                Coût : <strong className="tabular text-foreground">{formatCredits(total)}</strong>, débités au
                lancement et rendus si l&apos;analyse échoue.
              </>
            ) : (
              "Calcul du coût…"
            )}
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
        )}

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Annuler
          </Button>
          <Button
            disabled={run.isPending || chosen.length === 0 || total === null || !affordable}
            onClick={() =>
              total !== null &&
              run.mutate({ cost: total, modules: chosen }, { onSuccess: () => onOpenChange(false) })
            }
          >
            {run.isPending ? <Spinner data-icon="inline-start" /> : <SparklesIcon data-icon="inline-start" />}
            Lancer l&apos;analyse{total !== null && chosen.length > 0 && ` (${formatCredits(total)})`}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
