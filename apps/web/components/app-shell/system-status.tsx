"use client"

import { CloudIcon, FlaskConicalIcon, HardDriveIcon, UnplugIcon } from "lucide-react"

import { SidebarMenu, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { dataFlow } from "@/lib/privacy"
import { useSystem } from "@/lib/queries"
import { cn } from "@/lib/utils"

/** Where the models run, stated plainly: transparency is part of the product. */
export function SystemStatus() {
  const system = useSystem()

  let Icon = HardDriveIcon
  let label = "Connexion…"
  let detail = "Connexion à Asaru en cours."
  let tone = "text-muted-foreground"

  if (system.isError) {
    Icon = UnplugIcon
    label = "Asaru ne répond pas"
    detail = "Le service est momentanément indisponible. Cliquez pour réessayer."
    tone = "text-destructive"
  } else if (system.data?.fake_mode) {
    Icon = FlaskConicalIcon
    label = "Mode simulé"
    detail = "Démonstration : la transcription et les propositions sont des exemples préparés. Aucune IA n'est appelée."
    tone = "text-sens"
  } else if (system.data) {
    const flow = dataFlow(system.data)
    Icon = flow.cloud ? CloudIcon : HardDriveIcon
    label = flow.label
    detail = flow.text
  }

  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <Tooltip>
          <TooltipTrigger asChild>
            <SidebarMenuButton
              onClick={() => system.isError && system.refetch()}
              aria-label={`${label}. ${detail}`}
              className={cn("cursor-default", system.isError && "cursor-pointer")}
            >
              <Icon className={tone} />
              <span className={tone}>{label}</span>
            </SidebarMenuButton>
          </TooltipTrigger>
          <TooltipContent side="right" className="max-w-64">
            {detail}
          </TooltipContent>
        </Tooltip>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}
