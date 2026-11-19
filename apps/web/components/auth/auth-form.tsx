"use client"

import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"
import { useState } from "react"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { safeNext, useLogin, useRegister } from "@/lib/queries"

type Mode = "connexion" | "inscription"
type Errors = Partial<Record<"email" | "password" | "pseudonyme", string>>

const COPY = {
  connexion: {
    title: "Se connecter",
    lead: "Retrouvez vos projets là où vous les avez laissés.",
    submit: "Se connecter",
    other: { href: "/inscription", text: "Pas encore de compte ?", link: "Créer un compte" },
  },
  inscription: {
    title: "Créer un compte",
    lead: "Des crédits vous sont offerts pour préparer votre premier film.",
    submit: "Créer mon compte",
    other: { href: "/connexion", text: "Déjà un compte ?", link: "Se connecter" },
  },
} as const

export function AuthForm({ mode }: { mode: Mode }) {
  const router = useRouter()
  const suite = useSearchParams().get("suite")
  const login = useLogin()
  const register = useRegister()
  const action = mode === "connexion" ? login : register

  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [pseudonyme, setPseudonyme] = useState("")
  const [errors, setErrors] = useState<Errors>({})
  const copy = COPY[mode]

  function submit(e: React.FormEvent) {
    e.preventDefault()
    const found: Errors = {}
    if (!email.includes("@")) found.email = "Cette adresse e-mail ne semble pas valide."
    if (!password) found.password = "Saisissez votre mot de passe."
    else if (mode === "inscription" && password.length < 8) {
      found.password = "Choisissez un mot de passe d'au moins 8 caractères."
    }
    if (mode === "inscription" && pseudonyme.trim().length < 2) {
      found.pseudonyme = "Choisissez un pseudonyme d'au moins 2 caractères."
    }
    setErrors(found)
    if (Object.keys(found).length) return

    const done = { onSuccess: () => router.replace(safeNext(suite)) }
    if (mode === "connexion") login.mutate({ email, password }, done)
    else register.mutate({ email, password, pseudonyme: pseudonyme.trim() }, done)
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-6">
      <div className="flex flex-col gap-1.5">
        <h1 className="text-2xl font-semibold tracking-tight">{copy.title}</h1>
        <p className="text-sm text-muted-foreground">{copy.lead}</p>
      </div>

      <FieldGroup>
        {mode === "inscription" && (
          <Field data-invalid={!!errors.pseudonyme || undefined}>
            <FieldLabel htmlFor="pseudonyme">Pseudonyme public</FieldLabel>
            <Input
              id="pseudonyme"
              value={pseudonyme}
              maxLength={40}
              autoComplete="nickname"
              aria-invalid={!!errors.pseudonyme || undefined}
              disabled={action.isPending}
              onChange={(e) => {
                setPseudonyme(e.target.value)
                setErrors((x) => ({ ...x, pseudonyme: undefined }))
              }}
            />
            <FieldDescription>
              C&apos;est le nom affiché sur les sons que vous publiez. Il doit être unique ; vous pourrez le changer
              plus tard.
            </FieldDescription>
            {errors.pseudonyme && <FieldError>{errors.pseudonyme}</FieldError>}
          </Field>
        )}

        <Field data-invalid={!!errors.email || undefined}>
          <FieldLabel htmlFor="email">Adresse e-mail</FieldLabel>
          <Input
            id="email"
            type="email"
            value={email}
            autoComplete="email"
            aria-invalid={!!errors.email || undefined}
            disabled={action.isPending}
            onChange={(e) => {
              setEmail(e.target.value)
              setErrors((x) => ({ ...x, email: undefined }))
            }}
          />
          {errors.email && <FieldError>{errors.email}</FieldError>}
        </Field>

        <Field data-invalid={!!errors.password || undefined}>
          <FieldLabel htmlFor="password">Mot de passe</FieldLabel>
          <Input
            id="password"
            type="password"
            value={password}
            maxLength={256}
            autoComplete={mode === "connexion" ? "current-password" : "new-password"}
            aria-invalid={!!errors.password || undefined}
            disabled={action.isPending}
            onChange={(e) => {
              setPassword(e.target.value)
              setErrors((x) => ({ ...x, password: undefined }))
            }}
          />
          {mode === "inscription" && (
            <FieldDescription>8 caractères au moins.</FieldDescription>
          )}
          {errors.password && <FieldError>{errors.password}</FieldError>}
        </Field>
      </FieldGroup>

      {action.isError && (
        <Alert variant="destructive">
          <AlertDescription>{action.error.message}</AlertDescription>
        </Alert>
      )}

      <Button type="submit" disabled={action.isPending}>
        {action.isPending && <Spinner data-icon="inline-start" />}
        {copy.submit}
      </Button>

      <p className="text-center text-sm text-muted-foreground">
        {copy.other.text}{" "}
        <Link
          href={suite ? `${copy.other.href}?suite=${encodeURIComponent(suite)}` : copy.other.href}
          className="font-medium text-foreground underline underline-offset-4"
        >
          {copy.other.link}
        </Link>
      </p>
    </form>
  )
}
