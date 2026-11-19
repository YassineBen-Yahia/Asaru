"use client"

import { useEffect } from "react"
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useRouter } from "next/navigation"
import { toast } from "sonner"

import {
  api,
  ApiError,
  urls,
  type Decision,
  type EmbargoIn,
  type LibrarySound,
  type ManualNoteIn,
  type ManualSoundIn,
  type Me,
  type ModuleId,
  type NoteRequest,
  type Point,
  type PointsChangeOut,
  type ProjectOut,
  type SubtitleLine,
  type SubtitleRestore,
} from "@/lib/api"
import { isAnalysing } from "@/lib/labels"

export const keys = {
  system: ["system"] as const,
  me: ["me"] as const,
  packs: ["packs"] as const,
  ledger: ["ledger"] as const,
  gains: ["gains"] as const,
  library: ["library"] as const,
  sound: (id: string) => ["library", id] as const,
  projects: ["projects"] as const,
  project: (id: string) => ["projects", id] as const,
  points: (id: string) => ["projects", id, "points"] as const,
  subtitles: (id: string) => ["projects", id, "subtitles"] as const,
  waveform: (id: string) => ["projects", id, "waveform"] as const,
  export: (id: string) => ["projects", id, "export"] as const,
  exportQuote: (id: string) => ["projects", id, "export-quote"] as const,
  licences: (id: string) => ["projects", id, "licences"] as const,
  passport: (id: string) => ["projects", id, "passport"] as const,
  registry: (q: string, page: number) => ["registry", q, page] as const,
  registryEntry: (id: string) => ["registry", id] as const,
  myRegistry: ["my-registry"] as const,
  adminReports: ["admin-reports"] as const,
}

export const useSystem = () =>
  useQuery({ queryKey: keys.system, queryFn: api.system, staleTime: 60_000, retry: 1 })

/** The signed-in account with its balances; a 401 here sends the user to the sign-in page (providers.tsx). */
export const useMe = () => useQuery({ queryKey: keys.me, queryFn: api.me, staleTime: 30_000 })

/**
 * The account if a session exists, else `null`: for public pages, which must never send a visitor to the sign-in
 * page. The 401 is caught inside the query function, so the global 401 handler never sees it.
 */
export const useOptionalMe = () =>
  useQuery({
    queryKey: ["me", "optional"] as const,
    queryFn: async (): Promise<Me | null> => {
      try {
        return await api.me()
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null
        throw error
      }
    },
    staleTime: 30_000,
    retry: false,
  })

/** Only follow a `suite` parameter that stays on this site. */
export function safeNext(suite: string | null | undefined): string {
  return suite && suite.startsWith("/") && !suite.startsWith("//") ? suite : "/projets"
}

function useSessionMutation<V>(call: (input: V) => Promise<Me>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: call,
    onSuccess: (me) => {
      qc.clear() // another account's data never lingers in the cache
      qc.setQueryData(keys.me, me)
    },
  })
}

export const useLogin = () => useSessionMutation(api.login)
export const useRegister = () => useSessionMutation(api.register)

/** Pseudonym change: the account menu and every page read it from the `me` query. */
export function useUpdateProfile() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (pseudonyme: string) => api.updateProfile(pseudonyme),
    onSuccess: (me) => {
      qc.setQueryData(keys.me, me)
      // Sounds the account published carry its pseudonym.
      qc.invalidateQueries({ queryKey: keys.library })
      toast.success("Pseudonyme modifié.")
    },
  })
}

export function useChangePassword() {
  return useMutation({
    mutationFn: api.changePassword,
    onSuccess: () => toast.success("Mot de passe modifié. Vos autres appareils sont déconnectés."),
  })
}

export function useLogout() {
  const qc = useQueryClient()
  const router = useRouter()
  return useMutation({
    mutationFn: api.logout,
    onSettled: () => {
      qc.clear()
      router.replace("/connexion")
    },
  })
}

