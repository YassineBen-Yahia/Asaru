import Link from "next/link"
import { ArrowLeftIcon } from "lucide-react"

import { Logo } from "@/components/brand/logo"

/** Sign-in and sign-up: the form on the left, the ink screen of the home page on the right. */
export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-svh lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
      <main className="flex flex-col px-6 py-8 sm:px-10">
        <div className="flex items-center justify-between">
          <Link href="/" aria-label="Asaru, accueil" className="rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring">
            <Logo className="h-5" />
          </Link>
          <Link
            href="/"
            className="flex items-center gap-1.5 text-sm text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
          >
            <ArrowLeftIcon className="size-3.5" aria-hidden />
            Retour à l&apos;accueil
          </Link>
        </div>
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-12">{children}</div>
      </main>

      <aside
        aria-hidden
        className="relative hidden overflow-hidden bg-stage text-[#F4F0E8] lg:flex lg:flex-col lg:justify-end"
      >
        {/* three lanes of the editor, drawn as a still: the work stays on top, the layers sit beside it */}
        <div className="absolute inset-x-12 top-1/2 flex -translate-y-1/2 flex-col gap-3 opacity-90">
          <Lane label="Sous-titres" tone="bg-[#F4F0E8]/80" clips={[[4, 22], [26, 46], [52, 70], [74, 94]]} />
          <Lane label="Son" tone="bg-[#86AEDD]" clips={[[14, 40], [62, 80]]} />
          <Lane label="Sens" tone="bg-[#E2A752]" clips={[[28, 36], [70, 77]]} />
          <span className="absolute top-[-1.5rem] bottom-[-1.5rem] left-[58%] w-px bg-[#5FA8A0]" />
        </div>
        <div className="relative flex flex-col gap-4 p-12">
          <p dir="rtl" lang="ar" className="self-start text-2xl leading-relaxed text-[#F4F0E8]/90">
            يعطيك الصحة
          </p>
          <p className="max-w-md text-2xl font-semibold tracking-tight text-balance">
            Merci pour ton travail.
            <span className="mt-3 block text-sm font-normal tracking-normal text-[#E2A752]">
              « Que Dieu te donne la santé » : merci pour l&apos;effort fourni.
            </span>
          </p>
          <p className="max-w-md text-sm text-[#F4F0E8]/65">
            Une traduction ne suffit pas toujours. Asaru repère ce qui risque de se perdre à l&apos;étranger, et
            c&apos;est vous qui décidez de ce qui reste.
          </p>
        </div>
      </aside>
    </div>
  )
}

function Lane({ label, tone, clips }: { label: string; tone: string; clips: [number, number][] }) {
  return (
    <div className="flex items-center gap-4">
      <span className="w-20 shrink-0 text-xs text-[#F4F0E8]/55">{label}</span>
      <div className="relative h-7 flex-1 rounded-md bg-white/[0.04]">
        {clips.map(([a, b]) => (
          <span
            key={a}
            className={`absolute inset-y-1 rounded-[4px] ${tone}`}
            style={{ left: `${a}%`, width: `${b - a}%` }}
          />
        ))}
      </div>
    </div>
  )
}
