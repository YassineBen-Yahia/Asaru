"use client"

import { use } from "react"

import { ProjectView } from "@/components/workspace/project-view"

export default function ProjectPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params)
  return <ProjectView id={id} />
}