/** What an analysis would cost: asked as soon as the clip's length and the chosen modules are known. */
export const useAnalysisQuote = (durationS: number | null, modules: ModuleId[]) =>
  useQuery({
    queryKey: ["analysis-quote", durationS, [...modules].sort()] as const,
    queryFn: () => api.analysisQuote(durationS as number, modules),
    enabled: durationS !== null && modules.length > 0,
    staleTime: 0,
  })

export const usePacks = () => useQuery({ queryKey: keys.packs, queryFn: api.packs, staleTime: 60_000 })

export const useLedger = () => useQuery({ queryKey: keys.ledger, queryFn: api.history })

export const useGains = () => useQuery({ queryKey: keys.gains, queryFn: api.gains })

/** Buying a pack credits the account. */
export function useBuyPack() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (packId: string) => api.buyPack(packId),
    onSuccess: (me) => {
      qc.setQueryData(keys.me, me)
      qc.invalidateQueries({ queryKey: keys.ledger })
      toast.success("Crédits ajoutés.")
    },
    onError: (e) => toast.error(e.message),
  })
}

export function useWithdrawGains() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (credits: number) => api.withdrawGains(credits),
    onSuccess: (gains) => {
      qc.setQueryData(keys.gains, gains)
      qc.invalidateQueries({ queryKey: keys.me })
      qc.invalidateQueries({ queryKey: keys.ledger })
      toast.success("Retrait enregistré.")
    },
    onError: (e) => toast.error(e.message),
  })
}

export const useLibrary = () => useQuery({ queryKey: keys.library, queryFn: api.library, staleTime: 60_000 })

export const useSound = (id: string) => useQuery({ queryKey: keys.sound(id), queryFn: () => api.sound(id) })

/** Asks the glossary or the AI for a cultural note on a sound being published. Nothing is saved. */
export const useSuggestNote = () => useMutation({ mutationFn: (req: NoteRequest) => api.suggestNote(req) })

function useLibraryAction(action: (id: string) => Promise<LibrarySound>, done: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: action,
    onSuccess: (sound) => {
      qc.setQueryData(keys.sound(sound.id), sound)
      qc.invalidateQueries({ queryKey: keys.library, exact: true })
      toast.success(done)
    },
    onError: (e) => toast.error(e.message),
  })
}

/** The creator changes the price of their sound; licences already sold keep theirs. */
export function useSetSoundPrice() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { id: string; prix: number }) => api.setSoundPrice(v.id, v.prix),
    onSuccess: (sound) => {
      qc.setQueryData(keys.sound(sound.id), sound)
      qc.invalidateQueries({ queryKey: keys.library, exact: true })
      toast.success("Prix modifié. Les licences déjà vendues ne changent pas.")
    },
    onError: (e) => toast.error(e.message),
  })
}

export const useWithdrawSound = () => useLibraryAction(api.withdrawSound, "Son retiré de la bibliothèque.")

export const useWithdrawConsent = () => useLibraryAction(api.withdrawConsent, "Consentement à l'entraînement retiré.")

export const useProjects = () => useQuery({ queryKey: keys.projects, queryFn: api.projects })

export const useProject = (id: string) => useQuery({ queryKey: keys.project(id), queryFn: () => api.project(id) })

export const usePoints = (id: string, enabled = true) =>
  useQuery({ queryKey: keys.points(id), queryFn: () => api.points(id), enabled })

export const useSubtitles = (id: string, enabled = true) =>
  useQuery({ queryKey: keys.subtitles(id), queryFn: () => api.subtitles(id), enabled })

export const useExport = (id: string, enabled = true) =>
  useQuery({ queryKey: keys.export(id), queryFn: () => api.export(id), retry: false, enabled })

export const usePassport = (id: string, enabled = true) =>
  useQuery({ queryKey: keys.passport(id), queryFn: () => api.passport(id), retry: false, enabled })

