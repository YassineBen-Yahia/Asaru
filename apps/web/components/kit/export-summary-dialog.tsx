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
import { CallChip } from "@/components/motion/call-chip"
import { Checkbox } from "@/components/ui/checkbox"
import { DatePicker } from "@/components/ui/date-picker"
import { Label } from "@/components/ui/label"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import type { QuoteSound } from "@/lib/api"
import { todayDay } from "@/lib/day"
import { formatCredits } from "@/lib/labels"
import { useExportQuote, useRunExport } from "@/lib/queries"

const MOTIF_MAX = 200

function soundPrice(s: QuoteSound): React.ReactNode {
  if (s.deja_licencie) return "Licence déjà acquise"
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
  const today = todayDay()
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
            Voici ce que coûte cet export. Rien n&apos;est débité avant votre confirmation.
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
                  {q.frais_export > 0 ? formatCredits(q.frais_export) : "Déjà réglés"}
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
                        Retiré par son auteur·rice
                      </Badge>
                    )}
                  </span>
                  <span className="tabular shrink-0 text-muted-foreground">{soundPrice(s)}</span>
                </li>
              ))}
              {q.sons.length === 0 && (
                <li className="text-muted-foreground">
                  Aucun son ajouté : la bande-son d&apos;origine est gardée telle quelle.
                </li>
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
                Chaque son vous est accordé pour ce film, sans limite de durée et sans exclusivité. Le passeport
                mentionne la licence, jamais son prix.
              </p>
            )}

            {q.embargo_suspendu && (
              <p className="border-t pt-3 text-xs text-muted-foreground">
                Vous ne pouvez plus garder l&apos;identité de vos films secrète : elle sera publique dès l&apos;export.
              </p>
            )}
            {q.embargo_possible && (
              <fieldset className="flex flex-col gap-2 border-t pt-3">
                <legend className="mb-1 font-medium">Votre film dans le registre public</legend>
                <p className="text-xs text-muted-foreground">
                  Chaque export apparaît dans le registre public : on y voit ce que l&apos;IA a fait (sous-titres,
                  notes, sons) et l&apos;empreinte du kit. Si votre film n&apos;est pas encore sorti, vous pouvez
                  garder secrets son titre, son ou sa cinéaste et ses sons, pour un temps limité.
                </p>
                <RadioGroup value={mode} onValueChange={(v) => setMode(v as "now" | "seal")}>
                  <div className="flex items-center gap-2">
                    <RadioGroupItem value="now" id="publish-now" />
                    <Label htmlFor="publish-now" className="font-normal">
                      Rendre le titre public dès maintenant
                    </Label>
                  </div>
                  <div className="flex items-center gap-2">
                    <RadioGroupItem value="seal" id="publish-seal" />
                    <Label htmlFor="publish-seal" className="font-normal">
                      Garder le titre secret jusqu&apos;à la sortie du film
                    </Label>
                  </div>
                </RadioGroup>
                {mode === "seal" && (
                  <div className="flex flex-col gap-3 rounded-md border p-3">
                    <div className="flex flex-col gap-1.5">
                      <Label htmlFor="seal-motif">Pourquoi le garder secret ?</Label>
                      <Textarea
                        id="seal-motif"
                        rows={2}
                        value={motif}
                        maxLength={MOTIF_MAX}
                        placeholder="Par exemple : première en festival"
                        onChange={(e) => setMotif(e.target.value)}
                      />
                      <p className="text-xs text-muted-foreground">
                        Seule l&apos;équipe d&apos;Asaru le lira, et seulement pour vérifier un signalement.
                      </p>
                    </div>
                    <div className="flex flex-col gap-1.5">
                      <Label htmlFor="seal-date">Date de sortie prévue</Label>
                      <DatePicker
                        id="seal-date"
                        value={day}
                        min={today}
                        onChange={setDay}
                        presets={[
                          { label: "Dans 3 mois", months: 3 },
                          { label: "Dans 6 mois", months: 6 },
                          { label: "Dans 1 an", months: 12 },
                        ]}
                      />
                    </div>
                    <p className="text-xs text-muted-foreground">
                      Le titre devient public à la date de sortie prévue, plus tôt si vous le décidez, et au plus tard
                      dans {q.embargo_initial_mois} mois. Vous pourrez prolonger par périodes de 6 mois, jusqu&apos;à{" "}
                      {q.embargo_plafond_mois} mois. Au-delà, si le film n&apos;est toujours pas sorti, vous le
                      déclarerez : cette déclaration est datée et publique.{" "}
                      <strong className="font-medium text-foreground">
                        Si vous ne faites rien, le titre devient public à l&apos;échéance.
                      </strong>{" "}
                      Un rappel s&apos;affichera dans votre liste de projets.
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
                        J&apos;ai lu et j&apos;accepte ces conditions.
                      </Label>
                    </div>
                  </div>
                )}
                <p className="text-xs text-muted-foreground">
                  Ce choix est définitif : il ne pourra plus changer lors des prochains exports.
                </p>
              </fieldset>
            )}

            {q.manque_credits_achetes > 0 && q.solde >= q.total && (
              <Alert variant="destructive">
                <AlertDescription>
                  Les sons payants se règlent avec des crédits achetés, pas avec les crédits offerts à
                  l&apos;inscription. Il vous manque {formatCredits(q.manque_credits_achetes)} achetés. Vous pouvez
                  aussi remplacer ces sons par des sons gratuits.{" "}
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

        {run.isPending && (
          <CallChip
            icon={PackageIcon}
            name="Préparation du kit"
            detail="mixage, sous-titres, passeport"
            status="running"
            expectedMs={20_000}
            className="w-full"
          />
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
