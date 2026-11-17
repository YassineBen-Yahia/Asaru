import type { Metadata, Viewport } from "next"
import { IBM_Plex_Sans_Arabic, Manrope } from "next/font/google"

import "./globals.css"
import { Providers } from "@/components/providers"
import { cn } from "@/lib/utils"

// Manrope is the brand typeface (logo set in Manrope SemiBold).
const manrope = Manrope({ subsets: ["latin"], variable: "--font-manrope" })
// Darija is shown in Arabic script: a face drawn for it, matched to Manrope's proportions.
const plexArabic = IBM_Plex_Sans_Arabic({
  subsets: ["arabic"],
  weight: ["400", "500", "600"],
  variable: "--font-plex-arabic",
})

export const metadata: Metadata = {
  title: { default: "Asaru", template: "%s · Asaru" },
  description: "Préparer un film tunisien pour les publics étrangers, sans jamais modifier l'œuvre.",
}

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#F4F0E8" },
    { media: "(prefers-color-scheme: dark)", color: "#151817" },
  ],
}

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="fr" suppressHydrationWarning className={cn("antialiased", manrope.variable, plexArabic.variable)}>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  )
}
