import type { ModuleId, SystemInfo } from "@/lib/api"

/** Providers whose models run on someone else's servers. Everything else (local Whisper, AudioSet, Ollama) stays here. */
const CLOUD_PROVIDERS = new Set(["groq"])

const PROVIDER_NAMES: Record<string, string> = { groq: "Groq" }

export interface DataFlow {
  /** Something of the clip leaves our servers. */
  cloud: boolean
  /** Short label for the sidebar. */
  label: string
  /** One or two plain sentences, for people who are not technical. */
  text: string
}

const ALL_MODULES: ModuleId[] = ["subtitles", "culture", "foley"]

/**
 * Says what actually leaves our servers for an analysis, in plain French.
 *
 * Follows what each step really sends: the sound goes out only if the transcription runs online, the dialogue text
 * only if the writing model is online, some images only if the scene analysis uses an online vision model. `modules`
 * narrows it to the analyses chosen; without it, the worst case of all of them.
 * Not for fake mode (the callers say it before).
 */
export function dataFlow(system: SystemInfo, modules: ModuleId[] = ALL_MODULES): DataFlow {
  const online = (id: string) => system.cloud_allowed && CLOUD_PROVIDERS.has(id)
  const has = (id: ModuleId) => modules.includes(id)

  const usesTranscription = has("subtitles") || has("culture")
  const usesScenes = has("culture") || has("foley")
  const usesDialogue = has("subtitles") || has("culture")

  const audio = online(system.providers.asr) && usesTranscription
  const images = online(system.providers.vision) && usesScenes
  const dialogue = online(system.providers.llm) && usesDialogue
  const scenes = online(system.providers.llm) && usesScenes && !images

  const sent = [
    audio && "le son de votre clip",
    dialogue && "le texte des dialogues",
    images && "quelques images du film",
    scenes && "une description écrite des scènes",
  ].filter((item): item is string => Boolean(item))

  if (sent.length === 0) {
    return {
      cloud: false,
      label: "IA sur nos serveurs",
      text: "Tout se passe sur nos serveurs : rien de votre clip n'en sort.",
    }
  }

  const partner = [system.providers.asr, system.providers.llm, system.providers.vision]
    .filter(online)
    .map((id) => PROVIDER_NAMES[id] ?? id)
  const names = [...new Set(partner)].join(" et ")
  const list = sent.length > 1 ? `${sent.slice(0, -1).join(", ")} et ${sent[sent.length - 1]}` : sent[0]
  const stays = usesTranscription && !audio ? " Le son de votre clip, lui, reste sur nos serveurs." : ""

  return {
    cloud: true,
    label: audio ? "IA hébergée en ligne" : "IA en partie en ligne",
    text: `Pour l'analyse, nous envoyons à notre partenaire d'IA (${names}) : ${list}.${stays}`,
  }
}