/** Follows a running analysis over SSE and keeps the project cache live; refreshes data when it ends. */
export function useProjectEvents(id: string, status: ProjectOut["project"]["status"] | undefined) {
  const qc = useQueryClient()
  const live = status !== undefined && isAnalysing(status)

  useEffect(() => {
    if (!live) return
    const source = new EventSource(urls.events(id), { withCredentials: true })
    source.addEventListener("project", (e) => {
      const snapshot = JSON.parse((e as MessageEvent).data) as ProjectOut
      qc.setQueryData(keys.project(id), snapshot)
    })
    source.addEventListener("done", () => {
      source.close()
      qc.invalidateQueries({ queryKey: keys.project(id) })
      qc.invalidateQueries({ queryKey: keys.projects })
      // An analysis added later brings points (and subtitles) next to the ones already shown.
      qc.invalidateQueries({ queryKey: keys.points(id) })
      qc.invalidateQueries({ queryKey: keys.subtitles(id) })
    })
    source.addEventListener("deleted", () => source.close())
    // EventSource reconnects by itself on network errors; nothing to do in onerror.
    return () => source.close()
  }, [id, live, qc])
}

/** The updated point comes back with its `linked_to` already updated; created points are appended,
 * removed ones dropped. */
function replacePoint(points: Point[] | undefined, updated: Point, created: Point[] = [], removed: string[] = []) {
  if (!points) return points
  const next = points.filter((p) => !removed.includes(p.id)).map((p) => (p.id === updated.id ? updated : p))
  for (const c of created) if (!next.some((p) => p.id === c.id)) next.push(c)
  return next
}

export function useDecide(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { pointId: string; decision: Decision; proposal?: Record<string, unknown> }) =>
      api.decide(projectId, v.pointId, v.decision, v.proposal),
    onSuccess: (out) => {
      qc.setQueryData<Point[]>(keys.points(projectId), (old) =>
        replacePoint(old, out.point, out.created, out.removed)
      )
      qc.setQueryData(keys.project(projectId), out.project)
      qc.invalidateQueries({ queryKey: keys.projects })
      qc.invalidateQueries({ queryKey: keys.export(projectId) })
      if (out.removed.length) toast("La note culturelle jointe à ce son a été retirée.")
      if (out.created.length) {
        toast("Ce son est accompagné d'une note culturelle : elle a été ajoutée, à vous de la garder ou non.")
      }
    },
    onError: (e) => toast.error(e.message),
  })
}

/** Keeps the caches in step after a manual sound was added, moved or deleted. */
function useSoundEdit(projectId: string) {
  const qc = useQueryClient()
  return (project: ProjectOut) => {
    qc.setQueryData(keys.project(projectId), project)
    qc.invalidateQueries({ queryKey: keys.projects })
    qc.invalidateQueries({ queryKey: keys.export(projectId) })
    qc.invalidateQueries({ queryKey: keys.exportQuote(projectId) })
  }
}

/** Adds a sound by hand, already placed (the click is the decision); its cultural note, if any, comes with it. */
export function useAddSound(projectId: string) {
  const qc = useQueryClient()
  const refresh = useSoundEdit(projectId)
  return useMutation({
    mutationFn: (body: ManualSoundIn) => api.addSound(projectId, body),
    onSuccess: (out) => {
      qc.setQueryData<Point[]>(keys.points(projectId), (old) =>
        old ? replacePoint([...old, out.point], out.point, out.created, out.removed) : old
      )
      refresh(out.project)
      if (out.created.length) {
        toast("Ce son est accompagné d'une note culturelle : elle a été ajoutée, à vous de la garder ou non.")
      }
    },
    onError: (e) => toast.error(e.message),
  })
}

/** Adds a cultural note by hand, already placed (the click is the decision). */
export function useAddNote(projectId: string) {
  const qc = useQueryClient()
  const refresh = useSoundEdit(projectId)
  return useMutation({
    mutationFn: (body: ManualNoteIn) => api.addNote(projectId, body),
    onSuccess: (out) => {
      qc.setQueryData<Point[]>(keys.points(projectId), (old) => (old ? [...old, out.point] : old))
      refresh(out.project)
    },
    onError: (e) => toast.error(e.message),
  })
}

