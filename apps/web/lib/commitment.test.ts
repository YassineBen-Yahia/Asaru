import assert from "node:assert/strict"
import { test } from "node:test"

import { canonicalJson, commitment } from "./commitment.ts"

const entry = {
  titre: "Scène « du » souk",
  cineaste: "Amel",
  exporte_le: "2026-11-18T10:00:00+00:00",
  asaru_version: "0.1.0",
  sons: [{ titre: "Souk", nature: "reel", auteur: "Bilel", licence_id: "LIC-1" }],
  qui_a_fait_quoi: [{ element: "Sous-titres", mention: "générés par IA", detail: "d", ia: true }],
  energie: { estimation: null, mention: "non mesurée" },
  empreinte: "a".repeat(64),
  // not committed: they change after the export or never belong to the passport
  statut: "valide",
  etat: "revelee",
}

test("canonical JSON sorts keys and keeps accents, like the API", () => {
  assert.equal(canonicalJson({ b: 1, a: [true, null, "é"] }), '{"a":[true,null,"é"],"b":1}')
})

// The expected value was computed by `asaru.registry.store.commitment` (Python) on the same fields.
test("the commitment matches the API's value and ignores the fields it does not cover", async () => {
  const expected = "53d6028b69c02c4e9aec311334cfa6c9969459dc0a24b4a985c4c526ef9c06de"
  assert.equal(await commitment("ab".repeat(16), entry), expected)
  assert.equal(await commitment("ab".repeat(16), { ...entry, statut: "revoque" }), expected)
})

test("a changed field or salt changes the commitment", async () => {
  const expected = await commitment("ab".repeat(16), entry)
  assert.notEqual(await commitment("ab".repeat(16), { ...entry, titre: "Autre" }), expected)
  assert.notEqual(await commitment("cd".repeat(16), entry), expected)
})
