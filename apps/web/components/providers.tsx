"use client"

import { useState } from "react"
import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query"

import { ThemeProvider } from "@/components/theme-provider"
import { Toaster } from "@/components/ui/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"
import { ApiError } from "@/lib/api"

const AUTH_PAGES = ["/connexion", "/inscription"]

/** An expired or missing session: back to the sign-in page, which brings the user to where they were. */
function leaveForSignIn(error: unknown) {
  if (!(error instanceof ApiError) || error.status !== 401) return
  const { pathname, search } = window.location
  if (AUTH_PAGES.includes(pathname)) return // a wrong password also answers 401: stay on the form
  // A full navigation on purpose: it drops every cached query of the session that just ended.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign(`/connexion?suite=${encodeURIComponent(pathname + search)}`)
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        queryCache: new QueryCache({ onError: leaveForSignIn }),
        mutationCache: new MutationCache({ onError: leaveForSignIn }),
        defaultOptions: {
          queries: {
            staleTime: 5_000,
            refetchOnWindowFocus: true,
            // A 404 or 422 will not fix itself: only retry when the server is unreachable or failing.
            retry: (count, error) => count < 2 && (!(error instanceof ApiError) || error.status === 0 || error.status >= 500),
          },
        },
      })
  )
  return (
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <TooltipProvider delayDuration={400}>
          {children}
          <Toaster position="bottom-right" />
        </TooltipProvider>
      </ThemeProvider>
    </QueryClientProvider>
  )
}