function applyChange(old: Point[] | undefined, out: PointsChangeOut) {
  if (!old) return old
  const next = old.filter((p) => !out.removed.includes(p.id))
  return next.map((p) => out.points.find((c) => c.id === p.id) ?? p)
}

/**
 * Moves or trims a sound or a cultural note (the AI's as well as the user's). The new range shows at once, with
 * the notes that follow the sound, and goes back if the API refuses.
 */
export function useMoveSound(projectId: string) {
  const qc = useQueryClient()
  const refresh = useSoundEdit(projectId)
  return useMutation({
    mutationFn: (v: { pointId: string; start: number; end: number }) =>
      api.moveSound(projectId, v.pointId, { start: v.start, end: v.end }),
    onMutate: async (v) => {
      await qc.cancelQueries({ queryKey: keys.points(projectId) })
      const previous = qc.getQueryData<Point[]>(keys.points(projectId))
      qc.setQueryData<Point[]>(keys.points(projectId), (old) => {
        const target = old?.find((p) => p.id === v.pointId)
        if (!old || !target) return old
        const follow = new Set([v.pointId, ...target.linked_to])
        return old.map((p) => (follow.has(p.id) ? { ...p, start: v.start, end: v.end } : p))
      })
      return { previous }
    },
    onSuccess: (out) => {
      qc.setQueryData<Point[]>(keys.points(projectId), (old) => applyChange(old, out))
      refresh(out.project)
    },
    onError: (e, _v, context) => {
      if (context?.previous) qc.setQueryData(keys.points(projectId), context.previous)
      toast.error(e.message)
    },
  })
}

/** Deletes a manual sound and the cultural note that came with it. */
export function useRemoveSound(projectId: string) {
  const qc = useQueryClient()
  const refresh = useSoundEdit(projectId)
  return useMutation({
    mutationFn: (pointId: string) => api.removeSound(projectId, pointId),
    onSuccess: (out) => {
      qc.setQueryData<Point[]>(keys.points(projectId), (old) => applyChange(old, out))
      refresh(out.project)
    },
    onError: (e) => toast.error(e.message),
  })
}

export function useSetSme(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { pointId: string; change: { active?: boolean; texte?: string } }) =>
      api.setSme(projectId, v.pointId, v.change),
    onSuccess: (point) => {
      qc.setQueryData<Point[]>(keys.points(projectId), (old) => replacePoint(old, point))
      qc.invalidateQueries({ queryKey: keys.project(projectId) })
      qc.invalidateQueries({ queryKey: keys.export(projectId) })
    },
    onError: (e) => toast.error(e.message),
  })
}

type SubtitleList = { lines: SubtitleLine[] }
type SubtitleChange = { index: number; fr?: string; start?: number; end?: number }

