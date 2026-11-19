import assert from "node:assert/strict"
import { test } from "node:test"

import type { SystemInfo } from "./api.ts"
import { dataFlow } from "./privacy.ts"

const system = (providers: Partial<SystemInfo["providers"]> = {}, cloud_allowed = true): SystemInfo => ({
  version: "test",
  fake_mode: false,
  cloud_allowed,
  providers: { asr: "faster_whisper", llm: "groq", vision: "groq", ...providers },
  modules: [],
  billing: { commission: 0, commission_consentement: 0, prix_max_son: 0, devise: "crédits" },
})

test("the sound stays here when the transcription is local", () => {
  const flow = dataFlow(system())
  assert.equal(flow.cloud, true)
  assert.equal(flow.label, "IA en partie en ligne")
  assert.ok(flow.text.includes("le texte des dialogues et quelques images du film"))
  assert.ok(flow.text.includes("Le son de votre clip, lui, reste sur nos serveurs."))
  assert.ok(!flow.text.includes("le son de votre clip,"))
})

test("the sound is said to leave when the transcription is online", () => {
  const flow = dataFlow(system({ asr: "groq" }))
  assert.equal(flow.label, "IA hébergée en ligne")
  assert.ok(flow.text.includes("le son de votre clip, le texte des dialogues et quelques images du film"))
})

test("only what the chosen analyses send is mentioned", () => {
  assert.equal(
    dataFlow(system(), ["subtitles"]).text,
    "Pour l'analyse, nous envoyons à notre partenaire d'IA (Groq) : le texte des dialogues. Le son de votre clip, lui, reste sur nos serveurs.",
  )
  const foley = dataFlow(system({ asr: "groq" }), ["foley"])
  assert.ok(!foley.text.includes("le son de votre clip"))
  assert.ok(foley.text.includes("quelques images du film"))
  assert.ok(!foley.text.includes("dialogues"))
})

test("a written description of the scenes is mentioned when only the writing model is online", () => {
  assert.ok(dataFlow(system({ vision: "ollama" }), ["foley"]).text.includes("une description écrite des scènes"))
})

test("nothing leaves when everything is local or the cloud is not allowed", () => {
  const local = dataFlow(system({ llm: "ollama", vision: "ollama" }))
  assert.equal(local.cloud, false)
  assert.ok(local.text.includes("rien de votre clip n'en sort"))
  assert.equal(dataFlow(system({ asr: "groq" }, false)).cloud, false)
})
