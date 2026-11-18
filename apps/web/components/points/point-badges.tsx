import { AudioLinesIcon, BookOpenTextIcon, CircleCheckIcon, CircleDashedIcon, CircleXIcon, PenLineIcon } from "lucide-react"

import type { PointStatus, PointType } from "@/lib/api"
import { POINT_ORIGIN_LABELS, POINT_STATUS_LABELS, POINT_TYPE_LABELS } from "@/lib/labels"
import type { PointOrigin } from "@/lib/points"
import { cn } from "@/lib/utils"

export const TYPE_ICON = { son: AudioLinesIcon, sens: BookOpenTextIcon } as const

const TYPE_STYLE: Record<PointType, string> = {
  son: "bg-son-soft text-son",
  sens: "bg-sens-soft text-sens",
}

export function PointTypeTag({ type, className }: { type: PointType; className?: string }) {
  const Icon = TYPE_ICON[type]
  return (
    <span
      className={cn(
        "inline-flex h-5 items-center gap-1 rounded-md px-1.5 text-xs font-semibold",
        TYPE_STYLE[type],
        className
      )}
    >
      <Icon className="size-3" aria-hidden />
      {POINT_TYPE_LABELS[type]}
    </span>
  )
}

/** Who is behind a point: the AI, or the user. Text only, so nothing relies on colour. */
export function PointOriginTag({ origin, className }: { origin: PointOrigin; className?: string }) {
  return (
    <span className={cn("text-xs", origin === "ia" ? "text-muted-foreground" : "font-medium text-foreground", className)}>
      {POINT_ORIGIN_LABELS[origin]}
    </span>
  )
}

const STATUS_ICON = {
  a_valider: { icon: CircleDashedIcon, className: "text-muted-foreground" },
  approuve: { icon: CircleCheckIcon, className: "text-primary" },
  reecrit: { icon: PenLineIcon, className: "text-primary" },
  rejete: { icon: CircleXIcon, className: "text-muted-foreground" },
} as const

export function PointStatusIcon({ status, className }: { status: PointStatus; className?: string }) {
  const { icon: Icon, className: tone } = STATUS_ICON[status]
  return <Icon role="img" aria-label={POINT_STATUS_LABELS[status]} className={cn("size-4 shrink-0", tone, className)} />
}

export function PointStatusLabel({ status }: { status: PointStatus }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-sm">
      <PointStatusIcon status={status} />
      {POINT_STATUS_LABELS[status]}
    </span>
  )
}
