import type { Metadata } from "next"

import { SiteFooter } from "@/components/app-shell/site-footer"
import { Hero } from "@/components/landing/hero"
import { Programme } from "@/components/landing/programme"
import { Closing, Commitments, Creators } from "@/components/landing/sections"

export const metadata: Metadata = {
  title: { absolute: "Asaru · Votre film, compris ailleurs. Sans y toucher." },
}

export default function HomePage() {
  return (
    <>
      <Hero />
      <main>
        <Programme />
        <Commitments />
        <Creators />
        <Closing />
      </main>
      <SiteFooter />
    </>
  )
}
