"use client"

import { useState } from "react"

import { PageHeader } from "@/components/app-shell/page-header"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Separator } from "@/components/ui/separator"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { date } from "@/lib/format"
import { useChangePassword, useMe, useUpdateProfile } from "@/lib/queries"

const PSEUDONYM_MIN = 2
const PSEUDONYM_MAX = 40
const PASSWORD_MIN = 8

export function ProfileView() {
  const me = useMe()
  const account = me.data?.account

  return (
    <>
      <PageHeader crumbs={[{ label: "Profil" }]} />
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-xl flex-col gap-8 px-6 py-10">
          {account ? (
            <>
              <PseudonymForm key={account.pseudonyme} current={account.pseudonyme} />
              <Separator />
              <PasswordForm />
              <Separator />
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
                <dt className="text-muted-foreground">Adresse e-mail</dt>
                <dd className="truncate">{account.email}</dd>
                <dt className="text-muted-foreground">Compte créé le</dt>
                <dd>{date(account.created_at)}</dd>
              </dl>
            </>
          ) : (
            <Skeleton className="h-64 w-full" />
          )}
        </div>
      </div>
    </>
  )
}

function PseudonymForm({ current }: { current: string }) {
  const update = useUpdateProfile()
  const [value, setValue] = useState(current)
  const [error, setError] = useState<string | null>(null)

  const clean = value.trim().replace(/\s+/g, " ")
  const unchanged = clean === current
  const message = error ?? (update.isError ? update.error.message : null)

  function submit(e: React.FormEvent) {
    e.preventDefault()
    if (clean.length < PSEUDONYM_MIN || clean.length > PSEUDONYM_MAX) {
      return setError(`Le pseudonyme doit contenir de ${PSEUDONYM_MIN} à ${PSEUDONYM_MAX} caractères.`)
    }
    setError(null)
    update.mutate(clean)
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">Pseudonyme</h1>
        <p className="text-sm text-muted-foreground">
          C&apos;est le nom affiché sur les sons que vous publiez, et il doit être unique. Si vous le changez, vos sons
          prennent le nouveau nom ; les kits déjà exportés gardent l&apos;ancien.
        </p>
      </div>
      <Field data-invalid={!!message || undefined}>
        <FieldLabel htmlFor="pseudonyme">Pseudonyme public</FieldLabel>
        <Input
          id="pseudonyme"
          value={value}
          maxLength={PSEUDONYM_MAX}
          autoComplete="nickname"
          aria-invalid={!!message || undefined}
          disabled={update.isPending}
          onChange={(e) => {
            setValue(e.target.value)
            setError(null)
            update.reset()
          }}
        />
        {message && <FieldError>{message}</FieldError>}
      </Field>
      <div>
        <Button type="submit" disabled={update.isPending || unchanged}>
          {update.isPending && <Spinner data-icon="inline-start" />}
          Enregistrer le pseudonyme
        </Button>
      </div>
    </form>
  )
}

type PasswordErrors = Partial<Record<"current" | "next" | "confirm", string>>

function PasswordForm() {
  const change = useChangePassword()
  const [current, setCurrent] = useState("")
  const [next, setNext] = useState("")
  const [confirm, setConfirm] = useState("")
  const [errors, setErrors] = useState<PasswordErrors>({})

  function submit(e: React.FormEvent) {
    e.preventDefault()
    const found: PasswordErrors = {}
    if (!current) found.current = "Saisissez votre mot de passe actuel."
    if (next.length < PASSWORD_MIN) {
      found.next = `Le nouveau mot de passe doit faire ${PASSWORD_MIN} caractères au moins.`
    } else if (next === current) {
      found.next = "Choisissez un mot de passe différent de l'actuel."
    }
    if (confirm !== next) found.confirm = "Les deux mots de passe ne correspondent pas."
    setErrors(found)
    if (Object.keys(found).length) return
    change.mutate(
      { mot_de_passe_actuel: current, nouveau_mot_de_passe: next },
      {
        onSuccess: () => {
          setCurrent("")
          setNext("")
          setConfirm("")
        },
      }
    )
  }

  const clear = (key: keyof PasswordErrors) => {
    setErrors((x) => ({ ...x, [key]: undefined }))
    change.reset()
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <h2 className="text-xl font-semibold tracking-tight">Mot de passe</h2>
        <p className="text-sm text-muted-foreground">
          Changer de mot de passe vous déconnecte de vos autres appareils. Vous restez connecté·e ici.
        </p>
      </div>
      <FieldGroup>
        <Field data-invalid={!!errors.current || undefined}>
          <FieldLabel htmlFor="mdp-actuel">Mot de passe actuel</FieldLabel>
          <Input
            id="mdp-actuel"
            type="password"
            value={current}
            maxLength={256}
            autoComplete="current-password"
            aria-invalid={!!errors.current || undefined}
            disabled={change.isPending}
            onChange={(e) => {
              setCurrent(e.target.value)
              clear("current")
            }}
          />
          {errors.current && <FieldError>{errors.current}</FieldError>}
        </Field>
        <Field data-invalid={!!errors.next || undefined}>
          <FieldLabel htmlFor="mdp-nouveau">Nouveau mot de passe</FieldLabel>
          <Input
            id="mdp-nouveau"
            type="password"
            value={next}
            maxLength={256}
            autoComplete="new-password"
            aria-invalid={!!errors.next || undefined}
            disabled={change.isPending}
            onChange={(e) => {
              setNext(e.target.value)
              clear("next")
            }}
          />
          <FieldDescription>{PASSWORD_MIN} caractères au moins.</FieldDescription>
          {errors.next && <FieldError>{errors.next}</FieldError>}
        </Field>
        <Field data-invalid={!!errors.confirm || undefined}>
          <FieldLabel htmlFor="mdp-confirmation">Confirmer le nouveau mot de passe</FieldLabel>
          <Input
            id="mdp-confirmation"
            type="password"
            value={confirm}
            maxLength={256}
            autoComplete="new-password"
            aria-invalid={!!errors.confirm || undefined}
            disabled={change.isPending}
            onChange={(e) => {
              setConfirm(e.target.value)
              clear("confirm")
            }}
          />
          {errors.confirm && <FieldError>{errors.confirm}</FieldError>}
        </Field>
      </FieldGroup>
      {change.isError && (
        <Alert variant="destructive">
          <AlertDescription>{change.error.message}</AlertDescription>
        </Alert>
      )}
      <div>
        <Button type="submit" disabled={change.isPending}>
          {change.isPending && <Spinner data-icon="inline-start" />}
          Changer le mot de passe
        </Button>
      </div>
    </form>
  )
}
