"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useMemo, useState } from "react"
import { CheckCheckIcon, EllipsisIcon, KeyboardIcon, PackageIcon, Trash2Icon } from "lucide-react"

import { PageHeader } from "@/components/app-shell/page-header"
import { DeleteProjectDialog } from "@/components/projects/delete-project-dialog"
import { PassageTimeline } from "@/components/workspace/passage-timeline"
import { PointInspector } from "@/components/workspace/point-inspector"
import { PointsList } from "@/components/workspace/points-list"
import { SubtitlesList } from "@/components/workspace/subtitles-list"
import { VideoStage, type Layer } from "@/components/workspace/video-stage"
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
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Kbd } from "@/components/ui/kbd"
import { Progress } from "@/components/ui/progress"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { useHotkeys } from "@/hooks/use-hotkeys"
import { useVideoClock } from "@/hooks/use-video-clock"
import { urls, type LibrarySound, type Point, type PointType, type ProjectOut } from "@/lib/api"
import { byTime, matchesFilters, type StatusFilter, type TypeFilter } from "@/lib/points"
import {
  useAddCulturalNote,
  useApproveAll,
  useDecide,
  useLibrary,
  usePoints,
  useSetSme,
  useSubtitles,
} from "@/lib/queries"

const press = (decision: "accept" | "reject" | "edit") =>
  document.querySelector<HTMLButtonElement>(`[data-decision="${decision}"]:not(:disabled)`)?.click()

