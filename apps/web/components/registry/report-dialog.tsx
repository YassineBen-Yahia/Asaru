"use client"

import { useState } from "react"
import { FlagIcon } from "lucide-react"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { useReportEntry } from "@/lib/queries"

/**
 * « Signaler » : anyone (a sound creator, a festival, a viewer) can report that a sealed film has been made public,
 * with a link and a date. No account needed. A report changes nothing by itself: an admin checks it first.
 */
export function ReportDialog({ publicId, label = "Signaler une sortie publique" }: { publicId?: string; label?: string }) {
  const [open, setOpen] = useState(false)
  const [lien, setLien] = useState("")
  const [day, setDay] = useState("")
  const [sound, setSound] = useState("")
  const [details, setDetails] = useState("")
  const report = useReportEntry()
  const today = new Date().toISOString().slice(0, 10)
  const valid = /^https?:\/\/\S+$/.test(lien.trim()) && day !== "" && day <= today

  function submit(e: React.FormEvent) {
    e.preventDefault()
    report.mutate(
      {
        lien: lien.trim(),
        date_publique: day,
        son_id: sound.trim() || undefined,
        public_id: publicId,
        precisions: details.trim() || undefined,
      },
      {
        onSuccess: () => {
          setOpen(false)
          setLien("")
          setDay("")
          setSound("")
          setDetails("")
        },
      }
    )
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) report.reset()
        setOpen(next)
      }}
    >
      <DialogTrigger asChild>
        <Button variant="outline" size="sm">
          <FlagIcon data-icon="inline-start" />
          {label}
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <form onSubmit={submit} className="flex flex-col gap-4">
          <DialogHeader>
            <DialogTitle>Signaler une sortie publique</DialogTitle>
            <DialogDescription>
              Vous avez vu un film dont l&apos;identité est scellée dans le registre, rendu public ailleurs ? Indiquez
              où et depuis quand. Une personne de l&apos;équipe vérifie le signalement avant toute décision : il ne
              change rien tout seul. Le registre atteste uniquement de ce qu&apos;Asaru a fait ; Asaru ne peut pas
              détecter à lui seul une sortie en dehors de la plateforme.
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="report-lien">Lien où le film est public</Label>
            <Input
              id="report-lien"
              type="url"
              required
              placeholder="https://"
              value={lien}
              onChange={(e) => setLien(e.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="report-date">Date de sortie publique</Label>
            <Input
              id="report-date"
              type="date"
              required
              max={today}
              value={day}
              onChange={(e) => setDay(e.target.value)}
              className="w-fit"
            />
          </div>
          {!publicId && (
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="report-son">Votre son (facultatif)</Label>
              <Input
                id="report-son"
                value={sound}
                maxLength={100}
                placeholder="Identifiant du son, depuis sa page dans la bibliothèque"
                onChange={(e) => setSound(e.target.value)}
              />
              <p className="text-xs text-muted-foreground">
                Si vous avez publié un son que ce film utilise, Asaru vérifie en interne quels films scellés l&apos;ont
                licencié.
              </p>
            </div>
          )}
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="report-precisions">Précisions (facultatif)</Label>
            <Textarea
              id="report-precisions"
              rows={3}
              maxLength={1000}
              value={details}
              onChange={(e) => setDetails(e.target.value)}
            />
          </div>
          {report.isError && (
            <Alert variant="destructive">
              <AlertDescription>{report.error.message}</AlertDescription>
            </Alert>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>
              Annuler
            </Button>
            <Button type="submit" disabled={!valid || report.isPending}>
              {report.isPending && <Spinner data-icon="inline-start" />}
              Envoyer le signalement
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
