"use client"

import { useState } from "react"
import { CoinsIcon, RotateCwIcon } from "lucide-react"

import { PageHeader } from "@/components/app-shell/page-header"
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
import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import type { Pack } from "@/lib/api"
import { date } from "@/lib/format"
import { formatCredits, LEDGER_KIND_LABELS } from "@/lib/labels"
import { useBuyPack, useLedger, useMe, usePacks } from "@/lib/queries"

const money = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 3 })

function priceLabel(pack: Pack) {
  return pack.prix === 0 ? "Gratuit" : `${money.format(pack.prix)} ${pack.devise}`
}

export function CreditsView() {
  const me = useMe()
  const packs = usePacks()
  const ledger = useLedger()
  const buy = useBuyPack()
  const [chosen, setChosen] = useState<Pack | null>(null)

  const entries = ledger.data?.filter((e) => e.wallet === "credits") ?? []

  return (
    <>
      <PageHeader crumbs={[{ label: "Crédits" }]} />
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-4xl flex-col gap-8 px-6 py-10">
          <div className="flex flex-col gap-1">
            <p className="text-sm text-muted-foreground">Votre solde</p>
            <p className="tabular flex items-baseline gap-2 text-4xl font-semibold tracking-tight">
              {me.data ? me.data.credits.toLocaleString("fr-FR") : <Skeleton className="h-10 w-24" />}
              <span className="text-base font-normal text-muted-foreground">crédits</span>
            </p>
            <p className="text-sm text-muted-foreground">
              Ils paient l&apos;analyse d&apos;un clip, l&apos;export du kit et les sons sous licence. Écouter un
              son reste gratuit.
            </p>
            {me.data && me.data.credits > me.data.credits_sons && (
              <p className="text-sm text-muted-foreground">
                Les crédits offerts à l&apos;inscription servent à l&apos;analyse et à l&apos;export, et vous pouvez
                utiliser tous les sons gratuits. Les sons payants se paient avec des crédits achetés :{" "}
                <span className="tabular font-medium text-foreground">{formatCredits(me.data.credits_sons)}</span>{" "}
                peuvent y servir aujourd&apos;hui.
              </p>
            )}
          </div>

          <section className="flex flex-col gap-3">
            <h2 className="text-base font-semibold">Packs</h2>
            {packs.isError ? (
              <Alert variant="destructive">
                <AlertTitle>Impossible de charger les packs</AlertTitle>
                <AlertDescription>{packs.error.message}</AlertDescription>
                <AlertAction>
                  <Button size="sm" variant="outline" onClick={() => packs.refetch()}>
                    <RotateCwIcon data-icon="inline-start" />
                    Réessayer
                  </Button>
                </AlertAction>
              </Alert>
            ) : (
              <div className="grid gap-4 sm:grid-cols-3">
                {packs.isPending && [0, 1, 2].map((i) => <Skeleton key={i} className="h-48 rounded-xl" />)}
                {packs.data?.map((pack) => (
                  <Card key={pack.id}>
                    <CardHeader>
                      <CardTitle>{pack.nom}</CardTitle>
                      <CardDescription>{priceLabel(pack)}</CardDescription>
                    </CardHeader>
                    <CardContent className="flex flex-col gap-1">
                      <p className="tabular text-2xl font-semibold">{formatCredits(pack.credits)}</p>
                      {pack.prix > 0 && (
                        <p className="tabular text-xs text-muted-foreground">
                          {money.format(pack.prix_par_credit)} {pack.devise} le crédit
                        </p>
                      )}
                    </CardContent>
                    <CardFooter>
                      {pack.offert_a_l_inscription ? (
                        <Badge variant="secondary">Offert à l&apos;inscription</Badge>
                      ) : (
                        <Button variant="outline" className="w-full" onClick={() => setChosen(pack)}>
                          Acheter
                        </Button>
                      )}
                    </CardFooter>
                  </Card>
                ))}
              </div>
            )}
          </section>

          <section className="flex flex-col gap-3">
            <h2 className="text-base font-semibold">Historique</h2>
            {ledger.isError ? (
              <Alert variant="destructive">
                <AlertTitle>Impossible de charger l&apos;historique</AlertTitle>
                <AlertDescription>{ledger.error.message}</AlertDescription>
                <AlertAction>
                  <Button size="sm" variant="outline" onClick={() => ledger.refetch()}>
                    <RotateCwIcon data-icon="inline-start" />
                    Réessayer
                  </Button>
                </AlertAction>
              </Alert>
            ) : ledger.isPending ? (
              <Skeleton className="h-32 w-full" />
            ) : entries.length === 0 ? (
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <CoinsIcon className="size-4" aria-hidden /> Aucune opération pour l&apos;instant.
              </p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Date</TableHead>
                    <TableHead>Opération</TableHead>
                    <TableHead>Détail</TableHead>
                    <TableHead className="text-right">Crédits</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {entries.map((e) => (
                    <TableRow key={e.id}>
                      <TableCell className="whitespace-nowrap text-muted-foreground">{date(e.created_at)}</TableCell>
                      <TableCell>{LEDGER_KIND_LABELS[e.kind]}</TableCell>
                      <TableCell className="text-muted-foreground">{e.label}</TableCell>
                      <TableCell className="tabular text-right font-medium">
                        {e.amount > 0 ? `+${e.amount}` : e.amount}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </section>
        </div>
      </div>

      <AlertDialog open={chosen !== null} onOpenChange={(open) => !open && setChosen(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Acheter le pack {chosen?.nom} ?</AlertDialogTitle>
            <AlertDialogDescription>
              {chosen && `${formatCredits(chosen.credits)} seront ajoutés à votre solde. `}
              {chosen && chosen.prix > 0 && `Montant : ${priceLabel(chosen)}.`}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Annuler</AlertDialogCancel>
            <AlertDialogAction
              disabled={buy.isPending}
              onClick={(e) => {
                e.preventDefault()
                if (chosen) buy.mutate(chosen.id, { onSuccess: () => setChosen(null) })
              }}
            >
              {buy.isPending && <Spinner data-icon="inline-start" />}
              Ajouter les crédits
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
