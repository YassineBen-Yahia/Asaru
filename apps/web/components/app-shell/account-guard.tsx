"use client"

import { UnplugIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Spinner } from "@/components/ui/spinner"
import { ApiError } from "@/lib/api"
import { useMe } from "@/lib/queries"

/** Renders the app only once the account is known. A 401 sends the user to /connexion (providers.tsx). */
export function AccountGuard({ children }: { children: React.ReactNode }) {
  const me = useMe()

  if (me.isSuccess) return children

  if (me.isError && !(me.error instanceof ApiError && me.error.status === 401)) {
    return (
      <main className="flex min-h-svh items-center justify-center p-6">
        <Empty>
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <UnplugIcon />
            </EmptyMedia>
            <EmptyTitle>Nous n&apos;arrivons pas à vérifier votre connexion</EmptyTitle>
            <EmptyDescription>{me.error.message}</EmptyDescription>
          </EmptyHeader>
          <Button variant="outline" onClick={() => me.refetch()}>
            Réessayer
          </Button>
        </Empty>
      </main>
    )
  }

  return (
    <main className="flex min-h-svh items-center justify-center" aria-busy>
      <Spinner className="size-5 text-muted-foreground" />
    </main>
  )
}
