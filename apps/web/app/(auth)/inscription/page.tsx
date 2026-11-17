import type { Metadata } from "next"
import { Suspense } from "react"

import { AuthForm } from "@/components/auth/auth-form"

export const metadata: Metadata = { title: "Inscription" }

export default function SignUpPage() {
  return (
    <Suspense>
      <AuthForm mode="inscription" />
    </Suspense>
  )
}
