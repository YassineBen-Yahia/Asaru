import type { Metadata } from "next"

import { GainsView } from "@/components/billing/gains-view"

export const metadata: Metadata = { title: "Mes gains" }

export default function GainsPage() {
  return <GainsView />
}
