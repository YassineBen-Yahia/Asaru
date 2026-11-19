"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { ArrowRightIcon } from "lucide-react"

import { Logo } from "@/components/brand/logo"
import { Button } from "@/components/ui/button"
import { useOptionalMe } from "@/lib/queries"
import { cn } from "@/lib/utils"

const LINKS = [
  { href: "/#programme", label: "Comment ça marche" },
  { href: "/registre", label: "Registre public" },
] as const

/**
 * The header of every public page. `overlay` sits on the ink stage of the home page (paper text whatever the theme);
 * `solid` is the plain bar of the registry pages. The session is read without ever redirecting (useOptionalMe).
 */
export function PublicHeader({ variant = "solid" }: { variant?: "solid" | "overlay" }) {
  const pathname = usePathname()
  const me = useOptionalMe()
  const signedIn = !!me.data
  const overlay = variant === "overlay"

  return (
    <header
      className={cn(
        "z-20 w-full",
        overlay ? "absolute inset-x-0 top-0 text-[#F4F0E8]" : "sticky top-0 border-b bg-background/85 backdrop-blur-md"
      )}
    >
      <div className="mx-auto flex h-16 w-full max-w-6xl items-center gap-8 px-6">
        <Link
          href="/"
          aria-label="Asaru, accueil"
          className="rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <Logo className="h-5" tone={overlay ? "paper" : "theme"} />
        </Link>
        <nav aria-label="Navigation du site" className="hidden items-center gap-6 text-sm md:flex">
          {LINKS.map((l) => {
            const active = l.href === "/registre" && pathname.startsWith("/registre")
            return (
              <Link
                key={l.href}
                href={l.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "underline-offset-[6px] transition-colors hover:underline",
                  overlay ? "text-[#F4F0E8]/75 hover:text-[#F4F0E8]" : "text-muted-foreground hover:text-foreground",
                  active && "font-medium text-foreground underline"
                )}
              >
                {l.label}
              </Link>
            )
          })}
        </nav>
        <div className="ml-auto flex items-center gap-2">
          {signedIn ? (
            <Button asChild size="sm" className={cn(overlay && "bg-[#F4F0E8] text-[#1A1D1C] hover:bg-[#F4F0E8]/85")}>
              <Link href="/projets">
                Mes projets
                <ArrowRightIcon data-icon="inline-end" />
              </Link>
            </Button>
          ) : (
            <>
              <Button
                asChild
                size="sm"
                variant="ghost"
                className={cn(overlay && "text-[#F4F0E8] hover:bg-white/10 hover:text-[#F4F0E8]")}
              >
                <Link href="/connexion">Se connecter</Link>
              </Button>
              <Button
                asChild
                size="sm"
                className={cn("hidden sm:inline-flex", overlay && "bg-[#F4F0E8] text-[#1A1D1C] hover:bg-[#F4F0E8]/85")}
              >
                <Link href="/inscription">Créer un compte</Link>
              </Button>
            </>
          )}
        </div>
      </div>
    </header>
  )
}
