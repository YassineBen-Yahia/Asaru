"use client"

import { useRouter } from "next/navigation"
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { FileAudioIcon, UploadIcon } from "lucide-react"
import { toast } from "sonner"

import { PageHeader } from "@/components/app-shell/page-header"
import { SoundNoteField } from "@/components/library/sound-note-field"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
  FieldLegend,
  FieldSet,
  FieldTitle,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Progress } from "@/components/ui/progress"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Textarea } from "@/components/ui/textarea"
import { publishSound, type GuaranteeKey, type SoundNote } from "@/lib/api"
import { previewPrice, priceLabel } from "@/lib/pricing"
import { bytes } from "@/lib/format"
import {
  GUARANTEE_LABELS,
  SME_MAX,
  requiredGuarantees,
  smeError,
} from "@/lib/labels"
import { keys, useMe, useSystem } from "@/lib/queries"
import { cn } from "@/lib/utils"

const ACCEPT = ".wav,.mp3,.flac,.ogg,.m4a,audio/*"

type FieldName =
  | "audio"
  | "titre"
  | "description"
  | "tags"
  | "lieu"
  | "sme"
  | "note"
  | "voix"
  | "consent"
  | "prix"
  | "garanties"
type Errors = Partial<Record<FieldName, string>>

const splitTags = (text: string) => [
  ...new Set(
    text
      .split(",")
      .map((t) => t.trim().toLowerCase())
      .filter(Boolean)
  ),
]

/** "true" / "false" from a radio group, null while unanswered: no default for a consent question. */
const yesNo = (v: string | null) => (v === null ? null : v === "oui")

