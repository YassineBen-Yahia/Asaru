import type { Metadata } from "next"

import { CreditsView } from "@/components/billing/credits-view"

export const metadata: Metadata = { title: "Crédits" }

export default function CreditsPage() {
  return <CreditsView />
}
