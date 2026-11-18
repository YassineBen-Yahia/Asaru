"use client"

import Link from "next/link"
import { useState } from "react"
import { ArrowLeftIcon, BadgeCheckIcon, BadgeXIcon, FileQuestionIcon, RotateCwIcon } from "lucide-react"

import { ReportDialog } from "@/components/registry/report-dialog"
import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { ApiError, type RegistryEntryRevealed, type RegistryEntrySealed } from "@/lib/api"
import { commitment } from "@/lib/commitment"
import { monthLabel, publicationDay } from "@/lib/format"
import { AI_CONTRIBUTION_LABELS } from "@/lib/labels"
import { useRegistryEntry } from "@/lib/queries"

const NATURE_LABELS: Record<string, string> = {
  reel: "Enregistrement réel",
  synthetique_test: "Son synthétique (test)",
}

/** The public passport of one film, sealed or revealed. Every text comes from the API as plain text: React escapes it. */
export function RegistryEntryView({ id }: { id: string }) {
  const entry = useRegistryEntry(id)

  if (entry.isPending) return <Skeleton className="h-96" aria-busy />

  if (entry.isError) {
    if (entry.error instanceof ApiError && entry.error.status === 404) {
      return (
        <Empty>
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <FileQuestionIcon />
            </EmptyMedia>
            <EmptyTitle>Entrée introuvable</EmptyTitle>
            <EmptyDescription>Cette entrée n&apos;existe pas.</EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button asChild variant="outline">
              <Link href="/registre">Retour au registre</Link>
            </Button>
          </EmptyContent>
        </Empty>
      )
    }
    return (
      <Alert variant="destructive" className="max-w-xl">
        <AlertTitle>Impossible de charger cette entrée</AlertTitle>
        <AlertDescription>{entry.error.message}</AlertDescription>
        <AlertAction>
          <Button size="sm" variant="outline" onClick={() => entry.refetch()}>
            <RotateCwIcon data-icon="inline-start" />
            Réessayer
          </Button>
        </AlertAction>
      </Alert>
    )
  }

  return entry.data.etat === "scellee" ? <SealedEntry e={entry.data} /> : <RevealedEntry e={entry.data} />
}

function BackLink() {
  return (
    <Button asChild variant="ghost" size="sm" className="-ml-2 w-fit">
      <Link href="/registre">
        <ArrowLeftIcon data-icon="inline-start" />
        Registre public
      </Link>
    </Button>
  )
}

function Energy({ mention }: { mention: string }) {
  return (
    <section className="flex flex-col gap-3" aria-labelledby="energie-heading">
      <h2 id="energie-heading" className="text-sm font-semibold">
        Énergie
      </h2>
      <p className="text-sm">{mention}</p>
    </section>
  )
}

function Fingerprint({ value, previous }: { value: string; previous: string[] }) {
  return (
    <section className="flex flex-col gap-3" aria-labelledby="empreinte-heading">
      <h2 id="empreinte-heading" className="text-sm font-semibold">
        Empreinte du kit
      </h2>
      <p className="font-mono text-xs break-all select-all">{value}</p>
      <p className="text-xs text-muted-foreground">
        SHA-256 des fichiers du kit (le passeport lui-même n&apos;est pas couvert). Elle permet de vérifier
        qu&apos;un kit correspond à son passeport.
      </p>
      {previous.length > 0 && (
        <div className="flex flex-col gap-1">
          <p className="text-xs text-muted-foreground">
            Empreintes des exports précédents (un ré-export ne réécrit jamais une empreinte sans le dire) :
          </p>
          {previous.map((p) => (
            <p key={p} className="font-mono text-xs break-all text-muted-foreground">
              {p}
            </p>
          ))}
        </div>
      )}
    </section>
  )
}

function Declarations({ dates }: { dates: string[] }) {
  if (dates.length === 0) return null
  return (
    <section className="flex flex-col gap-3" aria-labelledby="declarations-heading">
      <h2 id="declarations-heading" className="text-sm font-semibold">
        Déclarations de non-sortie
      </h2>
      <ul className="flex flex-col gap-1 text-sm">
        {dates.map((d) => (
          <li key={d}>Le {publicationDay(d)}, l&apos;auteur·rice a déclaré que ce film n&apos;a pas été rendu public.</li>
        ))}
      </ul>
      <p className="text-xs text-muted-foreground">
        Une déclaration est la parole de l&apos;auteur·rice : Asaru ne peut pas la vérifier hors de la plateforme.
      </p>
    </section>
  )
}

