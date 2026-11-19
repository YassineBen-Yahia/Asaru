"use client"

import Link from "next/link"
import { useEffect, useState } from "react"
import {
  CaptionsIcon,
  DownloadIcon,
  EarIcon,
  FileArchiveIcon,
  FileJsonIcon,
  FileTextIcon,
  FilmIcon,
  IdCardIcon,
  InfoIcon,
  LayersIcon,
  PackageIcon,
  TriangleAlertIcon,
} from "lucide-react"

import { PageHeader } from "@/components/app-shell/page-header"
import { ExportSummaryDialog } from "@/components/kit/export-summary-dialog"
import { RegistryPanel } from "@/components/registry/my-entries"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Item, ItemActions, ItemContent, ItemDescription, ItemGroup, ItemMedia, ItemTitle } from "@/components/ui/item"
import { Separator } from "@/components/ui/separator"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { ApiError, urls, type ExportOut, type Passport, type ProjectOut } from "@/lib/api"
import { bytes, duration } from "@/lib/format"
import { POINT_STATUS_LABELS, POINT_TYPE_LABELS, isAnalysing } from "@/lib/labels"
import { useExport, usePassport, useProject } from "@/lib/queries"

const FILES: { test: RegExp; label: string; icon: typeof FilmIcon }[] = [
  { test: /_asaru\.mp4$/, label: "Le film, image intacte, avec ses pistes de sous-titres à activer dans le lecteur", icon: FilmIcon },
  {
    test: /_asaru_incruste\.mp4$/,
    label: "Copie de visionnage, lisible partout : sous-titres, SME et notes inscrits dans l'image (image réencodée)",
    icon: FilmIcon,
  },
  { test: /^fr\.(srt|vtt|ttml)$/, label: "Sous-titres français", icon: CaptionsIcon },
  {
    test: /^sme\.(srt|vtt|ttml)$/,
    label: "Sous-titres + SME, pour les spectateurs sourds et malentendants",
    icon: EarIcon,
  },
  {
    test: /^fr_contexte\.(srt|vtt|ttml)$/,
    label: "Sous-titres + notes culturelles (en VTT et TTML, les notes s'affichent en petit en haut à gauche)",
    icon: InfoIcon,
  },
  {
    test: /^sme_contexte\.(srt|vtt|ttml)$/,
    label: "Sous-titres + SME + notes culturelles",
    icon: LayersIcon,
  },
  { test: /^notes\.json$/, label: "Notes culturelles, avec leur auteur", icon: FileJsonIcon },
  { test: /^passport\.json$/, label: "Passeport, pour les logiciels : ce que l'IA a fait, ce que vous avez décidé", icon: IdCardIcon },
  { test: /^passport\.html$/, label: "Passeport, à lire ou imprimer", icon: FileTextIcon },
]

function describe(name: string) {
  return FILES.find((f) => f.test.test(name)) ?? { label: "Fichier du kit", icon: FileTextIcon }
}

