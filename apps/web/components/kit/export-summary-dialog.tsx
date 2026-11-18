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
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import type { QuoteSound } from "@/lib/api"
import { formatCredits } from "@/lib/labels"
import { useExportQuote, useRunExport } from "@/lib/queries"

const MOTIF_MAX = 200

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
  // The registry entry exists from the export either way; only the film's identity can be sealed (first export
  // only). Dates are UTC, like the API.
  const [mode, setMode] = useState<"now" | "seal">("now")
  const [motif, setMotif] = useState("")
  const [day, setDay] = useState("")
  const [accepted, setAccepted] = useState(false)
  const today = new Date().toISOString().slice(0, 10)
  const seal = q?.embargo_possible === true && mode === "seal"
  const sealValid =
    !seal || (motif.trim() !== "" && motif.trim().length <= MOTIF_MAX && day !== "" && day >= today && accepted)

  function confirm() {
    if (!q) return
    run.mutate(
      {
        total: q.total,
        embargo: seal ? { motif: motif.trim(), date_prevue: day, conditions_acceptees: accepted } : undefined,
      },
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
          setMotif("")
          setDay("")
          setAccepted(false)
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

            {q.embargo_suspendu && (
              <p className="border-t pt-3 text-xs text-muted-foreground">
                Votre option d&apos;embargo est suspendue : l&apos;identité du film sera publique dès l&apos;export.
              </p>
            )}
            {q.embargo_possible && (
              <fieldset className="flex flex-col gap-2 border-t pt-3">
                <legend className="mb-1 font-medium">Identité du film dans le registre public</legend>
                <p className="text-xs text-muted-foreground">
                  L&apos;entrée du registre est créée dès l&apos;export, sans exception : elle dit quels types d&apos;IA
                  ont servi (sous-titres, notes, sons), l&apos;énergie et l&apos;empreinte du kit. Seuls le titre, le
                  cinéaste et les sons peuvent être scellés, pour une durée limitée.
                </p>
                <RadioGroup value={mode} onValueChange={(v) => setMode(v as "now" | "seal")}>
                  <div className="flex items-center gap-2">
                    <RadioGroupItem value="now" id="publish-now" />
                    <Label htmlFor="publish-now" className="font-normal">
                      Rendre l&apos;identité publique dès l&apos;export
                    </Label>
                  </div>
                  <div className="flex items-center gap-2">
                    <RadioGroupItem value="seal" id="publish-seal" />
                    <Label htmlFor="publish-seal" className="font-normal">
                      Sceller l&apos;identité du film
                    </Label>
                  </div>
                </RadioGroup>
                {mode === "seal" && (
                  <div className="flex flex-col gap-3 rounded-md border p-3">
                    <div className="flex flex-col gap-1.5">
                      <Label htmlFor="seal-motif">Motif</Label>
                      <Textarea
                        id="seal-motif"
                        rows={2}
                        value={motif}
                        maxLength={MOTIF_MAX}
                        placeholder="Par exemple : première en festival"
                        onChange={(e) => setMotif(e.target.value)}
                      />
                      <p className="text-xs text-muted-foreground">
                        Vu seulement par l&apos;équipe d&apos;Asaru si un signalement doit être vérifié.
                      </p>
                    </div>
                    <div className="flex flex-col gap-1.5">
                      <Label htmlFor="seal-date">Date de sortie prévue</Label>
                      <Input
                        id="seal-date"
                        type="date"
                        value={day}
                        min={today}
                        onChange={(e) => setDay(e.target.value)}
                        className="w-fit"
                      />
                    </div>
                    <p className="text-xs text-muted-foreground">
                      L&apos;identité est révélée à la première de ces dates : la date de sortie prévue, la levée
                      anticipée par vous, ou la fin de la période ({q.embargo_initial_mois} mois, renouvelable par pas
                      de 6 mois jusqu&apos;à {q.embargo_plafond_mois} mois). Au plafond, si le film n&apos;est pas sorti,
                      vous révélez ou vous déclarez qu&apos;il n&apos;a pas été rendu public ; la déclaration est datée
                      et publique, et se répète à chaque période.{" "}
                      <strong className="font-medium text-foreground">
                        Sans action de votre part, l&apos;identité est révélée à l&apos;échéance.
                      </strong>{" "}
                      Aucun e-mail n&apos;est envoyé : un bandeau vous le rappelle dans l&apos;application.
                    </p>
                    <ul className="flex list-disc flex-col gap-1 pl-4 text-xs">
                      {q.conditions.map((c) => (
                        <li key={c}>{c}</li>
                      ))}
                    </ul>
                    <div className="flex items-start gap-2">
                      <Checkbox
                        id="seal-conditions"
                        checked={accepted}
                        onCheckedChange={(v) => setAccepted(v === true)}
                      />
                      <Label htmlFor="seal-conditions" className="font-normal">
                        J&apos;accepte ces conditions.
                      </Label>
                    </div>
                  </div>
                )}
                <p className="text-xs text-muted-foreground">
                  Le choix se fait maintenant : il ne pourra plus changer aux prochains exports. Le registre atteste
                  uniquement de ce qu&apos;Asaru a fait.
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
          <Button onClick={confirm} disabled={!q || !q.suffisant || run.isPending || !sealValid}>
            {run.isPending ? <Spinner data-icon="inline-start" /> : <PackageIcon data-icon="inline-start" />}
            {q && q.total > 0 ? `Confirmer et payer ${formatCredits(q.total)}` : "Exporter"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