function SealedEntry({ e }: { e: RegistryEntrySealed }) {
  return (
    <article className="flex flex-col gap-8">
      <div className="flex flex-col gap-2">
        <BackLink />
        <h1 className="text-xl font-semibold tracking-tight">Entrée scellée</h1>
        <p className="text-sm text-muted-foreground">
          Exportée en {monthLabel(e.exporte_mois)} (identifiant {e.id})
        </p>
        <p className="flex flex-wrap items-center gap-2">
          <Badge variant="outline">Statut : {e.statut}</Badge>
        </p>
      </div>

      <Alert>
        <AlertTitle>L&apos;identité de ce film est cachée pour une durée limitée</AlertTitle>
        <AlertDescription>
          <p>
            Le titre, le cinéaste et les sons (avec leurs créateurs) ne sont pas affichés. Ils seront publics au plus
            tard le <strong>{publicationDay(e.revelation_prevue)}</strong>, sauf déclaration de non-sortie par
            l&apos;auteur·rice au terme de l&apos;embargo.
          </p>
        </AlertDescription>
      </Alert>

      <section className="flex flex-col gap-3" aria-labelledby="contrib-heading">
        <h2 id="contrib-heading" className="text-sm font-semibold">
          Contributions de l&apos;IA
        </h2>
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Élément</TableHead>
              <TableHead>Contribution de l&apos;IA</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(Object.keys(AI_CONTRIBUTION_LABELS) as (keyof typeof AI_CONTRIBUTION_LABELS)[]).map((k) => (
              <TableRow key={k}>
                <TableCell className="font-medium">{AI_CONTRIBUTION_LABELS[k]}</TableCell>
                <TableCell>{e.contributions_ia[k] ? "oui" : "non"}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </section>

      <Energy mention={e.energie.mention} />
      <Fingerprint value={e.empreinte} previous={e.empreintes_precedentes} />

      <section className="flex flex-col gap-3" aria-labelledby="engagement-heading">
        <h2 id="engagement-heading" className="text-sm font-semibold">
          Engagement sur le passeport
        </h2>
        <p className="font-mono text-xs break-all select-all">{e.engagement ?? "—"}</p>
        <p className="text-xs text-muted-foreground">
          Empreinte salée du passeport public (titre, cinéaste, sons, qui a fait quoi). À la révélation, l&apos;entrée
          publie le sel : chacun peut alors recalculer cette valeur et vérifier que le passeport n&apos;a pas changé.
        </p>
      </section>

      <Declarations dates={e.declarations} />

      <div className="flex flex-col gap-3 border-t pt-4">
        <p className="text-xs text-muted-foreground">{e.limite}</p>
        <div>
          <ReportDialog publicId={e.id} label="Signaler : ce film est public" />
        </div>
      </div>
    </article>
  )
}

function RevealedEntry({ e }: { e: RegistryEntryRevealed }) {
  const revoked = e.etat === "revoquee"
  return (
    <article className="flex flex-col gap-8">
      <div className="flex flex-col gap-2">
        <BackLink />
        <h1 className="text-xl font-semibold tracking-tight">{e.titre || "Sans titre"}</h1>
        <p className="text-sm text-muted-foreground">
          {e.cineaste ? `Cinéaste : ${e.cineaste} · ` : ""}identité publique depuis le {publicationDay(e.publie_le)} ·
          exporté le {publicationDay(e.exporte_le)} (Asaru {e.asaru_version})
        </p>
        <p>
          <Badge variant={revoked ? "destructive" : "outline"}>Passeport : {e.statut}</Badge>
        </p>
      </div>

      {revoked && e.revoque && (
        <Alert variant="destructive">
          <AlertTitle>Passeport révoqué</AlertTitle>
          <AlertDescription>
            <p>
              Motif : {e.revoque.motif}. Le film est devenu public le {publicationDay(e.revoque.public_depuis)} ;
              l&apos;identité a été révélée à cette date. Les licences des sons restent valables.
            </p>
          </AlertDescription>
        </Alert>
      )}

      <section className="flex flex-col gap-3" aria-labelledby="fait-heading">
        <h2 id="fait-heading" className="text-sm font-semibold">
          Qui a fait quoi
        </h2>
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Élément</TableHead>
              <TableHead>Mention</TableHead>
              <TableHead>Détail</TableHead>
              <TableHead>IA</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {e.qui_a_fait_quoi.map((f, i) => (
              <TableRow key={`${f.element}-${i}`}>
                <TableCell className="font-medium">{f.element}</TableCell>
                <TableCell>{f.mention}</TableCell>
                <TableCell className="text-muted-foreground">{f.detail}</TableCell>
                <TableCell>{f.ia ? "oui" : "non"}</TableCell>
              </TableRow>
            ))}
            {e.qui_a_fait_quoi.length === 0 && (
              <TableRow>
                <TableCell colSpan={4} className="text-muted-foreground">
                  Rien à signaler.
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </section>

      <section className="flex flex-col gap-3" aria-labelledby="sons-heading">
        <h2 id="sons-heading" className="text-sm font-semibold">
          Sons ajoutés
        </h2>
        {e.sons.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Aucun son ajouté : la bande sonore d&apos;origine est conservée.
          </p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead>Son</TableHead>
                <TableHead>Créateur·rice</TableHead>
                <TableHead>Nature</TableHead>
                <TableHead>Licence</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {e.sons.map((s, i) => (
                <TableRow key={`${s.titre}-${i}`}>
                  <TableCell className="font-medium">{s.titre}</TableCell>
                  <TableCell>{s.auteur ?? "—"}</TableCell>
                  <TableCell className="text-muted-foreground">{NATURE_LABELS[s.nature] ?? s.nature}</TableCell>
                  <TableCell className="font-mono text-xs">{s.licence_id ?? "—"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </section>

      <Energy mention={e.energie.mention} />
      <Fingerprint value={e.empreinte} previous={e.empreintes_precedentes} />
      <Declarations dates={e.declarations} />
      <Verification e={e} />

      <p className="border-t pt-4 text-xs text-muted-foreground">{e.limite}</p>
    </article>
  )
}

/** Recomputes the salted commitment published when the entry was sealed, from the fields shown above. */
function Verification({ e }: { e: RegistryEntryRevealed }) {
  const [result, setResult] = useState<"match" | "mismatch" | null>(null)
  if (!e.engagement || !e.sel) {
    return (
      <section className="flex flex-col gap-3" aria-labelledby="verif-heading">
        <h2 id="verif-heading" className="text-sm font-semibold">
          Engagement sur le passeport
        </h2>
        <p className="text-xs text-muted-foreground">
          Cette entrée est antérieure à l&apos;engagement salé : aucune valeur n&apos;a été publiée.
        </p>
      </section>
    )
  }
  const { engagement, sel } = e
  async function check() {
    setResult((await commitment(sel, e as unknown as Record<string, unknown>)) === engagement ? "match" : "mismatch")
  }
  return (
    <section className="flex flex-col gap-3" aria-labelledby="verif-heading">
      <h2 id="verif-heading" className="text-sm font-semibold">
        Engagement sur le passeport
      </h2>
      <dl className="flex flex-col gap-1 text-xs">
        <dt className="text-muted-foreground">Engagement publié à l&apos;export</dt>
        <dd className="font-mono break-all select-all">{engagement}</dd>
        <dt className="mt-1 text-muted-foreground">Sel (publié à la révélation)</dt>
        <dd className="font-mono break-all select-all">{sel}</dd>
      </dl>
      <p className="text-xs text-muted-foreground">
        Engagement = SHA-256 du sel suivi du JSON canonique (clés triées, sans espaces) des champs titre, cineaste,
        exporte_le, asaru_version, sons, qui_a_fait_quoi, energie et empreinte de cette page.
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <Button size="sm" variant="outline" onClick={check}>
          Recalculer dans mon navigateur
        </Button>
        {result === "match" && (
          <span className="flex items-center gap-1.5 text-sm">
            <BadgeCheckIcon className="size-4" /> La valeur recalculée correspond à l&apos;engagement publié.
          </span>
        )}
        {result === "mismatch" && (
          <span className="flex items-center gap-1.5 text-sm text-destructive">
            <BadgeXIcon className="size-4" /> La valeur recalculée ne correspond pas.
          </span>
        )}
      </div>
    </section>
  )
}
