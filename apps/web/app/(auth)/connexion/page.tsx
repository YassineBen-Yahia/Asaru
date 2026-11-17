import type { Metadata } from "next"
import { Suspense } from "react"

import { AuthForm } from "@/components/auth/auth-form"

export const metadata: Metadata = { title: "Connexion" }

export default function SignInPage() {
  // useSearchParams (the `suite` parameter) needs a Suspense boundary on a statically rendered page.
  return (
    <Suspense>
      <AuthForm mode="connexion" />
    </Suspense>
  )
}
