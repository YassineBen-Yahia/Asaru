"use client"

import Link from "next/link"
import { useMemo, useState } from "react"
import {
  CircleAlertIcon,
  LockIcon,
  SearchIcon,
  ShoppingCartIcon,
  TriangleAlertIcon,
} from "lucide-react"

import { SoundBadges, SoundPlayer } from "@/components/library/sound-badges"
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
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldLabel,
  FieldTitle,
} from "@/components/ui/field"
import {
  InputGroup,
  InputGroupAddon,
  InputGroupInput,
} from "@/components/ui/input-group"
import { Label } from "@/components/ui/label"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Spinner } from "@/components/ui/spinner"
import { Switch } from "@/components/ui/switch"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import type { LibrarySound } from "@/lib/api"
import { priceLabel } from "@/lib/pricing"
import { useBuyLicence, useProjectLicences } from "@/lib/queries"
import { pickerResults, type PriceFilter } from "@/lib/sound-search"

/**
 * Search and choose a sound from the whole library. Used for an AI point (the AI's candidates come first and
 * carry a badge) and for a sound added by hand (no candidates). Playing a sound never selects it.
 */
export function SoundPicker({
  projectId,
  sounds,
  candidateIds,
  value,
  onChange,
  keepId,
  isLocked,
}: {
  projectId: string
  sounds: LibrarySound[]
  candidateIds: string[]
  value: string | null
  onChange: (id: string) => void
  /** A sound already placed here: it stays listed even if its creator withdrew it. */
  keepId: string | null
  isLocked: (id: string | null) => boolean
}) {
  const [query, setQuery] = useState("")
  const [price, setPrice] = useState<PriceFilter>("tous")
  const [mine, setMine] = useState(false)
  const licensed = useProjectLicences(projectId).data?.sons

  const { suggested, others } = useMemo(
    () => pickerResults(sounds, { query, price, mine, candidateIds, keepId }),
    [sounds, query, price, mine, candidateIds, keepId]
  )
  const count = suggested.length + others.length
  const filtered = query.trim() !== "" || price !== "tous" || mine

  const row = (s: LibrarySound) => (
    <SoundRow
      key={s.id}
      sound={s}
      projectId={projectId}
      locked={isLocked(s.id)}
      licensed={licensed?.includes(s.id) ?? false}
      suggested={candidateIds.includes(s.id)}
    />
  )

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-2">
        <InputGroup>
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
          <InputGroupInput
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Rechercher un son : titre, lieu, mot-clé…"
            aria-label="Rechercher un son"
          />
        </InputGroup>
        <div className="flex flex-wrap items-center gap-3">
          <ToggleGroup
            type="single"
            size="sm"
            variant="outline"
            spacing={0}
            value={price}
            onValueChange={(v) => v && setPrice(v as PriceFilter)}
            aria-label="Filtrer par prix"
          >
            <ToggleGroupItem value="tous">Tous</ToggleGroupItem>
            <ToggleGroupItem value="gratuits">Gratuits</ToggleGroupItem>
            <ToggleGroupItem value="payants">Payants</ToggleGroupItem>
          </ToggleGroup>
          <div className="flex items-center gap-2">
            <Switch id="picker-mine" checked={mine} onCheckedChange={setMine} />
            <Label htmlFor="picker-mine" className="font-normal">
              Mes sons
            </Label>
          </div>
        </div>
        <p className="sr-only" aria-live="polite">
          {count} son{count > 1 ? "s" : ""} trouvé{count > 1 ? "s" : ""}
        </p>
      </div>

      {count === 0 ? (
        <div className="flex flex-col items-start gap-2 py-2">
          <p className="text-sm text-muted-foreground">
            Aucun son ne correspond.
          </p>
          {filtered && (
            <Button
              variant="outline"
              size="xs"
              onClick={() => {
                setQuery("")
                setPrice("tous")
                setMine(false)
              }}
            >
              Effacer les filtres
            </Button>
          )}
        </div>
      ) : (
        <RadioGroup
          value={value ?? ""}
          onValueChange={onChange}
          aria-label="Son à placer"
          className="gap-4"
        >
          {suggested.length > 0 && (
            <section className="flex flex-col gap-3">
              <h3 className="text-xs font-medium text-muted-foreground">
                Suggérés par l&apos;IA
                {suggested.length > 1 ? ", du plus au moins pertinent" : ""}
              </h3>
              {suggested.map(row)}
            </section>
          )}
          {others.length > 0 && (
            <section className="flex flex-col gap-3">
              <h3 className="text-xs font-medium text-muted-foreground">
                {query.trim()
                  ? `Résultats (${others.length})`
                  : `Toute la bibliothèque (${others.length})`}
              </h3>
              {others.map(row)}
            </section>
          )}
        </RadioGroup>
      )}
    </div>
  )
}

