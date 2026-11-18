"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useMemo, useState } from "react"
import {
  AudioLinesIcon,
  PlusIcon,
  RotateCwIcon,
  SearchIcon,
} from "lucide-react"

import { PageHeader } from "@/components/app-shell/page-header"
import { SoundBadges, SoundPlayer } from "@/components/library/sound-badges"
import {
  Alert,
  AlertAction,
  AlertDescription,
  AlertTitle,
} from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import {
  InputGroup,
  InputGroupAddon,
  InputGroupInput,
} from "@/components/ui/input-group"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { Switch } from "@/components/ui/switch"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import type { LibrarySound } from "@/lib/api"
import { consentLabel } from "@/lib/labels"
import { priceLabel } from "@/lib/pricing"
import { useLibrary } from "@/lib/queries"

/** Lower-case, accents removed: « fête » matches « fete ». */
const fold = (text: string) =>
  text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()

function matches(sound: LibrarySound, query: string) {
  const haystack = fold(
    [
      sound.titre,
      sound.description,
      sound.lieu,
      sound.contexte,
      sound.auteur,
      sound.sme_fr,
      ...sound.tags,
    ]
      .filter(Boolean)
      .join(" ")
  )
  return fold(query)
    .split(/\s+/)
    .filter(Boolean)
    .every((word) => haystack.includes(word))
}

export function LibraryView() {
  const library = useLibrary()
  const [query, setQuery] = useState("")
  const [showWithdrawn, setShowWithdrawn] = useState(false)
  const [mineOnly, setMineOnly] = useState(false)

  const all = library.data ?? []
  const withdrawn = all.filter((s) => s.statut === "retire").length
  const shown = useMemo(
    () =>
      (library.data ?? []).filter(
        (s) => (showWithdrawn || s.statut === "publie") && (!mineOnly || s.est_a_moi) && matches(s, query)
      ),
    [library.data, showWithdrawn, mineOnly, query]
  )

  return (
    <>
      <PageHeader crumbs={[{ label: "Bibliothèque sonore" }]}>
        <Button asChild size="sm">
          <Link href="/sons/publier">
            <PlusIcon data-icon="inline-start" />
            Publier un son
          </Link>
        </Button>
      </PageHeader>

      <div className="flex-1 overflow-y-auto">
        <div className="flex flex-col gap-4 px-6 py-4">
          <div className="flex flex-col gap-1">
            <h1 className="text-xl font-semibold tracking-tight">
              Bibliothèque sonore
            </h1>
            <p className="max-w-3xl text-sm text-muted-foreground">
              Des enregistrements tunisiens réels, chacun avec son sous-titre
              SME. Asaru les propose quand un son manque dans un film. Vous les
              écoutez ici gratuitement, autant de fois que vous voulez. Les
              sons payants ont un aperçu avec une marque sonore : leur fichier
              propre n&apos;est livré qu&apos;au projet dont la licence est payée.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-4">
            <InputGroup className="max-w-sm">
              <InputGroupAddon>
                <SearchIcon />
              </InputGroupAddon>
              <InputGroupInput
                type="search"
                aria-label="Rechercher un son"
                placeholder="Souk, youyous, Sidi Bou Saïd…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </InputGroup>
            <div className="flex items-center gap-2">
              <Switch id="mine-only" checked={mineOnly} onCheckedChange={setMineOnly} />
              <Label htmlFor="mine-only" className="font-normal">
                Mes sons
              </Label>
            </div>
            {withdrawn > 0 && (
              <div className="flex items-center gap-2">
                <Switch
                  id="show-withdrawn"
                  checked={showWithdrawn}
                  onCheckedChange={setShowWithdrawn}
                />
                <Label htmlFor="show-withdrawn" className="font-normal">
                  Afficher les sons retirés ({withdrawn})
                </Label>
              </div>
            )}
          </div>

          {library.isPending && <LibrarySkeleton />}
          {library.isError && (
            <Alert variant="destructive" className="max-w-xl">
              <AlertTitle>Impossible de charger la bibliothèque</AlertTitle>
              <AlertDescription>{library.error.message}</AlertDescription>
              <AlertAction>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => library.refetch()}
                >
                  <RotateCwIcon data-icon="inline-start" />
                  Réessayer
                </Button>
              </AlertAction>
            </Alert>
          )}
          {library.isSuccess && all.length === 0 && <EmptyLibrary />}
          {library.isSuccess && all.length > 0 && shown.length === 0 && (
            <p className="py-8 text-center text-sm text-muted-foreground">
              Aucun son ne correspond à « {query} ».
            </p>
          )}
          {shown.length > 0 && <SoundsTable sounds={shown} />}
        </div>
      </div>
    </>
  )
}

function SoundsTable({ sounds }: { sounds: LibrarySound[] }) {
  const router = useRouter()
  return (
    <Table>
      <TableHeader>
        <TableRow className="hover:bg-transparent">
          <TableHead className="w-[32%]">Son</TableHead>
          <TableHead>Créateur·rice</TableHead>
          <TableHead>Sous-titre SME</TableHead>
          <TableHead>Prix</TableHead>
          <TableHead>Entraînement</TableHead>
          <TableHead className="w-64">Écouter</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {sounds.map((s) => {
          const href = `/sons/${s.id}`
          return (
            <TableRow
              key={s.id}
              className="cursor-pointer"
              onClick={() => router.push(href)}
            >
              <TableCell className="max-w-0">
                <Link
                  href={href}
                  className="block truncate font-medium outline-none focus-visible:underline"
                  onClick={(e) => e.stopPropagation()}
                >
                  {s.titre}
                </Link>
                <span className="block truncate text-xs text-muted-foreground">
                  {[s.lieu, s.contexte].filter(Boolean).join(", ") ||
                    "Lieu non renseigné"}
                </span>
                <SoundBadges sound={s} className="mt-1.5" />
              </TableCell>
              <TableCell className="text-muted-foreground">
                {s.auteur ?? "À compléter"}
              </TableCell>
              <TableCell className="font-mono text-xs">{s.sme_fr}</TableCell>
              <TableCell className="tabular whitespace-nowrap">{priceLabel(s.prix_detail)}</TableCell>
              <TableCell className="text-muted-foreground">
                {consentLabel(s)}
              </TableCell>
              <TableCell onClick={(e) => e.stopPropagation()}>
                <SoundPlayer sound={s} />
              </TableCell>
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}

function EmptyLibrary() {
  return (
    <Empty>
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <AudioLinesIcon />
        </EmptyMedia>
        <EmptyTitle>La bibliothèque est vide</EmptyTitle>
        <EmptyDescription>
          Publiez un enregistrement tunisien : il sera proposé aux cinéastes
          quand un son manque dans leur film.
        </EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button asChild>
          <Link href="/sons/publier">
            <PlusIcon data-icon="inline-start" />
            Publier un son
          </Link>
        </Button>
      </EmptyContent>
    </Empty>
  )
}

function LibrarySkeleton() {
  return (
    <div className="flex flex-col gap-3">
      {Array.from({ length: 4 }, (_, i) => (
        <Skeleton key={i} className="h-16 w-full" />
      ))}
    </div>
  )
}
