// Typed client for the Asaru FastAPI backend (apps/api, asaru/api/*_routes.py).
// Types mirror the Pydantic models; keep them in sync when the API contract changes: `lib/api-contract.ts` makes
// `pnpm typecheck` fail when a type here no longer has the fields of its model (see `pnpm gen:api`).

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "")

export type ModuleId = "subtitles" | "culture" | "foley"
export type PointType = "son" | "sens"
export type PointStatus = "a_valider" | "approuve" | "reecrit" | "rejete"
export type ProjectStatus = "cree" | "importe" | "en_analyse" | "analyse" | "valide" | "exporte" | "echec"
export type JobStatus = "en_attente" | "en_cours" | "termine" | "echec"
export type Decision = "approuve" | "reecrit" | "rejete"

export interface SystemInfo {
  version: string
  fake_mode: boolean
  cloud_allowed: boolean
  providers: { asr: string; llm: string; vision: string }
  modules: { id: ModuleId; requires: ModuleId[] }[]
  /** Provisional rates, to preview a price before publishing. */
  billing: { commission: number; commission_consentement: number; prix_max_son: number; devise: string }
}

export interface Job {
  module: string
  status: JobStatus
  started_at: string | null
  finished_at: string | null
  duration_s: number | null
  n_points: number
  error: string | null
}

export interface Project {
  id: string
  title: string
  created_at: string
  source_video: string
  rights_declared_at: string | null
  duration_s: number | null
  modules_selected: ModuleId[]
  modules_resolved: string[]
  modules_added: { module: string; required_by: string }[]
  jobs: Job[]
  providers_used: { role: string; provider: string; model: string; cloud: boolean }[]
  cloud_allowed: boolean
  status: ProjectStatus
  /** Set while an analysis added to a project that held work runs: the status it gets back. */
  statut_avant_analyse: ProjectStatus | null
  debit_analyse: number | null
  export_duration_s: number | null
  /** Per-module energy attribution. `non_mesure` is intentional when hardware/provider telemetry is unavailable. */
  energy: { version_methode: string; modules: Array<{ module: string; wh: number | null; status: string; duration_s: number }> }
  owner_id: string | null
}

export interface ProjectStats {
  jobs_total: number
  jobs_done: number
  current_job: string | null
  points_total: number
  by_type: Partial<Record<PointType, number>>
  by_status: Record<PointStatus, number>
  processing_mode: string | null
  exported: boolean
}

export interface ProjectOut {
  project: Project
  stats: ProjectStats
}

export interface SonCandidate {
  library_id: string
  score: number
}

export interface SonProposal {
  query: string
  candidates: SonCandidate[]
  chosen: string | null
  gain_db: number
  label?: string
  sme_actif?: boolean
  /** SME rewritten for this project only; absent = the creator's text. */
  sme_texte?: string
  /** The range the AI proposed, kept the first time the user moves the sound (absent on a sound added by hand). */
  intervalle_ia?: [number, number]
  proposition_ia?: Omit<SonProposal, "proposition_ia">
}

export interface SensProposal {
  glossary_id: string | null
  term: string
  note_short: string
  note_long: string
  in_glossary: boolean
  note_source?: "glossaire" | "llm_ancree_glossaire" | "llm" | "fiche_du_son"
  /** Set on a note that came with a placed sound: who wrote it when the sound was published. */
  redigee_par?: SoundNote["redigee_par"]
  sound_id?: string
  /** The range the AI proposed, kept the first time the user moves the note. */
  intervalle_ia?: [number, number]
  glossary_statut?: "brouillon" | "valide"
  match_score?: number
  proposition_ia?: Omit<SensProposal, "proposition_ia">
}

interface PointBase {
  id: string
  project_id: string
  start: number
  end: number
  risk: string
  nature: "ia" | "humain"
  status: PointStatus
  linked_to: string[]
  source_module: string
}

export type SonPoint = PointBase & { type: "son"; proposal: SonProposal }
export type SensPoint = PointBase & { type: "sens"; proposal: SensProposal }
export type Point = SonPoint | SensPoint

export interface SubtitleLine {
  index: number
  start: number
  end: number
  darija: string
  fr: string
  segment_id: number | null
  /** Shown when the native ASR score says this line needs a creator's review. */
  verification_required: boolean
  /** "humain" once the user rewrote or added the line. */
  nature: "ia" | "humain"
  /** The times the generator gave, kept the first time the user moves or trims the line. */
  start_ia: number | null
  end_ia: number | null
}

