"use client"

import { CloudIcon, FlaskConicalIcon, HardDriveIcon, UnplugIcon } from "lucide-react"

import { SidebarMenu, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { useSystem } from "@/lib/queries"
import { cn } from "@/lib/utils"

/** Where the models run, stated plainly: transparency is part of the product. */
export function SystemStatus() {
  const system = useSystem()

  let Icon = HardDriveIcon
  let label = "Connexion…"
  let detail = "Connexion au serveur Asaru."
  let tone = "text-muted-foreground"

  if (system.isError) {
    Icon = UnplugIcon
    label = "Serveur injoignable"
    detail = "Lancez le serveur Asaru (apps/api), puis cliquez pour réessayer."
    tone = "text-destructive"
  } else if (system.data?.fake_mode) {
    Icon = FlaskConicalIcon
    label = "Mode simulé"
    detail = "Les réponses de transcription et du modèle de langue sont figées : aucun modèle n'est appelé."
    tone = "text-sens"
  } else if (system.data) {
    const cloud = system.data.cloud_allowed && [system.data.providers.asr, system.data.providers.llm].includes("groq")
    Icon = cloud ? CloudIcon : HardDriveIcon
    label = cloud ? "Modèles dans le cloud" : "Modèles en local"
    detail = `Transcription : ${system.data.providers.asr} · Langage : ${system.data.providers.llm}`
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
