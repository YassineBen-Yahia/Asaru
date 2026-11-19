import { CheckIcon, PenLineIcon, XIcon } from "lucide-react"

import { LanesDemo } from "@/components/landing/lanes-demo"
import { cn } from "@/lib/utils"

/**
 * The programme of the screening: four slots, each a real step of Asaru shown by a fragment of its interface.
 * Fragments are examples (labelled so); the glossary note is quoted from Asaru's own cultural dictionary.
 */
export function Programme() {
  return (
    <section id="programme" aria-labelledby="programme-title" className="scroll-mt-16 border-b">
      <div className="mx-auto w-full max-w-6xl px-6 pt-24 pb-8 sm:pt-32">
        <div className="grid gap-6 border-b pb-10 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] md:items-end">
          <h2 id="programme-title" className="text-4xl font-semibold tracking-[-0.03em] sm:text-5xl">
            Au programme
          </h2>
          <p className="max-w-md text-lg text-muted-foreground md:justify-self-end">
            Quatre étapes, de l&apos;import au registre public. À chacune, l&apos;IA propose et vous décidez.
          </p>
        </div>

        <ol className="flex flex-col">
          <Slot
            time="00:00"
            title="La darija, en français"
            text="Asaru écoute votre clip une fois et écrit les sous-titres français de tout le film. Vous relisez, corrigez et recalez chaque ligne, directement sur la timeline."
          >
            <SubtitlesFragment />
          </Slot>
          <Slot
            time="00:30"
            title="Ce qui ne se traduit pas"
            text="Une formule de politesse, une fête, un plat : Asaru repère les références qu'un public étranger risque de manquer et rédige une note courte. Vous l'acceptez, la réécrivez ou l'écartez."
          >
            <NoteFragment />
          </Slot>
          <Slot
            wide
            time="01:02"
            title="Le son qui manque, enregistré pour de vrai"
            text="Là où un son se perd, placez un enregistrement réel de la bibliothèque, capté en Tunisie par celles et ceux qui le publient. Chaque son apporte sa ligne de sous-titres pour les spectateurs sourds et malentendants."
          >
            <LanesDemo />
          </Slot>
          <Slot
            time="Fin"
            title="Une trace que chacun peut vérifier"
            text="À l'export, votre kit emporte un passeport : ce que l'IA a proposé, ce que vous avez décidé, et l'empreinte de chaque fichier. Il est publié dans le registre public. Si le film n'est pas encore sorti, son titre peut rester secret pour un temps."
          >
            <PassportFragment />
          </Slot>
        </ol>
      </div>
    </section>
  )
}

function Slot({
  time,
  title,
  text,
  wide = false,
  children,
}: {
  time: string
  title: string
  text: string
  /** the fragment takes the whole width under the text (the timeline needs room) */
  wide?: boolean
  children: React.ReactNode
}) {
  return (
    <li className="grid gap-8 border-b py-14 last:border-b-0 md:grid-cols-[6rem_minmax(0,0.9fr)_minmax(0,1.1fr)] md:gap-x-10 md:gap-y-12 md:py-20">
      <span className="font-mono text-sm text-primary tabular-nums md:pt-1.5">{time}</span>
      <div className="flex flex-col gap-4">
        <h3 className="text-2xl font-semibold tracking-tight sm:text-3xl">{title}</h3>
        <p className="max-w-md text-base leading-relaxed text-muted-foreground">{text}</p>
      </div>
      <figure className={cn("flex flex-col gap-3", wide && "md:col-span-2 md:col-start-2")}>
        <div className="rounded-xl border bg-card p-4 shadow-[0_18px_40px_-28px_rgba(26,29,28,0.35)] sm:p-5">{children}</div>
        <figcaption className="text-xs text-muted-foreground">Exemple</figcaption>
      </figure>
    </li>
  )
}

