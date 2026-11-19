"use client"

import { CloudIcon, FlaskConicalIcon, HardDriveIcon, UnplugIcon } from "lucide-react"

import { SidebarMenu, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { useSystem } from "@/lib/queries"
import { cn } from "@/lib/utils"

const PROVIDERS: Record<string, string> = { groq: "Groq", fake: "exemples préparés" }
const provider = (id: string) => PROVIDERS[id] ?? id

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
    const cloud = system.data.cloud_allowed && [system.data.providers.asr, system.data.providers.llm].includes("groq")
    Icon = cloud ? CloudIcon : HardDriveIcon
    label = cloud ? "IA hébergée en ligne" : "IA sur ce serveur"
    detail = cloud
      ? `Pour l'analyse, le son du clip et son texte sont envoyés à ${provider(system.data.providers.asr)} (transcription) et ${provider(system.data.providers.llm)} (rédaction).`
      : `Transcription : ${provider(system.data.providers.asr)} · Rédaction : ${provider(system.data.providers.llm)}. Rien ne quitte ce serveur.`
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
