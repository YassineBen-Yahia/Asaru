// Garde-fou de typage : chaque type écrit à la main dans `api.ts` doit avoir les mêmes champs que le modèle
// Pydantic qu'il reflète (`api-schema.ts`, généré par `pnpm gen:api` depuis `openapi.json`).
// Un champ ajouté, retiré ou renommé d'un seul côté fait échouer `pnpm typecheck` ; le message d'erreur nomme
// les champs en trop (`seulementWeb`) ou manquants (`seulementApi`).
// Les types de `api.ts` restent écrits à la main parce qu'ils sont plus précis que le schéma (unions discriminées,
// propositions typées) ; ce fichier vérifie seulement qu'ils ne dérivent pas.
// Après un changement de modèle côté API : `python scripts/export_openapi.py` (apps/api), puis `pnpm gen:api`.

import type * as Web from "./api"
import type { components } from "./api-schema"

type Api<Name extends keyof components["schemas"]> = components["schemas"][Name]

type MemesChamps<W, A> = [Exclude<keyof W, keyof A>, Exclude<keyof A, keyof W>] extends [never, never]
  ? true
  : { seulementWeb: Exclude<keyof W, keyof A>; seulementApi: Exclude<keyof A, keyof W> }

type Verifie<T extends true> = T

export type Contrat = [
  Verifie<MemesChamps<Web.SystemInfo, Api<"SystemInfo">>>,
  Verifie<MemesChamps<Web.Job, Api<"Job">>>,
  Verifie<MemesChamps<Web.Project, Api<"Project">>>,
  Verifie<MemesChamps<Web.ProjectStats, Api<"ProjectStats">>>,
  Verifie<MemesChamps<Web.ProjectOut, Api<"ProjectOut">>>,
  Verifie<MemesChamps<Web.Point, Api<"Point">>>,
  Verifie<MemesChamps<Web.SubtitleLine, Api<"SubtitleLine">>>,
  Verifie<MemesChamps<Web.SoundNote, Api<"SoundNote">>>,
  Verifie<MemesChamps<Web.SoundPrice, Api<"SoundPrice">>>,
  Verifie<MemesChamps<Web.LibrarySound, Api<"LibrarySoundOut">>>,
  Verifie<MemesChamps<Web.NoteRequest, Api<"NoteRequest">>>,
  Verifie<MemesChamps<Web.NoteSuggestion, Api<"NoteSuggestion">>>,
  Verifie<MemesChamps<Web.Account, Api<"Account">>>,
  Verifie<MemesChamps<Web.Me, Api<"MeOut">>>,
  Verifie<MemesChamps<Web.AnalysisQuote, Api<"AnalysisQuote">>>,
  Verifie<MemesChamps<Web.AnalysisQuoteOut, Api<"AnalysisQuoteOut">>>,
  Verifie<MemesChamps<Web.QuoteSound, Api<"QuoteSound">>>,
  Verifie<MemesChamps<Web.ExportQuote, Api<"ExportQuoteOut">>>,
  Verifie<MemesChamps<Web.EmbargoIn, Api<"EmbargoIn">>>,
  Verifie<MemesChamps<Web.Pack, Api<"PackOut">>>,
  Verifie<MemesChamps<Web.LedgerEntry, Api<"LedgerEntry">>>,
  Verifie<MemesChamps<Web.Sale, Api<"SaleOut">>>,
  Verifie<MemesChamps<Web.Withdrawal, Api<"WithdrawalOut">>>,
  Verifie<MemesChamps<Web.Gains, Api<"GainsOut">>>,
  Verifie<MemesChamps<Web.LicenceOut, Api<"LicenceOut">>>,
  Verifie<MemesChamps<Web.ExportOut, Api<"ExportOut">>>,
  Verifie<MemesChamps<Web.RegistryStatus, Api<"RegistreStatut">>>,
  Verifie<MemesChamps<Web.RegistryFact, Api<"RegistreFait">>>,
  Verifie<MemesChamps<Web.RegistrySound, Api<"RegistreSon">>>,
  Verifie<MemesChamps<Web.AiContributions, Api<"ContributionsIA">>>,
  Verifie<MemesChamps<Web.RegistryCardSealed, Api<"RegistreCardScellee">>>,
  Verifie<MemesChamps<Web.RegistryCardRevealed, Api<"RegistreCardRevelee">>>,
  Verifie<MemesChamps<Web.RegistryList, Api<"RegistreListOut">>>,
  Verifie<MemesChamps<Web.RegistryEntrySealed, Api<"RegistreScelleeOut">>>,
  Verifie<MemesChamps<Web.RegistryEntryRevealed, Api<"RegistreEntryOut">>>,
  Verifie<MemesChamps<Web.MyRegistryEntry, Api<"MonEntree">>>,
  Verifie<MemesChamps<Web.ReportIn, Api<"SignalementIn">>>,
  Verifie<MemesChamps<Web.ReportCandidate, Api<"SignalementCandidat">>>,
  Verifie<MemesChamps<Web.AdminReport, Api<"SignalementAdmin">>>,
  Verifie<MemesChamps<Web.DecisionOut, Api<"DecisionOut">>>,
  Verifie<MemesChamps<Web.ManualSoundIn, Api<"ManualSoundIn">>>,
  Verifie<MemesChamps<Web.ManualNoteIn, Api<"ManualNoteIn">>>,
  Verifie<MemesChamps<Web.PointsChangeOut, Api<"PointsChangeOut">>>,
]
