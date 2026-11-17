"use client"

import { use } from "react"

import { KitView } from "@/components/kit/kit-view"

export default function KitPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params)
  return <KitView id={id} />
}