const LINES = [
  { t: "00:03", ar: "روّحت بالليل البارح؟", fr: "Tu es rentré tard hier ?", edited: false },
  { t: "00:14", ar: "السوق كان يسكّر", fr: "Le marché fermait.", edited: true },
  { t: "00:30", ar: "يعطيك الصحة", fr: "Merci pour ton travail.", edited: false },
]

function SubtitlesFragment() {
  return (
    <ul className="flex flex-col divide-y">
      {LINES.map((l) => (
        <li key={l.t} className="grid grid-cols-[3rem_1fr] gap-3 py-3 first:pt-0 last:pb-0">
          <span className="pt-0.5 font-mono text-[11px] text-muted-foreground tabular-nums">{l.t}</span>
          <span className="flex flex-col gap-1">
            <span dir="rtl" lang="ar" className="text-sm text-muted-foreground">
              {l.ar}
            </span>
            <span className="flex flex-wrap items-center gap-2 text-[15px] font-medium">
              {l.fr}
              {l.edited && (
                <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[11px] font-medium text-primary">
                  modifiée par vous
                </span>
              )}
            </span>
          </span>
        </li>
      ))}
    </ul>
  )
}

function NoteFragment() {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-2 text-xs">
        <span className="rounded-full bg-sens-soft px-2 py-0.5 font-medium text-sens">Sens</span>
        <span className="font-mono text-muted-foreground tabular-nums">00:30 – 00:41</span>
        <span className="ml-auto text-muted-foreground">Proposé par l&apos;IA</span>
      </div>
      <div className="flex flex-col gap-1.5">
        <p className="text-sm text-muted-foreground">
          Réplique : <span className="text-foreground">« Ya3tik essaha »</span>
        </p>
        <p className="text-[15px] font-medium">« Que Dieu te donne la santé » : merci pour l&apos;effort fourni.</p>
        <p className="text-sm leading-relaxed text-muted-foreground">
          Formule très courante en Tunisie pour remercier quelqu&apos;un de son travail. Une traduction littérale par
          « merci » perd la reconnaissance de l&apos;effort.
        </p>
      </div>
      <div className="flex flex-wrap gap-2" aria-hidden>
        <FakeButton icon={CheckIcon} label="Accepter" primary />
        <FakeButton icon={PenLineIcon} label="Réécrire" />
        <FakeButton icon={XIcon} label="Rejeter" />
      </div>
    </div>
  )
}

function FakeButton({ icon: Icon, label, primary = false }: { icon: typeof CheckIcon; label: string; primary?: boolean }) {
  return (
    <span
      className={cn(
        "inline-flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-sm font-medium",
        primary ? "border-transparent bg-primary text-primary-foreground" : "bg-background"
      )}
    >
      <Icon className="size-4" />
      {label}
    </span>
  )
}

const PASSPORT: [string, string][] = [
  ["Image du film", "copiée telle quelle, jamais réencodée"],
  ["Sous-titres", "générés par IA, 1 ligne modifiée par l'auteur·rice"],
  ["Notes culturelles", "1 proposée par l'IA, acceptée"],
  ["Sons", "2 ajoutés par l'auteur·rice, sous licence"],
]

function PassportFragment() {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-baseline justify-between gap-3">
        <p className="font-semibold">Passeport éthique</p>
        <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[11px] font-medium text-primary">Valide</span>
      </div>
      <dl className="grid grid-cols-[8.5rem_1fr] gap-x-4 gap-y-2 text-sm">
        {PASSPORT.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-muted-foreground">{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      <div className="flex flex-col gap-1 border-t pt-3">
        <span className="text-xs text-muted-foreground">Empreinte du kit (SHA-256)</span>
        <span className="font-mono text-xs break-all text-foreground/85">
          9f2c61d0b8e4a7350c1fe29a4d6b8e01 77c3a5f9e2b04d18c6a93e7f50b2e41a
        </span>
      </div>
    </div>
  )
}
