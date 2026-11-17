"use client"

import { useEffect, useRef } from "react"

function isTyping(target: EventTarget | null) {
  if (!(target instanceof HTMLElement)) return false
  return (
    target.isContentEditable ||
    ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName) ||
    // inside an open dialog or menu, keys belong to it
    !!target.closest("[role=dialog],[role=menu],[role=listbox][aria-multiselectable]")
  )
}

/** Single-key shortcuts (no modifier), ignored while typing. Keys are `KeyboardEvent.key` values. */
export function useHotkeys(map: Record<string, (e: KeyboardEvent) => void>, enabled = true) {
  const latest = useRef(map)
  useEffect(() => {
    latest.current = map
  })

  useEffect(() => {
    if (!enabled) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || isTyping(e.target)) return
      const key = e.key.length === 1 ? e.key.toLowerCase() : e.key
      const handler = latest.current[key]
      if (!handler) return
      e.preventDefault()
      handler(e)
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [enabled])
}