/** A deleted line, put back as it was (the undo of a deletion). */
export type SubtitleRestore = Pick<SubtitleLine, "index" | "nature" | "darija" | "segment_id" | "start_ia" | "end_ia">

export type SoundOrigin = "equipe" | "createur"
export type SoundStatus = "publie" | "retire"
export type GuaranteeKey = "proprietaire" | "voix_consentement" | "pas_de_musique_tiers" | "voix_entrainement"

/** Cultural note a sound comes with, as its creator decided it when publishing. */
export interface SoundNote {
  term: string
  note_short: string
  note_long: string
  redigee_par: "glossaire" | "ia" | "ia_reecrite" | "createur"
  glossary_id: string | null
  in_glossary: boolean
  modele: string | null
}

/** What a sound costs the buyer: the creator's share, the commission and the total (whole credits). */
export interface SoundPrice {
  createur: number
  commission: number
  total: number
}

export interface LibrarySound {
  id: string
  fichier: string
  titre: string
  tags: string[]
  lieu: string | null
  auteur: string | null
  licence: string | null
  nature: "reel" | "synthetique_test"
  voix_identifiables: boolean | null
  sme_fr: string
  glossary_ref: string | null
  source_url: string | null
  origine: SoundOrigin
  description: string | null
  contexte: string | null
  note: SoundNote | null
  consentement_entrainement: boolean | null
  consentement_retire_le: string | null
  garanties: GuaranteeKey[]
  garanties_le: string | null
  statut: SoundStatus
  publie_le: string | null
  retire_le: string | null
  /** The creator's price in credits (0 = free); `prix_detail` is what the buyer pays. */
  prix: number
  file_available: boolean
  prix_detail: SoundPrice
  /** The signed-in account published it. The API never sends the owner's id. */
  est_a_moi: boolean
}

export interface NoteRequest {
  titre: string
  description: string
  tags: string[]
  lieu: string
  contexte: string
}

export interface NoteSuggestion {
  note: SoundNote | null
  source: "glossaire" | "llm" | "aucune"
  glossary_statut: string | null
  avertissement: string | null
}

export interface Account {
  id: string
  email: string
  pseudonyme: string
  created_at: string
}

/** `GET /api/auth/moi` and the answer of sign-up, sign-in and pack purchase. */
export interface Me {
  account: Account
  credits: number
  /** The part of `credits` that can pay paying sounds: the free sign-up credits never can. */
  credits_sons: number
  gains_disponibles: number
  gains_en_attente: number
  /** May confirm registry reports. */
  est_admin: boolean
}

export interface AnalysisQuote {
  minutes: number
  detail: Record<string, number>
  total: number
}

export interface AnalysisQuoteOut {
  quote: AnalysisQuote
  solde: number
  suffisant: boolean
  solde_apres: number
  part_du_solde_pct: number | null
}

export interface QuoteSound {
  sound_id: string
  titre: string
  auteur: string | null
  createur: number
  commission: number
  total: number
  deja_licencie: boolean
  est_a_moi: boolean
  retire: boolean
}

export interface ExportQuote {
  frais_export: number
  sons: QuoteSound[]
  total: number
  solde: number
  solde_apres: number
  suffisant: boolean
  /** Credits that may pay paying sounds, and how many purchased credits this export's paying sounds lack. */
  solde_sons: number
  manque_credits_achetes: number
  /** No registry entry yet and the account's embargo is not suspended: the identity can be sealed. */
  embargo_possible: boolean
  embargo_suspendu: boolean
  embargo_initial_mois: number
  embargo_plafond_mois: number
  /** The clause the user accepts to seal the identity. */
  conditions: string[]
}

/** Sealing the film's identity at the first export (the entry exists either way). */
export interface EmbargoIn {
  motif: string
  /** Intended release date, YYYY-MM-DD. */
  date_prevue: string
  conditions_acceptees: boolean
}

export interface Pack {
  id: string
  nom: string
  /** Provisional amount, in `devise`. */
  prix: number
  devise: string
  credits: number
  offert_a_l_inscription: boolean
  prix_par_credit: number
}

