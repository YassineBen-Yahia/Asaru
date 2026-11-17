"use client"

import { use } from "react"

import { RegistryEntryView } from "@/components/registry/registry-entry-view"

export default function RegistryEntryPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params)
  return <RegistryEntryView id={id} />
}
