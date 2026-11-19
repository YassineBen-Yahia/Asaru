import Link from "next/link"

import { LogoMark } from "@/components/brand/logo"

/** The foot of the public pages: who made Asaru, and the two places a visitor can go. */
export function SiteFooter() {
  return (
    <footer className="border-t">
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-6 py-10 text-sm text-muted-foreground sm:flex-row sm:items-start sm:justify-between">
        <div className="flex max-w-sm flex-col gap-3">
          <LogoMark className="h-6 self-start" />
          <p>
            Asaru prépare les films tunisiens pour les publics étrangers, sans jamais toucher à l&apos;œuvre. Né au
            hackathon IA Éthique 360 de l&apos;OIF, à l&apos;INSAT de Tunis.
          </p>
        </div>
        <nav aria-label="Liens du pied de page" className="flex gap-10">
          <ul className="flex flex-col gap-2">
            <li>
              <Link href="/#programme" className="hover:text-foreground">
                Comment ça marche
              </Link>
            </li>
            <li>
              <Link href="/registre" className="hover:text-foreground">
                Registre public
              </Link>
            </li>
          </ul>
          <ul className="flex flex-col gap-2">
            <li>
              <Link href="/connexion" className="hover:text-foreground">
                Se connecter
              </Link>
            </li>
            <li>
              <Link href="/inscription" className="hover:text-foreground">
                Créer un compte
              </Link>
            </li>
          </ul>
        </nav>
      </div>
    </footer>
  )
}