export type LedgerWallet = "credits" | "gains"
export type LedgerKind =
  | "pack_offert"
  | "achat_pack"
  | "analyse"
  | "remboursement_analyse"
  | "export"
  | "licence"
  | "vente"
  | "retrait"

export interface LedgerEntry {
  id: number
  account_id: string
  wallet: LedgerWallet
  amount: number
  kind: LedgerKind
  project_id: string | null
  sound_id: string | null
  licence_id: string | null
  pack_id: string | null
  refunds: number | null
  label: string
  available_at: string | null
  created_at: string
}

export interface Sale {
  sound_id: string
  titre: string
  credits: number
  le: string
  disponible_le: string | null
}

export interface Withdrawal {
  credits: number
  /** Decimal as text, provisional. */
  montant: string
  devise: string
  le: string
  statut: string
}

export interface Gains {
  disponibles: number
  en_attente: number
  prochaine_disponibilite: string | null
  seuil_retrait: number
  taux_conversion: number
  devise: string
  ventes: Sale[]
  retraits: Withdrawal[]
}

/** Licence of a sound bought for a project from the editor. */
export interface LicenceOut {
  sound_id: string
  licence_id: string
  gratuite: boolean
  deja_licencie: boolean
  total: number
}

export interface ExportOut {
  info: {
    video: string
    /** The viewing copy with the subtitles drawn into the picture; null when it could not be made. */
    video_incrustee: string | null
    audio: string
    pistes: string[]
    fichiers: string[]
    avertissements: string[]
    duree_s: number
  }
  files: { name: string; size: number }[]
  stale: boolean
  registre: RegistryStatus | null
}

export type RegistryState = "scellee" | "revelee" | "revoquee"

/** The project's entry in the public registry, as its owner sees it. */
export interface RegistryStatus {
  id: string
  lien: string
  /** YYYY-MM-DD, UTC: the day the identity is (or becomes) public. */
  publie_le: string
  etat: RegistryState
}

export interface RegistryFact {
  element: string
  mention: string
  detail: string
  ia: boolean
}

export interface RegistrySound {
  titre: string
  nature: string
  auteur: string | null
  licence_id: string | null
}

/** Which kinds of AI contribution the film involved (all a sealed entry says about its content). */
export interface AiContributions {
  sous_titres: boolean
  notes: boolean
  sons: boolean
}

export interface RegistryCardSealed {
  etat: "scellee"
  id: string
  /** YYYY-MM. */
  exporte_mois: string
  contributions_ia: AiContributions
  revelation_prevue: string
}

export interface RegistryCardRevealed {
  etat: "revelee" | "revoquee"
  id: string
  titre: string
  cineaste: string | null
  publie_le: string
  nb_sons: number
  usage_ia: boolean
}

export type RegistryCard = RegistryCardSealed | RegistryCardRevealed

export interface RegistryList {
  items: RegistryCard[]
  page: number
  pages: number
  total: number
}

/** A sealed entry: no title, no filmmaker, no sound, no creator. */
export interface RegistryEntrySealed {
  etat: "scellee"
  id: string
  exporte_mois: string
  statut: string
  contributions_ia: AiContributions
  energie: { emissions_gco2e: number | null; facteur_gco2e_kwh: number; pays: string; annee: number; modules: Array<{ module: string; emissions_gco2e: number | null; duration_s: number | null; status: string }>; mention: string }
  empreinte: string
  empreintes_precedentes: string[]
  /** Salted commitment to the public passport; the salt is published at the reveal. */
  engagement: string | null
  revelation_prevue: string
  /** Dates of the « not made public » declarations. */
  declarations: string[]
  limite: string
}

/** What the public registry shows of a revealed passport; nothing else leaves the server. */
export interface RegistryEntryRevealed {
  etat: "revelee" | "revoquee"
  id: string
  titre: string
  cineaste: string | null
  publie_le: string
  exporte_le: string
  asaru_version: string
  sons: RegistrySound[]
  qui_a_fait_quoi: RegistryFact[]
  energie: { emissions_gco2e: number | null; facteur_gco2e_kwh: number; pays: string; annee: number; modules: Array<{ module: string; emissions_gco2e: number | null; duration_s: number | null; status: string }>; mention: string }
  empreinte: string
  empreintes_precedentes: string[]
  statut: string
  engagement: string | null
  sel: string | null
  declarations: string[]
  revoque: { motif: string; public_depuis: string } | null
  limite: string
}