export function PublishSoundView() {
  const router = useRouter()
  const qc = useQueryClient()
  const me = useMe().data
  const billing = useSystem().data?.billing

  const [file, setFile] = useState<File | null>(null)
  const [titre, setTitre] = useState("")
  const [description, setDescription] = useState("")
  const [tagsText, setTagsText] = useState("")
  const [lieu, setLieu] = useState("")
  const [contexte, setContexte] = useState("")
  const [sme, setSme] = useState("")
  const [note, setNote] = useState<SoundNote | null>(null)
  const [noteUndecided, setNoteUndecided] = useState(false)
  const [voix, setVoix] = useState<string | null>(null)
  const [consent, setConsent] = useState<string | null>(null)
  const [prixText, setPrixText] = useState("")
  const [garanties, setGaranties] = useState<Set<GuaranteeKey>>(new Set())
  const [errors, setErrors] = useState<Errors>({})
  const [progress, setProgress] = useState<number | null>(null)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const abort = useRef<AbortController | null>(null)

  const uploading = progress !== null
  const tags = splitTags(tagsText)
  const required = requiredGuarantees(
    yesNo(voix) === true,
    yesNo(consent) === true
  )
  const noteRequest = useMemo(
    () => ({ titre, description, tags: splitTags(tagsText), lieu, contexte }),
    [titre, description, tagsText, lieu, contexte]
  )
  const prix = prixText.trim() === "" ? null : Number(prixText)
  const prixValid = prix !== null && Number.isInteger(prix) && prix >= 0 && prix <= (billing?.prix_max_son ?? Infinity)
  const rate = billing ? (yesNo(consent) === true ? billing.commission_consentement : billing.commission) : null
  const shown = prixValid && rate !== null ? previewPrice(prix, rate) : null
  const onUndecidedChange = useCallback((u: boolean) => setNoteUndecided(u), [])
  const clear = (name: FieldName) =>
    setErrors((e) => ({ ...e, [name]: undefined }))

  function validate(): Errors {
    const found: Errors = {}
    if (!file) found.audio = "Choisissez l'enregistrement à publier."
    if (!titre.trim()) found.titre = "Donnez un titre au son."
    if (!description.trim()) found.description = "Décrivez ce qu'on entend."
    if (tags.length === 0)
      found.tags =
        "Ajoutez au moins un mot-clé : ils servent à proposer le son."
    if (!lieu.trim()) found.lieu = "Indiquez où le son a été enregistré."
    const sError = smeError(sme)
    if (sError) found.sme = sError
    if (noteUndecided)
      found.note = "Décidez de la note : gardez-la, réécrivez-la ou écartez-la."
    if (voix === null)
      found.voix = "Indiquez si des voix reconnaissables sont audibles."
    if (consent === null)
      found.consent = "Répondez à la question du consentement."
    if (!prixValid)
      found.prix = `Indiquez le prix en crédits : 0 pour un son gratuit, ${billing?.prix_max_son ?? 1000} au plus.`
    if (required.some((g) => !garanties.has(g)))
      found.garanties = "Cochez toutes les garanties avant de publier."
    return found
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    const found = validate()
    setErrors(found)
    if (Object.keys(found).length || !file) {
      document.querySelector<HTMLElement>("[aria-invalid=true]")?.focus()
      return
    }
    setSubmitError(null)
    setProgress(0)
    abort.current = new AbortController()
    try {
      const sound = await publishSound(
        {
          audio: file,
          titre,
          description,
          tags,
          lieu,
          contexte,
          prix: prix ?? 0,
          sme_fr: sme,
          voix_identifiables: voix === "oui",
          consentement_entrainement: consent === "oui",
          garanties: required,
          note,
        },
        setProgress,
        abort.current.signal
      )
      qc.setQueryData(keys.sound(sound.id), sound)
      qc.invalidateQueries({ queryKey: keys.library, exact: true })
      toast.success("Son publié dans la bibliothèque.")
      router.push(`/sons/${sound.id}`)
    } catch (err) {
      setProgress(null)
      if (err instanceof DOMException && err.name === "AbortError") return
      setSubmitError(
        err instanceof Error ? err.message : "La publication a échoué."
      )
    }
  }

  return (
    <>
      <PageHeader
        crumbs={[
          { label: "Bibliothèque sonore", href: "/sons" },
          { label: "Publier un son" },
        ]}
      />
      <div className="flex-1 overflow-y-auto">
        <form
          onSubmit={submit}
          noValidate
          className="mx-auto flex max-w-2xl flex-col gap-10 px-6 py-10"
        >
          <div className="flex flex-col gap-1">
            <h1 className="text-xl font-semibold tracking-tight">
              Publier un son
            </h1>
            <p className="text-sm text-muted-foreground">
              Un enregistrement réel, fait par vous. Il est publié dès
              l&apos;envoi et proposé aux cinéastes quand leur film manque de ce
              son. Vous pourrez le retirer à tout moment.
            </p>
          </div>

          {/* 1. Recording */}
          <Field data-invalid={!!errors.audio || undefined}>
            <FieldTitle>Enregistrement</FieldTitle>
            <AudioDropZone
              file={file}
              disabled={uploading}
              invalid={!!errors.audio}
              onFile={(f) => {
                setFile(f)
                clear("audio")
                if (!titre)
                  setTitre(
                    f.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ")
                  )
              }}
            />
            {errors.audio && <FieldError>{errors.audio}</FieldError>}
          </Field>

          {/* 2. Fiche */}
          <FieldSet>
            <FieldLegend>La fiche</FieldLegend>
            <FieldDescription>
              Elle sert à la recherche et dit aux cinéastes d&apos;où vient le
              son.
            </FieldDescription>
            <FieldGroup>
              <TextField
                id="titre"
                label="Titre"
                value={titre}
                max={120}
                error={errors.titre}
                disabled={uploading}
                placeholder="Souk El Attarine, un matin"
                onChange={(v) => {
                  setTitre(v)
                  clear("titre")
                }}
              />
              <Field data-invalid={!!errors.description || undefined}>
                <FieldLabel htmlFor="description">Description</FieldLabel>
                <Textarea
                  id="description"
                  rows={3}
                  maxLength={2000}
                  value={description}
                  disabled={uploading}
                  aria-invalid={!!errors.description || undefined}
                  placeholder="Marchands qui appellent, pas sur les pavés, un chariot au loin."
                  onChange={(e) => {
                    setDescription(e.target.value)
                    clear("description")
                  }}
                />
                {errors.description && (
                  <FieldError>{errors.description}</FieldError>
                )}
              </Field>
              <Field data-invalid={!!errors.tags || undefined}>
                <FieldLabel htmlFor="tags">Mots-clés</FieldLabel>
                <Input
                  id="tags"
                  value={tagsText}
                  disabled={uploading}
                  aria-invalid={!!errors.tags || undefined}
                  placeholder="souk, foule, marché, médina"
                  onChange={(e) => {
                    setTagsText(e.target.value)
                    clear("tags")
                  }}
                />
                <FieldDescription>Séparés par des virgules.</FieldDescription>
                {errors.tags && <FieldError>{errors.tags}</FieldError>}
              </Field>
              <div className="grid gap-6 sm:grid-cols-2">
                <TextField
                  id="lieu"
                  label="Lieu"
                  value={lieu}
                  max={200}
                  error={errors.lieu}
                  disabled={uploading}
                  placeholder="Tunis, médina"
                  onChange={(v) => {
                    setLieu(v)
                    clear("lieu")
                  }}
                />
                <TextField
                  id="contexte"
                  label="Contexte (facultatif)"
                  value={contexte}
                  max={200}
                  disabled={uploading}
                  placeholder="Matinée, jour de marché"
                  onChange={setContexte}
                />
              </div>
              {me && (
                <p className="text-sm text-muted-foreground">
                  Publié sous votre pseudonyme <strong className="font-medium text-foreground">{me.account.pseudonyme}</strong>
                  , affiché sur la fiche et dans le passeport des films qui utilisent le son.
                </p>
              )}
            </FieldGroup>
          </FieldSet>

          {/* 3. SME */}
          <FieldSet>
            <FieldLegend>Sous-titre SME</FieldLegend>
            <FieldDescription>
              Obligatoire. Il décrit le son aux spectateurs sourds ou
              malentendants : il rejoint leur couche de sous-titres chaque fois
              qu&apos;un film place ce son.
            </FieldDescription>
            <Field data-invalid={!!errors.sme || undefined}>
              <div className="flex items-baseline justify-between">
                <FieldLabel htmlFor="sme">Sous-titre</FieldLabel>
                <span
                  className={cn(
                    "text-xs text-muted-foreground tabular",
                    sme.trim().length > SME_MAX && "text-destructive"
                  )}
                >
                  {sme.trim().length} / {SME_MAX}
                </span>
              </div>
              <Input
                id="sme"
                value={sme}
                disabled={uploading}
                aria-invalid={!!errors.sme || undefined}
                placeholder="[Brouhaha du souk]"
                onChange={(e) => {
                  setSme(e.target.value)
                  clear("sme")
                }}
              />
              {errors.sme && <FieldError>{errors.sme}</FieldError>}
            </Field>
            <div
              className="flex aspect-[16/5] items-end justify-center rounded-lg bg-stage p-4"
              aria-hidden
            >
              <span className="rounded bg-black/70 px-2 py-0.5 text-center text-sm text-white">
                {sme.trim() || "[Brouhaha du souk]"}
              </span>
            </div>
            <ul className="flex list-disc flex-col gap-1 pl-5 text-sm text-muted-foreground">
              <li>Entre crochets : « [Brouhaha du souk] ».</li>
              <li>Une ligne de sous-titre au plus ({SME_MAX} caractères).</li>
              <li>
                Décrivez le son et sa source, au présent, sans prêter
                d&apos;émotion.
              </li>
              <li>Aucun nom de personne.</li>
            </ul>
          </FieldSet>

          {/* 4. Cultural note */}
          <FieldSet data-invalid={!!errors.note || undefined}>
            <FieldLegend>Note culturelle (facultative)</FieldLegend>
            <FieldDescription>
              Si ce son porte une référence qu&apos;un public étranger ne
              comprendra pas (youyous, appel à la prière, métier…), une note
              l&apos;accompagne. Le cinéaste qui place le son décide ensuite de
              la garder ou non.
            </FieldDescription>
            <SoundNoteField
              value={note}
              onChange={(n) => {
                setNote(n)
                clear("note")
              }}
              request={noteRequest}
              disabled={uploading}
              invalid={!!errors.note}
              onUndecidedChange={onUndecidedChange}
            />
            {errors.note && <FieldError>{errors.note}</FieldError>}
          </FieldSet>

          {/* 5. Voices and consent */}
          <FieldSet data-invalid={!!errors.voix || undefined}>
            <FieldLegend variant="label">
              Des voix reconnaissables sont-elles audibles ?
            </FieldLegend>
            <YesNo
              name="voix"
              value={voix}
              disabled={uploading}
              invalid={!!errors.voix}
              onChange={(v) => {
                setVoix(v)
                clear("voix")
              }}
            />
            {errors.voix && <FieldError>{errors.voix}</FieldError>}
          </FieldSet>

          <FieldSet data-invalid={!!errors.consent || undefined}>
            <FieldLegend variant="label">
              Consentez-vous à l&apos;entraînement des modèles d&apos;Asaru ?
            </FieldLegend>
            <ul className="flex list-disc flex-col gap-1 pl-5 text-sm text-muted-foreground">
              <li>
                Seulement pour les modèles propres à Asaru : reconnaissance de
                la darija et recherche de sons.
              </li>
              <li>
                Jamais pour cloner ou synthétiser une voix, ni pour vendre ou
                partager vos sons à des tiers.
              </li>
              <li>
                Vous pourrez retirer votre consentement à tout moment. Le
                retrait arrête les entraînements futurs ; un entraînement déjà
                fait ne peut pas être défait.
              </li>
              <li>
                Votre réponse est affichée sur la fiche du son et dans le
                passeport des films qui l&apos;utilisent.
              </li>
            </ul>
            <p className="text-sm text-muted-foreground">
              Asaru n&apos;entraîne aucun modèle aujourd&apos;hui : votre
              réponse vaudra pour les entraînements futurs.
            </p>
            <YesNo
              name="consent"
              value={consent}
              disabled={uploading}
              invalid={!!errors.consent}
              onChange={(v) => {
                setConsent(v)
                clear("consent")
              }}
            />
            {errors.consent && <FieldError>{errors.consent}</FieldError>}
          </FieldSet>

          {/* 5b. Price */}
          <FieldSet data-invalid={!!errors.prix || undefined}>
            <FieldLegend>Prix</FieldLegend>
            <FieldDescription>
              Chaque licence vendue vous rapporte ce prix en gains. Asaru ajoute sa commission : le cinéaste voit le
              prix commission comprise. Vous pourrez modifier votre prix à tout moment ; les licences déjà vendues ne
              changent pas. Montants provisoires.
            </FieldDescription>
            <Field data-invalid={!!errors.prix || undefined}>
              <FieldLabel htmlFor="prix">Votre prix, en crédits (0 = gratuit)</FieldLabel>
              <Input
                id="prix"
                inputMode="numeric"
                value={prixText}
                className="max-w-40"
                aria-invalid={!!errors.prix || undefined}
                disabled={uploading}
                onChange={(e) => {
                  setPrixText(e.target.value)
                  clear("prix")
                }}
              />
              {shown && billing && (
                <FieldDescription aria-live="polite">
                  {shown.total === 0
                    ? "Gratuit pour le cinéaste. Le son reste licencié par projet, sans commission."
                    : `Le cinéaste verra ${priceLabel(shown)}, dont ${shown.commission} de commission Asaru.`}
                  {shown.total > 0 &&
                    yesNo(consent) === true &&
                    " Commission réduite : vous avez consenti à l'entraînement."}
                </FieldDescription>
              )}
              {errors.prix && <FieldError>{errors.prix}</FieldError>}
            </Field>
          </FieldSet>

          {/* 6. Guarantees */}
          <FieldSet data-invalid={!!errors.garanties || undefined}>
            <FieldLegend>Vos garanties</FieldLegend>
            <FieldDescription>
              Le son est publié sans relecture préalable : vous en répondez.
            </FieldDescription>
            <FieldGroup className="gap-3">
              {required.map((g) => (
                <Field key={g} orientation="horizontal">
                  <Checkbox
                    id={`garantie-${g}`}
                    checked={garanties.has(g)}
                    disabled={uploading}
                    aria-invalid={
                      (!!errors.garanties && !garanties.has(g)) || undefined
                    }
                    onCheckedChange={(v) => {
                      const next = new Set(garanties)
                      if (v === true) next.add(g)
                      else next.delete(g)
                      setGaranties(next)
                      clear("garanties")
                    }}
                  />
                  <FieldLabel htmlFor={`garantie-${g}`} className="font-normal">
                    {GUARANTEE_LABELS[g]}
                  </FieldLabel>
                </Field>
              ))}
            </FieldGroup>
            {errors.garanties && <FieldError>{errors.garanties}</FieldError>}
          </FieldSet>

          {submitError && (
            <Alert variant="destructive">
              <AlertTitle>La publication a échoué</AlertTitle>
              <AlertDescription>{submitError}</AlertDescription>
            </Alert>
          )}

          <div className="flex flex-col gap-3 border-t pt-6">
            {uploading ? (
              <div className="flex items-center gap-4">
                <div className="flex flex-1 flex-col gap-1.5">
                  <div className="flex justify-between text-sm">
                    <span>
                      {progress < 1
                        ? "Envoi de l'enregistrement…"
                        : "Vérification du fichier…"}
                    </span>
                    <span className="text-muted-foreground tabular">
                      {Math.round(progress * 100)} %
                    </span>
                  </div>
                  <Progress
                    value={progress * 100}
                    aria-label="Envoi de l'enregistrement"
                  />
                </div>
                {progress < 1 && (
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => abort.current?.abort()}
                  >
                    Annuler
                  </Button>
                )}
              </div>
            ) : (
              <div className="flex justify-end">
                <Button type="submit">Publier le son</Button>
              </div>
            )}
          </div>
        </form>
      </div>
    </>
  )
}

