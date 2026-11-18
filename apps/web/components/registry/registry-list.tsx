"use client"

import Link from "next/link"
import { usePathname, useRouter, useSearchParams } from "next/navigation"
import { useState } from "react"
import { ChevronLeftIcon, ChevronRightIcon, LibraryBigIcon, RotateCwIcon, SearchIcon } from "lucide-react"

import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { Skeleton } from "@/components/ui/skeleton"
import type { RegistryCard } from "@/lib/api"
import { ReportDialog } from "@/components/registry/report-dialog"
import { monthLabel, publicationDay } from "@/lib/format"
import { aiContributionsLine } from "@/lib/labels"
import { useRegistry } from "@/lib/queries"

/** The public registry: the passports of exported films, searched by title, filmmaker or sound creator. */
export function RegistryList() {
  const router = useRouter()
  const pathname = usePathname()
  const params = useSearchParams()
  const q = params.get("q") ?? ""
  const page = Math.max(1, Number(params.get("page")) || 1)
  const [draft, setDraft] = useState(q)
  const registry = useRegistry(q, page)

  function go(next: { q?: string; page?: number }) {
    const search = new URLSearchParams()
    const nextQ = next.q ?? q
    if (nextQ.trim()) search.set("q", nextQ.trim())
    if ((next.page ?? 1) > 1) search.set("page", String(next.page))
    const qs = search.toString()
    router.push(qs ? `${pathname}?${qs}` : pathname)
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <h1 className="text-xl font-semibold tracking-tight">Registre public</h1>
        <p className="max-w-2xl text-sm text-muted-foreground">
          Chaque film exporté avec Asaru y figure dès l&apos;export : qui a fait quoi, l&apos;IA ou l&apos;humain, et
          les sons utilisés avec le nom de leurs créateurs. Le titre, le cinéaste et les sons d&apos;un film peuvent
          rester scellés pour une durée limitée. Les films, les sous-titres, les notes et les prix ne sont jamais
          publics. Le registre atteste uniquement de ce qu&apos;Asaru a fait : il ne peut pas prouver qu&apos;un film
          n&apos;utilise pas d&apos;IA ailleurs, et Asaru ne peut pas détecter à lui seul une sortie en dehors de la
          plateforme.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault()
          go({ q: draft })
        }}
      >
        <InputGroup className="max-w-sm">
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
          <InputGroupInput
            type="search"
            aria-label="Rechercher dans le registre"
            placeholder="Titre, cinéaste, créateur de sons…"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
        </InputGroup>
      </form>
      <ReportDialog />
      </div>

      {registry.isPending && <ListSkeleton />}
      {registry.isError && (
        <Alert variant="destructive" className="max-w-xl">
          <AlertTitle>Impossible de charger le registre</AlertTitle>
          <AlertDescription>{registry.error.message}</AlertDescription>
          <AlertAction>
            <Button size="sm" variant="outline" onClick={() => registry.refetch()}>
              <RotateCwIcon data-icon="inline-start" />
              Réessayer
            </Button>
          </AlertAction>
        </Alert>
      )}
      {registry.isSuccess && registry.data.total === 0 && (
        <Empty>
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <LibraryBigIcon />
            </EmptyMedia>
            <EmptyTitle>{q ? "Aucun résultat" : "Le registre est vide"}</EmptyTitle>
            <EmptyDescription>
              {q
                ? `Aucune entrée à identité publique ne correspond à « ${q} ». Les entrées scellées ne se cherchent pas.`
                : "Aucun film n'a encore été exporté."}
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      )}
      {registry.isSuccess && registry.data.items.length > 0 && (
        <>
          <ul className="flex flex-col gap-3">
            {registry.data.items.map((card) => (
              <li key={card.id}>
                <EntryCard card={card} />
              </li>
            ))}
          </ul>
          {registry.data.pages > 1 && (
            <nav aria-label="Pagination" className="flex items-center justify-between text-sm">
              <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => go({ page: page - 1 })}>
                <ChevronLeftIcon data-icon="inline-start" />
                Précédent
              </Button>
              <span className="tabular text-muted-foreground">
                Page {registry.data.page} sur {registry.data.pages}
              </span>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= registry.data.pages}
                onClick={() => go({ page: page + 1 })}
              >
                Suivant
                <ChevronRightIcon data-icon="inline-end" />
              </Button>
            </nav>
          )}
        </>
      )}
    </div>
  )
}

function EntryCard({ card }: { card: RegistryCard }) {
  const className =
    "flex flex-col gap-1.5 rounded-lg border p-4 outline-none transition-colors hover:bg-muted/50 focus-visible:ring-[3px] focus-visible:ring-ring/50"
  const href = `/registre/${encodeURIComponent(card.id)}`
  if (card.etat === "scellee") {
    return (
      <Link href={href} className={className}>
        <span className="flex flex-wrap items-center gap-2">
          <span className="font-medium">Entrée scellée</span>
          <Badge variant="outline">Identité scellée</Badge>
        </span>
        <span className="text-sm text-muted-foreground">
          {aiContributionsLine(card.contributions_ia)} · exportée en {monthLabel(card.exporte_mois)} · identité
          révélée au plus tard le {publicationDay(card.revelation_prevue)}
        </span>
      </Link>
    )
  }
  return (
    <Link href={href} className={className}>
      <span className="flex flex-wrap items-center gap-2">
        <span className="font-medium">{card.titre || "Sans titre"}</span>
        {card.usage_ia && <Badge variant="outline">Usage d&apos;IA déclaré</Badge>}
        {card.etat === "revoquee" && <Badge variant="destructive">Passeport révoqué</Badge>}
      </span>
      <span className="text-sm text-muted-foreground">
        {card.cineaste ? `Cinéaste : ${card.cineaste} · ` : ""}
        {card.nb_sons === 0 ? "aucun son ajouté" : `${card.nb_sons} son${card.nb_sons > 1 ? "s" : ""}`} · identité
        publique depuis le {publicationDay(card.publie_le)}
      </span>
    </Link>
  )
}

function ListSkeleton() {
  return (
    <div className="flex flex-col gap-3" aria-busy>
      {[0, 1, 2].map((i) => (
        <Skeleton key={i} className="h-20" />
      ))}
    </div>
  )
}
