import { cookies } from "next/headers"

import { AccountGuard } from "@/components/app-shell/account-guard"
import { AppSidebar } from "@/components/app-shell/app-sidebar"
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar"

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  // Restore the sidebar as the user left it (the sidebar component writes this cookie).
  const defaultOpen = (await cookies()).get("sidebar_state")?.value !== "false"

  return (
    <AccountGuard>
      <SidebarProvider defaultOpen={defaultOpen}>
        <AppSidebar />
        <SidebarInset className="h-svh min-w-0 overflow-hidden">{children}</SidebarInset>
      </SidebarProvider>
    </AccountGuard>
  )
}
