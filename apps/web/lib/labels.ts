// Every user-facing word for a backend identifier lives here, so the vocabulary stays consistent.
import type { PointOrigin } from "@/lib/points"
import type {
  GuaranteeKey,
  JobStatus,
  LedgerKind,
  LibrarySound,
  ModuleId,
  PointStatus,
  PointType,
  ProjectStatus,
  SoundNote,
  SoundOrigin,
  SoundStatus,
} from "@/lib/api"

export const MODULE_LABELS: Record<ModuleId, { title: string; description: string }> = {
  subtitles: {
    title: "Sous-titres",
    description: "Transcrit la darija et écrit les sous-titres français de tout le clip.",
  },
  culture: {
    title: "Sens : notes culturelles",
    description: "Repère les références qu'un public étranger risque de manquer et rédige une première note.",
  },
  foley: {
    title: "Son : sons manquants",
    description: "Repère les moments où un son manque et propose des enregistrements tunisiens de la bibliothèque.",
  },
}

// Internal pipeline steps, as shown in the live analysis view.
export const STEP_LABELS: Record<string, string> = {
  prepare: "Préparation de la vidéo",
  transcription: "Transcription de la darija",
  subtitles: "Sous-titres français",
  culture: "Références culturelles",
  sound_analysis: "Analyse de la bande-son",
  foley: "Propositions de sons",
}

export const POINT_TYPE_LABELS: Record<PointType, string> = { son: "Son", sens: "Sens" }

export const POINT_ORIGIN_LABELS: Record<PointOrigin, string> = {
  ia: "Détecté par l'IA",
  manuel: "Ajouté par vous",
  choix_humain: "Son choisi par vous",
}

export const POINT_STATUS_LABELS: Record<PointStatus, string> = {
  a_valider: "À traiter",
  approuve: "Accepté",
  reecrit: "Réécrit",
  rejete: "Rejeté",
}

export const PROJECT_STATUS_LABELS: Record<ProjectStatus, string> = {
  cree: "En attente",
  importe: "Importé",
  en_analyse: "Analyse en cours",
  analyse: "À traiter",
  valide: "En cours",
  exporte: "Kit exporté",
  echec: "Analyse échouée",
}

export const JOB_STATUS_LABELS: Record<JobStatus, string> = {
  en_attente: "En attente",
  en_cours: "En cours",
  termine: "Terminé",
  echec: "Échec",
}

export function isAnalysing(status: ProjectStatus) {
  return status === "cree" || status === "en_analyse"
}

export function isDone(status: PointStatus) {
  return status !== "a_valider"
}

// --- sound library ------------------------------------------------------------------------------

export const SOUND_ORIGIN_LABELS: Record<SoundOrigin, string> = { equipe: "Équipe", createur: "Créateur·rice" }

export const SOUND_STATUS_LABELS: Record<SoundStatus, string> = { publie: "Publié", retire: "Retiré" }

export const NOTE_AUTHOR_LABELS: Record<SoundNote["redigee_par"], string> = {
  glossaire: "reprise du dictionnaire culturel",
  ia: "proposée par l'IA, approuvée par l'auteur·rice du son",
  ia_reecrite: "proposée par l'IA, réécrite par l'auteur·rice du son",
  createur: "écrite par l'auteur·rice du son",
}

// Same wording as the API (asaru/library/publish.py, GARANTIES).
export const GUARANTEE_LABELS: Record<GuaranteeKey, string> = {
  proprietaire: "Cet enregistrement m'appartient.",
  voix_consentement: "Les personnes dont la voix est reconnaissable ont donné leur consentement.",
  pas_de_musique_tiers: "Aucune musique appartenant à un tiers n'y figure (par exemple, une radio dans le souk).",
  voix_entrainement: "Ces personnes ont aussi consenti à l'entraînement.",
}

export function requiredGuarantees(voices: boolean, consent: boolean): GuaranteeKey[] {
  const keys: GuaranteeKey[] = ["proprietaire", "voix_consentement", "pas_de_musique_tiers"]
  return voices && consent ? [...keys, "voix_entrainement"] : keys
}

export function consentLabel(s: Pick<LibrarySound, "consentement_entrainement" | "consentement_retire_le">) {
  if (s.consentement_retire_le) return `Retiré le ${new Date(s.consentement_retire_le).toLocaleDateString("fr-FR")}`
  if (s.consentement_entrainement == null) return "Non renseigné"
  return s.consentement_entrainement ? "Oui" : "Non"
}

// Limits shared with the API (config/settings.yaml): one subtitle line, short note.
export const SME_MAX = 42
export const NOTE_SHORT_MAX = 80

/** French message if the SME breaks the writing rules the API enforces, else null. */
export function smeError(sme: string): string | null {
  const text = sme.trim()
  if (!text) return "Écrivez le sous-titre SME : un son ne peut pas être publié sans lui."
  if (!text.startsWith("[") || !text.endsWith("]") || text.length < 3)
    return "Écrivez-le entre crochets, par exemple « [Brouhaha du souk] »."
  if (text.length > SME_MAX) return `Une ligne au plus : ${SME_MAX} caractères (il en fait ${text.length}).`
  return null
}

// Credits are Asaru's currency.
export const LEDGER_KIND_LABELS: Record<LedgerKind, string> = {
  pack_offert: "Pack offert",
  achat_pack: "Achat de crédits",
  analyse: "Analyse d'un clip",
  remboursement_analyse: "Remboursement d'une analyse",
  export: "Frais d'export",
  licence: "Licence d'un son",
  vente: "Vente d'un son",
  retrait: "Retrait de gains",
}

export function formatCredits(n: number) {
  return `${n.toLocaleString("fr-FR")} crédit${Math.abs(n) > 1 ? "s" : ""}`
}

/** Which kinds of AI contribution a sealed registry entry declares (yes/no each), as one line. */
export const AI_CONTRIBUTION_LABELS = { sous_titres: "Sous-titres", notes: "Notes culturelles", sons: "Sons" } as const

export function aiContributionsLine(c: { sous_titres: boolean; notes: boolean; sons: boolean }): string {
  const used = (Object.keys(AI_CONTRIBUTION_LABELS) as (keyof typeof AI_CONTRIBUTION_LABELS)[])
    .filter((k) => c[k])
    .map((k) => AI_CONTRIBUTION_LABELS[k].toLowerCase())
  return used.length > 0 ? `IA utilisée pour : ${used.join(", ")}` : "Aucune contribution de l'IA"
}
