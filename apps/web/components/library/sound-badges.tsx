import { CircleAlertIcon } from "lucide-react"

import { AudioPlayer } from "@/components/audio-player"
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
        <Badge variant="destructive">Son de test, ne pas diffuser</Badge>
      )}
      <Badge variant="outline">{SOUND_ORIGIN_LABELS[sound.origine]}</Badge>
      {sound.est_a_moi && <Badge variant="secondary">Votre son</Badge>}
      {(sound.note || sound.glossary_ref) && (
        <Badge variant="outline">Avec note culturelle</Badge>
      )}
    </span>
  )
}

export function VoicesNotChecked({ sound }: { sound: LibrarySound }) {
  if (sound.voix_identifiables != null) return null
  return (
    <span className="flex items-start gap-1.5 text-xs text-muted-foreground">
      <CircleAlertIcon className="mt-0.5 size-3.5 shrink-0" aria-hidden />
      Présence de voix reconnaissables : non vérifiée.
    </span>
  )
}

/**
 * A free sound plays as it is; a paying one plays with a soft audible tag. In the editor (`projectId`), a sound the
 * project holds the licence of (`licensed`) or the user's own plays clean: the tag only protects what is not paid for.
 */
export function SoundPlayer({
  sound,
  className,
  projectId,
  licensed = false,
}: {
  sound: LibrarySound
  className?: string
  projectId?: string
  licensed?: boolean
}) {
  const clean = !!projectId && (licensed || sound.est_a_moi)
  if (!sound.file_available) {
    return (
      <span className={cn("text-xs text-muted-foreground", className)}>
        Fichier pas encore disponible
      </span>
    )
  }
  return (
    <div className="flex flex-col gap-0.5">
      <AudioPlayer
        src={urls.soundAudio(sound.id, clean ? projectId : undefined)}
        label={sound.titre}
        className={cn("w-full", className)}
      />
      {sound.prix > 0 && (
        <span className="text-[11px] text-muted-foreground">
          {clean ? "Version complète, sans signal sonore" : "Écoute avec un léger signal sonore, retiré une fois la licence acquise"}
        </span>
      )}
    </div>
  )
}
