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
import { DatePicker } from "@/components/ui/date-picker"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { todayDay } from "@/lib/day"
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
  const today = todayDay()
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
              Un film dont le titre est secret dans le registre a été montré en public ? Dites-nous où et depuis
              quand. L&apos;équipe d&apos;Asaru vérifie chaque signalement avant de prendre une décision.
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
            <DatePicker id="report-date" value={day} max={today} onChange={setDay} />
          </div>
          {!publicId && (
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="report-son">Votre son (facultatif)</Label>
              <Input
                id="report-son"
                value={sound}
                maxLength={100}
                placeholder="L'identifiant affiché sur la page du son"
                onChange={(e) => setSound(e.target.value)}
              />
              <p className="text-xs text-muted-foreground">
                Si ce film utilise un son que vous avez publié, nous retrouverons les films secrets qui l&apos;ont
                choisi.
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