/** Edits of the subtitle lines (text, add, delete): every answer is the whole new list, which replaces the cache. */
export function useSubtitleEdits(projectId: string) {
  const qc = useQueryClient()
  const shared = {
    onSuccess: (out: { lines: SubtitleLine[] }) => {
      qc.setQueryData(keys.subtitles(projectId), out)
      qc.invalidateQueries({ queryKey: keys.project(projectId) })
      qc.invalidateQueries({ queryKey: keys.export(projectId) })
    },
    onError: (e: Error) => toast.error(e.message),
  }
  return {
    edit: useMutation<{ lines: SubtitleLine[] }, Error, SubtitleChange, { previous?: SubtitleList }>({
      mutationFn: ({ index, ...change }) => api.editSubtitle(projectId, index, change),
      // A move or a trim shows at once and goes back if the API refuses it (a text edit waits for the answer).
      onMutate: async (v) => {
        if (v.start === undefined || v.end === undefined) return {}
        await qc.cancelQueries({ queryKey: keys.subtitles(projectId) })
        const previous = qc.getQueryData<SubtitleList>(keys.subtitles(projectId))
        qc.setQueryData<SubtitleList>(keys.subtitles(projectId), (old) =>
          old
            ? { ...old, lines: old.lines.map((ln) => (ln.index === v.index ? { ...ln, start: v.start!, end: v.end! } : ln)) }
            : old
        )
        return { previous }
      },
      onSuccess: shared.onSuccess,
      onError: (e, _v, context) => {
        if (context?.previous) qc.setQueryData(keys.subtitles(projectId), context.previous)
        shared.onError(e)
      },
    }),
    add: useMutation({
      mutationFn: (v: { fr: string; start: number; end: number; restaurer?: SubtitleRestore }) =>
        api.addSubtitle(projectId, v),
      ...shared,
    }),
    remove: useMutation({ mutationFn: (index: number) => api.deleteSubtitle(projectId, index), ...shared }),
  }
}

/** What exporting would cost now (fees, sounds still to license), asked when the summary opens. */
export const useExportQuote = (projectId: string, enabled: boolean) =>
  useQuery({
    queryKey: keys.exportQuote(projectId),
    queryFn: () => api.exportQuote(projectId),
    enabled,
    staleTime: 0,
    gcTime: 0,
  })

/** The film's audio peaks for the timeline (null: no audio track). The audio of a project never changes. */
export const useFilmWaveform = (projectId: string) =>
  useQuery({ queryKey: keys.waveform(projectId), queryFn: () => api.waveform(projectId), staleTime: Infinity, retry: 1 })

/** The sounds whose licence the project holds (bought in the editor or at export): they play without the tag. */
export const useProjectLicences = (projectId: string) =>
  useQuery({ queryKey: keys.licences(projectId), queryFn: () => api.licences(projectId), staleTime: 30_000 })

/** Buys a sound's licence for the project, to hear it without the tag; the export never charges it again. */
export function useBuyLicence(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (soundId: string) => api.buyLicence(projectId, soundId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: keys.licences(projectId) })
      qc.invalidateQueries({ queryKey: keys.exportQuote(projectId) })
      qc.invalidateQueries({ queryKey: keys.me })
      qc.invalidateQueries({ queryKey: keys.ledger })
      qc.invalidateQueries({ queryKey: keys.library, exact: true })
      toast.success("Licence achetée : le son s'écoute maintenant sans marque sonore.")
    },
    onError: (e) => toast.error(e.message),
  })
}

export function useRunExport(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    // `total` is the one the user confirmed: the API answers 409 (with the new quote) if a price moved.
    // `embargo` (motif, intended date, conditions) is only sent at the first export, to seal the identity.
    mutationFn: ({ total, embargo }: { total: number; embargo?: EmbargoIn }) =>
      api.runExport(projectId, total, embargo),
    onSuccess: (out) => {
      qc.setQueryData(keys.export(projectId), out)
      qc.invalidateQueries({ queryKey: keys.me })
      qc.invalidateQueries({ queryKey: keys.ledger })
      qc.invalidateQueries({ queryKey: keys.project(projectId) })
      // The export licensed the sounds it placed: the editor must now play them without the tag.
      qc.invalidateQueries({ queryKey: keys.licences(projectId) })
      qc.invalidateQueries({ queryKey: keys.passport(projectId) })
      qc.invalidateQueries({ queryKey: keys.projects })
      qc.invalidateQueries({ queryKey: keys.myRegistry })
      toast.success("Kit de voyage exporté.")
    },
    // Errors are shown in the summary dialog itself (402, 409), next to the numbers they are about.
    onError: () => qc.invalidateQueries({ queryKey: keys.exportQuote(projectId) }),
  })
}

