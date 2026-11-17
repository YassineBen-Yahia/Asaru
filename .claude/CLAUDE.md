# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

Asaru: hackathon project (IA Éthique 360, OIF / INSAT) that prepares a Tunisian film for foreign audiences **without modifying the work**. The AI proposes, a human decides, and an "ethics passport" records who did what. Two apps: `apps/api` (Python pipeline + FastAPI) and `apps/web` (Next.js UI that calls it). There is no CLI anymore. All user-facing text, prompts, errors and docs are in **French** — keep that.

## Commands

Requires Python ≥3.11, `ffmpeg` + `ffprobe` on PATH, Node + pnpm, and (for real models) `GROQ_API_KEY` in `apps/api/.env` (copy `.env.example`). `make` is not installed on the author's Windows machine — the raw commands below work without it.

```bash
make setup | api | demo | web | dev | test | lint | test-video     # root Makefile, POSIX/Git Bash
# apps/api (run from apps/api, with its venv's python)
python -m uvicorn asaru.api.main:app --reload --port 8000           # API; ASARU_FAKE=1 → canned ASR/LLM, no key
python -m pytest -q                                                 # offline; e2e/API tests skip without ffmpeg
python -m pytest tests/test_api.py::test_full_flow_analyse_decide_export
python -m ruff check asaru scripts tests                            # line length 120, py311
# apps/web
pnpm dev | pnpm typecheck | pnpm lint                               # UI on :3000, API URL from NEXT_PUBLIC_API_URL
```

`apps/web` uses **Next.js 16** with breaking changes vs. older versions: read `apps/web/node_modules/next/dist/docs/` before using an API you're unsure of (e.g. `params` is a Promise; client pages use `use(params)`). Other scripts in `apps/api/scripts/`: `eval_asr.py` (WER/CER via jiwer, needs a human reference), `fetch_freesound.py` (CC0 sounds, needs `FREESOUND_API_KEY`).

## Architecture

Paths below are relative to `apps/api/` (config paths resolve from there: `config.API_ROOT`). One Python package `asaru/`, no external services. Projects, points, decisions and library sounds live in a local SQLite file (`storage/asaru.db`, stdlib `sqlite3`, `core/db.py`: WAL, one connection per operation, migrations by `PRAGMA user_version` — append to `MIGRATIONS`, never edit one); `ProjectRepository` hides it. A project folder `storage/projects/<id>/` (git-ignored) still holds the source video, `audio.wav`, `keyframes/`, JSON artifacts (transcript, subtitles), a disk `cache/` and `export/`. Old folders with `project.json` are ignored.

**Central object: the `Point` (point de passage)** in `asaru/core/schemas.py` — a time interval + `risk` + type-specific `proposal` dict + `nature` (ia/humain) + `status` (a_valider/approuve/reecrit/rejete) + `linked_to`. **Only two types: `son` and `sens`** (product principle 10), and **no validator roles** — one user decides everything. Language and access are handled without points: subtitles cover the whole clip (`subtitles_fr.json`, no per-line flags), and every library sound carries a **mandatory** SME (`LibrarySound.sme_fr`) that joins the SME track when the sound is placed, unless the user unchecks it (`SonProposal.sme_actif`). Proposal shapes are validated by `*Proposal` models (extra keys are kept). Per the README, changing this contract needs team agreement.

**Pipeline** (`asaru/core/pipeline.py`): `resolve()` expands the user-selectable modules (`subtitles`, `culture`, `foley`) into a dependency-ordered list, auto-adding internal ones (`prepare`, `transcription`, `sound_analysis`) and reporting why. `create_project()` imports the video; `analyse_project()` runs the modules in order (`run_pipeline()` = both, used by tests), persisting points, artifacts and the project after every module. Dependency chain: `culture→subtitles→transcription→prepare`; `foley→sound_analysis→prepare`. Only `culture` (sens) and `foley` (son) produce points.

**Module protocol** (`asaru/modules/base.py`): `name`, `requires`, `run(ctx) -> list[Point]`. Modules never touch the API or storage: they read earlier results from `ctx.outputs[<module>]`, publish artifacts with `ctx.publish(name, data, filename)`, and create points only through `ctx.make_point(...)` (assigns ID, validates proposal). A module may return an existing point (same `id`) to update it. ASR/LLM clients are created lazily on `ctx.asr` / `ctx.llm`, so a Son-only project needs no key.

**Provider adapters** (`core/asr.py`, `core/llm.py`, `core/http.py`, `core/cache.py`): chosen in `config/settings.yaml` (`providers.*`); model names live **only** there. LLM calls return JSON validated by Pydantic, retried once with the validation error; HTTP retries on 429/5xx with backoff; every ASR/LLM response is cached on disk by input hash. `privacy.cloud_allowed: false` makes Groq adapters raise `CloudNotAllowedError`.