export function Workspace({ data }: { data: ProjectOut }) {
  const { project, stats } = data
  const router = useRouter()
  const clock = useVideoClock()

  const hasSubtitles = project.modules_resolved.includes("subtitles")
  const types = useMemo(() => {
    const t: PointType[] = []
    if (project.modules_resolved.includes("foley")) t.push("son")
    if (project.modules_resolved.includes("culture") || project.modules_resolved.includes("foley")) t.push("sens")
    return t
  }, [project.modules_resolved])

  const pointsQuery = usePoints(project.id)
  const subtitlesQuery = useSubtitles(project.id, hasSubtitles)
  const libraryQuery = useLibrary()
  const decide = useDecide(project.id)
  const setSme = useSetSme(project.id)
  const addNote = useAddCulturalNote(project.id)
  const approveAll = useApproveAll(project.id)

  const points = useMemo(() => [...(pointsQuery.data ?? [])].sort(byTime), [pointsQuery.data])
  const lines = subtitlesQuery.data?.lines ?? []
  const library = useMemo(
    () => Object.fromEntries((libraryQuery.data ?? []).map((s) => [s.id, s])) as Record<string, LibrarySound>,
    [libraryQuery.data]
  )

  const [typeFilter, setTypeFilter] = useState<TypeFilter>("tous")
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("tous")
  const [layers, setLayers] = useState<Layer[]>(["subtitles", "sme", "notes"])
  const [editing, setEditing] = useState(false)
  const [chosenId, setChosenId] = useState<string | null>(null)
  const [tab, setTab] = useState<string | null>(null)
  const [confirmAll, setConfirmAll] = useState(false)
  const [deleting, setDeleting] = useState(false)

  const visible = points.filter((p) => matchesFilters(p, typeFilter, statusFilter))
  // Until the user picks one, focus the first point still to decide.
  const selectedId = chosenId ?? points.find((p) => p.status === "a_valider")?.id ?? points[0]?.id ?? null
  const selected = points.find((p) => p.id === selectedId) ?? null
  const activeTab = tab ?? (points.length === 0 && hasSubtitles ? "subtitles" : "points")

  const done = stats.points_total - (stats.by_status.a_valider ?? 0)
  const title = project.title || project.source_video

  function select(p: Point | undefined) {
    if (!p) return
    setChosenId(p.id)
    setEditing(false)
    clock.seek(p.start)
  }

  function step(delta: 1 | -1) {
    const list = visible.length ? visible : points
    const i = list.findIndex((p) => p.id === selectedId)
    select(list[Math.min(Math.max(i + delta, 0), list.length - 1)] ?? list[0])
  }

  useHotkeys({
    j: () => step(1),
    k: () => step(-1),
    ArrowDown: () => step(1),
    ArrowUp: () => step(-1),
    " ": () => clock.toggle(),
    a: () => press("accept"),
    r: () => press("reject"),
    e: () => press("edit"),
  })

  return (
    <>
      <PageHeader crumbs={[{ label: "Projets", href: "/projets" }, { label: title }]}>
        {stats.points_total > 0 && (
          <div className="hidden items-center gap-2.5 md:flex">
            <Progress value={(done / stats.points_total) * 100} className="h-1 w-24" aria-label="Points traités" />
            <span className="tabular text-sm text-muted-foreground">
              {done} sur {stats.points_total} traités
            </span>
          </div>
        )}
        <ShortcutsHint />
        <Button asChild size="sm">
          <Link href={`/projets/${project.id}/kit`}>
            <PackageIcon data-icon="inline-start" />
            {stats.exported ? "Kit de voyage" : "Exporter le kit"}
          </Link>
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon-sm" aria-label="Plus d'actions">
              <EllipsisIcon />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-64">
            <DropdownMenuGroup>
              <DropdownMenuItem
                disabled={(stats.by_status.a_valider ?? 0) === 0}
                onSelect={() => setConfirmAll(true)}
              >
                <CheckCheckIcon />
                Tout accepter (preuve technique)
              </DropdownMenuItem>
            </DropdownMenuGroup>
            <DropdownMenuSeparator />
            <DropdownMenuGroup>
              <DropdownMenuItem variant="destructive" onSelect={() => setDeleting(true)}>
                <Trash2Icon />
                Supprimer le projet
              </DropdownMenuItem>
            </DropdownMenuGroup>
          </DropdownMenuContent>
        </DropdownMenu>
      </PageHeader>

      <div className="grid min-h-0 flex-1 grid-cols-1 overflow-y-auto lg:grid-cols-[18rem_minmax(0,1fr)_21rem] lg:overflow-hidden xl:grid-cols-[20rem_minmax(0,1fr)_24rem]">
        <aside className="order-3 flex min-h-[28rem] flex-col border-r lg:order-1 lg:min-h-0" aria-label="Points et sous-titres">
          <Tabs value={activeTab} onValueChange={setTab} className="flex min-h-0 flex-1 flex-col gap-0">
            <div className="border-b px-3 py-2">
              <TabsList className="w-full">
                <TabsTrigger value="points">
                  Points
                  <span className="tabular text-muted-foreground">{stats.points_total}</span>
                </TabsTrigger>
                <TabsTrigger value="subtitles">Sous-titres</TabsTrigger>
              </TabsList>
            </div>
            <TabsContent value="points" className="flex min-h-0 flex-col">
              {pointsQuery.isPending ? (
                <ListSkeleton />
              ) : (
                <PointsList
                  points={visible}
                  total={points.length}
                  library={library}
                  selectedId={selectedId}
                  onSelect={select}
                  typeFilter={typeFilter}
                  statusFilter={statusFilter}
                  onTypeFilter={setTypeFilter}
                  onStatusFilter={setStatusFilter}
                  availableTypes={types}
                />
              )}
            </TabsContent>
            <TabsContent value="subtitles" className="flex min-h-0 flex-col">
              <SubtitlesList
                lines={lines}
                loading={subtitlesQuery.isPending && hasSubtitles}
                enabled={hasSubtitles}
                time={clock.time}
                onSeek={clock.seek}
              />
            </TabsContent>
          </Tabs>
        </aside>

        <main className="order-1 flex min-h-[24rem] min-w-0 flex-col lg:order-2 lg:min-h-0" aria-label="Lecteur">
          <VideoStage
            src={urls.video(project.id)}
            clock={clock}
            lines={lines}
            points={points}
            library={library}
            layers={layers}
            onLayersChange={setLayers}
          />
          <PassageTimeline
            clock={clock}
            duration={clock.duration || project.duration_s || 0}
            lines={lines}
            points={points}
            selectedId={selectedId}
            onSelect={select}
            types={types}
          />
        </main>

        <aside className="order-2 flex min-h-[24rem] flex-col border-l lg:order-3 lg:min-h-0" aria-label="Détail du point">
          <PointInspector
            point={selected}
            points={points}
            library={library}
            editing={editing}
            onEditingChange={setEditing}
            actions={{
              pending: decide.isPending || setSme.isPending || addNote.isPending,
              decide: (decision, proposal) => {
                if (!selected) return
                setChosenId(selected.id) // stay on the decided point: the result is visible right away
                decide.mutate({ pointId: selected.id, decision, proposal })
              },
              setSme: (active) => selected && setSme.mutate({ pointId: selected.id, active }),
              addCulturalNote: () =>
                selected &&
                addNote.mutate(selected.id, {
                  // Jump to the new note so the user can decide on it.
                  onSuccess: (out) => setChosenId(out.note.id),
                }),
              playPassage: () => selected && clock.playRange(selected.start, selected.end),
              select: (id) => select(points.find((p) => p.id === id)),
            }}
          />
        </aside>
      </div>

      <AlertDialog open={confirmAll} onOpenChange={setConfirmAll}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Tout accepter sans relire ?</AlertDialogTitle>
            <AlertDialogDescription>
              Les {stats.by_status.a_valider} points encore à traiter seront acceptés tels que l&apos;IA les a
              proposés. Cette option sert aux démonstrations techniques : le passeport indiquera que le projet a
              été validé en bloc.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Annuler</AlertDialogCancel>
            <AlertDialogAction onClick={() => approveAll.mutate()}>Tout accepter</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
      <DeleteProjectDialog
        projectId={project.id}
        title={title}
        open={deleting}
        onOpenChange={setDeleting}
        onDeleted={() => router.push("/projets")}
      />
    </>
  )
}

function ShortcutsHint() {
  const rows: [string, string][] = [
    ["J  K", "Point suivant, précédent"],
    ["Espace", "Lecture, pause"],
    ["A", "Accepter ou placer"],
    ["E", "Réécrire la note"],
    ["R", "Rejeter"],
  ]
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label="Raccourcis clavier" className="hidden lg:inline-flex">
          <KeyboardIcon />
        </Button>
      </TooltipTrigger>
      <TooltipContent align="end" className="p-3">
        <dl className="grid grid-cols-[auto_1fr] items-center gap-x-3 gap-y-1.5">
          {rows.map(([keys, label]) => (
            <div key={label} className="contents">
              <dt className="flex gap-1">
                {keys.split("  ").map((k) => (
                  <Kbd key={k}>{k}</Kbd>
                ))}
              </dt>
              <dd>{label}</dd>
            </div>
          ))}
        </dl>
      </TooltipContent>
    </Tooltip>
  )
}

function ListSkeleton() {
  return (
    <div className="flex flex-col gap-2 p-3">
      {Array.from({ length: 6 }, (_, i) => (
        <Skeleton key={i} className="h-12" />
      ))}
    </div>
  )
}
