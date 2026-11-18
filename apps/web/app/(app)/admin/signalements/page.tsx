import type { Metadata } from "next"

import { AdminReportsView } from "@/components/registry/admin-reports-view"

export const metadata: Metadata = { title: "Signalements du registre" }

export default function AdminReportsPage() {
  return <AdminReportsView />
}
