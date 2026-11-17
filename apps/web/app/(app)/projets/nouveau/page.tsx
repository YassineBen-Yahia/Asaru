import type { Metadata } from "next"

import { NewProjectView } from "@/components/projects/new-project-view"

export const metadata: Metadata = { title: "Nouveau projet" }

export default function NewProjectPage() {
  return <NewProjectView />
}
