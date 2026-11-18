"use client"

import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { MAX_CHARS, MAX_LINES, cleanText, textProblem } from "@/lib/subtitle-text"
import { cn } from "@/lib/utils"

/** The text of one subtitle line: validated like the API does, saved with the button or Ctrl+Entrée. */
export function LineEditor({
  initial,
  label,
  pending,
  onSave,
  onCancel,
  submitLabel = "Enregistrer",
}: {
  initial: string
  label: string
  pending: boolean
  onSave: (text: string) => void
  onCancel: () => void
  submitLabel?: string
}) {
  const [text, setText] = useState(initial)
  const error = textProblem(text)
  // An empty box is the starting point of a new line: not worth an error before the user typed anything.
  const shownError = text.trim() === "" && initial === "" ? null : error

  function submit() {
    if (error || pending) return
    onSave(cleanText(text).join("\n"))
  }

  return (
    <form
      className="flex flex-col gap-2 rounded-md border bg-card p-2.5"
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <Textarea
        autoFocus
        rows={2}
        value={text}
        aria-label={label}
        aria-invalid={!!shownError || undefined}
        placeholder="Texte du sous-titre"
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Escape") onCancel()
          if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) submit()
        }}
      />
      <p className={cn("text-xs", shownError ? "text-destructive" : "text-muted-foreground")}>
        {shownError ?? `${label}. ${MAX_LINES} lignes de ${MAX_CHARS} caractères au plus. Les horaires se règlent sur la frise.`}
      </p>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" size="sm" onClick={onCancel}>
          Annuler
        </Button>
        <Button type="submit" size="sm" disabled={!!error || pending}>
          {pending && <Spinner data-icon="inline-start" />}
          {submitLabel}
        </Button>
      </div>
    </form>
  )
}
