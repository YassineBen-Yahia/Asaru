import assert from "node:assert/strict"
import { test } from "node:test"

import type { LibrarySound } from "./api.ts"
import {
  fold,
  pickerResults,
  searchSounds,
  type PickerOptions,
} from "./sound-search.ts"

let n = 0
function sound(
  p: Partial<LibrarySound> & { titre: string },
  total = 0
): LibrarySound {
  n += 1
  return {
    id: `s${n}`,
    tags: [],
    lieu: null,
    auteur: null,
    description: null,
    contexte: null,
    sme_fr: "Brouhaha",
    statut: "publie",
    est_a_moi: false,
    prix_detail: { createur: total, commission: 0, total },
    ...p,
  } as LibrarySound
}

const titles = (list: LibrarySound[]) => list.map((s) => s.titre)

test("fold removes accents and case", () => {
  assert.equal(fold("Fête À Tunis"), "fete a tunis")
})

test("an accent-free query finds an accented title", () => {
  const found = searchSounds(
    [sound({ titre: "Fête du village" }), sound({ titre: "Pas de pierre" })],
    "fete"
  )
  assert.deepEqual(titles(found), ["Fête du village"])
})

test("one typo is tolerated in a word of 5+ letters", () => {
  const found = searchSounds(
    [sound({ titre: "Ambiance de marché" })],
    "ambience"
  )
  assert.deepEqual(titles(found), ["Ambiance de marché"])
})

test("a short word is never fuzzy", () => {
  assert.deepEqual(searchSounds([sound({ titre: "pis" })], "pas"), [])
})

test("every word must match", () => {
  const list = [
    sound({ titre: "Souk du matin" }),
    sound({ titre: "Souk du soir" }),
  ]
  assert.deepEqual(titles(searchSounds(list, "souk matin")), ["Souk du matin"])
})

test("a title hit ranks above a description-only hit", () => {
  const list = [
    sound({ titre: "Autre", description: "un marché animé" }),
    sound({ titre: "Marché animé" }),
  ]
  assert.deepEqual(titles(searchSounds(list, "marche")), [
    "Marché animé",
    "Autre",
  ])
})

test("a blank query keeps the input order", () => {
  const list = [sound({ titre: "b" }), sound({ titre: "a" })]
  assert.deepEqual(titles(searchSounds(list, "")), ["b", "a"])
  assert.deepEqual(titles(searchSounds(list, "   ")), ["b", "a"])
})

test("regex characters are plain text and never throw", () => {
  const list = [sound({ titre: "Souk" })]
  assert.deepEqual(searchSounds(list, "a(b"), [])
  assert.deepEqual(searchSounds(list, "["), [])
})

const opts: PickerOptions = {
  query: "",
  price: "tous",
  mine: false,
  candidateIds: [],
  keepId: null,
}

test("withdrawn sounds are hidden unless kept", () => {
  const gone = sound({ titre: "Retiré", statut: "retire" })
  const there = sound({ titre: "Là" })
  assert.deepEqual(titles(pickerResults([gone, there], opts).others), ["Là"])
  assert.deepEqual(
    titles(pickerResults([gone, there], { ...opts, keepId: gone.id }).others),
    ["Là", "Retiré"]
  )
})

test("price and mine filters", () => {
  const free = sound({ titre: "Libre" }, 0)
  const paid = sound({ titre: "Payant" }, 5)
  const own = sound({ titre: "Le mien", est_a_moi: true }, 5)
  assert.deepEqual(
    titles(
      pickerResults([free, paid, own], { ...opts, price: "gratuits" }).others
    ),
    ["Libre"]
  )
  assert.deepEqual(
    titles(
      pickerResults([free, paid, own], { ...opts, price: "payants" }).others
    ),
    ["Le mien", "Payant"]
  )
  assert.deepEqual(
    titles(pickerResults([free, paid, own], { ...opts, mine: true }).others),
    ["Le mien"]
  )
})

test("a blank query puts the AI candidates first, in the AI order", () => {
  const a = sound({ titre: "A" })
  const b = sound({ titre: "B" })
  const c = sound({ titre: "C" })
  const out = pickerResults([a, b, c], { ...opts, candidateIds: [c.id, a.id] })
  assert.deepEqual(titles(out.suggested), ["C", "A"])
  assert.deepEqual(titles(out.others), ["B"])
})

test("a non-blank query returns one relevance-ranked list", () => {
  const a = sound({ titre: "Souk" })
  const out = pickerResults([a], {
    ...opts,
    query: "souk",
    candidateIds: [a.id],
  })
  assert.deepEqual(out.suggested, [])
  assert.deepEqual(titles(out.others), ["Souk"])
})
