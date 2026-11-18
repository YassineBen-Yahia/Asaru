# Search and add sounds in the editor: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the user search the whole sound library from the editor, swap the AI's pick for any sound, and add a sound with no AI point (drag on the Son lane, or a button at the playhead), with clear free/paid/AI/own labelling.

**Architecture:** A manual sound is an ordinary `son` Point (`source_module: "manuel"`, `nature: "humain"`, created already `approuve`), created by new routes backed by a pure module `asaru/validation/manual.py`. The two `foley` gates in export and billing are dropped. The editor gets a client-side search library (`lib/sound-search.ts`), a `SoundPicker` used by AI points and by a new "draft sound" panel, and a draggable Son lane. The AI scene-based suggestion is scaffolded only (fake mode canned, real mode `NotImplementedError`, route 501, no UI).

**Tech Stack:** FastAPI + Pydantic + pytest (`apps/api`), Next.js 16 + React + TanStack Query + shadcn/ui + Tailwind v4 (`apps/web`), Node's built-in test runner for pure web helpers.

**Spec:** `docs/superpowers/specs/2026-11-18-recherche-ajout-sons-design.md`

## Global Constraints

- All user-facing text, errors (`{"detail": "<French message>"}`) and prompts are in **French**. The currency is « crédits », never « pièces ».
- `Point` and `SonProposal` contracts do not change; no new point types, roles or SQLite migration.
- Python ≥ 3.11, ruff line length 120: run `python -m ruff check asaru scripts tests` from `apps/api` (use the venv's python). Tests run offline; ffmpeg-dependent ones use `@needs_ffmpeg`.
- `apps/web` is **Next.js 16**: read `apps/web/node_modules/next/dist/docs/` before using an API you are unsure of. Web checks: `pnpm typecheck`, `pnpm lint`, `pnpm test` (added in Task 5).
- A manual sound goes through the same gates as an AI one: free sign-up credits never pay a paying sound (402 `PaidSoundLocked`), withdrawn sound refused (409), anything touching a balance stays inside the existing helpers.
- Never claim more than the backend does: no visible AI-suggestion button, no relevance score shown for the fake AI list. Human choices are never labelled « IA ».
- Manual points: `label` = `"Son ajouté par vous"`, `query` = `""`, `candidates` = `[]`, `gain_db` = `settings.export.foley_default_gain_db`, `sme_actif` = `true`. Minimum length 0.1 s; bounds `0 <= start < end <= project.duration_s` (no upper bound if `duration_s` is None).
- Default draft length from the button: 5 s, clamped to the film end (`DEFAULT_DRAFT_S`, flagged `[à confirmer]`). A drag shorter than 0.5 s is a seek, not a draft.
- Work on a new branch from the current one: `git checkout -b feat/recherche-ajout-sons`. Commit steps below run only if the user has allowed commits.

## Review Focus

Failure modes the spec implies; each is pinned by a test in the task named.

1. Drag right-to-left, past the film start or end, or a range under 0.1 s: clamped and sorted in the UI (Task 8), refused 422 by the API (Task 1).
2. A paying sound added manually with only free sign-up credits: 402, nothing created (Task 1); the picker shows it locked (Task 7).
3. Deleting a manual sound that brought a cultural note: the note goes too, and the next added point never reuses the freed id (Task 2).
4. Search input made of spaces, regex characters (`a(b`, `[`), accents or a typo: no crash, no filter for blank input, accents and one typo tolerated (Task 5).
5. A withdrawn sound already placed on the point stays visible and keepable in the picker, while withdrawn sounds are hidden otherwise (Task 5).

---

### Task 1: Create a manual sound (`POST /api/projects/{id}/points`)

**Files:**
- Create: `apps/api/asaru/validation/manual.py`, `apps/api/tests/test_manual_sounds.py`
- Modify: `apps/api/asaru/api/models.py` (new `ManualSoundIn`), `apps/api/asaru/api/routes.py` (route near `decide_point`, refactor `_check_sound_affordable` at ~l.555)

**Interfaces:**
- Produces (`manual.py`):
  - `MANUAL_MODULE = "manuel"`, `MIN_LENGTH_S = 0.1`, `class ManualSoundError(ValueError)` (French message).
  - `check_interval(start: float, end: float, duration: float | None) -> None`, raises `ManualSoundError`.
  - `add_manual_sound(points: list[Point], project_id: str, sound_id: str, start: float, end: float, gain_db: float, reserved: Iterable[str] = ()) -> tuple[Point, Decision]`: builds the point (see Global Constraints), appends it to `points`, returns it with `Decision(point_id=..., decision="approuve", mode="manuel")`. Ids come from `id_factory(points, reserved)`.
- Produces (`models.py`): `ManualSoundIn(type: Literal["son"] = "son", start: float, end: float, chosen: str, gain_db: float | None = None)`.
- Produces (route): `POST /projects/{project_id}/points`, status 201, `response_model=DecisionOut`. `ManualSoundError` maps to 422.
- Produces (`routes.py`): `_check_sound_affordable` keeps its signature but delegates to a new `_check_affordable(project: Project, rec: LibrarySound, account: Account, settings: Settings) -> None` (same 402 rules).

- [ ] **Step 1: Write the failing tests** in `tests/test_manual_sounds.py`. Reuse the `app`, `client`, `other`, `wav` fixtures and helpers as defined in `test_free_credits_and_profile.py` (copy the fixtures; import `upload` from `.test_api` and `publish` from `.test_library_api`). Every test uploads with `modules=["subtitles"]` (no foley) and is `@needs_ffmpeg`. Tests (`add(client, pid, **body)` posts to `/api/projects/{pid}/points` with `{"start": 1, "end": 3, "chosen": "souk_ambiance", **body}`):
  - `test_adds_a_placed_human_point_without_foley`: 201; `point` has `type == "son"`, `status == "approuve"`, `nature == "humain"`, `source_module == "manuel"`, `proposal["chosen"] == "souk_ambiance"`, `proposal["candidates"] == []`, `proposal["gain_db"] == settings.export.foley_default_gain_db`; it is in `GET …/points`; `repo.load_decisions(pid)[-1].mode == "manuel"`; project status becomes `"valide"`.
  - `test_overlap_with_other_points_is_allowed`: two adds over `1–3` both answer 201.
  - `test_refuses_bad_ranges` (parametrized `(start, end)`): `(3, 1)`, `(2, 2)`, `(-1, 2)`, `(1, 99)`, `(1, 1.05)` all 422 with a French `detail`.
  - `test_unknown_sound_is_404`, `test_withdrawn_sound_is_409` (other publishes a sound then `POST /api/library/{id}/retirer`), `test_paying_sound_with_only_free_credits_is_402_and_creates_nothing` (detail contains `"crédits achetés"`; points list unchanged).
  - `test_sound_with_a_note_adds_its_linked_note`: `chosen="youyous"` → `created` has one `sens` point whose `linked_to` is the new id.
  - `test_needs_session_and_ownership`: anonymous `TestClient(app)` → 401; `other` on Amel's project → 404.
- [ ] **Step 2: Run** `python -m pytest tests/test_manual_sounds.py -q` from `apps/api`. Expected: FAIL (404/405 on the route).
- [ ] **Step 3: Implement** `manual.py` and the route. Route order under `runner.lock`: `load_project`, `ensure_editable`, `check_interval`, `load_sound` (404), published check (`SoundWithdrawnError` → 409), file present (else 422 « Le fichier audio de ce son est absent de la bibliothèque. »), `_check_affordable`, `add_manual_sound`, `sync_sound_notes(..., reserved=_used_ids(...))`, `save_points`, `append_decisions`, `mark_edited`, return `DecisionOut`.
- [ ] **Step 4: Run** the tests again, plus `python -m pytest -q` and `python -m ruff check asaru scripts tests`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: add a sound by hand to a project`.

### Task 2: Move and delete a manual sound

**Files:**
- Modify: `apps/api/asaru/validation/manual.py`, `apps/api/asaru/api/models.py`, `apps/api/asaru/api/routes.py`, `apps/api/tests/test_manual_sounds.py`

**Interfaces:**
- Consumes: Task 1 (`MANUAL_MODULE`, `check_interval`, `ManualSoundError`, `add_manual_sound`).
- Produces (`manual.py`): `move_manual_sound(points: list[Point], point_id: str, start: float, end: float, duration: float | None) -> list[Point]` (the point plus its linked notes, whose `start`/`end` follow); `remove_manual_sound(points: list[Point], point_id: str) -> list[str]` (removes the point and its linked notes in place, returns every removed id). Both raise `KeyError` for an unknown id and `ManualSoundError` (« Seuls les sons ajoutés par vous peuvent être déplacés ou supprimés. ») when `source_module != "manuel"`.
- Produces (`models.py`): `IntervalIn(start: float, end: float)`, `PointsChangeOut(points: list[Point], removed: list[str], project: ProjectOut)`.
- Produces (routes): `PUT /projects/{id}/points/{point_id}/intervalle` and `DELETE /projects/{id}/points/{point_id}`, both `PointsChangeOut`; `ManualSoundError` → 422, unknown point → 404.

- [ ] **Step 1: Write the failing tests** (same file, same fixtures):
  - `test_move_updates_the_point_and_its_note`: add `youyous` at `1–3`, PUT `{start: 2, end: 4}` → 200, returned `points` hold the sound and its note both at `2–4`; persisted by a fresh `GET …/points`.
  - `test_move_refuses_bad_range_and_ai_points`: `(4, 2)` → 422; PUT on an AI point from a `["foley"]` upload → 422 with « Seuls les sons ajoutés par vous… ».
  - `test_delete_removes_the_point_and_its_note_and_never_reuses_ids`: add `youyous` (ids `a` for the sound, `n` for the note), DELETE → `removed == [a, n]` (any order), both gone; a new add gets an id different from `a` and `n`.
  - `test_delete_refuses_ai_points` → 422; both routes 401 without session, 404 on someone else's project.
- [ ] **Step 2: Run** `python -m pytest tests/test_manual_sounds.py -q`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** the two functions and routes (same lock/ownership/`ensure_editable`/`mark_edited` pattern as Task 1). Deleted ids stay reserved because the add decision remains in `decisions.json`.
- [ ] **Step 4: Run** the full suite and ruff. Expected: pass.
- [ ] **Step 5: Commit** `feat: move and delete a sound added by hand`.

### Task 3: Export and billing without the `foley` gate, passport wording

**Files:**
- Modify: `apps/api/asaru/export/kit.py` (~l.118-120), `apps/api/asaru/billing/export.py` (`placed_sounds`, l.65-66), `apps/api/asaru/export/passport.py` (`_who_did_what`, ~l.147-151), `apps/api/tests/test_manual_sounds.py`, existing tests that assert the old « module foley non sélectionné » behaviour if any (`grep -rn "foley non" tests`).

**Interfaces:**
- Consumes: Task 1 (`add` helper, manual points exist in a project without `foley`).

- [ ] **Step 1: Write the failing tests** (in `test_manual_sounds.py`, `@needs_ffmpeg`, project uploaded with `["subtitles"]`):
  - `test_export_mixes_and_licenses_a_manual_sound_without_foley`: add a free team sound, `GET …/export/devis` lists it (look at `test_export_billing.py::test_quote_lists_fees_and_sound_prices` for the quote's shape), export succeeds, `GET …/licences` contains the sound id, and the exported MP4's audio differs from the source audio's MD5 (or `passport["traitement"]` / kit warnings show it was mixed: follow how `test_export_billing.py` proves a mix).
  - `test_passport_says_manual_sound_was_added_by_the_author`: after export, `passport["qui_a_fait_quoi"]` has an entry with `element == "Son"`, `mention == "ajouté par l'auteur·rice"`, `ia is False`.
  - `test_without_any_sound_the_original_audio_is_kept`: subtitles-only project, no sound, export succeeds and warnings do not mention foley.
- [ ] **Step 2: Run** them. Expected: FAIL (nothing mixed, nothing billed, old wording).
- [ ] **Step 3: Implement.** Delete the `"foley" not in project.modules_resolved` tests in `kit.py` and `placed_sounds` (keep the audio description for the no-sound case, reworded « bande sonore d'origine conservée (aucun son placé) »). In `_who_did_what`, a placed son point with `source_module == "manuel"` reads « ajouté par l'auteur·rice » (`ia=False`); other human choices keep « choisi par l'auteur·rice hors proposition ».
- [ ] **Step 4: Run** `python -m pytest -q` and ruff; fix tests that encoded the old foley gate only if they asserted the gate itself. Expected: pass.
- [ ] **Step 5: Commit** `feat: export and bill manual sounds in every project`.

### Task 4: Scaffold the AI scene suggestion (stub, no UI)

**Files:**
- Create: `apps/api/asaru/library/suggest.py`, `apps/api/tests/test_sound_suggestions.py`
- Modify: `apps/api/asaru/modules/fakes.py`, `apps/api/asaru/api/models.py`, `apps/api/asaru/api/routes.py`

**Interfaces:**
- Produces (`models.py`): `SoundSuggestion(sound_id: str, raison: str)`, `SoundSuggestionsIn(start: float, end: float, query: str = "")`, `SoundSuggestionsOut(suggestions: list[SoundSuggestion])`.
- Produces (`suggest.py`): `suggest_sounds(settings: Settings, library: dict[str, LibrarySound], start: float, end: float, dialogue: list[str], query: str = "") -> list[SoundSuggestion]`. Fake mode (`settings.fake_mode`) returns `fake_sound_suggestions(query or " ".join(dialogue), library)`; otherwise raises `NotImplementedError` with a comment describing the intended call (all published records + the dialogue around the range, Pydantic-validated JSON from `ctx.llm`, disk-cached, one reason per sound).
- Produces (`fakes.py`): `fake_sound_suggestions(query: str, library: dict[str, LibrarySound], k: int = 3) -> list[SoundSuggestion]` built on `fake_foley_search`, reason « Suggestion simulée : mots communs avec « {query} ». ».
- Produces (route): `POST /projects/{id}/sons/suggestions` → `SoundSuggestionsOut`; outside fake mode answers 501 `{"detail": "Les suggestions de l'IA pour un moment du film ne sont pas encore disponibles."}`. Dialogue = French lines of `subtitles_fr.json` overlapping the range (empty list if the artifact is absent). Searches `searchable(load_library(settings))` only.

- [ ] **Step 1: Write the failing tests:** fake mode `query="souk"` → 200 and the first suggestion has `sound_id == "souk_ambiance"` and a non-empty `raison`; `settings.providers.llm = "groq"` (and `asr`) → 501 with the French detail above; `suggest_sounds` called directly with real-mode settings raises `NotImplementedError`; 401 without session, 404 on someone else's project.
- [ ] **Step 2: Run** `python -m pytest tests/test_sound_suggestions.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** as specified. No web client code for this route.
- [ ] **Step 4: Run** full suite + ruff. Expected: pass.
- [ ] **Step 5: Commit** `feat: scaffold AI sound suggestions (stub)`.

### Task 5: Web search library (`lib/sound-search.ts`) and test runner

**Files:**
- Create: `apps/web/lib/sound-search.ts`, `apps/web/lib/sound-search.test.ts`
- Modify: `apps/web/package.json` (`"test": "node --test lib/*.test.ts"`), `apps/web/tsconfig.json` (`allowImportingTsExtensions: true`), `apps/web/components/library/library-view.tsx` (use the new search instead of its local `fold`/`matches`)

**Interfaces:**
- Produces (`sound-search.ts`; imports **types only**, via `import type`, so Node can run it):
  - `fold(text: string): string` (lower-case, accents removed).
  - `searchSounds(sounds: LibrarySound[], query: string): LibrarySound[]`: blank query returns the input order; every word must match; a word matches a field by substring after folding, or by edit distance ≤ 1 against a token of that field when the word has 5+ letters (≤ 2 when 9+), never for shorter words; score per word = best field weight (titre 4, tags 3, lieu 2, description/contexte/auteur/sme_fr 1), halved for a fuzzy match; sorted by total score, ties keep input order. Query is never used as a regex.
  - `type PriceFilter = "tous" | "gratuits" | "payants"`.
  - `pickerResults(sounds: LibrarySound[], opts: { query: string; price: PriceFilter; mine: boolean; candidateIds: string[]; keepId: string | null }): { suggested: LibrarySound[]; others: LibrarySound[] }`: withdrawn sounds are dropped unless `id === keepId`; `price` uses `prix_detail.total`; `mine` uses `est_a_moi`; when the query is blank, `suggested` holds the candidates (in `candidateIds` order) that pass the filters and `others` the rest by title; when the query is not blank, `suggested` is empty and `others` is the relevance-ranked list.

- [ ] **Step 1: Write the failing tests** (`node:test` + `node:assert/strict`, import `./sound-search.ts`; build sounds with a small `sound(partial)` factory): `"fete"` finds « Fête du village »; `"ambience"` finds « Ambiance de marché » (one typo); `"pas"` does not match « pis » (short word, no fuzzy); two words both required; a title hit ranks above a description-only hit; blank and `"   "` queries keep input order; `"a(b"` and `"["` return `[]` without throwing; `pickerResults`: withdrawn hidden but kept when `keepId` matches, price filters, `mine`, blank query puts candidates first in AI order, non-blank query returns `suggested == []`.
- [ ] **Step 2: Run** `pnpm test` from `apps/web` after adding the script. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `sound-search.ts` and wire `library-view.tsx` to `searchSounds` (its filters for withdrawn/mine stay as they are). Add the tsconfig flag and the script.
- [ ] **Step 4: Run** `pnpm test`, `pnpm typecheck`, `pnpm lint`. Expected: pass; `/sons` search still works.
- [ ] **Step 5: Commit** `feat: tolerant sound search shared by the library and the editor`.

### Task 6: Web data layer and provenance labels

**Files:**
- Create: `apps/web/lib/points.test.ts`
- Modify: `apps/web/lib/api.ts`, `apps/web/lib/queries.ts`, `apps/web/lib/points.ts`, `apps/web/lib/labels.ts`, `apps/web/components/points/point-badges.tsx`, `apps/web/components/workspace/points-list.tsx`

**Interfaces:**
- Produces (`api.ts`): `ManualSoundIn { start: number; end: number; chosen: string; gain_db?: number }`, `PointsChangeOut { points: Point[]; removed: string[]; project: ProjectOut }`, `api.addSound(projectId: string, body: ManualSoundIn): Promise<DecisionOut>` (`POST …/points`, adds `type: "son"`), `api.moveSound(projectId: string, pointId: string, range: { start: number; end: number }): Promise<PointsChangeOut>`, `api.removeSound(projectId: string, pointId: string): Promise<PointsChangeOut>`.
- Produces (`queries.ts`): `useAddSound(projectId)`, `useMoveSound(projectId)`, `useRemoveSound(projectId)` mutations that update `keys.points`, `keys.project`, `keys.projects`, `keys.export`, and toast on error like `useDecide` (reuse `replacePoint`; extend it or add a helper to apply a `PointsChangeOut`). `useAddSound` also shows the cultural-note toasts `useDecide` shows.
- Produces (`points.ts`, imports types only): `type PointOrigin = "ia" | "manuel" | "choix_humain"`; `pointOrigin(p: Point): PointOrigin` (`manuel` when `source_module === "manuel"`; `choix_humain` when a son point's `nature === "humain"` and `proposal.proposition_ia` exists; else `ia`); `DEFAULT_DRAFT_S = 5`; `pointTitle` falls back to `"Son ajouté par vous"` when a son point has neither `label` nor `query`.
- Produces (`labels.ts`): `POINT_ORIGIN_LABELS: Record<PointOrigin, string>` = « Détecté par l'IA » / « Ajouté par vous » / « Son choisi par vous ». (`point-badges.tsx`): `PointOriginTag({ origin })`, shown in `points-list.tsx` rows and (Task 7) the inspector header.

- [ ] **Step 1: Write the failing tests** in `lib/points.test.ts`: `pointOrigin` returns the right value for an AI son point, a manual one, an AI point rewritten with another sound, and a `sens` point (always `ia`); `pointTitle` of a manual point with empty `query` is « Son ajouté par vous ».
- [ ] **Step 2: Run** `pnpm test`. Expected: FAIL.
- [ ] **Step 3: Implement** the types, client calls, hooks, helpers, labels and the origin tag in the list.
- [ ] **Step 4: Run** `pnpm test`, `pnpm typecheck`, `pnpm lint`. Expected: pass.
- [ ] **Step 5: Commit** `feat: web client and provenance labels for manual sounds`.

### Task 7: `SoundPicker` in the inspector (search for AI points)

**Files:**
- Create: `apps/web/components/workspace/sound-picker.tsx`
- Modify: `apps/web/components/workspace/point-inspector.tsx` (`SonDetail`, move `SoundChoice`/`BuyLicence` out or export them), `apps/web/components/workspace/workspace.tsx` (pass the library list)

**Interfaces:**
- Consumes: `pickerResults`, `PriceFilter` (Task 5); `PointOriginTag` (Task 6).
- Produces: `SoundPicker({ projectId, sounds, candidateIds, value, onChange, keepId, isLocked }: { projectId: string; sounds: LibrarySound[]; candidateIds: string[]; value: string | null; onChange: (id: string) => void; keepId: string | null; isLocked: (id: string | null) => boolean })`. Contents: search input (`InputGroup` with a search icon, label « Rechercher un son »), price toggle (Tous / Gratuits / Payants), a « Mes sons » toggle, a « Suggérés par l'IA » heading above the candidates when the query is blank, then the other results; each row is today's `SoundChoice` (radio, badges, creator, place, price or « Licence achetée pour ce projet », lock message, withdrawn/missing-file warnings, player outside the label, `BuyLicence`) plus a « Suggéré par l'IA » badge when the id is in `candidateIds`. No result: « Aucun son ne correspond. » with a « Effacer les filtres » button. Results container is scrollable (`max-h` ~ 24rem) and announces the count with `aria-live="polite"`.
- `SonDetail` renders `SoundPicker` instead of the candidate-only radio list; the "Aucun son ne correspond à ce moment" text stays above it when `candidates` is empty. The inspector header shows `PointOriginTag` and, for `choix_humain`, « L'IA proposait : {titre} » from `proposition_ia.chosen`.

- [ ] **Step 1: Implement** the component and wire it. No automated UI tests exist in this repo; the pure logic is covered in Task 5.
- [ ] **Step 2: Verify** `pnpm typecheck && pnpm lint && pnpm test`, then run API (`ASARU_FAKE=1 python -m uvicorn asaru.api.main:app --port 8000` from `apps/api`) and `pnpm dev`; upload a clip with foley and check in the browser: typing finds sounds outside the AI's three, accents and a typo work, free/paid/AI badges and the lock message show, playing a result never selects it, picking another sound and « Placer ce son » changes the point and shows « Son choisi par vous ».
- [ ] **Step 3: Commit** `feat: search the whole library from a sound point`.

### Task 8: Draft sound (Son lane drag, « Ajouter un son », manual point actions)

**Files:**
- Create: `apps/web/components/workspace/new-sound-panel.tsx`
- Modify: `apps/web/lib/points.ts` + `points.test.ts`, `apps/web/components/workspace/passage-timeline.tsx`, `apps/web/components/workspace/workspace.tsx`, `apps/web/components/workspace/point-inspector.tsx` (export `DecisionBar`; manual-point actions)

**Interfaces:**
- Consumes: `SoundPicker` (Task 7), `useAddSound`/`useMoveSound`/`useRemoveSound`, `DEFAULT_DRAFT_S` (Task 6).
- Produces (`points.ts`): `draftRange(anchor: number, current: number, total: number): { start: number; end: number }` (sorted, clamped to `[0, total]`, rounded to 0.01) and `MIN_DRAG_S = 0.5`.
- Produces (`PassageTimeline` new props): `draft: { start: number; end: number } | null`, `onDraft: (range: { start: number; end: number }) => void`, `onAddAtPlayhead: () => void`. A pointer-down on empty Son-lane space (not on a `[data-marker]`) starts a ghost range (dashed son-coloured marker) instead of scrubbing; on release, a span ≥ `MIN_DRAG_S` calls `onDraft(draftRange(...))`, otherwise it seeks. The Son lane label cell holds a small « + » button (`aria-label="Ajouter un son"`) calling `onAddAtPlayhead`. The draft is drawn as a dashed marker. Scrubbing on the ruler and subtitles lane is unchanged.
- Produces (`NewSoundPanel`): `NewSoundPanel({ projectId, draft, duration, sounds, onChange, onPlay, onCancel, onPlaced })` where `onChange(range)`, `onPlay()` plays the range, `onPlaced(pointId: string)` runs after a successful add. Shows two number inputs « Début (s) » / « Fin (s) » (step 0.1, same bounds as the API, inline French error), `SoundPicker` with `candidateIds=[]`, and a `DecisionBar` whose accept button (`data-decision="accept"`, « Placer ce son ») is disabled until a valid sound and range are set and whose reject button (`data-decision="reject"`, « Annuler ») cancels. Escape cancels.
- `workspace.tsx`: `types` always contains `"son"`; state `draft`; while `draft` is set the right panel shows `NewSoundPanel` instead of `PointInspector`; `onAddAtPlayhead` opens a draft `{ start: clock.time, end: Math.min(clock.time + DEFAULT_DRAFT_S, duration) }`; `onPlaced` selects the new point and clears the draft; selecting any point clears the draft.
- Manual points in `PointPanel` (`source_module === "manuel"`): « Modifier le moment » (the same two inputs + « Enregistrer », via `useMoveSound`), « Supprimer » behind an `AlertDialog` confirmation (via `useRemoveSound`, then select the neighbouring point); no « Ne rien placer ». Placing another sound on a manual point still works through the picker.

- [ ] **Step 1: Write the failing tests** in `lib/points.test.ts`: `draftRange(8, 3, 10)` → `{start: 3, end: 8}`; `draftRange(2, -5, 10)` → `{start: 0, end: 2}`; `draftRange(9, 30, 10)` → `{start: 9, end: 10}`; `draftRange(1.234, 4.567, 10)` → `{start: 1.23, end: 4.57}`.
- [ ] **Step 2: Run** `pnpm test`. Expected: FAIL.
- [ ] **Step 3: Implement** `draftRange`/`MIN_DRAG_S`, then the timeline, panel, workspace wiring and manual-point actions. The Son lane stays visible even for projects analysed without foley.
- [ ] **Step 4: Verify** `pnpm test && pnpm typecheck && pnpm lint`, then in the browser (`ASARU_FAKE=1`): upload a clip with only subtitles; the Son lane exists; drag right-to-left and past the end, the range is sorted and clamped; a tiny drag only seeks; « + » opens a 5 s draft at the playhead; placing a free sound adds a « Ajouté par vous » point; moving and deleting it works; placing a paying sound with only free credits shows the lock and the API refuses; export the kit and check the passport says « ajouté par l'auteur·rice ».
- [ ] **Step 5: Commit** `feat: add sounds by dragging on the timeline or from the playhead`.

### Task 9: Documentation and final verification

**Files:**
- Modify: `.claude/CLAUDE.md`, `.claude/Asaru_reference_doc.md`, and `docs/architecture.md` / `docs/donnees.md` only where they describe son points or the `foley` gate (`grep -n "foley\|point son\|candidates" docs/*.md`).

- [ ] **Step 1: Update CLAUDE.md** with targeted edits (no rewrite): manual sound points (`source_module: "manuel"`, the three routes, id reservation), export/billing no longer gated on `foley`, the new editor pieces (`SoundPicker`, `lib/sound-search.ts`, Son lane drag, `pnpm test`), and under « Simulated / stubbed » the `suggest_sounds` scaffold (real mode `NotImplementedError`, route 501, no UI; planned as the LLM ranking of the library against the scene). Add the same facts to the reference doc, and remove the « Code lags the doc » line items this work closes if any.
- [ ] **Step 2: Run everything:** `python -m pytest -q`, `python -m ruff check asaru scripts tests` (in `apps/api`), `pnpm test && pnpm typecheck && pnpm lint` (in `apps/web`). Expected: all green, ffmpeg tests not skipped on a machine with ffmpeg.
- [ ] **Step 3: Commit** `docs: record manual sounds and the stubbed AI suggestion` (CLAUDE.md and the reference doc are committed to sync the team).
