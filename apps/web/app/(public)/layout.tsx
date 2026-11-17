import Link from "next/link"

import { Logo } from "@/components/brand/logo"
import { Button } from "@/components/ui/button"

/** The pages anyone can open: no account, no sidebar, nothing private is ever requested from here. */
export default function PublicLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-svh flex-col">
      <header className="border-b">
        <div className="mx-auto flex h-14 w-full max-w-4xl items-center gap-6 px-6">
          <Link href="/registre" aria-label="Asaru, registre public">
            <Logo className="h-5" />
          </Link>
          <nav aria-label="Navigation publique" className="text-sm">
            <Link href="/registre" className="font-medium underline-offset-4 hover:underline">
              Registre public
            </Link>
          </nav>
          <Button asChild variant="outline" size="sm" className="ml-auto">
            <Link href="/connexion">Se connecter</Link>
          </Button>
        </div>
      </header>
      <main className="mx-auto w-full max-w-4xl flex-1 px-6 py-8">{children}</main>
    </div>
  )
}