/** Relaunches a failed analysis, or (with `modules`) adds analyses to a project that holds work. */
export function useRetryAnalysis(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    // `cost` is the one shown on the button: the API answers 409 if it changed.
    mutationFn: (v: { cost: number; modules?: ModuleId[] }) => api.analyse(projectId, v.cost, v.modules),
    // The new status ("cree") switches the page back to live progress and reopens the SSE stream.
    onSuccess: (out) => {
      qc.setQueryData(keys.project(projectId), out)
      qc.invalidateQueries({ queryKey: keys.me })
      qc.invalidateQueries({ queryKey: keys.ledger })
    },
    onError: (e) => {
      qc.invalidateQueries({ queryKey: ["analysis-quote"] })
      toast.error(e.message)
    },
  })
}

export function useDeleteProject() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.deleteProject(id),
    onSuccess: (_, id) => {
      qc.setQueryData<ProjectOut[]>(keys.projects, (old) => old?.filter((p) => p.project.id !== id))
      qc.removeQueries({ queryKey: keys.project(id) })
      toast.success("Projet supprimé.")
    },
    onError: (e) => toast.error(e.message),
  })
}

/** The public registry, searched by title, filmmaker or sound creator. Needs no session. */
export const useRegistry = (q: string, page: number) =>
  useQuery({
    queryKey: keys.registry(q, page),
    queryFn: () => api.registry(q, page),
    placeholderData: keepPreviousData,
  })

export const useRegistryEntry = (id: string) =>
  useQuery({ queryKey: keys.registryEntry(id), queryFn: () => api.registryEntry(id) })

/** Anyone can report that a sealed film was made public (no session). It changes nothing until an admin decides. */
export const useReportEntry = () =>
  useMutation({
    mutationFn: api.reportEntry,
    onSuccess: () => toast.success("Signalement envoyé. Un·e administrateur·rice va le vérifier."),
  })

/** The signed-in account's registry entries: what is sealed, until when, and what can be done now. */
export const useMyRegistryEntries = () =>
  useQuery({ queryKey: keys.myRegistry, queryFn: api.myRegistryEntries, staleTime: 30_000 })

/** Reveal now, renew, declare « not made public », or move the intended date of one of the account's entries. */
export function useRegistryAction() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { id: string; action: "lever" | "renouveler" | "declarer" | "date-prevue"; datePrevue?: string }) =>
      api.registryAction(v.id, v.action, v.datePrevue),
    onSuccess: (_, v) => {
      qc.invalidateQueries({ queryKey: keys.myRegistry })
      qc.invalidateQueries({ queryKey: ["registry"] })
      qc.invalidateQueries({ queryKey: ["projects"] })
      toast.success(
        {
          lever: "L'identité du film est maintenant publique.",
          renouveler: "Embargo renouvelé.",
          declarer: "Déclaration enregistrée : l'entrée reste scellée pour une période.",
          "date-prevue": "Date de sortie prévue modifiée.",
        }[v.action]
      )
    },
    onError: (e) => toast.error(e.message),
  })
}

/** Registry reports waiting for an admin (403 for anyone else). */
export const useAdminReports = (enabled: boolean) =>
  useQuery({ queryKey: keys.adminReports, queryFn: api.adminReports, enabled, retry: false })

export function useReportDecision() {
  const qc = useQueryClient()
  const done = () => {
    qc.invalidateQueries({ queryKey: keys.adminReports })
    qc.invalidateQueries({ queryKey: ["registry"] })
  }
  return {
    confirm: useMutation({
      mutationFn: (v: { id: number; publicId: string; publicDepuis: string }) =>
        api.confirmReport(v.id, v.publicId, v.publicDepuis),
      onSuccess: () => {
        done()
        toast.success("Signalement confirmé : l'entrée est révélée et révoquée.")
      },
      onError: (e) => toast.error(e.message),
    }),
    dismiss: useMutation({
      mutationFn: (id: number) => api.dismissReport(id),
      onSuccess: () => {
        done()
        toast.success("Signalement classé.")
      },
      onError: (e) => toast.error(e.message),
    }),
  }
}
