import { CircleAlertIcon } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { urls, type LibrarySound } from "@/lib/api"
import { SOUND_ORIGIN_LABELS } from "@/lib/labels"
import { cn } from "@/lib/utils"

/** Nature, origin, status and what comes with the sound. Real recordings only reach the library. */
export function SoundBadges({
  sound,
  className,
}: {
  sound: LibrarySound
  className?: string
}) {
  return (
    <span className={cn("flex flex-wrap items-center gap-1.5", className)}>
      {sound.statut === "retire" && <Badge variant="destructive">Retiré</Badge>}
      {sound.nature === "reel" ? (
        <Badge variant="secondary">Enregistrement réel</Badge>
      ) : (
        <Badge variant="destructive">Son de test, à ne pas diffuser</Badge>
      )}
      <Badge variant="outline">{SOUND_ORIGIN_LABELS[sound.origine]}</Badge>
      {(sound.note || sound.glossary_ref) && (
        <Badge variant="outline">Note culturelle jointe</Badge>
      )}
    </span>
  )
}

export function VoicesNotChecked({ sound }: { sound: LibrarySound }) {
  if (sound.voix_identifiables != null) return null
  return (
    <span className="flex items-start gap-1.5 text-xs text-muted-foreground">
      <CircleAlertIcon className="mt-0.5 size-3.5 shrink-0" aria-hidden />
      Voix identifiables : non vérifié.
    </span>
  )
}

/** The clean recording. There is no audible preview tag yet: the UI never says otherwise. */
export function SoundPlayer({
  sound,
  className,
}: {
  sound: LibrarySound
  className?: string
}) {
  if (!sound.file_available) {
    return (
      <span className={cn("text-xs text-muted-foreground", className)}>
        Enregistrement en attente
      </span>
    )
  }
  return (
    <audio
      controls
      preload="none"
      src={urls.soundAudio(sound.id)}
      aria-label={`Écouter « ${sound.titre} »`}
      className={cn("h-8 w-full min-w-48", className)}
    />
  )
}
