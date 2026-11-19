"use client"

import { useState } from "react"
import { CoinsIcon, RotateCwIcon } from "lucide-react"

import { PageHeader } from "@/components/app-shell/page-header"
import { PixelMeter } from "@/components/motion/pixel-meter"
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
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import type { Pack } from "@/lib/api"
import { date } from "@/lib/format"
import { formatCredits, LEDGER_KIND_LABELS } from "@/lib/labels"
import { useBuyPack, useLedger, useMe, usePacks } from "@/lib/queries"
import { cn } from "@/lib/utils"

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
  const biggest = Math.max(1, ...(packs.data?.map((p) => p.credits) ?? [1]))

  return (
    <>
      <PageHeader crumbs={[{ label: "Crédits" }]} />
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-4xl flex-col gap-12 px-6 py-10">
          <section className="flex flex-col gap-2" aria-labelledby="balance-heading">
            <h1 id="balance-heading" className="text-sm text-muted-foreground">
              Votre solde
            </h1>
            <p className="flex items-baseline gap-2 text-5xl font-semibold tracking-tight tabular-nums">
              {me.data ? me.data.credits.toLocaleString("fr-FR") : <Skeleton className="h-12 w-28" />}
              <span className="text-lg font-normal tracking-normal text-muted-foreground">crédits</span>
            </p>
            <p className="max-w-prose text-sm text-muted-foreground">
              Vos crédits servent à analyser vos clips, à exporter vos kits et à acquérir des sons. L&apos;écoute
              reste gratuite.
            </p>
            {me.data && me.data.credits > me.data.credits_sons && (
              <p className="max-w-prose text-sm text-muted-foreground">
                Les crédits offerts à l&apos;inscription règlent les analyses et les exports, pas les sons payants. Pour
                ces derniers, vous disposez de{" "}
                <span className="font-medium text-foreground tabular-nums">{formatCredits(me.data.credits_sons)}</span>.
              </p>
            )}
          </section>

          <section className="flex flex-col gap-4" aria-labelledby="packs-heading">
            <h2 id="packs-heading" className="text-lg font-semibold tracking-tight">
              Recharger
            </h2>
            {packs.isError ? (
              <Alert variant="destructive">
                <AlertTitle>Les packs n&apos;ont pas pu être chargés</AlertTitle>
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
                {packs.isPending && [0, 1, 2].map((i) => <Skeleton key={i} className="h-64 rounded-xl" />)}
                {packs.data?.map((pack, i) => (
                  <PackCard
                    key={pack.id}
                    pack={pack}
                    seed={i + 1}
                    level={0.25 + 0.6 * (Math.log(pack.credits + 1) / Math.log(biggest + 1))}
                    onBuy={() => setChosen(pack)}
                  />
                ))}
              </div>
            )}
          </section>

          <section className="flex flex-col gap-3" aria-labelledby="history-heading">
            <h2 id="history-heading" className="text-lg font-semibold tracking-tight">
              Historique
            </h2>
            {ledger.isError ? (
              <Alert variant="destructive">
                <AlertTitle>L&apos;historique n&apos;a pas pu être chargé</AlertTitle>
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
                      <TableCell className={cn("text-right font-medium tabular-nums", e.amount > 0 && "text-primary")}>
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

/** One pack: its meter rises behind the content while the card is hovered or focused. */
function PackCard({ pack, level, seed, onBuy }: { pack: Pack; level: number; seed: number; onBuy: () => void }) {
  const [active, setActive] = useState(false)
  return (
    <div
      onPointerEnter={() => setActive(true)}
      onPointerLeave={() => setActive(false)}
      onFocus={() => setActive(true)}
      onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setActive(false)}
      className="relative isolate flex min-h-64 flex-col overflow-hidden rounded-xl border bg-card p-5 transition-[border-color,box-shadow] duration-300 hover:border-primary/40 hover:shadow-[0_12px_32px_-18px_color-mix(in_oklch,var(--primary)_55%,transparent)]"
    >
      <PixelMeter level={level} active={active} seed={seed} className="-z-10" />
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="font-semibold">{pack.nom}</h3>
        <span className="text-sm text-muted-foreground">{priceLabel(pack)}</span>
      </div>
      <p className="mt-6 flex items-baseline gap-1.5">
        <span className="text-4xl font-semibold tracking-tight tabular-nums">{pack.credits.toLocaleString("fr-FR")}</span>
        <span className="text-sm text-muted-foreground">crédits</span>
      </p>
      {pack.prix > 0 && (
        <p className="mt-1 text-xs text-muted-foreground tabular-nums">
          {money.format(pack.prix_par_credit)} {pack.devise} le crédit
        </p>
      )}
      <div className="mt-auto pt-6">
        {pack.offert_a_l_inscription ? (
          <Badge variant="secondary">Offert à l&apos;inscription</Badge>
        ) : (
          <Button variant="outline" className="w-full bg-background/80" onClick={onBuy}>
            Choisir ce pack
          </Button>
        )}
      </div>
    </div>
  )
}
