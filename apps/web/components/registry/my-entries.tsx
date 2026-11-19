"use client"

import Link from "next/link"
import { useState } from "react"
import { BellRingIcon, LibraryBigIcon } from "lucide-react"

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { DatePicker } from "@/components/ui/date-picker"
import { Label } from "@/components/ui/label"
import type { MyRegistryEntry } from "@/lib/api"
import { todayDay } from "@/lib/day"
import { publicationDay } from "@/lib/format"
import { useMyRegistryEntries, useRegistryAction } from "@/lib/queries"

/** An entry is worth a reminder when the owner can act now, or the reveal is a month away. */
const SOON_DAYS = 30

function needsAttention(e: MyRegistryEntry): boolean {
  return e.etat === "scellee" && (e.action !== null || (e.jours_restants ?? Infinity) <= SOON_DAYS)
}

function daysLeft(n: number | null): string {
  if (n === null) return ""
  if (n <= 0) return "aujourd'hui"
  return n === 1 ? "demain" : `dans ${n} jours`
}

/** The reminder on the projects page: the only notice a sealed identity gives (no e-mail is sent). */
export function EmbargoBanner() {
  const entries = useMyRegistryEntries()
  const due = (entries.data ?? []).filter(needsAttention)
  if (due.length === 0) return null
  return (
    <div className="flex flex-col gap-3 px-6 pt-4">
      {due.map((e) => (
        <Alert key={e.id}>
          <BellRingIcon />
          <AlertTitle>
            Le titre de « {e.titre || "Sans titre"} » deviendra public {daysLeft(e.jours_restants)}
          </AlertTitle>
          <AlertDescription>
            <p>
              {e.action === "renouveler" && "Vous pouvez prolonger le secret. "}
              {e.action === "declarer" &&
                "Vous pouvez le rendre public, ou déclarer que le film n'est toujours pas sorti. "}
              Si vous ne faites rien, le titre, l&apos;auteur·rice et les sons du film seront publics le{" "}
              {publicationDay(e.publie_le)}. Tout se gère depuis la page « Kit de voyage » du projet.
            </p>
          </AlertDescription>
          <AlertAction>
            <Button asChild size="sm" variant="outline">
              <Link href={`/registre/${encodeURIComponent(e.id)}`}>Voir la page publique</Link>
            </Button>
          </AlertAction>
        </Alert>
      ))}
    </div>
  )
}

/** The project's registry entry on its kit page: what it shows, and what the owner can do while it is sealed. */
export function RegistryPanel({ entryId }: { entryId: string }) {
  const entries = useMyRegistryEntries()
  const entry = entries.data?.find((e) => e.id === entryId)
  if (!entry) return null

  const link = (
    <Link href={`/registre/${encodeURIComponent(entry.id)}`} className="underline underline-offset-4">
      Voir la page publique
    </Link>
  )

  if (entry.etat === "revoquee") {
    return (
      <Alert variant="destructive">
        <LibraryBigIcon />
        <AlertTitle>Passeport révoqué</AlertTitle>
        <AlertDescription>
          <p>
            Motif : {entry.revoque_motif}. Le titre du film est public depuis le {publicationDay(entry.publie_le)}. Le
            passeport de votre kit n&apos;est plus valable : seul le registre fait foi. {link}
          </p>
        </AlertDescription>
      </Alert>
    )
  }
  if (entry.etat === "revelee") {
    return (
      <Alert>
        <LibraryBigIcon />
        <AlertTitle>Votre film est dans le registre public</AlertTitle>
        <AlertDescription>
          <p>
            Tout le monde peut consulter son passeport depuis le {publicationDay(entry.publie_le)}. {link}
          </p>
        </AlertDescription>
      </Alert>
    )
  }
  return <SealedPanel entry={entry} link={link} />
}

