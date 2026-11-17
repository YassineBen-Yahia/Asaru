"use client"

import { useState } from "react"
import { FlaskConicalIcon, RotateCwIcon } from "lucide-react"

import { PageHeader } from "@/components/app-shell/page-header"
import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Field, FieldDescription, FieldError, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import type { Gains } from "@/lib/api"
import { date } from "@/lib/format"
import { formatCredits, SIMULATED_WITHDRAWAL_NOTE } from "@/lib/labels"
import { useGains, useWithdrawGains } from "@/lib/queries"

const money = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export function GainsView() {
  const gains = useGains()

  return (
    <>
      <PageHeader crumbs={[{ label: "Mes gains" }]} />
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-4xl flex-col gap-8 px-6 py-10">
          {gains.isError ? (
            <Alert variant="destructive">
              <AlertTitle>Impossible de charger vos gains</AlertTitle>
              <AlertDescription>{gains.error.message}</AlertDescription>
              <AlertAction>
                <Button size="sm" variant="outline" onClick={() => gains.refetch()}>
                  <RotateCwIcon data-icon="inline-start" />
                  Réessayer
                </Button>
              </AlertAction>
            </Alert>
          ) : gains.isPending ? (
            <Skeleton className="h-64 w-full" />
          ) : (
            <GainsContent gains={gains.data} />
          )}
        </div>
      </div>
    </>
  )
}

function GainsContent({ gains }: { gains: Gains }) {
  const withdraw = useWithdrawGains()
  const [text, setText] = useState("")
  const [error, setError] = useState<string | null>(null)

  const credits = Number(text)
  const estimate = Number.isInteger(credits) && credits > 0 ? credits * gains.taux_conversion : null

  function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!Number.isInteger(credits) || credits <= 0) return setError("Saisissez un nombre entier de crédits.")
    if (credits < gains.seuil_retrait) return setError(`Le retrait minimum est de ${formatCredits(gains.seuil_retrait)}.`)
    if (credits > gains.disponibles) return setError(`Vous ne pouvez retirer que ${formatCredits(gains.disponibles)}.`)
    setError(null)
    withdraw.mutate(credits, { onSuccess: () => setText("") })
  }

  return (
    <>
      <div className="grid gap-6 sm:grid-cols-2">
        <div className="flex flex-col gap-1">
          <p className="text-sm text-muted-foreground">Disponibles</p>
          <p className="tabular text-4xl font-semibold tracking-tight">{gains.disponibles.toLocaleString("fr-FR")}</p>
        </div>
        <div className="flex flex-col gap-1">
          <p className="text-sm text-muted-foreground">En attente de rétention</p>
          <p className="tabular text-4xl font-semibold tracking-tight">{gains.en_attente.toLocaleString("fr-FR")}</p>
          {gains.prochaine_disponibilite && (
            <p className="text-xs text-muted-foreground">
              Prochains gains disponibles : {date(gains.prochaine_disponibilite)}
            </p>
          )}
        </div>
      </div>

      <p className="text-sm text-muted-foreground">
        Chaque licence vendue pour l&apos;un de vos sons crédite vos gains, hors commission d&apos;Asaru. Les gains
        ne se dépensent pas dans Asaru : ils se retirent. Ils restent en attente quelques jours avant d&apos;être
        disponibles.
      </p>

      <Alert>
        <FlaskConicalIcon />
        <AlertTitle>Prototype</AlertTitle>
        <AlertDescription>{SIMULATED_WITHDRAWAL_NOTE}</AlertDescription>
      </Alert>

      <form onSubmit={submit} noValidate className="flex max-w-sm flex-col gap-3">
        <Field data-invalid={!!error || undefined}>
          <FieldLabel htmlFor="retrait">Crédits à retirer</FieldLabel>
          <Input
            id="retrait"
            inputMode="numeric"
            value={text}
            aria-invalid={!!error || undefined}
            disabled={withdraw.isPending}
            onChange={(e) => {
              setText(e.target.value)
              setError(null)
            }}
          />
          <FieldDescription>
            Minimum {formatCredits(gains.seuil_retrait)}.
            {estimate !== null && ` Soit environ ${money.format(estimate)} ${gains.devise} (montant provisoire).`}
          </FieldDescription>
          {error && <FieldError>{error}</FieldError>}
        </Field>
        <Button type="submit" disabled={withdraw.isPending || gains.disponibles < gains.seuil_retrait}>
          {withdraw.isPending && <Spinner data-icon="inline-start" />}
          Demander le retrait (simulé)
        </Button>
      </form>

      <section className="flex flex-col gap-3">
        <h2 className="text-base font-semibold">Ventes</h2>
        {gains.ventes.length === 0 ? (
          <p className="text-sm text-muted-foreground">Aucune licence vendue pour l&apos;instant.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Date</TableHead>
                <TableHead>Son</TableHead>
                <TableHead>Disponible le</TableHead>
                <TableHead className="text-right">Gain</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {gains.ventes.map((v, i) => (
                <TableRow key={`${v.sound_id}-${v.le}-${i}`}>
                  <TableCell className="whitespace-nowrap text-muted-foreground">{date(v.le)}</TableCell>
                  <TableCell>{v.titre}</TableCell>
                  <TableCell className="whitespace-nowrap text-muted-foreground">
                    {v.disponible_le ? date(v.disponible_le) : "Disponible"}
                  </TableCell>
                  <TableCell className="tabular text-right font-medium">+{v.credits}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="text-base font-semibold">Retraits</h2>
        {gains.retraits.length === 0 ? (
          <p className="text-sm text-muted-foreground">Aucun retrait demandé.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Date</TableHead>
                <TableHead>Montant (provisoire)</TableHead>
                <TableHead>Statut</TableHead>
                <TableHead className="text-right">Crédits</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {gains.retraits.map((r, i) => (
                <TableRow key={`${r.le}-${i}`}>
                  <TableCell className="whitespace-nowrap text-muted-foreground">{date(r.le)}</TableCell>
                  <TableCell className="tabular">
                    {money.format(Number(r.montant))} {r.devise}
                  </TableCell>
                  <TableCell className="text-muted-foreground">
                    {r.statut === "simule" ? "Simulé, aucun virement" : r.statut}
                  </TableCell>
                  <TableCell className="tabular text-right font-medium">−{r.credits}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </section>
    </>
  )
}
