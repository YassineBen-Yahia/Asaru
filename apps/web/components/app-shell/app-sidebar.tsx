"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import {
  ArrowUpRightIcon,
  AudioLinesIcon,
  CoinsIcon,
  FilmIcon,
  FlagIcon,
  LibraryBigIcon,
  PlusIcon,
  TrendingUpIcon,
  UploadIcon,
} from "lucide-react"

import { AccountMenu } from "@/components/app-shell/account-menu"
import { Logo, LogoMark } from "@/components/brand/logo"
import { SystemStatus } from "@/components/app-shell/system-status"
import { ThemeMenu } from "@/components/app-shell/theme-menu"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
} from "@/components/ui/sidebar"
import { ProjectStatusDot } from "@/components/projects/project-status"
import { Skeleton } from "@/components/ui/skeleton"
import { formatCredits } from "@/lib/labels"
import { useMe, useProjects } from "@/lib/queries"

const RECENT_COUNT = 6

export function AppSidebar() {
  const pathname = usePathname()
  const projects = useProjects()
  const me = useMe().data
  const recent = projects.data?.slice(0, RECENT_COUNT) ?? []

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="h-12 justify-center px-4 group-data-[collapsible=icon]:px-2">
        {/* plain link: the menu-button styles would force the logo down to icon size */}
        <Link
          href="/projets"
          aria-label="Asaru, projets"
          className="flex w-fit items-center rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring group-data-[collapsible=icon]:mx-auto"
        >
          <Logo className="h-[18px] group-data-[collapsible=icon]:hidden" />
          <LogoMark className="hidden h-[18px] group-data-[collapsible=icon]:block" />
        </Link>
      </SidebarHeader>

      <SidebarContent>
        <SidebarGroup className="pb-0">
          <SidebarGroupContent>
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton
                  asChild
                  isActive={pathname === "/projets/nouveau"}
                  tooltip="Nouveau projet"
                  className="bg-primary text-primary-foreground hover:bg-primary/85 hover:text-primary-foreground active:bg-primary/85 active:text-primary-foreground data-[active=true]:bg-primary data-[active=true]:text-primary-foreground"
                >
                  <Link href="/projets/nouveau">
                    <PlusIcon />
                    <span>Nouveau projet</span>
                  </Link>
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>

        <SidebarGroup>
          <SidebarGroupLabel>Films</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton asChild isActive={pathname === "/projets"} tooltip="Mes projets">
                  <Link href="/projets">
                    <FilmIcon />
                    <span>Mes projets</span>
                  </Link>
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>

        <SidebarGroup>
          <SidebarGroupLabel>Sons</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton
                  asChild
                  isActive={pathname === "/sons" || (pathname.startsWith("/sons/") && pathname !== "/sons/publier")}
                  tooltip="Bibliothèque sonore"
                >
                  <Link href="/sons">
                    <AudioLinesIcon />
                    <span>Bibliothèque sonore</span>
                  </Link>
                </SidebarMenuButton>
              </SidebarMenuItem>
              <SidebarMenuItem>
                <SidebarMenuButton asChild isActive={pathname === "/sons/publier"} tooltip="Publier un son">
                  <Link href="/sons/publier">
                    <UploadIcon />
                    <span>Publier un son</span>
                  </Link>
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>

        <SidebarGroup>
          <SidebarGroupLabel>Compte</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton
                  asChild
                  isActive={pathname === "/credits"}
                  tooltip={me ? `Crédits : ${formatCredits(me.credits)}` : "Crédits"}
                >
                  <Link href="/credits">
                    <CoinsIcon />
                    <span>Crédits</span>
                    {me && <span className="tabular ml-auto text-xs text-muted-foreground">{me.credits}</span>}
                  </Link>
                </SidebarMenuButton>
              </SidebarMenuItem>
              <SidebarMenuItem>
                <SidebarMenuButton
                  asChild
                  isActive={pathname === "/gains"}
                  tooltip={me ? `Gains : ${formatCredits(me.gains_disponibles)} disponibles` : "Gains"}
                >
                  <Link href="/gains">
                    <TrendingUpIcon />
                    <span>Mes gains</span>
                    {me && me.gains_disponibles + me.gains_en_attente > 0 && (
                      <span className="tabular ml-auto text-xs text-muted-foreground">{me.gains_disponibles}</span>
                    )}
                  </Link>
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>

        {me?.est_admin && (
          <SidebarGroup>
            <SidebarGroupLabel>Administration</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>
                <SidebarMenuItem>
                  <SidebarMenuButton
                    asChild
                    isActive={pathname === "/admin/signalements"}
                    tooltip="Signalements du registre"
                  >
                    <Link href="/admin/signalements">
                      <FlagIcon />
                      <span>Signalements</span>
                    </Link>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        )}

        <SidebarGroup className="group-data-[collapsible=icon]:hidden">
          <SidebarGroupLabel>Récents</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {/* fixed widths: the stock menu skeleton picks random ones and breaks hydration */}
              {projects.isPending &&
                ["70%", "55%", "62%"].map((w) => (
                  <SidebarMenuItem key={w} className="flex h-8 items-center gap-2 px-2">
                    <Skeleton className="size-2 rounded-full" />
                    <Skeleton className="h-3.5" style={{ width: w }} />
                  </SidebarMenuItem>
                ))}
              {recent.map(({ project }) => {
                const href = `/projets/${project.id}`
                return (
                  <SidebarMenuItem key={project.id}>
                    <SidebarMenuButton asChild isActive={pathname.startsWith(href)}>
                      <Link href={href}>
                        <ProjectStatusDot status={project.status} />
                        <span>{project.title || project.source_video}</span>
                      </Link>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                )
              })}
              {projects.isSuccess && recent.length === 0 && (
                <p className="px-2 py-1 text-xs text-muted-foreground">Vos derniers projets s&apos;afficheront ici.</p>
              )}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>

      <SidebarFooter>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton asChild tooltip="Registre public (s'ouvre dans un nouvel onglet)">
              <Link href="/registre" target="_blank" rel="noopener">
                <LibraryBigIcon />
                <span>Registre public</span>
                <ArrowUpRightIcon className="ml-auto opacity-60" aria-label="S'ouvre dans un nouvel onglet" />
              </Link>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
        <SystemStatus />
        <ThemeMenu />
        <AccountMenu />
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}
