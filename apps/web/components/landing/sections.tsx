import Link from "next/link"
import { ArrowRightIcon } from "lucide-react"

import { Button } from "@/components/ui/button"

const COMMITMENTS = [
  {
    title: "L'œuvre reste intacte.",
    text: "Le film du kit garde son image d'origine, copiée telle quelle. Sous-titres, notes et sons s'ajoutent à côté, et l'empreinte du kit permet de le vérifier.",
  },
  {
    title: "Vous avez le dernier mot.",
    text: "Chaque note et chaque son proposés par l'IA attendent votre décision. Les sous-titres se corrigent ligne par ligne, et le passeport distingue ce que vous avez écrit de ce que l'IA a produit.",
  },
  {
    title: "Tout le monde peut vérifier.",
    text: "Le registre est public et sans compte : festivals, distributeurs et spectateurs y lisent ce que l'IA a fait sur un film.",
  },
]

/** What Asaru promises, said once, plainly: three sentences a filmmaker can hold us to. */
export function Commitments() {
  return (
    <section aria-labelledby="commitments-title" className="bg-stage text-[#F4F0E8]">
      <div className="mx-auto w-full max-w-6xl px-6 py-24 sm:py-32">
        <h2 id="commitments-title" className="sr-only">
          Nos engagements
        </h2>
        <ul className="grid gap-12 md:grid-cols-3 md:gap-10">
          {COMMITMENTS.map((c) => (
            <li key={c.title} className="flex flex-col gap-4 border-t border-[#F4F0E8]/15 pt-6">
              <p className="text-2xl font-semibold tracking-tight text-balance">{c.title}</p>
              <p className="leading-relaxed text-[#F4F0E8]/70">{c.text}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}

const SOUNDS = [
  { title: "Ambiance des marchés", sme: "[Brouhaha du marché]", bars: [3, 5, 4, 7, 6, 8, 5, 6, 9, 7, 5, 6, 4, 7, 8, 6, 5, 7, 6, 4] },
  { title: "Ambiance de rue", sme: "[Bruit de la rue]", bars: [4, 4, 6, 5, 3, 7, 8, 4, 5, 6, 3, 5, 7, 6, 4, 5, 6, 8, 5, 3] },
  { title: "Adhan à Tunis", sme: "[Appel à la prière au loin]", bars: [2, 3, 5, 7, 8, 8, 7, 6, 7, 8, 9, 8, 6, 5, 6, 7, 6, 4, 3, 2] },
]

/** The other side of the library: the people who record Tunisia. */
export function Creators() {
  return (
    <section aria-labelledby="creators-title" className="border-b">
      <div className="mx-auto grid w-full max-w-6xl gap-12 px-6 py-24 sm:py-32 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] md:items-center">
        <div className="flex flex-col gap-5">
          <h2 id="creators-title" className="text-4xl font-semibold tracking-[-0.03em] sm:text-5xl">
            Vous enregistrez la Tunisie ?
          </h2>
          <p className="max-w-md text-lg leading-relaxed text-muted-foreground">
            Publiez vos sons dans la bibliothèque : marchés, rues, mer, appel à la prière. Vous fixez le prix ou
            choisissez la gratuité, et chaque film qui utilise votre son vous rapporte des gains.
          </p>
          <p className="max-w-md text-sm leading-relaxed text-muted-foreground">
            Vous garantissez que l&apos;enregistrement vous appartient et que les voix reconnaissables ont donné leur
            accord. L&apos;usage de vos sons pour entraîner une IA reste votre choix, et vous pouvez le retirer.
          </p>
          <div>
            <Button asChild variant="outline" size="lg" className="h-11 px-5 text-base">
              <Link href="/sons/publier">
                Publier un son
                <ArrowRightIcon data-icon="inline-end" />
              </Link>
            </Button>
          </div>
        </div>
        <figure className="flex flex-col gap-3">
          <ul className="flex flex-col divide-y rounded-xl border bg-card">
            {SOUNDS.map((s) => (
              <li key={s.title} className="flex items-center gap-4 px-5 py-4">
                <span aria-hidden className="flex h-8 w-24 shrink-0 items-center gap-[3px]">
                  {s.bars.map((h, i) => (
                    <span key={i} className="w-[3px] rounded-full bg-son/70" style={{ height: `${h * 10}%` }} />
                  ))}
                </span>
                <span className="flex min-w-0 flex-col gap-0.5">
                  <span className="truncate font-medium">{s.title}</span>
                  <span className="truncate font-mono text-xs text-muted-foreground">{s.sme}</span>
                </span>
              </li>
            ))}
          </ul>
          <figcaption className="text-xs text-muted-foreground">
            Trois enregistrements de l&apos;équipe, déjà dans la bibliothèque, avec leur ligne de sous-titres SME.
          </figcaption>
        </figure>
      </div>
    </section>
  )
}

/** The close: one sentence, one action. */
export function Closing() {
  return (
    <section aria-labelledby="closing-title">
      <div className="mx-auto flex w-full max-w-6xl flex-col items-start gap-8 px-6 py-24 sm:py-32">
        <h2 id="closing-title" className="max-w-3xl text-[clamp(2.25rem,5vw,4rem)] leading-[1.02] font-semibold tracking-[-0.035em]">
          Votre prochain public ne parle pas darija. Votre film, si.
        </h2>
        <div className="flex flex-wrap items-center gap-4">
          <Button asChild size="lg" className="h-11 px-5 text-base">
            <Link href="/inscription?suite=%2Fprojets%2Fnouveau">
              Créer un compte
              <ArrowRightIcon data-icon="inline-end" />
            </Link>
          </Button>
          <p className="text-sm text-muted-foreground">Des crédits vous sont offerts pour votre premier film.</p>
        </div>
      </div>
    </section>
  )
}
