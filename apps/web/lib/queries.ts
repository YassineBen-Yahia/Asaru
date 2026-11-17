"use client"

import { useEffect } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"

import { api, urls, type Decision, type Point, type ProjectOut } from "@/lib/api"
import { isAnalysing } from "@/lib/labels"

export const keys = {
  system: ["system"] as const,
  library: ["library"] as const,
  projects: ["projects"] as const,
  project: (id: string) => ["projects", id] as const,
  points: (id: string) => ["projects", id, "points"] as const,
  subtitles: (id: string) => ["projects", id, "subtitles"] as const,
  export: (id: string) => ["projects", id, "export"] as const,
  passport: (id: string) => ["projects", id, "passport"] as const,
}

export const useSystem = () =>
  useQuery({ queryKey: keys.system, queryFn: api.system, staleTime: 60_000, retry: 1 })

export const useLibrary = () => useQuery({ queryKey: keys.library, queryFn: api.library, staleTime: 60_000 })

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
    const source = new EventSource(urls.events(id))
    source.addEventListener("project", (e) => {
      const snapshot = JSON.parse((e as MessageEvent).data) as ProjectOut
      qc.setQueryData(keys.project(id), snapshot)
    })
    source.addEventListener("done", () => {
      source.close()
      qc.invalidateQueries({ queryKey: keys.project(id) })
      qc.invalidateQueries({ queryKey: keys.projects })
    })
    source.addEventListener("deleted", () => source.close())
    // EventSource reconnects by itself on network errors; nothing to do in onerror.
    return () => source.close()
  }, [id, live, qc])
}

/** The updated point comes back with its `linked_to` already updated; created points are appended. */
function replacePoint(points: Point[] | undefined, updated: Point, created: Point[] = []) {
  if (!points) return points
  const next = points.map((p) => (p.id === updated.id ? updated : p))
  for (const c of created) if (!next.some((p) => p.id === c.id)) next.push(c)
  return next
}

export function useDecide(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { pointId: string; decision: Decision; proposal?: Record<string, unknown> }) =>
      api.decide(projectId, v.pointId, v.decision, v.proposal),
    onSuccess: (out) => {
      qc.setQueryData<Point[]>(keys.points(projectId), (old) => replacePoint(old, out.point))
      qc.setQueryData(keys.project(projectId), out.project)
      qc.invalidateQueries({ queryKey: keys.projects })
      qc.invalidateQueries({ queryKey: keys.export(projectId) })
    },
    onError: (e) => toast.error(e.message),
  })
}

/** Explicit request: a placed sound only gets a linked Sens point when the user asks for one. */
export function useAddCulturalNote(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (pointId: string) => api.addCulturalNote(projectId, pointId),
    onSuccess: (out) => {
      qc.setQueryData<Point[]>(keys.points(projectId), (old) => replacePoint(old, out.son, [out.note]))
      qc.setQueryData(keys.project(projectId), out.project)
      qc.invalidateQueries({ queryKey: keys.projects })
      qc.invalidateQueries({ queryKey: keys.export(projectId) })
      toast("Note culturelle ajoutée : elle est à décider.")
    },
    onError: (e) => toast.error(e.message),
  })
}

export function useSetSme(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: { pointId: string; active: boolean }) => api.setSme(projectId, v.pointId, v.active),
    onSuccess: (point) => {
      qc.setQueryData<Point[]>(keys.points(projectId), (old) => replacePoint(old, point))
      qc.invalidateQueries({ queryKey: keys.project(projectId) })
      qc.invalidateQueries({ queryKey: keys.export(projectId) })
    },
    onError: (e) => toast.error(e.message),
  })
}

export function useApproveAll(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.approveAll(projectId),
    onSuccess: (out) => {
      qc.setQueryData(keys.project(projectId), out.project)
      qc.invalidateQueries({ queryKey: keys.points(projectId) })
      qc.invalidateQueries({ queryKey: keys.projects })
      toast.success(`${out.decisions} points acceptés en bloc. Le passeport le signalera.`)
    },
    onError: (e) => toast.error(e.message),
  })
}

export function useRunExport(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.runExport(projectId),
    onSuccess: (out) => {
      qc.setQueryData(keys.export(projectId), out)
      qc.invalidateQueries({ queryKey: keys.project(projectId) })
      qc.invalidateQueries({ queryKey: keys.passport(projectId) })
      qc.invalidateQueries({ queryKey: keys.projects })
      toast.success("Kit de voyage exporté.")
    },
    onError: (e) => toast.error(e.message),
  })
}

export function useRetryAnalysis(projectId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.retryAnalysis(projectId),
    // The new status ("cree") switches the page back to live progress and reopens the SSE stream.
    onSuccess: (out) => qc.setQueryData(keys.project(projectId), out),
    onError: (e) => toast.error(e.message),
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
