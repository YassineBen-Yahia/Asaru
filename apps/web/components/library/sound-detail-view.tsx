"use client"

import { useState } from "react"
import { RotateCwIcon } from "lucide-react"

import { PageHeader } from "@/components/app-shell/page-header"
import {
  SoundBadges,
  SoundPlayer,
  VoicesNotChecked,
} from "@/components/library/sound-badges"
import {
  Alert,
  AlertAction,
  AlertDescription,
  AlertTitle,
} from "@/components/ui/alert"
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
import { Button, buttonVariants } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import type { LibrarySound } from "@/lib/api"
import { date } from "@/lib/format"
import {
  GUARANTEE_LABELS,
  NOTE_AUTHOR_LABELS,
  SOUND_STATUS_LABELS,
  consentLabel,
} from "@/lib/labels"
import { useSound, useWithdrawConsent, useWithdrawSound } from "@/lib/queries"

export function SoundDetailView({ id }: { id: string }) {
  const sound = useSound(id)
  const title = sound.data?.titre ?? "Son"

  return (
    <>
      <PageHeader
        crumbs={[
          { label: "Bibliothèque sonore", href: "/sons" },
          { label: title },
        ]}
      />
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-3xl flex-col gap-8 px-6 py-10">
          {sound.isPending && <Skeleton className="h-64 w-full" />}
          {sound.isError && (
            <Alert variant="destructive">
              <AlertTitle>Impossible d&apos;afficher ce son</AlertTitle>
              <AlertDescription>{sound.error.message}</AlertDescription>
              <AlertAction>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => sound.refetch()}
                >
                  <RotateCwIcon data-icon="inline-start" />
                  Réessayer
                </Button>
              </AlertAction>
            </Alert>
          )}
          {sound.data && <SoundDetail sound={sound.data} />}
        </div>
      </div>
    </>
  )
}

function SoundDetail({ sound }: { sound: LibrarySound }) {
  const mine = sound.origine === "createur"
  return (
    <>
      <div className="flex flex-col gap-3">
        <h1 className="text-xl font-semibold tracking-tight">{sound.titre}</h1>
        <SoundBadges sound={sound} />
        {sound.description && (
          <p className="text-sm leading-relaxed">{sound.description}</p>
        )}
        <SoundPlayer sound={sound} className="max-w-md" />
        {sound.file_available && (
          <p className="text-xs text-muted-foreground">
            Fichier d&apos;origine : la marque sonore des aperçus n&apos;est pas
            encore en place.
          </p>
        )}
      </div>

      <dl className="grid gap-x-6 gap-y-4 text-sm sm:grid-cols-[12rem_1fr]">
        <Row label="Créateur·rice">{sound.auteur ?? "À compléter"}</Row>
        <Row label="Lieu">{sound.lieu ?? "Non renseigné"}</Row>
        {sound.contexte && <Row label="Contexte">{sound.contexte}</Row>}
        <Row label="Mots-clés">{sound.tags.join(", ") || "Aucun"}</Row>
        <Row label="Sous-titre SME">
          <span className="font-mono text-xs">{sound.sme_fr}</span>
          <span className="block text-xs text-muted-foreground">
            {mine ? "Écrit par le créateur du son." : "Rédigé par l'équipe."}
          </span>
        </Row>
        <Row label="Voix reconnaissables">
          {sound.voix_identifiables == null ? (
            <VoicesNotChecked sound={sound} />
          ) : sound.voix_identifiables ? (
            "Oui"
          ) : (
            "Non"
          )}
        </Row>
        <Row label="Consentement à l'entraînement">{consentLabel(sound)}</Row>
        <Row label="Licence">
          {mine ? (
            <span className="text-muted-foreground">
              Aucune licence émise : les pièces et les licences ne sont pas
              encore en place.
            </span>
          ) : (
            (sound.licence ?? "À compléter")
          )}
        </Row>
        <Row label="Statut">
          {SOUND_STATUS_LABELS[sound.statut]}
          {sound.statut === "publie" &&
            sound.publie_le &&
            mine &&
            `, le ${date(sound.publie_le)}`}
          {sound.statut === "retire" &&
            sound.retire_le &&
            `, le ${date(sound.retire_le)}`}
        </Row>
        {mine && sound.garanties.length > 0 && (
          <Row label="Garanties du créateur">
            <ul className="flex list-disc flex-col gap-1 pl-4">
              {sound.garanties.map((g) => (
                <li key={g}>{GUARANTEE_LABELS[g]}</li>
              ))}
            </ul>
            {sound.garanties_le && (
              <span className="mt-1 block text-xs text-muted-foreground">
                Données le {date(sound.garanties_le)}.
              </span>
            )}
          </Row>
        )}
        <Row label="Note culturelle">
          {sound.note ? (
            <span className="flex flex-col gap-1.5">
              <span className="text-xs font-medium">{sound.note.term}</span>
              <span className="border-l-2 border-sens pl-3">
                {sound.note.note_short}
              </span>
              {sound.note.note_long && (
                <span className="text-muted-foreground">
                  {sound.note.note_long}
                </span>
              )}
              <span className="text-xs text-muted-foreground">
                Note {NOTE_AUTHOR_LABELS[sound.note.redigee_par]}.
                {!sound.note.in_glossary &&
                  " Hors dictionnaire culturel : à vérifier."}
              </span>
            </span>
          ) : sound.glossary_ref ? (
            `Entrée « ${sound.glossary_ref} » du dictionnaire culturel.`
          ) : (
            <span className="text-muted-foreground">Aucune</span>
          )}
        </Row>
      </dl>

      {mine ? (
        <Withdrawals sound={sound} />
      ) : (
        <p className="border-t pt-6 text-sm text-muted-foreground">
          Son de l&apos;équipe : il se gère dans le dépôt
          (data/library/records.yaml), pas depuis cette page.
        </p>
      )}
    </>
  )
}

