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
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import type { MyRegistryEntry } from "@/lib/api"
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
            L&apos;identité de « {e.titre || "Sans titre"} » sera révélée {daysLeft(e.jours_restants)}
          </AlertTitle>
          <AlertDescription>
            <p>
              {e.action === "renouveler" && "Vous pouvez renouveler l'embargo. "}
              {e.action === "declarer" && "Vous pouvez révéler, ou déclarer que le film n'a pas été rendu public. "}
              Sans action de votre part, le titre, le cinéaste et les sons deviennent publics le{" "}
              {publicationDay(e.publie_le)}.
            </p>
          </AlertDescription>
          <AlertAction>
            <Button asChild size="sm" variant="outline">
              <Link href="/projets">Voir</Link>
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
      Voir l&apos;entrée
    </Link>
  )

  if (entry.etat === "revoquee") {
    return (
      <Alert variant="destructive">
        <LibraryBigIcon />
        <AlertTitle>Passeport révoqué</AlertTitle>
        <AlertDescription>
          <p>
            Motif public : {entry.revoque_motif}. L&apos;identité du film est publique depuis le{" "}
            {publicationDay(entry.publie_le)}. Le statut à jour est celui du registre. {link}
          </p>
        </AlertDescription>
      </Alert>
    )
  }
  if (entry.etat === "revelee") {
    return (
      <Alert>
        <LibraryBigIcon />
        <AlertTitle>Identité publique dans le registre</AlertTitle>
        <AlertDescription>
          <p>
            Le passeport complet est consultable par tous depuis le {publicationDay(entry.publie_le)}. {link}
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
  const today = new Date().toISOString().slice(0, 10)

  return (
    <Alert>
      <LibraryBigIcon />
      <AlertTitle>Identité du film scellée dans le registre</AlertTitle>
      <AlertDescription>
        <div className="flex flex-col gap-3">
          <p>
            L&apos;entrée est publique : types d&apos;IA, énergie, empreinte. Le titre, le cinéaste et les sons
            deviennent publics au plus tard le <strong>{publicationDay(entry.publie_le)}</strong>
            {entry.jours_restants !== null && ` (${daysLeft(entry.jours_restants)})`}. {link}
          </p>
          <ul className="flex flex-col gap-0.5 text-xs text-muted-foreground">
            {entry.date_prevue && <li>Date de sortie prévue : {publicationDay(entry.date_prevue)}</li>}
            {entry.echeance && <li>Période en cours jusqu&apos;au {publicationDay(entry.echeance)}</li>}
            {entry.plafond_le && <li>Plafond de l&apos;embargo : {publicationDay(entry.plafond_le)}</li>}
            {entry.derniere_declaration_le && (
              <li>Dernière déclaration de non-sortie : {publicationDay(entry.derniere_declaration_le)}</li>
            )}
          </ul>
          {entry.action === null && (
            <p className="text-xs text-muted-foreground">
              Le renouvellement, ou la déclaration au plafond, sera possible dans les derniers jours avant le{" "}
              {entry.echeance ? publicationDay(entry.echeance) : "terme"}. Sans action de votre part, l&apos;identité
              est révélée à l&apos;échéance.
            </p>
          )}

          <div className="flex flex-wrap items-end gap-2">
            {entry.action && (
              <div className="flex flex-wrap items-end gap-2">
                <div className="flex flex-col gap-1">
                  <Label htmlFor={`new-date-${entry.id}`} className="text-xs">
                    Nouvelle date de sortie prévue (facultatif)
                  </Label>
                  <Input
                    id={`new-date-${entry.id}`}
                    type="date"
                    min={today}
                    value={newDate}
                    onChange={(e) => setNewDate(e.target.value)}
                    className="w-fit"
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
                    Renouveler l&apos;embargo
                  </Button>
                ) : (
                  <Button size="sm" disabled={act.isPending} onClick={() => setConfirm("declarer")}>
                    Déclarer : film non rendu public
                  </Button>
                )}
              </div>
            )}
            {entry.peut_lever && (
              <Button size="sm" variant="outline" disabled={act.isPending} onClick={() => setConfirm("lever")}>
                Révéler maintenant
              </Button>
            )}
          </div>
        </div>
      </AlertDescription>

      <AlertDialog open={confirm !== null} onOpenChange={(open) => !open && setConfirm(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {confirm === "lever" ? "Révéler l'identité du film ?" : "Déclarer que le film n'a pas été rendu public ?"}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {confirm === "lever"
                ? "Le titre, le cinéaste et les sons deviennent publics tout de suite. Cette action est définitive."
                : "L'entrée reste scellée pour une période. La date de cette déclaration est publique. Une fausse déclaration entraîne la révélation forcée, la révocation du passeport et la suspension de l'option d'embargo."}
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
              {confirm === "lever" ? "Révéler" : "Je déclare"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </Alert>
  )
}
