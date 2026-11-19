import type { Metadata, Viewport } from "next"
import { Geist_Mono, IBM_Plex_Sans_Arabic, Onest } from "next/font/google"

import "./globals.css"
import { Providers } from "@/components/providers"
import { cn } from "@/lib/utils"

// Interface face: Saans when it is installed (see globals.css), else Onest, the closest free grotesque.
// The logo is drawn as paths, so it keeps its own Manrope lettering whatever the interface face.
const onest = Onest({ subsets: ["latin", "latin-ext"], variable: "--font-onest" })
// Data only (timecodes, fingerprints, identifiers).
const geistMono = Geist_Mono({ subsets: ["latin"], variable: "--font-geist-mono" })
// Darija is shown in Arabic script, in a face drawn for it.
const plexArabic = IBM_Plex_Sans_Arabic({
  subsets: ["arabic"],
  weight: ["400", "500", "600"],
  variable: "--font-plex-arabic",
})

export const metadata: Metadata = {
  title: { default: "Asaru", template: "%s · Asaru" },
  description:
    "Sous-titres français de la darija, notes culturelles, sons tunisiens réels et sous-titres SME : Asaru prépare votre film pour les publics étrangers, sans jamais modifier l'œuvre.",
}

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#F4F0E8" },
    { media: "(prefers-color-scheme: dark)", color: "#151817" },
  ],
}

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="fr" suppressHydrationWarning className={cn("antialiased", onest.variable, geistMono.variable, plexArabic.variable)}>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  )
}
