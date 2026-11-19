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
        <AlertTitle>Cette page n&apos;a pas pu être chargée</AlertTitle>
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
        Calculée (SHA-256) sur tous les fichiers du kit, sauf le passeport. Elle permet de vérifier qu&apos;un kit est
        bien celui décrit ici.
      </p>
      {previous.length > 0 && (
        <div className="flex flex-col gap-1">
          <p className="text-xs text-muted-foreground">
            Empreintes des exports précédents, toujours conservées :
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
        Film déclaré non sorti
      </h2>
      <ul className="flex flex-col gap-1 text-sm">
        {dates.map((d) => (
          <li key={d}>Le {publicationDay(d)}, l&apos;auteur·rice a déclaré que ce film n&apos;était pas sorti.</li>
        ))}
      </ul>
      <p className="text-xs text-muted-foreground">
        C&apos;est la parole de l&apos;auteur·rice : Asaru ne peut pas savoir si un film a été montré ailleurs.
      </p>
    </section>
  )
}

function SealedEntry({ e }: { e: RegistryEntrySealed }) {
  return (
    <article className="flex flex-col gap-8">
      <div className="flex flex-col gap-2">
        <BackLink />
        <h1 className="text-3xl font-semibold tracking-[-0.02em]">Titre secret</h1>
        <p className="text-sm text-muted-foreground">
          Exporté en {monthLabel(e.exporte_mois)} · identifiant <span className="font-mono">{e.id}</span>
        </p>
        <p className="flex flex-wrap items-center gap-2">
          <Badge variant="outline">Passeport {e.statut}</Badge>
        </p>
      </div>

      <Alert>
        <AlertTitle>Ce film n&apos;est pas encore sorti</AlertTitle>
        <AlertDescription>
          <p>
            Son titre, son auteur·rice et ses sons restent secrets pour l&apos;instant. Ils seront publics au plus
            tard le <strong>{publicationDay(e.revelation_prevue)}</strong>, sauf si l&apos;auteur·rice déclare alors
            que le film n&apos;est toujours pas sorti.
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
          Une empreinte du passeport, publiée dès maintenant. Quand le titre deviendra public, chacun pourra la
          recalculer et vérifier que le passeport n&apos;a pas été modifié entre-temps.
        </p>
      </section>

      <Declarations dates={e.declarations} />

      <div className="flex flex-col gap-3 border-t pt-4">
        <p className="text-xs text-muted-foreground">{e.limite}</p>
        <div>
          <ReportDialog publicId={e.id} label="Signaler : ce film est déjà sorti" />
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
          {e.cineaste ? `Un film de ${e.cineaste} · ` : ""}public depuis le {publicationDay(e.publie_le)} ·
          exporté le {publicationDay(e.exporte_le)} (Asaru {e.asaru_version})
        </p>
        <p>
          <Badge variant={revoked ? "destructive" : "outline"}>Passeport {e.statut}</Badge>
        </p>
      </div>

      {revoked && e.revoque && (
        <Alert variant="destructive">
          <AlertTitle>Passeport révoqué</AlertTitle>
          <AlertDescription>
            <p>
              Motif : {e.revoque.motif}. Le film était sorti le {publicationDay(e.revoque.public_depuis)} ; son titre
              est public depuis cette date. Les licences des sons restent valables.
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
            Aucun son ajouté : la bande-son d&apos;origine est gardée telle quelle.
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
          Ce film a été exporté avant la mise en place de cette vérification : aucune empreinte n&apos;a été publiée.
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
        <dt className="text-muted-foreground">Empreinte publiée à l&apos;export</dt>
        <dd className="font-mono break-all select-all">{engagement}</dd>
        <dt className="mt-1 text-muted-foreground">Sel (publié quand le titre est devenu public)</dt>
        <dd className="font-mono break-all select-all">{sel}</dd>
      </dl>
      <p className="text-xs text-muted-foreground">
        Pour les curieux : SHA-256 du sel suivi du JSON canonique (clés triées, sans espaces) des champs titre,
        cineaste, exporte_le, asaru_version, sons, qui_a_fait_quoi, energie et empreinte de cette page. Le bouton
        ci-dessous fait ce calcul dans votre navigateur.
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
