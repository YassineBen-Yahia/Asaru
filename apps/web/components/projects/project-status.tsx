import { Badge } from "@/components/ui/badge"
import type { ProjectStatus } from "@/lib/api"
import { PROJECT_STATUS_LABELS } from "@/lib/labels"
import { cn } from "@/lib/utils"

const DOT: Record<ProjectStatus, string> = {
  cree: "bg-primary motion-safe:animate-pulse",
  importe: "border-[1.5px] border-dashed border-muted-foreground",
  en_analyse: "bg-primary motion-safe:animate-pulse",
  analyse: "border-[1.5px] border-muted-foreground",
  valide: "border-[1.5px] border-primary bg-[linear-gradient(90deg,var(--primary)_50%,transparent_50%)]",
  exporte: "bg-primary",
  echec: "bg-destructive",
}

export function ProjectStatusDot({ status, className }: { status: ProjectStatus; className?: string }) {
  return (
    <span
      aria-label={PROJECT_STATUS_LABELS[status]}
      role="img"
      className={cn("inline-block size-2 shrink-0 rounded-full", DOT[status], className)}
    />
  )
}

export function ProjectStatusBadge({ status }: { status: ProjectStatus }) {
  return (
    <Badge variant="outline" className="gap-1.5 font-normal">
      <ProjectStatusDot status={status} />
      {PROJECT_STATUS_LABELS[status]}
    </Badge>
  )
}