function TextField({
  id,
  label,
  value,
  onChange,
  max,
  error,
  disabled,
  placeholder,
  description,
}: {
  id: string
  label: string
  value: string
  onChange: (v: string) => void
  max: number
  error?: string
  disabled?: boolean
  placeholder?: string
  description?: string
}) {
  return (
    <Field data-invalid={!!error || undefined}>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Input
        id={id}
        value={value}
        maxLength={max}
        disabled={disabled}
        placeholder={placeholder}
        aria-invalid={!!error || undefined}
        onChange={(e) => onChange(e.target.value)}
      />
      {description && <FieldDescription>{description}</FieldDescription>}
      {error && <FieldError>{error}</FieldError>}
    </Field>
  )
}

function YesNo({
  name,
  value,
  onChange,
  disabled,
  invalid,
}: {
  name: string
  value: string | null
  onChange: (v: string) => void
  disabled?: boolean
  invalid?: boolean
}) {
  return (
    <RadioGroup
      value={value ?? ""}
      onValueChange={onChange}
      disabled={disabled}
      className="flex gap-6"
      aria-invalid={invalid || undefined}
    >
      {(["oui", "non"] as const).map((v) => (
        <Field key={v} orientation="horizontal" className="w-auto">
          <RadioGroupItem
            value={v}
            id={`${name}-${v}`}
            aria-invalid={invalid || undefined}
          />
          <FieldLabel htmlFor={`${name}-${v}`} className="font-normal">
            {v === "oui" ? "Oui" : "Non"}
          </FieldLabel>
        </Field>
      ))}
    </RadioGroup>
  )
}

