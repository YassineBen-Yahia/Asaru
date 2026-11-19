"use client"

import Link from "next/link"
import { ArrowRightIcon } from "lucide-react"

import { PublicHeader } from "@/components/app-shell/public-header"
import { SlicedWaves } from "@/components/motion/sliced-waves"
import { Button } from "@/components/ui/button"
import { useOptionalMe } from "@/lib/queries"

/**
 * The screen: the soundtrack as ribbons of light low in the frame, the promise over it, and a subtitle with its
 * cultural note where subtitles sit, at the bottom of the picture.
 */
export function Hero() {
  const me = useOptionalMe()
  const start = me.data ? "/projets/nouveau" : "/inscription?suite=%2Fprojets%2Fnouveau"

  return (
    <section
      aria-labelledby="hero-title"
      className="relative isolate flex min-h-[100svh] flex-col overflow-hidden bg-stage text-[#F4F0E8]"
    >
      <PublicHeader variant="overlay" />
      <SlicedWaves
        className="absolute inset-0 -z-20"
        color1="#5FA8A0"
        color2="#86AEDD"
        color3="#E2A752"
        ribbons={3}
        spacing={20}
        amplitude={0.05}
        ribbonHeight={0.13}
        spread={0.07}
        position={0.86}
        perspective={0.55}
        speed={0.5}
        brightness={0.9}
        glow={0.7}
        grain={0.06}
        fade={0.2}
      />
      {/* keeps the words readable over the brightest ribbons */}
      <div
        aria-hidden
        className="absolute inset-0 -z-10 bg-[linear-gradient(180deg,#151817_0%,#151817_45%,transparent_78%)] opacity-85"
      />

      <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col px-6 pt-36 pb-10 sm:pt-44">
        <h1
          id="hero-title"
          className="max-w-4xl text-[clamp(2.75rem,7vw,5.75rem)] leading-[0.98] font-semibold tracking-[-0.035em]"
        >
          Votre film, compris ailleurs.
          <span className="block text-[#5FA8A0]">Sans y toucher.</span>
        </h1>
        <p className="mt-8 max-w-xl text-lg leading-relaxed text-[#F4F0E8]/75">
          Asaru traduit la darija en sous-titres français, repère les références qui ne passent pas les frontières et
          place des sons tunisiens enregistrés pour de vrai. L&apos;IA propose, vous décidez, et un passeport public
          garde la trace de qui a fait quoi.
        </p>
        <div className="mt-10 flex flex-wrap items-center gap-3">
          <Button asChild size="lg" className="h-11 bg-[#F4F0E8] px-5 text-base text-[#1A1D1C] hover:bg-[#F4F0E8]/85">
            <Link href={start}>
              Préparer un film
              <ArrowRightIcon data-icon="inline-end" />
            </Link>
          </Button>
          <Button
            asChild
            size="lg"
            variant="ghost"
            className="h-11 px-5 text-base text-[#F4F0E8] ring-1 ring-[#F4F0E8]/25 hover:bg-white/10 hover:text-[#F4F0E8]"
          >
            <Link href="/registre">Voir le registre public</Link>
          </Button>
        </div>

        {/* a subtitle, where subtitles live: bottom centre of the picture */}
        <figure className="mt-auto flex flex-col items-center gap-2 self-center pt-24 text-center" aria-label="Exemple de sous-titre avec sa note culturelle">
          <span className="rounded-md bg-[#151817]/85 px-2.5 py-1 text-xs text-[#E2A752] ring-1 ring-[#E2A752]/35">
            « Que Dieu te donne la santé » : merci pour l&apos;effort fourni.
          </span>
          <span dir="rtl" lang="ar" className="rounded-sm bg-black/70 px-3 py-0.5 text-base text-[#F4F0E8]/80">
            يعطيك الصحة
          </span>
          <span className="rounded-sm bg-black/75 px-3 py-1 text-xl font-medium">
            Merci pour ton travail.
          </span>
        </figure>
      </div>
    </section>
  )
}
