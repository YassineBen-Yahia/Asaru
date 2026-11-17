import type { Metadata } from "next"

import { PublishSoundView } from "@/components/library/publish-sound-view"

export const metadata: Metadata = { title: "Publier un son" }

export default function PublishSoundPage() {
  return <PublishSoundView />
}
