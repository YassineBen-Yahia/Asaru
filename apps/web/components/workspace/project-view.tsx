"use client"

import Link from "next/link"
import { useEffect } from "react"
import { FileQuestionIcon, RotateCwIcon } from "lucide-react"

import { PageHeader } from "@/components/app-shell/page-header"
import { AnalysisView } from "@/components/workspace/analysis-view"
import { Workspace } from "@/components/workspace/workspace"
import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import { ApiError } from "@/lib/api"
import { isAnalysing } from "@/lib/labels"
import { useProject, useProjectEvents } from "@/lib/queries"

export function ProjectView({ id }: { id: string }) {
  const query = useProject(id)
  const project = query.data?.project
  useProjectEvents(id, project?.status)

  useEffect(() => {
    if (project) document.title = `${project.title || project.source_video} · Asaru`
  }, [project])

  if (query.isPending) {
    return (
      <>
        <PageHeader crumbs={[{ label: "Projets", href: "/projets" }, { label: "Chargement…" }]} />
        <div className="grid flex-1 grid-cols-[20rem_1fr_22rem] gap-px bg-border">
          <Skeleton className="rounded-none" />
          <Skeleton className="rounded-none" />
          <Skeleton className="rounded-none" />
        </div>
      </>
    )
  }

  if (query.isError) {
    const missing = query.error instanceof ApiError && query.error.status === 404
    return (
      <>
        <PageHeader crumbs={[{ label: "Projets", href: "/projets" }, { label: missing ? "Introuvable" : "Erreur" }]} />
        {missing ? (
          <Empty className="flex-1">
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <FileQuestionIcon />
              </EmptyMedia>
              <EmptyTitle>Ce projet n&apos;existe pas</EmptyTitle>
              <EmptyDescription>Il a peut-être été supprimé. Retrouvez vos projets dans la liste.</EmptyDescription>
            </EmptyHeader>
            <EmptyContent>
              <Button asChild variant="outline">
                <Link href="/projets">Voir les projets</Link>
              </Button>
            </EmptyContent>
          </Empty>
        ) : (
          <div className="mx-auto w-full max-w-xl p-6">
            <Alert variant="destructive">
              <AlertTitle>Impossible de charger le projet</AlertTitle>
              <AlertDescription>{query.error.message}</AlertDescription>
              <AlertAction>
                <Button size="sm" variant="outline" onClick={() => query.refetch()}>
                  <RotateCwIcon data-icon="inline-start" />
                  Réessayer
                </Button>
              </AlertAction>
            </Alert>
          </div>
        )}
      </>
    )
  }

  const { stats } = query.data
  if (isAnalysing(query.data.project.status) || query.data.project.status === "echec") {
    return <AnalysisView project={query.data.project} stats={stats} />
  }
  return <Workspace data={query.data} />
}
