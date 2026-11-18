/**
 * Undo and redo for what is done on the timeline. A command knows how to do itself and how to revert itself (both
 * call the API); the stack keeps the last `LIMIT` of them in memory. No DOM, no React: the hook that wraps it lives
 * in `hooks/use-edit-history.ts`.
 */

export interface Command {
  label: string
  /** Does the edit (again). */
  run: () => Promise<void>
  /** Takes the edit back. */
  revert: () => Promise<void>
}

export const HISTORY_LIMIT = 50

export class EditHistory {
  private undoStack: Command[] = []
  private redoStack: Command[] = []
  private busy = false
  private listeners = new Set<() => void>()

  /** Bumped on every change, for `useSyncExternalStore`. */
  version = 0

  subscribe = (fn: () => void) => {
    this.listeners.add(fn)
    return () => {
      this.listeners.delete(fn)
    }
  }

  private changed() {
    this.version++
    this.listeners.forEach((fn) => fn())
  }

  get canUndo() {
    return this.undoStack.length > 0 && !this.busy
  }
  get canRedo() {
    return this.redoStack.length > 0 && !this.busy
  }
  get undoLabel() {
    return this.undoStack.at(-1)?.label
  }
  get redoLabel() {
    return this.redoStack.at(-1)?.label
  }

  /** Records an edit that was just done. A new edit forgets what could have been redone. */
  push(command: Command) {
    this.undoStack.push(command)
    if (this.undoStack.length > HISTORY_LIMIT) this.undoStack.shift()
    this.redoStack = []
    this.changed()
  }

  /** Takes back the last edit. A command that fails is dropped, so one stuck edit never blocks the older ones. */
  async undo(): Promise<boolean> {
    if (this.busy) return false
    const command = this.undoStack.pop()
    if (!command) return false
    return this.apply(command, "revert", this.redoStack)
  }

  async redo(): Promise<boolean> {
    if (this.busy) return false
    const command = this.redoStack.pop()
    if (!command) return false
    return this.apply(command, "run", this.undoStack)
  }

  private async apply(command: Command, how: "run" | "revert", then: Command[]): Promise<boolean> {
    this.busy = true
    this.changed()
    try {
      await command[how]()
      then.push(command)
      return true
    } catch {
      return false
    } finally {
      this.busy = false
      this.changed()
    }
  }

  clear() {
    this.undoStack = []
    this.redoStack = []
    this.changed()
  }
}
