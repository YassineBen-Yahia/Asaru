"use client"

import { useEffect, useRef } from "react"
import { ListFilterIcon } from "lucide-react"

import { PointOriginTag, PointStatusIcon, TYPE_ICON } from "@/components/points/point-badges"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import type { LibrarySound, Point, PointType } from "@/lib/api"
import { scriptProps, timecode } from "@/lib/format"
import { pointOrigin, pointSubtitle, pointTitle, type StatusFilter, type TypeFilter } from "@/lib/points"
import { cn } from "@/lib/utils"

const TYPE_TEXT: Record<PointType, string> = { son: "text-son", sens: "text-sens" }

export function PointsList({
  points,
  total,
  library,
  selectedId,
  onSelect,
  typeFilter,
  statusFilter,
  onTypeFilter,
  onStatusFilter,
  availableTypes,
}: {
  points: Point[]
  total: number
  library: Record<string, LibrarySound>
  selectedId: string | null
  onSelect: (p: Point) => void
  typeFilter: TypeFilter
  statusFilter: StatusFilter
  onTypeFilter: (f: TypeFilter) => void
  onStatusFilter: (f: StatusFilter) => void
  availableTypes: PointType[]
}) {
  const list = useRef<HTMLDivElement>(null)

  // keep the selected point in view when it changes from the keyboard or the timeline
  useEffect(() => {
    list.current?.querySelector(`[data-id="${selectedId}"]`)?.scrollIntoView({ block: "nearest" })
  }, [selectedId])

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-col gap-2 border-b p-3">
        {availableTypes.length > 1 && (
          <ToggleGroup
            type="single"
            size="sm"
            variant="outline"
            spacing={0}
            value={typeFilter}
            onValueChange={(v) => v && onTypeFilter(v as TypeFilter)}
            aria-label="Filtrer par type"
            className="w-full *:flex-1"
          >
            <ToggleGroupItem value="tous">Tous</ToggleGroupItem>
            <ToggleGroupItem value="son">Son</ToggleGroupItem>
            <ToggleGroupItem value="sens">Sens</ToggleGroupItem>
          </ToggleGroup>
        )}
        <ToggleGroup
          type="single"
          size="sm"
          variant="outline"
          spacing={0}
          value={statusFilter}
          onValueChange={(v) => v && onStatusFilter(v as StatusFilter)}
          aria-label="Filtrer par statut"
          className="w-full *:flex-1"
        >
          <ToggleGroupItem value="tous">Tous</ToggleGroupItem>
          <ToggleGroupItem value="a_traiter">À traiter</ToggleGroupItem>
          <ToggleGroupItem value="traites">Traités</ToggleGroupItem>
          <ToggleGroupItem value="rejetes">Rejetés</ToggleGroupItem>
        </ToggleGroup>
      </div>

      {points.length === 0 ? (
        <Empty className="flex-1 border-0">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <ListFilterIcon />
            </EmptyMedia>
            <EmptyTitle>{total === 0 ? "Aucun point de passage" : "Aucun point pour ce filtre"}</EmptyTitle>
            <EmptyDescription>
              {total === 0
                ? "Aucune suggestion justifiable n'a été trouvée à partir du dialogue, des images ou de l'audio. Relisez le film : la liste n'est jamais exhaustive."
                : "Changez de filtre pour retrouver les autres points."}
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <div
          ref={list}
          role="listbox"
          aria-label="Points de passage"
          className="flex min-h-0 flex-1 flex-col overflow-y-auto p-1.5"
        >
          {points.map((p) => {
            const selected = p.id === selectedId
            const Icon = TYPE_ICON[p.type]
            const title = pointTitle(p)
            const sub = pointSubtitle(p, library)
            return (
              <div
                key={p.id}
                data-id={p.id}
                role="option"
                aria-selected={selected}
                tabIndex={selected ? 0 : -1}
                onClick={() => onSelect(p)}
                className={cn(
                  "group flex cursor-pointer gap-2.5 rounded-md px-2.5 py-2 outline-none",
                  "hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring",
                  selected && "bg-accent",
                  p.status === "rejete" && "opacity-60"
                )}
              >
                <Icon className={cn("mt-0.5 size-4 shrink-0", TYPE_TEXT[p.type])} aria-hidden />
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline gap-2">
                    <span className="truncate text-sm font-medium" {...scriptProps(title)}>
                      {title}
                    </span>
                    <span className="tabular ml-auto shrink-0 text-xs text-muted-foreground">
                      {timecode(p.start)}
                    </span>
                  </div>
                  <p className="line-clamp-2 text-xs text-muted-foreground" {...scriptProps(sub)}>
                    {sub}
                  </p>
                  {p.type === "son" && <PointOriginTag origin={pointOrigin(p)} />}
                </div>
                <PointStatusIcon status={p.status} className="mt-0.5" />
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