**Validation** (`asaru/validation/links.py`): `decide()` applies approve/rewrite/reject (rewrite keeps the AI text in `proposition_ia` and flips `nature` to `humain`). A library sound may **carry a cultural note** like it carries its SME (most don't); `sound_note()` is the one place resolving it (today: the glossary entry of `glossary_ref`; the planned marketplace will have the AI suggest it at publish time). `sync_sound_notes()` runs after every decision: placing a sound with a note adds a linked `sens` point (`a_valider`, `source_module: regle_de_lien`, `proposal.sound_id`); the user may reject the note and keep the sound; rejecting or replacing the sound **removes** its note whatever its status (`DecisionOut.removed`). IDs in `decisions.json` are never reused. `set_sme()` toggles a son point's `sme_actif` without changing its status.

**Export** (`asaru/export/kit.py` orchestrates): only `approuve`/`reecrit` points are exported; pending ones are skipped with a warning. Mixes foley sounds (ffmpeg `adelay`+`amix`, original level kept) only if `foley` ran; writes SRT/VTT (`fr`, `fr_contexte`, and `sme` = dialogue + `sme_fr` of each sound actually mixed with `sme_actif` true — no sound placed, no SME track); muxes one MP4 with `-c:v copy` (video **never re-encoded**, verified by MD5 in tests) and soft `mov_text` tracks; writes `notes.json` and `passport.json`/`.html` (Jinja2 template in `export/templates/`).

**API** (`asaru/api/`): `create_app(settings, executor)` in `app.py`, routes in `routes.py` (all under `/api`, errors always `{"detail": "<French message>"}`), `runner.py` runs analyses in a 2-thread pool with a per-project lock for writes. Upload creates the project synchronously, then analysis runs in the background; `GET /projects/{id}/events` streams progress over SSE (FastAPI's native `EventSourceResponse`) by re-reading `project.json`, so it survives page reloads. On start-up `recover_interrupted()` marks half-run analyses as failed; `POST /projects/{id}/analyse` relaunches a failed one. Any decision after an export sets status back to `valide` → kit flagged `stale`; re-export clears `export/` first. Tests drive the API with `TestClient` and an inline executor (`tests/test_api.py`).

**Web** (`apps/web/`): App Router, shadcn/ui (radix base, `nova` style) + Tailwind v4, TanStack Query. `lib/api.ts` = typed client whose types mirror the Pydantic models (update both together); `lib/queries.ts` = hooks + `useProjectEvents` (SSE → query cache); `lib/labels.ts` = every French label for a backend id. Routes: `/projets`, `/projets/nouveau`, `/projets/[id]` (live analysis → workspace), `/projets/[id]/kit`. The workspace (`components/workspace/`) shares one `useVideoClock` between video stage (overlay layers), `PassageTimeline` (lanes per point type) and lists; hotkeys press the visible `[data-decision]` buttons so keyboard and mouse always agree. Brand tokens live in `app/globals.css` (teal/ink/paper; `son` = blue, `sens` = ochre — reserved for point types; AA contrast checked); the logo is inlined from `components/brand/logo-paths.ts` so it follows the theme.

## Real vs simulated

Real: orchestration/dependency resolution, ffmpeg prep, Groq Whisper transcription, LLM subtitle correction/segmentation/translation, glossary fuzzy match (rapidfuzz) + LLM notes, validation/link rules, full export.
**Simulated / stubbed:** `sound_analysis` returns fixed events from `modules/fakes.py`; foley search is keyword overlap (title, tags, description) over published library sounds; `FasterWhisperASR`, `VoskLintoASR` and `core/vision.py` raise `NotImplementedError`. `data/library/sounds/` has **no audio files** (entries in `records.yaml` are "[EN ATTENTE]"; export skips them with a warning). The 10-entry glossary is all `statut: brouillon` (no Tunisian reviewer yet). Don't present any of these as validated or measured — the repo's rule is "never claim more than is true" (unmeasured figures are written `[à mesurer]`).

## Gotchas

- **Code still lags the team reference doc** (v1.2, `.claude/Asaru_reference_doc.md`; point types, roles and the sound marketplace are aligned). Missing: auth, coins/packs/prices, licences, audible preview tag + export gate, AI-generated sounds, public registry, line-by-line subtitle editing and "marquer comme relus". Sounds are listened to as their clean file. Export **mixes** placed sounds into the MP4 audio, whereas the doc wants separate tracks. Check with the user before building any of these.
- Never reintroduce `langue`/`acces` points, per-point roles, or SME for sounds already in the film (out of scope per the product doc).
- Tests use a temp library of sine waves marked `nature: synthetique_test` (never put in `data/library`); the export warns if such a sound is mixed. Real library records must be `nature: reel`, CC0 or team-recorded, with `voix_identifiables` checked.
- **Sound marketplace** (`asaru/library/`, routes `/api/library*`, web `/sons*`): published at once (no moderation, removed from the reference doc in v1.2); the fiche needs SME (brackets, ≤ 42 chars), the creator's guarantees (`GARANTIES`, a 4th one when identifiable voices + training consent), training consent (no default). The AI-suggested cultural note is decided on the form before sending (`POST /api/library/note-suggestion` saves nothing). Withdrawing a sound or the consent is definitive and only for `origine: createur`; a withdrawn sound stays exportable where already placed (`SoundWithdrawnError` elsewhere). The team YAML is imported into the DB once per process. Never claim moderation, a licence, or training in progress.
- Old project folders created before the 2-type change won't load (`langue`/`acces` no longer valid). Context notes (`fr_contexte`) are dropped when <1 s of gap remains or >2 notes land on one line (reported in `notes.json`).
- Never claim in UI copy more than the backend does (product principle 4), e.g. don't say sounds are separate tracks.
- `.claude/` is in `.gitignore`, so this file is not versioned.
