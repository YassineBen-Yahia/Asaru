"use client"

import { useEffect, useId, useMemo, useRef, useState } from "react"
import { FileVideoIcon, UploadIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { bytes, duration } from "@/lib/format"
import { cn } from "@/lib/utils"

export function VideoDropZone({
  file,
  onFile,
  invalid,
  disabled,
  describedBy,
  onDuration,
}: {
  file: File | null
  onFile: (file: File) => void
  /** The clip's length once the browser has read it (null: it cannot read this format). */
  onDuration?: (file: File, seconds: number | null) => void
  invalid?: boolean
  disabled?: boolean
  describedBy?: string
}) {
  const inputId = useId()
  const input = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  // Duration is read from the preview's metadata and only valid for the file it was read from.
  const [meta, setMeta] = useState<{ file: File; length: number } | null>(null)
  const length = meta?.file === file ? meta.length : null

  const preview = useMemo(() => (file ? URL.createObjectURL(file) : null), [file])
  useEffect(() => () => {
    if (preview) URL.revokeObjectURL(preview)
  }, [preview])

  const pick = (files: FileList | null) => {
    const f = files?.[0]
    if (f) onFile(f)
  }

  const browse = (
    <input
      ref={input}
      id={inputId}
      type="file"
      accept="video/*"
      aria-label="Clip vidéo"
      className="sr-only"
      disabled={disabled}
      aria-describedby={describedBy}
      aria-invalid={invalid || undefined}
      onChange={(e) => pick(e.target.files)}
    />
  )

  if (file && preview) {
    return (
      <div className="flex items-center gap-4 rounded-lg border bg-card p-3">
        <video
          src={preview}
          muted
          preload="metadata"
          onLoadedMetadata={(e) => {
            const seconds = e.currentTarget.duration
            setMeta({ file, length: seconds })
            onDuration?.(file, Number.isFinite(seconds) && seconds > 0 ? seconds : null)
          }}
          onError={() => onDuration?.(file, null)}
          className="aspect-video w-36 shrink-0 rounded-md bg-stage object-cover"
        />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium">{file.name}</p>
          <p className="tabular text-sm text-muted-foreground">
            {bytes(file.size)}
            {length != null && Number.isFinite(length) && <>, {duration(length)}</>}
          </p>
        </div>
        {browse}
        <Button variant="outline" size="sm" disabled={disabled} onClick={() => input.current?.click()}>
          Changer
        </Button>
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
        {dragging ? <FileVideoIcon className="size-5" /> : <UploadIcon className="size-5" />}
      </span>
      <span className="text-sm">
        <span className="font-medium text-primary">Choisissez un clip</span> ou déposez-le ici
      </span>
      <span className="text-xs text-muted-foreground">MP4, MOV, MKV… Fiction ou documentaire, de toute durée.</span>
    </label>
  )
}