export type RegistryEntry = RegistryEntrySealed | RegistryEntryRevealed

/** An entry of the signed-in account, with what the owner can do about it. */
export interface MyRegistryEntry {
  id: string
  lien: string
  titre: string
  etat: RegistryState
  exporte_le: string
  publie_le: string
  echeance: string | null
  plafond_le: string | null
  date_prevue: string | null
  motif: string | null
  derniere_declaration_le: string | null
  jours_restants: number | null
  /** Possible now: only in the last days before the period ends. */
  action: "renouveler" | "declarer" | null
  peut_lever: boolean
  revoque_motif: string | null
}

export interface ReportIn {
  lien: string
  date_publique: string
  son_id?: string
  public_id?: string
  precisions?: string
}

export interface ReportCandidate {
  id: string
  titre: string
  cineaste: string | null
  etat: RegistryState
  exporte_mois: string
  publie_le: string
  date_prevue: string | null
  motif: string | null
  derniere_declaration_le: string | null
}

export interface AdminReport {
  id: number
  created_at: string
  lien: string
  date_publique: string
  son_id: string | null
  public_id: string | null
  precisions: string
  statut: "ouvert" | "confirme" | "classe"
  traite_le: string | null
  candidats: ReportCandidate[]
}

export interface DecisionOut {
  point: Point
  /** Cultural notes that came with a sound just placed. */
  created: Point[]
  /** IDs of notes withdrawn because their sound was rejected or replaced. */
  removed: string[]
  project: ProjectOut
}

/** A sound added by hand (no AI point): when it plays and which library sound. */
export interface ManualSoundIn {
  type?: "son" // the API's default; only sounds can be added this way
  start: number
  end: number
  chosen: string
  gain_db?: number
}

/** A cultural note written by hand (no AI point): when it shows, what it explains, the note the viewer reads. */
export interface ManualNoteIn {
  start: number
  end: number
  term: string
  note_short: string
  note_long?: string
}

/** What moving or deleting a manual sound changed: the points to replace and the ids to drop. */
export interface PointsChangeOut {
  points: Point[]
  removed: string[]
  project: ProjectOut
}

// Passport is a free-form document (export/passport.py); only the fields the UI reads are typed.
export interface Passport {
  genere_le: string
  projet: { id: string; titre: string; cineaste: string | null }
  modules: { selectionnes: string[]; executes: string[] }
  traitement: {
    mode: string
    cloud_autorise: boolean
    modeles: { role: string; provider: string; model: string; cloud: boolean }[]
    temps_par_module_s: Record<string, number | null>
    temps_export_s: number | null
  }
  points: { total: number; par_type: Record<string, number>; par_statut: Record<string, number> }
  validation_complete_par_approve_all: boolean
  sons: {
    id: string
    titre: string
    nature: string
    auteur: string | null
    /** The project's licence for this sound (never a price); null when exported without billing. */
    licence: { id: string; type: string; gratuite: boolean } | null
    /** Team sounds only: the recording's own licence (CC0, team-recorded...). */
    licence_origine?: string | null
    origine?: SoundOrigin
    usage: string
  }[]
  glossaire: { id: string; statut: string; valide_par: string | null }[]
  statut: string
  energie: { emissions_gco2e: number | null; facteur_gco2e_kwh: number; pays: string; annee: number; modules: Array<{ module: string; emissions_gco2e: number | null; duration_s: number | null; status: string }>; mention: string }
  /** SHA-256 of every file of the kit but the passport itself. */
  empreinte: { algorithme: string; valeur: string; fichiers: Record<string, string> } | null
  qui_a_fait_quoi: RegistryFact[]
  public: { id: string; lien: string; publie_le: string; scelle: boolean } | null
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    /** On a 409 (cost or quote changed): the new quote, as the API sends it. */
    readonly devis?: unknown
  ) {
    super(message)
    this.name = "ApiError"
  }
}

const OFFLINE_MESSAGE = "Le serveur Asaru ne répond pas. Vérifiez qu'il est lancé, puis réessayez."

/** The French message of an error body, `{detail}` (a string, or FastAPI's validation list of {loc, msg}). */
function detailOf(body: unknown, status: number): string {
  const d = (body as { detail?: unknown } | null)?.detail
  if (typeof d === "string") return d
  if (Array.isArray(d) && typeof d[0]?.msg === "string") return d[0].msg
  return `Erreur ${status}`
}

