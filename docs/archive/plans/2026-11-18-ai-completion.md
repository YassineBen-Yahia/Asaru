# AI Completion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace ASARU's simulated-only sound intelligence and draft-only cultural corpus with a traceable, testable AI pipeline that produces subtitles, cultural context, and reviewable real-sound proposals.

**Architecture:** Keep the existing module pipeline and its human approval boundary. Add a structured vision adapter and LLM-backed scene/event and library-ranking helpers; in offline fake mode they use deterministic fixtures. Expand the YAML glossary from the curated user-supplied dataset while keeping every entry `brouillon` until a Tunisian reviewer validates it.

**Tech Stack:** Python 3.11+, FastAPI, Pydantic, httpx/OpenAI-compatible Groq/Ollama endpoints, FFmpeg, RapidFuzz, PyYAML, pytest.

**Spec:** `README.md`, `docs/architecture.md`, `docs/ethique.md`, and the supplied SAFAR reference, technical, and working documents.

## Global Constraints

- The video stream remains unmodified; generated content is always a proposal subject to human approval.
- Only the existing `son` and `sens` point types may be emitted.
- Real audio in the library is preferred; synthetic sound generation remains out of scope.
- All cultural entries remain `brouillon` with `valide_par: null` until independently validated by a Tunisian reviewer.
- The Scribd control file is never ingested as source content; it is only used for lexical checks because its metadata flags rights restrictions.
- Cloud providers must honor `privacy.cloud_allowed`; fake mode must remain offline and deterministic.

## Review Focus

- A sound-analysis provider failure must fail the job visibly, never fabricate suggestions.
- Scene descriptions and sound events must be bounded to the clip duration and use Pydantic validation.
- Library ranking must not recommend withdrawn sounds or invent identifiers.
- Arabic script, French accents, Latin transliteration, and digit transliteration must normalize consistently.
- Expanded entries must preserve short-note limits and draft provenance.

---

### Task 1: Curated glossary ingestion and matching

**Files:**
- Modify: `apps/api/data/glossary/tn_culture.yaml`
- Modify: `apps/api/asaru/modules/culture/glossary.py`
- Modify: `apps/api/tests/test_subtitles.py`

**Interfaces:**
- Produces: `normalize(text: str) -> str` and the existing `find_in_text(...) -> list[Match]`.
- Consumes: `GlossaryEntry` and the existing culture module.

- [ ] **Step 1: Write failing tests** for digit transliteration and a curated proverb match while asserting all entries are draft and notes fit the 80-character limit.
- [ ] **Step 2: Run** `pytest tests/test_subtitles.py -k glossary -v` and confirm the new tests fail.
- [ ] **Step 3: Add the curated, non-Scribd entries from `proverbes_tunisiens_base_fr.json` to the YAML glossary** with source URLs, forms in Arabic and transliteration, and draft status; normalize transliteration digits (`3`, `5`, `7`, `9`) without weakening Arabic matching.
- [ ] **Step 4: Run** `pytest tests/test_subtitles.py -k glossary -v` and confirm it passes.

### Task 2: Multimodal scene and sound-event analysis

**Files:**
- Modify: `apps/api/asaru/core/vision.py`
- Modify: `apps/api/asaru/modules/base.py`
- Modify: `apps/api/asaru/core/pipeline.py`
- Modify: `apps/api/asaru/modules/sound/module.py`
- Modify: `apps/api/asaru/modules/fakes.py`
- Modify: `apps/api/asaru/core/schemas.py`
- Create: `apps/api/asaru/modules/sound/prompts.py`
- Modify: `apps/api/tests/test_adapters.py`
- Modify: `apps/api/tests/test_pipeline_e2e.py`

**Interfaces:**
- Produces: `VisionClient.describe(images: list[Path]) -> list[str]` and validated `SoundEvent` artefacts.
- Consumes: prepared keyframes, `Context.vision`, `Context.llm`, `SoundEvent` and the sound module output read by `FoleyModule`.

- [ ] **Step 1: Write failing tests** for provider privacy, deterministic fake scene analysis, bounded event timestamps, and the vision provider recorded in the project passport.
- [ ] **Step 2: Run** the targeted adapter/pipeline tests and confirm failure because the adapter or real event analysis is absent.
- [ ] **Step 3: Implement the OpenAI-compatible vision adapter** with base64 keyframes, cache, retry, provider metadata, and cloud/privacy enforcement; add lazy `Context.vision` and provider recording.
- [ ] **Step 4: Implement the sound module** to describe prepared frames, request structured expected sound events from the LLM, validate/clamp events, publish `sound_events.json`, and use a deterministic fake handler only in fake mode.
- [ ] **Step 5: Run** targeted tests and the API suite for this module, confirming they pass.

### Task 3: Real AI library ranking for an editor-selected moment

**Files:**
- Modify: `apps/api/asaru/library/suggest.py`
- Modify: `apps/api/asaru/api/routes.py`
- Modify: `apps/api/asaru/modules/foley/module.py`
- Modify: `apps/api/tests/test_sound_suggestions.py`

**Interfaces:**
- Produces: `suggest_sounds(settings, library, start, end, dialogue, query, llm=None) -> list[SoundSuggestion]`.
- Consumes: a validated `SoundSuggestion`, searchable library records, and an optional LLM client.

- [ ] **Step 1: Write failing tests** showing real mode invokes a structured LLM response, rejects unknown and withdrawn sound IDs, and retains fake-mode behavior.
- [ ] **Step 2: Run** `pytest tests/test_sound_suggestions.py -v` and confirm the real-mode test fails.
- [ ] **Step 3: Implement structured LLM ranking** over real library metadata, filter IDs against the searchable library, wire the route to `make_llm`, and use the same function from foley when proposing candidates.
- [ ] **Step 4: Run** `pytest tests/test_sound_suggestions.py -v` and confirm it passes.

### Task 4: Full verification and demo execution

**Files:**
- Modify: `README.md`
- Test: `apps/api/tests/`

**Interfaces:**
- Consumes: every completed AI module and `ASARU_FAKE=1` offline mode.

- [ ] **Step 1: Update the README's real-versus-simulated table and run instructions** to accurately describe the new AI stages and their review boundaries.
- [ ] **Step 2: Run** `python -m pytest` from `apps/api` and resolve regressions.
- [ ] **Step 3: Execute an offline end-to-end analysis** with subtitles, culture, and foley on the generated sample clip; inspect the points and artefacts.
- [ ] **Step 4: Commit the feature branch** with the tests and documentation.