function AudioDropZone({
  file,
  onFile,
  invalid,
  disabled,
}: {
  file: File | null
  onFile: (file: File) => void
  invalid?: boolean
  disabled?: boolean
}) {
  const inputId = useId()
  const input = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const preview = useMemo(
    () => (file ? URL.createObjectURL(file) : null),
    [file]
  )
  useEffect(
    () => () => {
      if (preview) URL.revokeObjectURL(preview)
    },
    [preview]
  )

  const pick = (files: FileList | null) => {
    const f = files?.[0]
    if (f) onFile(f)
  }
  const browse = (
    <input
      ref={input}
      id={inputId}
      type="file"
      accept={ACCEPT}
      aria-label="Enregistrement"
      className="sr-only"
      disabled={disabled}
      aria-invalid={invalid || undefined}
      onChange={(e) => pick(e.target.files)}
    />
  )

  if (file && preview) {
    return (
      <div className="flex flex-col gap-3 rounded-lg border bg-card p-3">
        <div className="flex items-center gap-3">
          <FileAudioIcon
            className="size-5 shrink-0 text-muted-foreground"
            aria-hidden
          />
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium">{file.name}</p>
            <p className="text-sm text-muted-foreground tabular">
              {bytes(file.size)}
            </p>
          </div>
          {browse}
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={disabled}
            onClick={() => input.current?.click()}
          >
            Changer
          </Button>
        </div>
        {/* Local playback, before anything is sent */}
        <audio
          controls
          src={preview}
          className="h-8 w-full"
          aria-label="Réécouter avant l'envoi"
        />
      </div>
    )
  }

  return (
    <label
      htmlFor={inputId}
      onDragOver={(e) => {
        e.preventDefault()
        setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault()
        setDragging(false)
        pick(e.dataTransfer.files)
      }}
      className={cn(
        "flex cursor-pointer flex-col items-center gap-3 rounded-lg border border-dashed px-6 py-10 text-center transition-colors",
        "hover:bg-muted/50 has-[:focus-visible]:border-ring has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50",
        dragging && "border-primary bg-primary/5",
        invalid && "border-destructive"
      )}
    >
      {browse}
      <span className="flex size-10 items-center justify-center rounded-full bg-muted text-muted-foreground">
        {dragging ? (
          <FileAudioIcon className="size-5" />
        ) : (
          <UploadIcon className="size-5" />
        )}
      </span>
      <span className="text-sm">
        <span className="font-medium text-primary">
          Choisissez un enregistrement
        </span>{" "}
        ou déposez-le ici
      </span>
      <span className="text-xs text-muted-foreground">
        WAV, MP3, FLAC, OGG ou M4A, jusqu&apos;à 50 Mo.
      </span>
    </label>
  )
}
