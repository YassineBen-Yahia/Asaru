import { SparklesIcon } from "lucide-react"

/**
 * Shown while the user adds a sound or a note by hand over a moment the AI had spotted (rejected or not): the passport
 * will say « moment signalé par l'IA ». Told before the add, never blocking, never a warning: it is a fact, not a fault.
 */
export function AiMomentNotice({ what }: { what: "son" | "note" }) {
  return (
    <p
      role="status"
      className="flex items-start gap-2 rounded-lg border bg-muted/40 px-2.5 py-2 text-sm text-muted-foreground"
    >
      <SparklesIcon className="mt-0.5 size-4 shrink-0" aria-hidden />
      <span>
        L&apos;IA avait signalé ce moment. Le passeport l&apos;indiquera, même si vous choisissez
        {what === "son" ? " un autre son" : " d'autres mots"} : elle a trouvé le moment, vous choisissez le contenu.
      </span>
    </p>
  )
}