async function errorFrom(res: Response): Promise<ApiError> {
  let body: unknown = null
  try {
    body = await res.json()
  } catch {
    // not JSON
  }
  return new ApiError(detailOf(body, res.status), res.status, (body as { devis?: unknown } | null)?.devis)
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      credentials: "include", // the session cookie (`asaru_session`) travels with every call
      headers: init?.body && !(init.body instanceof FormData)
        ? { "Content-Type": "application/json", ...init.headers }
        : init?.headers,
    })
  } catch {
    throw new ApiError(OFFLINE_MESSAGE, 0)
  }
  if (!res.ok) throw await errorFrom(res)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

const json = (body: unknown) => JSON.stringify(body)

export const api = {
  system: () => request<SystemInfo>("/api/system"),
  me: () => request<Me>("/api/auth/moi"),
  register: (input: { email: string; password: string; pseudonyme: string }) =>
    request<Me>("/api/auth/inscription", { method: "POST", body: json(input) }),
  login: (input: { email: string; password: string }) =>
    request<Me>("/api/auth/connexion", { method: "POST", body: json(input) }),
  logout: () => request<void>("/api/auth/deconnexion", { method: "POST" }),
  packs: () => request<Pack[]>("/api/packs"),
  buyPack: (id: string) => request<Me>(`/api/packs/${encodeURIComponent(id)}/achat`, { method: "POST" }),
  updateProfile: (pseudonyme: string) =>
    request<Me>("/api/compte/profil", { method: "PUT", body: json({ pseudonyme }) }),
  changePassword: (input: { mot_de_passe_actuel: string; nouveau_mot_de_passe: string }) =>
    request<void>("/api/compte/mot-de-passe", { method: "PUT", body: json(input) }),
  history: () => request<LedgerEntry[]>("/api/compte/historique"),
  gains: () => request<Gains>("/api/compte/gains"),
  withdrawGains: (credits: number) =>
    request<Gains>("/api/compte/gains/retrait", { method: "POST", body: json({ credits }) }),
  analysisQuote: (durationS: number, modules: ModuleId[]) => {
    const q = new URLSearchParams({ duree_s: String(durationS) })
    for (const m of modules) q.append("modules", m)
    return request<AnalysisQuoteOut>(`/api/billing/devis-analyse?${q}`)
  },
  setSoundPrice: (id: string, prix: number) =>
    request<LibrarySound>(`/api/library/${encodeURIComponent(id)}/prix`, { method: "PUT", body: json({ prix }) }),
  library: () => request<LibrarySound[]>("/api/library"),
  sound: (id: string) => request<LibrarySound>(`/api/library/${encodeURIComponent(id)}`),
  suggestNote: (req: NoteRequest) =>
    request<NoteSuggestion>("/api/library/note-suggestion", { method: "POST", body: json(req) }),
  withdrawSound: (id: string) =>
    request<LibrarySound>(`/api/library/${encodeURIComponent(id)}/retirer`, { method: "POST" }),
  withdrawConsent: (id: string) =>
    request<LibrarySound>(`/api/library/${encodeURIComponent(id)}/retirer-consentement`, { method: "POST" }),
  projects: () => request<ProjectOut[]>("/api/projects"),
  project: (id: string) => request<ProjectOut>(`/api/projects/${id}`),
  deleteProject: (id: string) => request<void>(`/api/projects/${id}`, { method: "DELETE" }),
  /** Relaunches a failed analysis (no `modules`), or adds analyses to a project that is not failing. */
  analyse: (id: string, cout: number, modules: ModuleId[] = []) =>
    request<ProjectOut>(`/api/projects/${id}/analyse`, { method: "POST", body: json({ cout_accepte: cout, modules }) }),
  points: (id: string) => request<Point[]>(`/api/projects/${id}/points`),
  subtitles: (id: string) => request<{ lines: SubtitleLine[] }>(`/api/projects/${id}/subtitles`),
  /** Peaks of the film's audio (one byte per 1/20 s), or null when the film has no audio track. */
  waveform: async (id: string): Promise<Uint8Array | null> => {
    let res: Response
    try {
      res = await fetch(`${API_URL}/api/projects/${id}/waveform`, { credentials: "include" })
    } catch {
      throw new ApiError(OFFLINE_MESSAGE, 0)
    }
    if (res.status === 404) return null
    if (!res.ok) throw await errorFrom(res)
    return new Uint8Array(await res.arrayBuffer())
  },
  /** The text of a line, its times (both together), or both. */
  editSubtitle: (id: string, index: number, change: { fr?: string; start?: number; end?: number }) =>
    request<{ lines: SubtitleLine[] }>(`/api/projects/${id}/subtitles/${index}`, { method: "PUT", body: json(change) }),
  addSubtitle: (id: string, line: { fr: string; start: number; end: number; restaurer?: SubtitleRestore }) =>
    request<{ lines: SubtitleLine[] }>(`/api/projects/${id}/subtitles`, { method: "POST", body: json(line) }),
  deleteSubtitle: (id: string, index: number) =>
    request<{ lines: SubtitleLine[] }>(`/api/projects/${id}/subtitles/${index}`, { method: "DELETE" }),
  decide: (id: string, pointId: string, decision: Decision, proposal?: Record<string, unknown>) =>
    request<DecisionOut>(`/api/projects/${id}/points/${pointId}/decision`, {
      method: "POST",
      body: json({ decision, proposal }),
    }),
  addNote: (id: string, body: ManualNoteIn) =>
    request<DecisionOut>(`/api/projects/${id}/notes`, { method: "POST", body: json(body) }),
  addSound: (id: string, body: ManualSoundIn) =>
    request<DecisionOut>(`/api/projects/${id}/points`, { method: "POST", body: json({ type: "son", ...body }) }),
  moveSound: (id: string, pointId: string, range: { start: number; end: number }) =>
    request<PointsChangeOut>(`/api/projects/${id}/points/${pointId}/intervalle`, { method: "PUT", body: json(range) }),
  removeSound: (id: string, pointId: string) =>
    request<PointsChangeOut>(`/api/projects/${id}/points/${pointId}`, { method: "DELETE" }),
  /** `active` switches the SME on or off; `texte` rewrites it for this project ("" = back to the creator's). */
  setSme: (id: string, pointId: string, change: { active?: boolean; texte?: string }) =>
    request<Point>(`/api/projects/${id}/points/${pointId}/sme`, { method: "PUT", body: json(change) }),
  export: (id: string) => request<ExportOut>(`/api/projects/${id}/export`),
  exportQuote: (id: string) => request<ExportQuote>(`/api/projects/${id}/export/devis`),
  /** Ids of the sounds whose licence the project holds: they play without the tag. */
  licences: (id: string) => request<{ sons: string[] }>(`/api/projects/${id}/licences`),
  buyLicence: (id: string, soundId: string) =>
    request<LicenceOut>(`/api/projects/${id}/sons/${encodeURIComponent(soundId)}/licence`, { method: "POST" }),
  runExport: (id: string, total: number, embargo?: EmbargoIn) =>
    request<ExportOut>(`/api/projects/${id}/export`, {
      method: "POST",
      body: json({ total_accepte: total, ...(embargo ? { embargo } : {}) }),
    }),
  passport: (id: string) => request<Passport>(`/api/projects/${id}/passport`),
  /** Public: no session needed. */
  registry: (q: string, page: number) => {
    const params = new URLSearchParams({ page: String(page) })
    if (q.trim()) params.set("q", q.trim())
    return request<RegistryList>(`/api/registre?${params}`)
  },
  registryEntry: (id: string) => request<RegistryEntry>(`/api/registre/${encodeURIComponent(id)}`),
  /** Public: anyone can report that a sealed film was made public. */
  reportEntry: (body: ReportIn) =>
    request<{ id: number }>("/api/registre/signalements", { method: "POST", body: json(body) }),
  myRegistryEntries: () => request<MyRegistryEntry[]>("/api/compte/registre"),
  /** `action`: reveal now, renew, declare « not made public », or move the intended date. */
  registryAction: (id: string, action: "lever" | "renouveler" | "declarer" | "date-prevue", datePrevue?: string) =>
    request<MyRegistryEntry>(`/api/compte/registre/${encodeURIComponent(id)}/${action}`, {
      method: "POST",
      body: json(datePrevue ? { date_prevue: datePrevue } : {}),
    }),
  adminReports: () => request<AdminReport[]>("/api/admin/signalements"),
  confirmReport: (id: number, publicId: string, publicDepuis: string) =>
    request<AdminReport>(`/api/admin/signalements/${id}/confirmer`, {
      method: "POST",
      body: json({ public_id: publicId, public_depuis: publicDepuis }),
    }),
  dismissReport: (id: number) =>
    request<AdminReport>(`/api/admin/signalements/${id}/classer`, { method: "POST" }),
}