export function KitView({ id }: { id: string }) {
  const project = useProject(id)
  const kit = useExport(id, project.data?.stats.exported === true)
  const exported = kit.isSuccess
  const passport = usePassport(id, exported)
  const [summary, setSummary] = useState(false)

  const p = project.data?.project
  const title = p ? p.title || p.source_video : "…"

  useEffect(() => {
    if (p) document.title = `Kit de voyage, ${title} · Asaru`
  }, [p, title])

  const notFound = kit.error instanceof ApiError && kit.error.status === 404

  return (
    <>
      <PageHeader
        crumbs={[
          { label: "Projets", href: "/projets" },
          { label: title, href: `/projets/${id}` },
          { label: "Kit de voyage" },
        ]}
      />
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-3xl flex-col gap-8 px-6 py-10">
          <div className="flex items-start justify-between gap-6">
            <div className="flex flex-col gap-1">
              <h1 className="text-2xl font-semibold tracking-tight">Kit de voyage</h1>
              <p className="max-w-prose text-sm text-muted-foreground">
                Tout ce que votre film emporte à l&apos;étranger : sous-titres, sous-titres SME, notes culturelles
                et passeport. Seul ce que vous avez accepté y entre, et l&apos;image du film reste intacte.
              </p>
            </div>
            {project.data && !isAnalysing(project.data.project.status) && project.data.project.status !== "echec" && (
              <Button onClick={() => setSummary(true)} className="shrink-0">
                <PackageIcon data-icon="inline-start" />
                {exported ? "Réexporter" : "Exporter le kit"}
              </Button>
            )}
          </div>
          <ExportSummaryDialog projectId={id} open={summary} onOpenChange={setSummary} />

          {project.data && <BeforeExport data={project.data} kit={kit.data} />}

          {(project.isPending || (kit.isPending && kit.fetchStatus !== "idle")) && <Skeleton className="h-64" />}
          {kit.isError && !notFound && (
            <Alert variant="destructive">
              <AlertTitle>Le kit n&apos;a pas pu être chargé</AlertTitle>
              <AlertDescription>{kit.error.message}</AlertDescription>
            </Alert>
          )}
          {kit.data?.registre && <RegistryPanel entryId={kit.data.registre.id} />}
          {kit.data && <KitFiles id={id} kit={kit.data} />}
          {passport.data && <PassportSummary passport={passport.data} />}
        </div>
      </div>
    </>
  )
}

function BeforeExport({ data, kit }: { data: ProjectOut; kit?: ExportOut }) {
  const { project, stats } = data
  const pending = stats.by_status.a_valider ?? 0

  if (isAnalysing(project.status)) {
    return (
      <Alert>
        <Spinner />
        <AlertTitle>Analyse en cours</AlertTitle>
        <AlertDescription>Vous pourrez exporter le kit dès la fin de l&apos;analyse.</AlertDescription>
      </Alert>
    )
  }
  return (
    <div className="flex flex-col gap-3">
      {kit?.stale && (
        <Alert>
          <InfoIcon />
          <AlertTitle>Le kit ne correspond plus à vos choix</AlertTitle>
          <AlertDescription>Vous avez modifié le projet depuis le dernier export. Réexportez pour le mettre à jour.</AlertDescription>
        </Alert>
      )}
      {pending > 0 && (
        <Alert>
          <TriangleAlertIcon />
          <AlertTitle>
            {pending} proposition{pending > 1 ? "s" : ""} en attente de votre décision
          </AlertTitle>
          <AlertDescription>
            <p>
              {pending > 1 ? "Elles ne seront pas" : "Elle ne sera pas"} dans le kit.{" "}
              <Link href={`/projets/${project.id}`} className="underline underline-offset-4">
                Retour au projet
              </Link>
            </p>
          </AlertDescription>
        </Alert>
      )}
    </div>
  )
}

