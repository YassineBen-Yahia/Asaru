"use client"

import Link from "next/link"
import { useState } from "react"
import { FlagIcon, RotateCwIcon, ShieldAlertIcon } from "lucide-react"

import { PageHeader } from "@/components/app-shell/page-header"
import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import type { AdminReport, ReportCandidate } from "@/lib/api"
import { monthLabel, publicationDay } from "@/lib/format"
import { useAdminReports, useMe, useReportDecision } from "@/lib/queries"

const STATE_LABELS = { scellee: "scellée", revelee: "révélée", revoquee: "révoquée" } as const
const REPORT_STATUS = { ouvert: "Ouvert", confirme: "Confirmé", classe: "Classé" } as const

/** Registry reports, for the accounts flagged `is_admin`: check the evidence, then confirm or dismiss. */
export function AdminReportsView() {
  const me = useMe()
  const isAdmin = me.data?.est_admin === true
  const reports = useAdminReports(isAdmin)

  return (
    <>
      <PageHeader crumbs={[{ label: "Signalements du registre" }]} />
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-3xl flex-col gap-4 p-6">
          {me.isSuccess && !isAdmin && (
            <Empty>
              <EmptyHeader>
                <EmptyMedia variant="icon">
                  <ShieldAlertIcon />
                </EmptyMedia>
                <EmptyTitle>Page réservée</EmptyTitle>
                <EmptyDescription>Seuls les administrateurs du registre peuvent traiter les signalements.</EmptyDescription>
              </EmptyHeader>
            </Empty>
          )}
          {(me.isPending || (isAdmin && reports.isPending)) && <Skeleton className="h-48" aria-busy />}
          {reports.isError && (
            <Alert variant="destructive">
              <AlertTitle>Impossible de charger les signalements</AlertTitle>
              <AlertDescription>{reports.error.message}</AlertDescription>
              <AlertAction>
                <Button size="sm" variant="outline" onClick={() => reports.refetch()}>
                  <RotateCwIcon data-icon="inline-start" />
                  Réessayer
                </Button>
              </AlertAction>
            </Alert>
          )}
          {reports.data?.length === 0 && (
            <Empty>
              <EmptyHeader>
                <EmptyMedia variant="icon">
                  <FlagIcon />
                </EmptyMedia>
                <EmptyTitle>Aucun signalement</EmptyTitle>
                <EmptyDescription>Les signalements envoyés depuis le registre public apparaissent ici.</EmptyDescription>
              </EmptyHeader>
            </Empty>
          )}
          {reports.data && reports.data.length > 0 && (
            <>
              <p className="text-sm text-muted-foreground">
                Vérifiez le lien, puis confirmez pour l&apos;entrée concernée : l&apos;identité est révélée à la date
                de sortie réelle, le passeport est révoqué (« fausse déclaration de non-sortie ») et l&apos;option
                d&apos;embargo est suspendue pour ce compte. Les licences de sons restent valables. Le délai de réponse
                laissé à l&apos;auteur·rice (proposition : 14 jours) se gère à la main : aucun e-mail n&apos;est envoyé.
              </p>
              <ul className="flex flex-col gap-4">
                {reports.data.map((r) => (
                  <li key={r.id}>
                    <ReportCard report={r} />
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </div>
    </>
  )
}

function ReportCard({ report: r }: { report: AdminReport }) {
  const { dismiss } = useReportDecision()
  const open = r.statut === "ouvert"
  return (
    <div className="flex flex-col gap-3 rounded-lg border p-4 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">Signalement n° {r.id}</span>
        <Badge variant={open ? "default" : "outline"}>{REPORT_STATUS[r.statut]}</Badge>
        <span className="text-xs text-muted-foreground">reçu le {publicationDay(r.created_at)}</span>
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        <dt className="text-muted-foreground">Lien</dt>
        <dd className="break-all">
          <a href={r.lien} target="_blank" rel="noopener noreferrer" className="underline underline-offset-4">
            {r.lien}
          </a>
        </dd>
        <dt className="text-muted-foreground">Public depuis</dt>
        <dd>{publicationDay(r.date_publique)}</dd>
        {r.son_id && (
          <>
            <dt className="text-muted-foreground">Son signalé</dt>
            <dd>
              <Link href={`/sons/${encodeURIComponent(r.son_id)}`} className="font-mono text-xs underline underline-offset-4">
                {r.son_id}
              </Link>
            </dd>
          </>
        )}
        {r.public_id && (
          <>
            <dt className="text-muted-foreground">Entrée indiquée</dt>
            <dd className="font-mono text-xs">{r.public_id}</dd>
          </>
        )}
        {r.precisions && (
          <>
            <dt className="text-muted-foreground">Précisions</dt>
            <dd className="whitespace-pre-wrap">{r.precisions}</dd>
          </>
        )}
      </dl>

      {r.candidats.length === 0 ? (
        <p className="text-xs text-muted-foreground">
          Aucune entrée scellée n&apos;a licencié ce son et aucune entrée n&apos;est indiquée.
        </p>
      ) : (
        <ul className="flex flex-col gap-3">
          {r.candidats.map((c) => (
            <li key={c.id}>
              <Candidate report={r} candidate={c} />
            </li>
          ))}
        </ul>
      )}

      {open && (
        <div>
          <Button size="sm" variant="outline" disabled={dismiss.isPending} onClick={() => dismiss.mutate(r.id)}>
            Classer sans suite
          </Button>
        </div>
      )}
    </div>
  )
}

function Candidate({ report, candidate: c }: { report: AdminReport; candidate: ReportCandidate }) {
  const { confirm } = useReportDecision()
  const [day, setDay] = useState(report.date_publique)
  const today = new Date().toISOString().slice(0, 10)
  return (
    <div className="flex flex-col gap-2 rounded-md bg-muted/40 p-3">
      <p className="flex flex-wrap items-center gap-2">
        <Link href={`/registre/${encodeURIComponent(c.id)}`} className="font-medium underline underline-offset-4">
          {c.titre || "Sans titre"}
        </Link>
        <Badge variant="outline">{STATE_LABELS[c.etat]}</Badge>
        <span className="text-xs text-muted-foreground">
          {c.cineaste ? `${c.cineaste} · ` : ""}exportée en {monthLabel(c.exporte_mois)}
        </span>
      </p>
      <ul className="flex flex-col gap-0.5 text-xs text-muted-foreground">
        {c.motif && <li>Motif de l&apos;embargo : {c.motif}</li>}
        {c.date_prevue && <li>Sortie prévue : {publicationDay(c.date_prevue)}</li>}
        <li>Identité publique le {publicationDay(c.publie_le)}</li>
        {c.derniere_declaration_le && (
          <li>Dernière déclaration de non-sortie : {publicationDay(c.derniere_declaration_le)}</li>
        )}
      </ul>
      {report.statut === "ouvert" && c.etat !== "revoquee" && (
        <div className="flex flex-wrap items-end gap-2">
          <div className="flex flex-col gap-1">
            <Label htmlFor={`pub-${report.id}-${c.id}`} className="text-xs">
              Date de sortie réelle
            </Label>
            <Input
              id={`pub-${report.id}-${c.id}`}
              type="date"
              max={today}
              value={day}
              onChange={(e) => setDay(e.target.value)}
              className="w-fit"
            />
          </div>
          <Button
            size="sm"
            variant="destructive"
            disabled={confirm.isPending || day === "" || day > today}
            onClick={() => confirm.mutate({ id: report.id, publicId: c.id, publicDepuis: day })}
          >
            Confirmer pour cette entrée
          </Button>
        </div>
      )}
    </div>
  )
}