export const urls = {
  /**
   * What anyone can hear: the recording of a free sound, the tagged preview of a paying one. With a project
   * (the editor), a sound the project holds the licence of plays clean.
   */
  soundAudio: (id: string, projectId?: string) =>
    `${API_URL}/api/library/${encodeURIComponent(id)}/audio${projectId ? `?projet=${encodeURIComponent(projectId)}` : ""}`,
  /** The clean recording, for the sound's creator only. */
  soundFile: (id: string) => `${API_URL}/api/library/${encodeURIComponent(id)}/fichier`,
  video: (id: string) => `${API_URL}/api/projects/${id}/video`,
  events: (id: string) => `${API_URL}/api/projects/${id}/events`,
  /** Every file of the kit (« Fichiers du kit ») in one zip. */
  exportZip: (id: string) => `${API_URL}/api/projects/${id}/export/zip`,
  exportFile: (id: string, name: string) =>
    `${API_URL}/api/projects/${id}/export/files/${encodeURIComponent(name)}`,
}

export interface CreateProjectInput {
  video: File
  title: string
  modules: ModuleId[]
  rightsDeclared: boolean
  /** The analysis cost shown to the user, in credits; the API answers 409 if it changed. */
  coutAccepte: number
}

/** Upload with progress (fetch has no upload progress), resolves with the created project. */
export function createProject(
  input: CreateProjectInput,
  onProgress: (fraction: number) => void,
  signal?: AbortSignal
): Promise<ProjectOut> {
  const form = new FormData()
  form.append("video", input.video)
  if (input.title.trim()) form.append("title", input.title.trim())
  form.append("rights_declared", String(input.rightsDeclared))
  form.append("cout_accepte", String(input.coutAccepte))
  for (const m of input.modules) form.append("modules", m)

  return sendForm<ProjectOut>("/api/projects", form, onProgress, signal)
}