function KitFiles({ id, kit }: { id: string; kit: ExportOut }) {
  return (
    <section className="flex flex-col gap-3" aria-labelledby="files-heading">
      <div className="flex items-baseline justify-between">
        <h2 id="files-heading" className="text-base font-semibold">
          Fichiers du kit
        </h2>
        <div className="flex items-center gap-3">
          <span className="tabular text-xs text-muted-foreground">Préparé en {duration(kit.info.duree_s)}</span>
          <Button asChild variant="outline" size="sm">
            <a href={urls.exportZip(id)} download aria-label="Télécharger tous les fichiers du kit en un seul zip">
              <FileArchiveIcon data-icon="inline-start" />
              Tout télécharger (.zip)
            </a>
          </Button>
        </div>
      </div>
      <ItemGroup className="gap-0 rounded-lg border">
        {kit.files.map((f, i) => {
          const { label, icon: Icon } = describe(f.name)
          return (
            <div key={f.name}>
              {i > 0 && <Separator />}
              <Item size="xs" className="px-3 py-2.5">
                <ItemMedia variant="icon">
                  <Icon />
                </ItemMedia>
                <ItemContent>
                  <ItemTitle className="font-mono text-[13px]">{f.name}</ItemTitle>
                  <ItemDescription>{label}</ItemDescription>
                </ItemContent>
                <ItemActions>
                  <span className="tabular text-xs text-muted-foreground">{bytes(f.size)}</span>
                  <Button asChild variant="ghost" size="icon-sm">
                    <a href={urls.exportFile(id, f.name)} download aria-label={`Télécharger ${f.name}`}>
                      <DownloadIcon />
                    </a>
                  </Button>
                </ItemActions>
              </Item>
            </div>
          )
        })}
      </ItemGroup>
      <p className="text-xs text-muted-foreground">Bande-son : {kit.info.audio}.</p>
      {kit.info.avertissements.length > 0 && (
        <Alert>
          <TriangleAlertIcon />
          <AlertTitle>À savoir</AlertTitle>
          <AlertDescription>
            <ul className="list-disc pl-4">
              {kit.info.avertissements.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          </AlertDescription>
        </Alert>
      )}
    </section>
  )
}

function PassportSummary({ passport }: { passport: Passport }) {
  const rows: [string, React.ReactNode][] = [
    ["Traitement", passport.traitement.mode],
    [
      "Modèles",
      passport.traitement.modeles.length
        ? passport.traitement.modeles.map((m) => `${m.model} (${m.provider})`).join(", ")
        : "Aucun modèle appelé",
    ],
    [
      "Propositions",
      Object.entries(passport.points.par_type)
        .map(([t, n]) => `${n} ${POINT_TYPE_LABELS[t as "son" | "sens"] ?? t}`)
        .join(", ") || "Aucun",
    ],
    [
      "Décisions",
      Object.entries(passport.points.par_statut)
        .map(([s, n]) => `${n} ${(POINT_STATUS_LABELS[s as keyof typeof POINT_STATUS_LABELS] ?? s).toLowerCase()}`)
        .join(", ") || "Aucune",
    ],
    [
      "Sons ajoutés",
      passport.sons.length
        ? passport.sons
            .map(
              (s) =>
                `${s.titre} (${
                  s.licence ? `licence ${s.licence.id}${s.licence.gratuite ? ", gratuite" : ""}` : "licence non émise"
                })`
            )
            .join(", ")
        : "Aucun, la bande-son d'origine est gardée",
    ],
    ["Statut", passport.statut === "valide" ? "Valide" : passport.statut],
    [
      "Empreinte carbone",
      passport.energie.emissions_gco2e === null
        ? "Non mesurée"
        : `${passport.energie.emissions_gco2e.toFixed(4)} gCO₂e (Tunisie, 2025)`,
    ],
    [
      "Empreinte du kit",
      passport.empreinte ? (
        <span className="font-mono text-xs break-all" title={passport.empreinte.valeur}>
          {passport.empreinte.algorithme.toUpperCase()} {passport.empreinte.valeur.slice(0, 12)}…
        </span>
      ) : (
        "Non calculée"
      ),
    ],
    [
      "Dictionnaire culturel",
      passport.glossaire.length
        ? `${passport.glossaire.length} entrée${passport.glossaire.length > 1 ? "s" : ""}, ${
            passport.glossaire.every((g) => g.statut === "valide") ? "toutes relues" : "dont certaines pas encore relues"
          }`
        : "Non utilisé",
    ],
  ]

  return (
    <section className="flex flex-col gap-3" aria-labelledby="passport-heading">
      <div className="flex items-center gap-2">
        <h2 id="passport-heading" className="text-base font-semibold">
          Passeport
        </h2>
        {passport.validation_complete_par_approve_all && <Badge variant="destructive">Tout accepté en une fois</Badge>}
      </div>
      <p className="text-sm text-muted-foreground">
        Pour chaque élément du kit, il indique ce que l&apos;IA a proposé et ce que vous avez décidé.
      </p>
      <dl className="grid grid-cols-[10rem_1fr] gap-x-6 gap-y-2.5 rounded-lg border p-4 text-sm">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-muted-foreground">{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
