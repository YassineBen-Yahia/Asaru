"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useState } from "react"
import { EllipsisIcon, PlusIcon, RotateCwIcon, Trash2Icon } from "lucide-react"

import { LogoMark } from "@/components/brand/logo"
import { PageHeader } from "@/components/app-shell/page-header"
import { DeleteProjectDialog } from "@/components/projects/delete-project-dialog"
import { ProjectStatusBadge } from "@/components/projects/project-status"
import { EmbargoBanner } from "@/components/registry/my-entries"
import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Progress } from "@/components/ui/progress"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import type { ProjectOut } from "@/lib/api"
import { date, duration } from "@/lib/format"
import { isAnalysing } from "@/lib/labels"
import { useProjects } from "@/lib/queries"

export function ProjectsView() {
  const projects = useProjects()

  return (
    <>
      <PageHeader crumbs={[{ label: "Projets" }]}>
        {projects.data && projects.data.length > 0 && (
          <Button asChild size="sm">
            <Link href="/projets/nouveau">
              <PlusIcon data-icon="inline-start" />
              Nouveau projet
            </Link>
          </Button>
        )}
      </PageHeader>

      <div className="flex-1 overflow-y-auto">
        <EmbargoBanner />
        {projects.isPending && <ProjectsSkeleton />}
        {projects.isError && (
          <div className="mx-auto max-w-xl p-6">
            <Alert variant="destructive">
              <AlertTitle>Vos projets n&apos;ont pas pu être chargés</AlertTitle>
              <AlertDescription>{projects.error.message}</AlertDescription>
              <AlertAction>
                <Button size="sm" variant="outline" onClick={() => projects.refetch()}>
                  <RotateCwIcon data-icon="inline-start" />
                  Réessayer
                </Button>
              </AlertAction>
            </Alert>
          </div>
        )}
        {projects.data?.length === 0 && <NoProjects />}
        {projects.data && projects.data.length > 0 && <ProjectsTable projects={projects.data} />}
      </div>
    </>
  )
}

function NoProjects() {
  return (
    <Empty className="h-full">
      <EmptyHeader>
        <EmptyMedia>
          <LogoMark className="h-10" />
        </EmptyMedia>
        <EmptyTitle>Préparez votre premier film</EmptyTitle>
        <EmptyDescription>
          Importez un clip : Asaru écrit les sous-titres français, repère ce qui risque de se perdre à
          l&apos;étranger et vous laisse décider de tout.
        </EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button asChild>
          <Link href="/projets/nouveau">
            <PlusIcon data-icon="inline-start" />
            Importer un clip
          </Link>
        </Button>
      </EmptyContent>
    </Empty>
  )
}

function ProjectsTable({ projects }: { projects: ProjectOut[] }) {
  const router = useRouter()
  const [toDelete, setToDelete] = useState<ProjectOut["project"] | null>(null)

  return (
    <div className="px-6 py-4">
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead className="w-[40%]">Titre</TableHead>
            <TableHead>Statut</TableHead>
            <TableHead>Décisions</TableHead>
            <TableHead className="text-right">Durée</TableHead>
            <TableHead className="text-right">Créé</TableHead>
            <TableHead className="w-10">
              <span className="sr-only">Actions</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {projects.map(({ project, stats }) => {
            const href = `/projets/${project.id}`
            const done = stats.points_total - (stats.by_status.a_valider ?? 0)
            return (
              <TableRow key={project.id} className="cursor-pointer" onClick={() => router.push(href)}>
                <TableCell className="max-w-0">
                  <Link href={href} className="block truncate font-medium outline-none focus-visible:underline" onClick={(e) => e.stopPropagation()}>
                    {project.title || project.source_video}
                  </Link>
                  <span className="block truncate text-xs text-muted-foreground">{project.source_video}</span>
                </TableCell>
                <TableCell>
                  <ProjectStatusBadge status={project.status} />
                </TableCell>
                <TableCell>
                  {isAnalysing(project.status) || project.status === "echec" ? (
                    <span className="text-muted-foreground">—</span>
                  ) : stats.points_total === 0 ? (
                    <span className="text-muted-foreground">Aucune proposition</span>
                  ) : (
                    <div className="flex items-center gap-3">
                      <Progress
                        value={(done / stats.points_total) * 100}
                        className="h-1 w-20"
                        aria-label="Propositions décidées"
                      />
                      <span className="tabular text-muted-foreground">
                        {done} / {stats.points_total}
                      </span>
                    </div>
                  )}
                </TableCell>
                <TableCell className="tabular text-right text-muted-foreground">{duration(project.duration_s)}</TableCell>
                <TableCell className="text-right text-muted-foreground">{date(project.created_at)}</TableCell>
                <TableCell onClick={(e) => e.stopPropagation()}>
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <Button variant="ghost" size="icon-sm" aria-label={`Actions pour ${project.title}`}>
                        <EllipsisIcon />
                      </Button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      <DropdownMenuGroup>
                        <DropdownMenuItem
                          variant="destructive"
                          disabled={isAnalysing(project.status)}
                          onSelect={() => setToDelete(project)}
                        >
                          <Trash2Icon />
                          Supprimer
                        </DropdownMenuItem>
                      </DropdownMenuGroup>
                    </DropdownMenuContent>
                  </DropdownMenu>
                </TableCell>
              </TableRow>
            )
          })}
        </TableBody>
      </Table>
      {toDelete && (
        <DeleteProjectDialog
          projectId={toDelete.id}
          title={toDelete.title || toDelete.source_video}
          open
          onOpenChange={(open) => !open && setToDelete(null)}
        />
      )}
    </div>
  )
}

function ProjectsSkeleton() {
  return (
    <div className="flex flex-col gap-3 px-6 py-6">
      {Array.from({ length: 4 }, (_, i) => (
        <Skeleton key={i} className="h-11 w-full" />
      ))}
    </div>
  )
}
