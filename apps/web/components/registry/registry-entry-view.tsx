"use client"

import Link from "next/link"
import { ArrowLeftIcon, FileQuestionIcon, RotateCwIcon } from "lucide-react"

import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { ApiError } from "@/lib/api"
import { publicationDay } from "@/lib/format"
import { useRegistryEntry } from "@/lib/queries"

const NATURE_LABELS: Record<string, string> = {
  reel: "Enregistrement réel",
  synthetique_test: "Son synthétique (test)",
}

/** The public passport of one film. Every text comes from the API as plain text: React escapes it. */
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
            <EmptyDescription>Cette entrée n&apos;existe pas ou n&apos;est pas encore publiée.</EmptyDescription>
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

  const e = entry.data
  return (
    <article className="flex flex-col gap-8">
      <div className="flex flex-col gap-2">
        <Button asChild variant="ghost" size="sm" className="-ml-2 w-fit">
          <Link href="/registre">
            <ArrowLeftIcon data-icon="inline-start" />
            Registre public
          </Link>
        </Button>
        <h1 className="text-xl font-semibold tracking-tight">{e.titre || "Sans titre"}</h1>
        <p className="text-sm text-muted-foreground">
          {e.cineaste ? `Cinéaste : ${e.cineaste} · ` : ""}publié le {publicationDay(e.publie_le)} · exporté le{" "}
          {publicationDay(e.exporte_le)} (Asaru {e.asaru_version})
        </p>
        <p>
          <Badge variant="outline">Passeport : {e.statut}</Badge>
        </p>
      </div>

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

      <section className="flex flex-col gap-3" aria-labelledby="energie-heading">
        <h2 id="energie-heading" className="text-sm font-semibold">
          Énergie
        </h2>
        <p className="text-sm">{e.energie.mention}</p>
      </section>

      <section className="flex flex-col gap-3" aria-labelledby="empreinte-heading">
        <h2 id="empreinte-heading" className="text-sm font-semibold">
          Empreinte du kit
        </h2>
        <p className="font-mono text-xs break-all select-all">{e.empreinte}</p>
        <p className="text-xs text-muted-foreground">
          SHA-256 des fichiers du kit (le passeport lui-même n&apos;est pas couvert). Elle permet de vérifier
          qu&apos;un kit correspond à son passeport.
        </p>
      </section>

      <p className="border-t pt-4 text-xs text-muted-foreground">{e.limite}</p>
    </article>
  )
}