function SealedPanel({ entry, link }: { entry: MyRegistryEntry; link: React.ReactNode }) {
  const act = useRegistryAction()
  const [confirm, setConfirm] = useState<"lever" | "declarer" | null>(null)
  const [newDate, setNewDate] = useState("")
  const today = todayDay()

  return (
    <Alert>
      <LibraryBigIcon />
      <AlertTitle>Le titre de votre film est secret dans le registre</AlertTitle>
      <AlertDescription>
        <div className="flex flex-col gap-3">
          <p>
            Le registre montre déjà ce que l&apos;IA a fait et l&apos;empreinte du kit. Le titre, l&apos;auteur·rice
            et les sons deviendront publics au plus tard le <strong>{publicationDay(entry.publie_le)}</strong>
            {entry.jours_restants !== null && ` (${daysLeft(entry.jours_restants)})`}. {link}
          </p>
          <ul className="flex flex-col gap-0.5 text-xs text-muted-foreground">
            {entry.date_prevue && <li>Sortie prévue le {publicationDay(entry.date_prevue)}</li>}
            {entry.echeance && <li>Période en cours jusqu&apos;au {publicationDay(entry.echeance)}</li>}
            {entry.plafond_le && <li>Secret possible au plus tard jusqu&apos;au {publicationDay(entry.plafond_le)}</li>}
            {entry.derniere_declaration_le && (
              <li>Film déclaré non sorti le {publicationDay(entry.derniere_declaration_le)}</li>
            )}
          </ul>
          {entry.action === null && (
            <p className="text-xs text-muted-foreground">
              Vous pourrez prolonger le secret, ou déclarer que le film n&apos;est pas sorti, peu avant le{" "}
              {entry.echeance ? publicationDay(entry.echeance) : "terme de la période"}. Si vous ne faites rien, le
              titre devient public à cette date.
            </p>
          )}

          <div className="flex flex-wrap items-end gap-2">
            {entry.action && (
              <div className="flex flex-wrap items-end gap-2">
                <div className="flex flex-col gap-1">
                  <Label htmlFor={`new-date-${entry.id}`} className="text-xs">
                    Nouvelle date de sortie prévue (facultatif)
                  </Label>
                  <DatePicker
                    id={`new-date-${entry.id}`}
                    min={today}
                    value={newDate}
                    onChange={setNewDate}
                    clearable
                  />
                </div>
                {entry.action === "renouveler" ? (
                  <Button
                    size="sm"
                    disabled={act.isPending}
                    onClick={() =>
                      act.mutate({ id: entry.id, action: "renouveler", datePrevue: newDate || undefined })
                    }
                  >
                    Prolonger le secret
                  </Button>
                ) : (
                  <Button size="sm" disabled={act.isPending} onClick={() => setConfirm("declarer")}>
                    Déclarer que le film n&apos;est pas sorti
                  </Button>
                )}
              </div>
            )}
            {entry.peut_lever && (
              <Button size="sm" variant="outline" disabled={act.isPending} onClick={() => setConfirm("lever")}>
                Rendre public maintenant
              </Button>
            )}
          </div>
        </div>
      </AlertDescription>

      <AlertDialog open={confirm !== null} onOpenChange={(open) => !open && setConfirm(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {confirm === "lever" ? "Rendre le titre public maintenant ?" : "Déclarer que le film n'est pas sorti ?"}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {confirm === "lever"
                ? "Le titre, l'auteur·rice et les sons du film deviennent publics tout de suite. Vous ne pourrez pas revenir en arrière."
                : "Le titre reste secret pour une nouvelle période, et la date de votre déclaration devient publique. Une fausse déclaration rend le titre public, révoque le passeport et vous retire la possibilité de garder vos titres secrets."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Annuler</AlertDialogCancel>
            <AlertDialogAction
              onClick={() => {
                if (confirm) {
                  act.mutate({ id: entry.id, action: confirm, datePrevue: newDate || undefined })
                }
                setConfirm(null)
              }}
            >
              {confirm === "lever" ? "Rendre public" : "Je déclare"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </Alert>
  )
}
