import type { Metadata } from "next"
import { Suspense } from "react"

import { RegistryList } from "@/components/registry/registry-list"

export const metadata: Metadata = { title: "Registre public" }

export default function RegistryPage() {
  // useSearchParams (the `q` and `page` parameters) needs a Suspense boundary on a statically rendered page.
  return (
    <Suspense>
      <RegistryList />
    </Suspense>
  )
}
