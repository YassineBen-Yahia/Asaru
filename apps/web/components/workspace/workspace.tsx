"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useEffect, useMemo, useRef, useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import {
  EllipsisIcon,
  KeyboardIcon,
  PackageIcon,
  SparklesIcon,
  Trash2Icon,
} from "lucide-react"

import { PageHeader } from "@/components/app-shell/page-header"
import { DeleteProjectDialog } from "@/components/projects/delete-project-dialog"
import { AddAnalysisDialog, pendingModules } from "@/components/workspace/add-analysis-dialog"
import {
  LineInspector,
  NewLinePanel,
} from "@/components/workspace/line-inspector"
import {
  Timeline,
  type ClipRef,
  type TimelineHandle,
} from "@/components/workspace/timeline/timeline"
import { NewNotePanel } from "@/components/workspace/new-note-panel"
import { NewSoundPanel } from "@/components/workspace/new-sound-panel"
import { PointInspector } from "@/components/workspace/point-inspector"
import { PointsList } from "@/components/workspace/points-list"
import { SubtitlesList } from "@/components/workspace/subtitles-list"
import { VideoStage, type Layer, type Volumes } from "@/components/workspace/video-stage"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Kbd } from "@/components/ui/kbd"
import { Progress } from "@/components/ui/progress"
import {
  ResizableHandle,
  ResizablePanel,
  ResizablePanelGroup,
} from "@/components/ui/resizable"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import { useEditHistory } from "@/hooks/use-edit-history"
import { useHotkeys } from "@/hooks/use-hotkeys"
import { useSoundPlayback } from "@/hooks/use-sound-playback"
import { useVideoClock } from "@/hooks/use-video-clock"
import {
  urls,
  type LibrarySound,
  type Point,
  type ProjectOut,
  type SubtitleLine,
} from "@/lib/api"
import type { Range } from "@/lib/clip-drag"
import {
  activeSorted,
  byTime,
  defaultDraft,
  laneTypes,
  matchesFilters,
  type Draft,
  type DraftType,
  type Selection,
  type StatusFilter,
  type TypeFilter,
} from "@/lib/points"
import { spanAt } from "@/lib/subtitle-span"
import { FILM_PEAKS_PER_SECOND } from "@/lib/waveform"
import {
  keys,
  useAddNote,
  useAddSound,
  useDecide,
  useFilmWaveform,
  useLibrary,
  useMoveSound,
  usePoints,
  useProjectLicences,
  useRemoveSound,
  useSetSme,
  useSubtitleEdits,
  useSubtitles,
} from "@/lib/queries"

const press = (decision: "accept" | "reject" | "edit") =>
  document
    .querySelector<HTMLButtonElement>(
      `[data-decision="${decision}"]:not(:disabled)`
    )
    ?.click()

/** One frame at 25 fps: the step of the `,` and `.` keys. */
const FRAME_S = 0.04

function isTyping(target: EventTarget | null) {
  return (
    target instanceof HTMLElement &&
    (target.isContentEditable ||
      ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName) ||
      !!target.closest("[role=dialog]"))
  )
}