function SoundRow({
  sound,
  projectId,
  locked,
  licensed,
  suggested,
}: {
  sound: LibrarySound
  projectId: string
  locked: boolean
  licensed: boolean
  suggested: boolean
}) {
  const inputId = `sound-${sound.id}`
  // A paying sound that is neither the user's own nor already licensed in this project can be bought here.
  const buyable =
    sound.file_available &&
    sound.statut !== "retire" &&
    sound.prix_detail.total > 0 &&
    !sound.est_a_moi &&
    !licensed
  return (
    <div className="flex flex-col gap-1.5">
      <FieldLabel htmlFor={inputId}>
        <Field orientation="horizontal">
          <RadioGroupItem value={sound.id} id={inputId} />
          <FieldContent>
            <FieldTitle>{sound.titre}</FieldTitle>
            <FieldDescription className="flex flex-col gap-1.5">
              <span className="flex flex-wrap items-center gap-1.5">
                {suggested && <Badge>Suggéré par l&apos;IA</Badge>}
                <Badge
                  variant={
                    sound.prix_detail.total === 0 ? "secondary" : "outline"
                  }
                >
                  {licensed && sound.prix_detail.total > 0
                    ? "Licence achetée"
                    : priceLabel(sound.prix_detail)}
                </Badge>
              </span>
              <SoundBadges sound={sound} />
              <span>
                {sound.auteur ? `Par ${sound.auteur}` : "Auteur·rice non renseigné·e"}
                {sound.lieu ? `, ${sound.lieu}` : ""}
              </span>
              {sound.prix_detail.total > 0 && !licensed && !sound.est_a_moi && (
                <span className="tabular">Débités à l&apos;export du kit.</span>
              )}
              {locked && (
                <span className="flex items-start gap-1.5 text-destructive">
                  <LockIcon className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                  Son payant : il se paie avec des crédits achetés, pas avec les
                  crédits offerts à l&apos;inscription.{" "}
                  <Link
                    href="/credits"
                    className="font-medium underline underline-offset-4"
                  >
                    Acheter des crédits
                  </Link>
                </span>
              )}
              {sound.statut === "retire" && (
                <span className="flex items-start gap-1.5 text-destructive">
                  <TriangleAlertIcon
                    className="mt-0.5 size-3.5 shrink-0"
                    aria-hidden
                  />
                  Retiré de la bibliothèque par son auteur·rice : il ne peut
                  plus être placé, sauf s&apos;il l&apos;était déjà ici.
                </span>
              )}
              {!sound.file_available && (
                <span className="flex items-start gap-1.5 text-destructive">
                  <TriangleAlertIcon
                    className="mt-0.5 size-3.5 shrink-0"
                    aria-hidden
                  />
                  Fichier pas encore disponible : ce son ne serait pas mixé dans
                  le film exporté.
                </span>
              )}
              {sound.voix_identifiables == null && (
                <span className="flex items-start gap-1.5">
                  <CircleAlertIcon
                    className="mt-0.5 size-3.5 shrink-0"
                    aria-hidden
                  />
                  Présence de voix reconnaissables : non vérifiée.
                </span>
              )}
            </FieldDescription>
          </FieldContent>
        </Field>
      </FieldLabel>
      {/* Outside the radio label, so playing a sound never picks it. */}
      {sound.file_available && (
        <SoundPlayer sound={sound} projectId={projectId} licensed={licensed} />
      )}
      {buyable && (
        <BuyLicence projectId={projectId} sound={sound} locked={locked} />
      )}
    </div>
  )
}

/** Buys the licence of a paying sound for this project, to hear it without the tag. Asks first: it spends credits. */
function BuyLicence({
  projectId,
  sound,
  locked,
}: {
  projectId: string
  sound: LibrarySound
  locked: boolean
}) {
  const [open, setOpen] = useState(false)
  const buy = useBuyLicence(projectId)
  return (
    <>
      <div className="flex flex-col items-start gap-1">
        <Button
          variant="outline"
          size="xs"
          disabled={locked || buy.isPending}
          onClick={() => setOpen(true)}
        >
          {buy.isPending ? (
            <Spinner data-icon="inline-start" />
          ) : (
            <ShoppingCartIcon data-icon="inline-start" />
          )}
          Acheter la licence, {priceLabel(sound.prix_detail)}
        </Button>
        <span className="text-[11px] text-muted-foreground">
          Pour l&apos;écouter sans signal sonore. L&apos;export ne vous la
          facturera pas une seconde fois.
        </span>
      </div>
      <AlertDialog open={open} onOpenChange={setOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              Acheter la licence de « {sound.titre} » ?
            </AlertDialogTitle>
            <AlertDialogDescription>
              {priceLabel(sound.prix_detail)} seront débités maintenant, pour ce
              projet uniquement. Vous l&apos;écouterez ensuite sans signal
              sonore, et l&apos;export ne le facturera plus. L&apos;achat
              n&apos;est pas remboursé si vous ne placez pas ce son.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Annuler</AlertDialogCancel>
            <AlertDialogAction
              disabled={buy.isPending}
              onClick={(e) => {
                e.preventDefault()
                buy.mutate(sound.id, { onSuccess: () => setOpen(false) })
              }}
            >
              Acheter la licence
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