function Row({
  label,
  children,
}: {
  label: string
  children: React.ReactNode
}) {
  return (
    <>
      <dt className="text-muted-foreground">{label}</dt>
      <dd>{children}</dd>
    </>
  )
}

function Withdrawals({ sound }: { sound: LibrarySound }) {
  const [confirm, setConfirm] = useState<"son" | "consentement" | null>(null)
  const withdrawSound = useWithdrawSound()
  const withdrawConsent = useWithdrawConsent()
  const canWithdrawConsent =
    sound.consentement_entrainement === true && !sound.consentement_retire_le
  const close = () => setConfirm(null)

  if (sound.statut === "retire" && !canWithdrawConsent) return null

  return (
    <section className="flex flex-col gap-3 border-t pt-6">
      <h2 className="text-sm font-medium">Retraits</h2>
      <div className="flex flex-wrap gap-2">
        {sound.statut === "publie" && (
          <Button variant="outline" onClick={() => setConfirm("son")}>
            Retirer le son
          </Button>
        )}
        {canWithdrawConsent && (
          <Button variant="outline" onClick={() => setConfirm("consentement")}>
            Retirer le consentement à l&apos;entraînement
          </Button>
        )}
      </div>

      <AlertDialog
        open={confirm !== null}
        onOpenChange={(open) => !open && close()}
      >
        <AlertDialogContent>
          {confirm === "son" ? (
            <AlertDialogHeader>
              <AlertDialogTitle>Retirer « {sound.titre} » ?</AlertDialogTitle>
              <AlertDialogDescription>
                Le son ne sera plus proposé dans les nouveaux films. Les projets
                qui l&apos;ont déjà placé le gardent et peuvent toujours
                l&apos;exporter. Ce retrait est définitif.
              </AlertDialogDescription>
            </AlertDialogHeader>
          ) : (
            <AlertDialogHeader>
              <AlertDialogTitle>Retirer votre consentement ?</AlertDialogTitle>
              <AlertDialogDescription>
                Ce son ne servira à aucun entraînement futur des modèles
                d&apos;Asaru. Un entraînement déjà fait ne peut pas être défait
                (Asaru n&apos;en a fait aucun à ce jour). Ce retrait est
                définitif.
              </AlertDialogDescription>
            </AlertDialogHeader>
          )}
          <AlertDialogFooter>
            <AlertDialogCancel>Annuler</AlertDialogCancel>
            <AlertDialogAction
              className={buttonVariants({ variant: "destructive" })}
              disabled={withdrawSound.isPending || withdrawConsent.isPending}
              onClick={(e) => {
                e.preventDefault()
                const action =
                  confirm === "son" ? withdrawSound : withdrawConsent
                action.mutate(sound.id, { onSuccess: close })
              }}
            >
              {confirm === "son" ? "Retirer le son" : "Retirer le consentement"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  )
}
