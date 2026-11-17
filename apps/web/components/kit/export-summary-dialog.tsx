"use client"

import Link from "next/link"
import { useState } from "react"
import { PackageIcon } from "lucide-react"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import type { QuoteSound } from "@/lib/api"
import { publicationDay } from "@/lib/format"
import { formatCredits } from "@/lib/labels"
import { useExportQuote, useRunExport } from "@/lib/queries"

function soundPrice(s: QuoteSound): React.ReactNode {
  if (s.deja_licencie) return "Déjà licencié dans ce projet"
  if (s.total === 0) return s.est_a_moi ? "Gratuit (votre son)" : "Gratuit"
  return formatCredits(s.total)
}

/** The bill, shown before anything is debited: nothing is charged until the user confirms here. */
export function ExportSummaryDialog({
  projectId,
  open,
  onOpenChange,
}: {
  projectId: string
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const quote = useExportQuote(projectId, open)
  const run = useRunExport(projectId)
  const q = quote.data
  // Publication in the public registry: immediate, or on a chosen day (first export only, UTC like the API).
  const [mode, setMode] = useState<"now" | "date">("now")
  const [day, setDay] = useState("")
  const today = new Date().toISOString().slice(0, 10)
  const embargo = q?.embargo_possible === true && mode === "date"
  const dayValid = !embargo || (day !== "" && day >= today && day <= (q?.embargo_max ?? ""))

  function confirm() {
    if (!q) return
    run.mutate(
      { total: q.total, publicationDifferee: embargo ? day : undefined },
      { onSuccess: () => onOpenChange(false) }
    )
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) {
          run.reset()
          setMode("now")
          setDay("")
        }
        onOpenChange(next)
      }}
    >
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Exporter le kit de voyage</DialogTitle>
          <DialogDescription>
            Vérifiez ce qui sera débité. Rien ne l&apos;est avant votre confirmation.
          </DialogDescription>
        </DialogHeader>

        {quote.isPending && <Skeleton className="h-40" />}
        {quote.isError && (
          <Alert variant="destructive">
            <AlertDescription>{quote.error.message}</AlertDescription>
          </Alert>
        )}

        {q && (
          <div className="flex flex-col gap-3 text-sm">
            <ul className="flex flex-col gap-2">
              <li className="flex justify-between gap-4">
                <span>Frais d&apos;export</span>
                <span className="tabular text-muted-foreground">
                  {q.frais_export > 0 ? formatCredits(q.frais_export) : "Déjà payés"}
                </span>
              </li>
              {q.sons.map((s) => (
                <li key={s.sound_id} className="flex justify-between gap-4">
                  <span className="flex min-w-0 flex-col gap-1">
                    <span className="truncate">
                      {s.titre}
                      {s.auteur && <span className="text-muted-foreground"> · {s.auteur}</span>}
                    </span>
                    {s.retire && (
                      <Badge variant="outline" className="w-fit">
                        Retiré par son créateur
                      </Badge>
                    )}
                  </span>
                  <span className="tabular shrink-0 text-muted-foreground">{soundPrice(s)}</span>
                </li>
              ))}
              {q.sons.length === 0 && (
                <li className="text-muted-foreground">Aucun son à licencier : la bande-son d&apos;origine est conservée.</li>
              )}
            </ul>

            <div className="flex flex-col gap-1 border-t pt-3">
              <p className="flex justify-between gap-4 font-medium">
                <span>Total</span>
                <span className="tabular">{formatCredits(q.total)}</span>
              </p>
              <p className="flex justify-between gap-4 text-muted-foreground">
                <span>Votre solde</span>
                <span className="tabular">{formatCredits(q.solde)}</span>
              </p>
              <p className="flex justify-between gap-4 text-muted-foreground">
                <span>Solde après l&apos;export</span>
                <span className="tabular">{formatCredits(q.solde_apres)}</span>
              </p>
            </div>

            {q.sons.some((s) => !s.deja_licencie) && (
              <p className="text-xs text-muted-foreground">
                Chaque son devient une licence pour ce projet, perpétuelle et non exclusive. Elle figure dans le
                passeport sans son prix.
              </p>
            )}

            {q.embargo_possible && (
              <fieldset className="flex flex-col gap-2 border-t pt-3">
                <legend className="mb-1 font-medium">Publication au registre public</legend>
                <RadioGroup value={mode} onValueChange={(v) => setMode(v as "now" | "date")}>
                  <div className="flex items-center gap-2">
                    <RadioGroupItem value="now" id="publish-now" />
                    <Label htmlFor="publish-now" className="font-normal">
                      Dès l&apos;export
                    </Label>
                  </div>
                  <div className="flex items-center gap-2">
                    <RadioGroupItem value="date" id="publish-date" />
                    <Label htmlFor="publish-date" className="font-normal">
                      À une date
                    </Label>
                  </div>
                </RadioGroup>
                {mode === "date" && (
                  <Input
                    type="date"
                    aria-label="Date de publication"
                    value={day}
                    min={today}
                    max={q.embargo_max}
                    onChange={(e) => setDay(e.target.value)}
                    className="w-fit"
                  />
                )}
                <p className="text-xs text-muted-foreground">
                  La publication au registre est automatique. La date se fixe maintenant et ne pourra plus changer ;
                  elle ne peut pas dépasser le {publicationDay(q.embargo_max)}.
                </p>
              </fieldset>
            )}

            {q.manque_credits_achetes > 0 && q.solde >= q.total && (
              <Alert variant="destructive">
                <AlertDescription>
                  Les sons payants se paient avec des crédits achetés : les crédits offerts à l&apos;inscription ne
                  peuvent pas les régler. Il vous manque {formatCredits(q.manque_credits_achetes)} achetés, ou
                  remplacez ces sons par des sons gratuits dans le projet.{" "}
                  <Link href="/credits" className="font-medium underline underline-offset-4">
                    Acheter des crédits
                  </Link>
                </AlertDescription>
              </Alert>
            )}
            {q.solde < q.total && (
              <Alert variant="destructive">
                <AlertDescription>
                  Il vous manque {formatCredits(q.total - q.solde)}.{" "}
                  <Link href="/credits" className="font-medium underline underline-offset-4">
                    Obtenir des crédits
                  </Link>
                </AlertDescription>
              </Alert>
            )}
          </div>
        )}

        {run.isError && (
          <Alert variant="destructive">
            <AlertDescription>{run.error.message}</AlertDescription>
          </Alert>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Annuler
          </Button>
          <Button onClick={confirm} disabled={!q || !q.suffisant || run.isPending || !dayValid}>
            {run.isPending ? <Spinner data-icon="inline-start" /> : <PackageIcon data-icon="inline-start" />}
            {q && q.total > 0 ? `Confirmer et payer ${formatCredits(q.total)}` : "Exporter"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