export interface PublishSoundInput {
  audio: File
  titre: string
  description: string
  tags: string[]
  lieu: string
  contexte: string
  /** The creator's price in credits; 0 = free. */
  prix: number
  sme_fr: string
  voix_identifiables: boolean
  consentement_entrainement: boolean
  garanties: GuaranteeKey[]
  note: SoundNote | null
}

/** Publishes a sound (multipart, with upload progress). The sound is published at once. */
export function publishSound(
  input: PublishSoundInput,
  onProgress: (fraction: number) => void,
  signal?: AbortSignal
): Promise<LibrarySound> {
  const form = new FormData()
  form.append("audio", input.audio)
  for (const key of ["titre", "description", "lieu", "contexte", "sme_fr"] as const) {
    form.append(key, input[key].trim())
  }
  form.append("prix", String(input.prix))
  for (const t of input.tags) form.append("tags", t)
  for (const g of input.garanties) form.append("garanties", g)
  form.append("voix_identifiables", String(input.voix_identifiables))
  form.append("consentement_entrainement", String(input.consentement_entrainement))
  if (input.note) form.append("note", JSON.stringify(input.note))
  return sendForm<LibrarySound>("/api/library", form, onProgress, signal)
}

/** POST a multipart form with upload progress (fetch has none). */
function sendForm<T>(path: string, form: FormData, onProgress: (f: number) => void, signal?: AbortSignal): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open("POST", `${API_URL}${path}`)
    xhr.withCredentials = true
    xhr.responseType = "json"
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(e.loaded / e.total)
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) return resolve(xhr.response as T)
      reject(new ApiError(detailOf(xhr.response, xhr.status), xhr.status, xhr.response?.devis))
    }
    xhr.onerror = () => reject(new ApiError(OFFLINE_MESSAGE, 0))
    xhr.onabort = () => reject(new DOMException("Envoi annulé", "AbortError"))
    signal?.addEventListener("abort", () => xhr.abort(), { once: true })
    xhr.send(form)
  })
}
