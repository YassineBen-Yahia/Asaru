"use client"

import { useState, useSyncExternalStore } from "react"

import { EditHistory } from "@/lib/edit-history"

/** One undo/redo history for the workspace; the component re-renders when it changes. */
export function useEditHistory() {
  const [history] = useState(() => new EditHistory())
  useSyncExternalStore(
    history.subscribe,
    () => history.version,
    () => 0
  )
  return history
}
