// Every user-facing word for a backend identifier lives here, so the vocabulary stays consistent.
import type { JobStatus, ModuleId, PointStatus, PointType, ProjectStatus } from "@/lib/api"

export const MODULE_LABELS: Record<ModuleId, { title: string; description: string }> = {
  subtitles: {
    title: "Sous-titres",
    description: "Transcrit la darija et génère les sous-titres français de tout le clip.",
  },
  culture: {
    title: "Sens",
    description: "Repère les références culturelles qui ne passeront pas et rédige un brouillon de note.",
  },
  foley: {
    title: "Son",
    description: "Repère les moments où le son manque et propose des sons tunisiens de la bibliothèque.",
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

export const POINT_STATUS_LABELS: Record<PointStatus, string> = {
  a_valider: "À traiter",
  approuve: "Accepté",
  reecrit: "Réécrit",
  rejete: "Rejeté",
}

export const PROJECT_STATUS_LABELS: Record<ProjectStatus, string> = {
  cree: "En attente",
  en_analyse: "Analyse en cours",
  analyse: "À traiter",
  valide: "En cours de décision",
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
