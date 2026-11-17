"use client"

import { use } from "react"

import { SoundDetailView } from "@/components/library/sound-detail-view"

export default function SoundPage({
  params,
}: {
  params: Promise<{ id: string }>
}) {
  const { id } = use(params)
  return <SoundDetailView id={id} />
}
