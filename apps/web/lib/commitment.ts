/**
 * The salted commitment of a revealed registry entry: SHA-256 of the salt followed by the canonical JSON (keys sorted,
 * no spaces, non-ASCII kept as is) of the fields the entry shows. It mirrors `registry.store.commitment` in the API:
 * anyone can recompute it, in the browser or with any SHA-256 tool, and compare it with the value published when the
 * entry was sealed.
 */
export const COMMITTED_KEYS = [
  "titre",
  "cineaste",
  "exporte_le",
  "asaru_version",
  "sons",
  "qui_a_fait_quoi",
  "energie",
  "empreinte",
] as const

export function canonicalJson(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonicalJson).join(",")}]`
  if (value !== null && typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
    return `{${entries.map(([k, v]) => `${JSON.stringify(k)}:${canonicalJson(v)}`).join(",")}}`
  }
  return JSON.stringify(value)
}

export async function commitment(salt: string, entry: Record<string, unknown>): Promise<string> {
  const committed: Record<string, unknown> = {}
  for (const key of COMMITTED_KEYS) committed[key] = entry[key]
  const bytes = new TextEncoder().encode(salt + canonicalJson(committed))
  const digest = await crypto.subtle.digest("SHA-256", bytes)
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("")
}