export function Workspace({ data }: { data: ProjectOut }) {
  const { project, stats } = data
  const router = useRouter()
  const qc = useQueryClient()
  const clock = useVideoClock()
  const history = useEditHistory()

  const pointsQuery = usePoints(project.id)
  const subtitlesQuery = useSubtitles(project.id)
  const libraryQuery = useLibrary()
  const decide = useDecide(project.id)
  const setSme = useSetSme(project.id)
  const moveSound = useMoveSound(project.id)
  const removeSound = useRemoveSound(project.id)
  const addSound = useAddSound(project.id)
  const addNote = useAddNote(project.id)
  const subtitleEdits = useSubtitleEdits(project.id)

  const points = useMemo(
    () => [...(pointsQuery.data ?? [])].sort(byTime),
    [pointsQuery.data]
  )
  const types = useMemo(() => laneTypes(), [])
  const lines = useMemo(
    () => subtitlesQuery.data?.lines ?? [],
    [subtitlesQuery.data]
  )
  const sortedLines = useMemo(
    () => [...lines].sort((a, b) => a.start - b.start || a.index - b.index),
    [lines]
  )
  const sounds = libraryQuery.data ?? []
  const library = useMemo(
    () =>
      Object.fromEntries(
        (libraryQuery.data ?? []).map((s) => [s.id, s])
      ) as Record<string, LibrarySound>,
    [libraryQuery.data]
  )

  const [typeFilter, setTypeFilter] = useState<TypeFilter>("tous")
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("tous")
  const [layers, setLayers] = useState<Layer[]>(["subtitles", "sme", "notes"])
  const [editing, setEditing] = useState(false)
  // `undefined` = the user has not picked anything yet (the first point to decide is shown); `null` = nothing.
  const [chosen, setChosen] = useState<Selection | undefined>(undefined)
  const [tab, setTab] = useState<string | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [analysing, setAnalysing] = useState(false)
  // The element being added by hand (a subtitle, a sound or a note), not confirmed yet: it has a place on the
  // timeline and a form on the right, and goes away with Échap, a click on empty space, or « Annuler ».
  const [draft, setDraft] = useState<Draft | null>(null)
  const [editRequest, setEditRequest] = useState<{
    index: number
    nonce: number
  } | null>(null)
  const [snap, setSnap] = useState(true)
  const [volumes, setVolumes] = useState<Volumes>({ film: 1, filmMuted: false, sounds: 1, soundsMuted: false })

  const visible = points.filter((p) =>
    matchesFilters(p, typeFilter, statusFilter)
  )
  // Until the user picks one, focus the first point still to decide.
  const defaultId =
    points.find((p) => p.status === "a_valider")?.id ?? points[0]?.id ?? null
  const selection: Selection =
    chosen !== undefined
      ? chosen
      : defaultId
        ? { kind: "point", id: defaultId }
        : null
  const selectedId = selection?.kind === "point" ? selection.id : null
  const selected = points.find((p) => p.id === selectedId) ?? null
  const selectedLine =
    selection?.kind === "line"
      ? (lines.find((ln) => ln.index === selection.index) ?? null)
      : null
  // With no point at all, open the subtitles; but only once the points have loaded (a long film's thousands of
  // lines must not be mounted for the instant the list is still empty).
  const activeTab =
    tab ??
    (!pointsQuery.isPending && points.length === 0
      ? "subtitles"
      : "points")

  const done = stats.points_total - (stats.by_status.a_valider ?? 0)
  const title = project.title || project.source_video
  const measuredEnergyWh = project.energy.modules.reduce((total, item) => total + (item.wh ?? 0), 0)
  const energyMeasured = project.energy.modules.some((item) => item.wh !== null)
  // The API checks ranges against the probed duration: prefer it to the browser's own reading.
  const duration = project.duration_s || clock.duration || 0
  const timeline = useRef<TimelineHandle>(null)
  const filmBytes = useFilmWaveform(project.id).data
  const filmWave = useMemo(
    () => (filmBytes ? { peaks: filmBytes, perSecond: FILM_PEAKS_PER_SECOND } : null),
    [filmBytes]
  )
  const licensed = useProjectLicences(project.id).data?.sons
  // The sounds placed in the film are heard along the video, as the export will mix them.
  const { previewIds, waves } = useSoundPlayback({
    clock,
    projectId: project.id,
    points,
    library,
    licensed: licensed ?? [],
    soundsVolume: volumes.sounds,
    soundsMuted: volumes.soundsMuted,
    filmVolume: volumes.film,
    filmMuted: volumes.filmMuted,
  })

  // ---- selection ----

  function select(p: Point | undefined) {
    if (!p) return
    setChosen({ kind: "point", id: p.id })
    setEditing(false)
    setDraft(null)
    clock.seek(p.start)
  }

  function selectLine(ln: SubtitleLine) {
    setChosen({ kind: "line", index: ln.index })
    setEditing(false)
    setDraft(null)
    clock.seek(ln.start)
  }

  function selectClip(clip: ClipRef) {
    if (clip.kind === "point") select(points.find((p) => p.id === clip.id))
    else {
      const ln = lines.find((l) => l.index === clip.index)
      if (ln) selectLine(ln)
    }
  }

  function step(delta: 1 | -1) {
    const list = visible.length ? visible : points
    const i = list.findIndex((p) => p.id === selectedId)
    select(list[Math.min(Math.max(i + delta, 0), list.length - 1)] ?? list[0])
  }

  const rangeOf = (clip: ClipRef): Range | null => {
    if (clip.kind === "point") {
      const p = points.find((x) => x.id === clip.id)
      return p ? { start: p.start, end: p.end } : null
    }
    const ln = lines.find((x) => x.index === clip.index)
    return ln ? { start: ln.start, end: ln.end } : null
  }

  // ---- edits on the timeline, each one undoable ----

  /** Moves or trims a sound or a note. */
  function movePoint(pointId: string, to: Range) {
    const p = points.find((x) => x.id === pointId)
    if (!p) return
    const from = { start: p.start, end: p.end }
    const resized =
      Math.abs(to.end - to.start - (from.end - from.start)) > 0.0005
    const noun = p.type === "son" ? "le son" : "la note"
    moveSound.mutate(
      { pointId, ...to },
      {
        onSuccess: () =>
          history.push({
            label: `${resized ? "Ajuster" : "Déplacer"} ${noun}`,
            run: async () =>
              void (await moveSound.mutateAsync({ pointId, ...to })),
            revert: async () =>
              void (await moveSound.mutateAsync({ pointId, ...from })),
          }),
      }
    )
  }

  function moveLine(index: number, to: Range) {
    const ln = lines.find((x) => x.index === index)
    if (!ln) return
    const from = { start: ln.start, end: ln.end }
    const resized =
      Math.abs(to.end - to.start - (from.end - from.start)) > 0.0005
    subtitleEdits.edit.mutate(
      { index, ...to },
      {
        onSuccess: () =>
          history.push({
            label: `${resized ? "Ajuster" : "Déplacer"} le sous-titre`,
            run: async () =>
              void (await subtitleEdits.edit.mutateAsync({ index, ...to })),
            revert: async () =>
              void (await subtitleEdits.edit.mutateAsync({ index, ...from })),
          }),
      }
    )
  }

  function commit(clip: ClipRef, range: Range) {
    if (clip.kind === "point") movePoint(clip.id, range)
    else moveLine(clip.index, range)
  }

  /** Adds a sound by hand that was just placed: record how to take it back (and put it back). */
  function recordAddedSound(pointId: string) {
    const p = qc
      .getQueryData<Point[]>(keys.points(project.id))
      ?.find((x) => x.id === pointId)
    if (!p || p.type !== "son" || !p.proposal.chosen) return
    const body = {
      start: p.start,
      end: p.end,
      chosen: p.proposal.chosen,
      gain_db: p.proposal.gain_db,
    }
    let id = pointId // a sound put back gets a new id: ids are never reused
    history.push({
      label: "Ajouter un son",
      run: async () => void (id = (await addSound.mutateAsync(body)).point.id),
      revert: async () => void (await removeSound.mutateAsync(id)),
    })
  }

  /** Adds a cultural note written by hand that was just placed: record how to take it back (and put it back). */
  function recordAddedNote(pointId: string) {
    const p = qc
      .getQueryData<Point[]>(keys.points(project.id))
      ?.find((x) => x.id === pointId)
    if (!p || p.type !== "sens") return
    const body = {
      start: p.start,
      end: p.end,
      term: p.proposal.term,
      note_short: p.proposal.note_short,
      note_long: p.proposal.note_long,
    }
    let id = pointId // a note put back gets a new id: ids are never reused
    history.push({
      label: "Ajouter une note",
      run: async () => void (id = (await addNote.mutateAsync(body)).point.id),
      revert: async () => void (await removeSound.mutateAsync(id)),
    })
  }

  function addLine(fr: string) {
    if (draft?.type !== "line") return
    const before = new Set(lines.map((ln) => ln.index))
    const body = { fr, start: draft.start, end: draft.end }
    subtitleEdits.add.mutate(body, {
      onSuccess: (out) => {
        const created = out.lines.find((ln) => !before.has(ln.index))
        setDraft(null)
        if (!created) return
        setChosen({ kind: "line", index: created.index })
        let index = created.index
        history.push({
          label: "Ajouter un sous-titre",
          run: async () => {
            const again = await subtitleEdits.add.mutateAsync(body)
            index =
              again.lines.find(
                (ln) => ln.fr === created.fr && ln.start === created.start
              )?.index ?? index
          },
          revert: async () =>
            void (await subtitleEdits.remove.mutateAsync(index)),
        })
      },
    })
  }

  function deleteLine(ln: SubtitleLine) {
    const restore = {
      fr: ln.fr,
      start: ln.start,
      end: ln.end,
      restaurer: {
        index: ln.index,
        nature: ln.nature,
        darija: ln.darija,
        segment_id: ln.segment_id,
        start_ia: ln.start_ia,
        end_ia: ln.end_ia,
      },
    }
    subtitleEdits.remove.mutate(ln.index, {
      onSuccess: () => {
        setChosen(null)
        history.push({
          label: "Supprimer le sous-titre",
          run: async () =>
            void (await subtitleEdits.remove.mutateAsync(ln.index)),
          revert: async () =>
            void (await subtitleEdits.add.mutateAsync(restore)),
        })
        toast("Sous-titre supprimé.", {
          action: { label: "Annuler", onClick: () => void history.undo() },
        })
      },
    })
  }

  /** Removes the selected clip: a subtitle or a sound added by hand is deleted, the AI's are rejected. */
  function removeClip(clip: ClipRef) {
    if (clip.kind === "line") {
      const ln = lines.find((l) => l.index === clip.index)
      if (ln) deleteLine(ln)
      return
    }
    const p = points.find((x) => x.id === clip.id)
    if (!p) return
    if (p.source_module === "manuel") {
      // How to put it back (undo): a sound or a note written by hand is created again, with a new id.
      const putBack: (() => Promise<string>) | null =
        p.type === "son" && p.proposal.chosen
          ? async () =>
              (
                await addSound.mutateAsync({
                  start: p.start,
                  end: p.end,
                  chosen: p.proposal.chosen!,
                  gain_db: p.proposal.gain_db,
                })
              ).point.id
          : p.type === "sens"
            ? async () =>
                (
                  await addNote.mutateAsync({
                    start: p.start,
                    end: p.end,
                    term: p.proposal.term,
                    note_short: p.proposal.note_short,
                    note_long: p.proposal.note_long,
                  })
                ).point.id
            : null
      const thing = p.type === "son" ? "Son" : "Note"
      let id = p.id
      const at = points.findIndex((x) => x.id === p.id)
      const next = points[at - 1] ?? points[at + 1]
      removeSound.mutate(p.id, {
        onSuccess: () => {
          setChosen(next ? { kind: "point", id: next.id } : null)
          if (!putBack) return
          history.push({
            label: p.type === "son" ? "Supprimer le son" : "Supprimer la note",
            run: async () => void (await removeSound.mutateAsync(id)),
            revert: async () => void (id = await putBack()),
          })
          toast(`${thing} ${p.type === "son" ? "supprimé" : "supprimée"}.`, {
            action: { label: "Annuler", onClick: () => void history.undo() },
          })
        },
      })
    } else if (p.status !== "rejete") {
      decide.mutate({ pointId: p.id, decision: "rejete" })
    }
  }

  /** Starts adding something by hand at a time (the playhead): a range is proposed, the form opens. */
  function startDraft(type: DraftType, at = clock.getTime()) {
    if (duration <= 0) return
    let range: Range | null
    if (type === "line") {
      range = spanAt(sortedLines, at, duration)
      if (!range) {
        toast.error(
          "Pas de place pour un sous-titre ici : choisissez un endroit libre sur la frise."
        )
        return
      }
    } else if (type === "sens") {
      // A note usually explains what is said: start from the line on screen.
      const line = activeSorted(sortedLines, at)
      range = line
        ? { start: line.start, end: line.end }
        : defaultDraft(at, duration)
    } else range = defaultDraft(at, duration)
    setEditing(false)
    setDraft({ type, ...range })
    clock.seek(range.start)
  }

  const adding =
    addSound.isPending || addNote.isPending || subtitleEdits.add.isPending

  // Échap gives up the element being added (unless a menu or a dialog is open: the key is theirs then).
  useEffect(() => {
    if (!draft || adding) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || e.defaultPrevented) return
      if (
        e.target instanceof HTMLElement &&
        e.target.closest("[role=dialog],[role=menu],[role=listbox]")
      )
        return
      setDraft(null)
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [draft, adding])

  const selectedRange = selection ? rangeOf(selection) : null

  function toggleLoop() {
    if (clock.looping) {
      clock.stopLoop()
      clock.toggle() // the loop was the only reason it played: pause
    } else if (selectedRange) clock.playLoop(selectedRange.start, selectedRange.end)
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
    Delete: () => selection && removeClip(selection),
    Backspace: () => selection && removeClip(selection),
    "+": () => timeline.current?.zoomIn(),
    "=": () => timeline.current?.zoomIn(),
    "-": () => timeline.current?.zoomOut(),
    "\\": () => timeline.current?.fit(),
    z: () =>
      selectedRange &&
      timeline.current?.zoomToRange(selectedRange.start, selectedRange.end),
    l: () => toggleLoop(),
    n: () => startDraft("son"),
    t: () => startDraft("line"),
    m: () => startDraft("sens"),
    ",": () => clock.seek(clock.getTime() - FRAME_S),
    ".": () => clock.seek(clock.getTime() + FRAME_S),
  })

  // Ctrl/⌘+Z undoes, Ctrl/⌘+Shift+Z (or Ctrl+Y) redoes.
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || isTyping(e.target)) return
      const key = e.key.toLowerCase()
      if (key === "z" && !e.shiftKey) void history.undo()
      else if ((key === "z" && e.shiftKey) || key === "y") void history.redo()
      else return
      e.preventDefault()
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [history])

  return (
    <>
      <PageHeader
        crumbs={[{ label: "Projets", href: "/projets" }, { label: title }]}
      >
        {energyMeasured && (
          <span className="hidden text-sm text-muted-foreground md:inline">
            Énergie IA estimée : {measuredEnergyWh.toFixed(3)} Wh
          </span>
        )}
        {stats.points_total > 0 && (
          <div className="hidden items-center gap-2.5 md:flex">
            <Progress
              value={(done / stats.points_total) * 100}
              className="h-1 w-24"
              aria-label="Propositions décidées"
            />
            <span className="text-sm text-muted-foreground tabular">
              {done} sur {stats.points_total} décidée{done > 1 ? "s" : ""}
            </span>
          </div>
        )}
        <ShortcutsHint />
        {pendingModules(project).length > 0 && (
          <Button size="sm" variant="outline" onClick={() => setAnalysing(true)}>
            <SparklesIcon data-icon="inline-start" />
            Analyser
          </Button>
        )}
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
                variant="destructive"
                onSelect={() => setDeleting(true)}
              >
                <Trash2Icon />
                Supprimer le projet
              </DropdownMenuItem>
            </DropdownMenuGroup>
          </DropdownMenuContent>
        </DropdownMenu>
      </PageHeader>

      <div className="grid min-h-0 flex-1 grid-cols-1 overflow-y-auto lg:grid-cols-[18rem_minmax(0,1fr)_21rem] lg:overflow-hidden xl:grid-cols-[20rem_minmax(0,1fr)_24rem]">
        <aside
          className="order-3 flex min-h-[28rem] flex-col border-r lg:order-1 lg:min-h-0"
          aria-label="Propositions et sous-titres"
        >
          <Tabs
            value={activeTab}
            onValueChange={setTab}
            className="flex min-h-0 flex-1 flex-col gap-0"
          >
            <div className="border-b px-3 py-2">
              <TabsList className="w-full">
                <TabsTrigger value="points">
                  Points
                  <span className="text-muted-foreground tabular">
                    {stats.points_total}
                  </span>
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
                lines={sortedLines}
                loading={subtitlesQuery.isPending}
                clock={clock}
                duration={clock.duration || project.duration_s || 0}
                selectedIndex={
                  selection?.kind === "line" ? selection.index : null
                }
                onSelectLine={selectLine}
                onDelete={deleteLine}
                editRequest={editRequest}
                edits={subtitleEdits}
              />
            </TabsContent>
          </Tabs>
        </aside>

        <main
          className="order-1 flex min-h-[32rem] min-w-0 flex-col lg:order-2 lg:min-h-0"
          aria-label="Lecteur et frise"
        >
          <ResizablePanelGroup
            orientation="vertical"
            className="min-h-0 flex-1"
          >
            {/* the panels would scroll by themselves when their content is a few pixels wider; the stage and the
                timeline each handle their own overflow */}
            <ResizablePanel defaultSize="56" minSize="22" className="overflow-hidden!">
              <div className="flex h-full min-h-0 min-w-0 flex-col">
                <VideoStage
                  src={urls.video(project.id)}
                  clock={clock}
                  lines={sortedLines}
                  points={points}
                  library={library}
                  layers={layers}
                  onLayersChange={setLayers}
                  volumes={volumes}
                  onVolumesChange={setVolumes}
                />
              </div>
            </ResizablePanel>
            <ResizableHandle withHandle aria-label="Redimensionner la frise" />
            <ResizablePanel defaultSize="44" minSize="22" className="overflow-hidden!">
              <div className="flex h-full min-h-0 min-w-0 flex-col">
                <Timeline
                  ref={timeline}
                  clock={clock}
                  duration={duration}
                  lines={lines}
                  points={points}
                  library={library}
                  previewIds={previewIds}
                  waves={waves}
                  filmWave={filmWave}
                  types={types}
                  selection={selection}
                  onSelect={selectClip}
                  draft={draft}
                  onDraftCreate={(type, range) => {
                    setEditing(false)
                    setDraft({ type, ...range })
                    clock.seek(range.start)
                  }}
                  onDraftChange={(range) =>
                    setDraft((d) => d && { ...d, ...range })
                  }
                  onDraftDiscard={() => setDraft(null)}
                  onAddAtPlayhead={(type) => startDraft(type)}
                  onAddLineAt={(time) => startDraft("line", time)}
                  onEditLine={(index) => {
                    setTab("subtitles")
                    setEditRequest({ index, nonce: Date.now() })
                  }}
                  onCommit={commit}
                  snap={snap}
                  onSnapChange={setSnap}
                  loop={{ active: clock.looping, available: !!selectedRange, toggle: toggleLoop }}
                  history={{
                    canUndo: history.canUndo,
                    canRedo: history.canRedo,
                    undo: () => void history.undo(),
                    redo: () => void history.redo(),
                    undoLabel: history.undoLabel,
                    redoLabel: history.redoLabel,
                  }}
                />
              </div>
            </ResizablePanel>
          </ResizablePanelGroup>
        </main>

        <aside
          className="order-2 flex min-h-[24rem] flex-col border-l lg:order-3 lg:min-h-0"
          aria-label="Détail"
        >
          {draft?.type === "son" ? (
            <NewSoundPanel
              projectId={project.id}
              draft={draft}
              duration={duration}
              points={points}
              sounds={sounds}
              onChange={(range) => setDraft((d) => d && { ...d, ...range })}
              onPlay={() => clock.playRange(draft.start, draft.end)}
              onCancel={() => setDraft(null)}
              onPlaced={(pointId) => {
                setChosen({ kind: "point", id: pointId })
                setDraft(null)
                recordAddedSound(pointId)
              }}
            />
          ) : draft?.type === "sens" ? (
            <NewNotePanel
              draft={draft}
              duration={duration}
              points={points}
              pending={addNote.isPending}
              onChange={(range) => setDraft((d) => d && { ...d, ...range })}
              onPlay={() => clock.playRange(draft.start, draft.end)}
              onCancel={() => setDraft(null)}
              onSave={(note) =>
                addNote.mutate(
                  { start: draft.start, end: draft.end, ...note },
                  {
                    onSuccess: (out) => {
                      setChosen({ kind: "point", id: out.point.id })
                      setDraft(null)
                      recordAddedNote(out.point.id)
                    },
                  }
                )
              }
            />
          ) : draft?.type === "line" ? (
            <NewLinePanel
              draft={draft}
              duration={duration}
              pending={subtitleEdits.add.isPending}
              onChange={(range) => setDraft((d) => d && { ...d, ...range })}
              onCancel={() => setDraft(null)}
              onSave={addLine}
            />
          ) : selectedLine ? (
            <LineInspector
              line={selectedLine}
              duration={duration}
              pending={
                subtitleEdits.edit.isPending || subtitleEdits.remove.isPending
              }
              onText={(fr) =>
                subtitleEdits.edit.mutate({ index: selectedLine.index, fr })
              }
              onRange={(range) => moveLine(selectedLine.index, range)}
              onDelete={() => deleteLine(selectedLine)}
              onPlay={() =>
                clock.playRange(selectedLine.start, selectedLine.end)
              }
            />
          ) : (
            <PointInspector
              projectId={project.id}
              point={selected}
              points={points}
              library={library}
              editing={editing}
              onEditingChange={setEditing}
              duration={duration}
              actions={{
                pending:
                  decide.isPending ||
                  setSme.isPending ||
                  moveSound.isPending ||
                  removeSound.isPending,
                decide: (decision, proposal) => {
                  if (!selected) return
                  setChosen({ kind: "point", id: selected.id }) // stay on the decided point: the result is visible right away
                  decide.mutate({ pointId: selected.id, decision, proposal })
                },
                setSme: (change, onSuccess) =>
                  selected &&
                  setSme.mutate(
                    { pointId: selected.id, change },
                    { onSuccess }
                  ),
                playPassage: () =>
                  selected && clock.playRange(selected.start, selected.end),
                select: (id) => select(points.find((p) => p.id === id)),
                move: (range) => selected && movePoint(selected.id, range),
                remove: () =>
                  selected && removeClip({ kind: "point", id: selected.id }),
              }}
            />
          )}
        </aside>
      </div>

      <AddAnalysisDialog
        project={project}
        hasSubtitleLines={lines.length > 0}
        open={analysing}
        onOpenChange={setAnalysing}
      />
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
    ["J  K", "Proposition suivante, précédente"],
    ["Espace", "Lecture, pause"],
    ["A", "Accepter ou placer"],
    ["E", "Réécrire la note"],
    ["R", "Rejeter"],
    ["Suppr", "Supprimer ou rejeter le clip"],
    ["Ctrl  Z", "Annuler"],
    ["Ctrl  Maj  Z", "Rétablir"],
    ["+  -", "Zoom avant, arrière"],
    ["\\", "Tout le film"],
    ["Z", "Zoomer sur le clip"],
    ["N", "Nouveau son ici"],
    ["T", "Nouveau sous-titre ici"],
    ["M", "Nouvelle note culturelle ici"],
    ["Échap", "Abandonner l'ajout en cours"],
    ["L", "Lire le clip en boucle"],
    [",  .", "Image précédente, suivante"],
    ["Maj", "(en glissant) inverse l'aimantation"],
  ]
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label="Raccourcis clavier"
          className="hidden lg:inline-flex"
        >
          <KeyboardIcon />
        </Button>
      </TooltipTrigger>
      <TooltipContent align="end" className="p-3">
        <dl className="grid grid-cols-[auto_1fr] items-center gap-x-3 gap-y-1.5">
          {rows.map(([combo, label]) => (
            <div key={label} className="contents">
              <dt className="flex gap-1">
                {combo.split("  ").map((k) => (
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
