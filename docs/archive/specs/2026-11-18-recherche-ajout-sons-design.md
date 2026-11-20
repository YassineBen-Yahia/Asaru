# Search and add sounds in the editor: design

Date: 2026-11-18. Size: a project (backend + editor UI + export rule). Status: waiting for approval.
Language: this doc is in English; every UI string, error message and prompt it names is French, as in the rest of the repo.

## Intent and why

Today a `son` point only offers the (up to 3) sounds the AI proposed, chosen by `fake_foley_search` (keyword overlap). The user can't look at the rest of the library from the editor, can't tell why a sound is there, and can't add a sound the AI didn't flag. Asaru's rule is "the AI proposes, a human decides": the human must be able to decide freely, with the whole library in reach, and the interface must say clearly what comes from the AI, what is free, what is paid.

## Goals

1. **Search the whole library from the editor**, for an AI point ("Chercher un autre son") and for a new sound.
2. **Add a sound with no AI point**, two ways in: drag a range on the Son lane of the timeline, or the "Ajouter un son" button (range starts at the playhead, editable).
3. **Clear labelling** of every result and every placed sound: suggested by the AI / chosen by the user / added by the user, free / paid (price) / licence already bought / the user's own.
4. Manual sounds work in **every project**, including those analysed without the `foley` module.
5. **Scaffold** (not build) the AI scene-based suggestion, and record it in the docs as stubbed.

## Non-goals

- Smart (semantic, embedding, LLM) search. Only the scaffold in goal 5, with no UI.
- Moving or resizing existing markers by drag; editing the time range of AI points (only manual points are editable in time).
- Several sounds in one gesture, looping a short sound over a long range, reading the sound's real duration.
- New point types, roles, or changes to billing amounts.

## Anti-goals (a failure even if it works)

- Calling a human choice "IA", or the reverse. The passport must say who did what.
- A free sign-up credit paying a paying sound (existing gate, must also cover manual adds).
- UI copy claiming more than the backend does (CLAUDE.md principle 4): no visible AI-suggestion button until it works; no ranking score shown for the fake AI list.

## Constraints from the code

- A manual sound is a `Point` of type `son`: `source_module: "manuel"`, `nature: "humain"`, `status: approuve` at creation, `proposal` valid as `SonProposal` (`query: ""`, `candidates: []`, `chosen`, `gain_db` = `export.foley_default_gain_db`, `sme_actif: true`). No contract change: `Point` and `SonProposal` stay as they are.
- `mixdown.py` already trims each sound to `end - start` with a fade-out (min 0.1 s), so a dragged range is audible. A sound shorter than the range just ends early.
- Two places stop everything when `foley` is not in `project.modules_resolved`: `export/kit.py` (~l.118) and `billing/export.py::placed_sounds` (l.65). Both must drop that test (no son point kept means no placement means original audio, which is already the outcome). `placed_sounds` stays the one rule for what is mixed AND charged.
- Workspace derives its lanes from `modules_resolved` (`workspace.tsx`, `types`): the Son lane must always exist.
- IDs: `id_factory(points, reserved=_used_ids(...))`, never reuse a decision-log id. Deleting a point must remove its linked notes itself (`sync_sound_notes` only walks existing son points).

## Approaches considered

**Interaction (decided in conversation):** (1) button + playhead, (2) drag on the Son lane, (3) sound first, time later. **Chosen: 1 + 2**, both opening the same picker; 3 rejected (easy to get wrong).

**Search smartness (decided):** (a) tolerant local search, (b) LLM query expansion, (c) LLM ranks the library against the scene (dialogue around the range, with a reason per result), (d) embeddings. **Chosen: (a) now; (c) scaffolded only; (b) dropped (c covers it); (d) dropped** (new dependency or service for a library of 3 real sounds).

**Where search runs:** client-side over the library the editor already loads (`useLibrary`) vs a new server route. **My call: client-side**: instant, offline, no request per keystroke, works in fake mode. Revisit when the library no longer fits in one response.

## Design

### Backend (`apps/api`)

- `POST /api/projects/{id}/points` (session required, another account's project is 404, `ensure_editable`, under `runner.lock`). Body `{type: "son", start, end, chosen, gain_db?}`. Validates `0 <= start < end <= project.duration_s`, minimum 0.1 s, the sound exists, is published, has its file (withdrawn: 409 like `SoundWithdrawnError`). Applies the existing per-sound gate (refactor `_check_sound_affordable` to take a sound id, 402 `PaidSoundLocked` / `InsufficientCredits`). Creates the point, runs `sync_sound_notes`, appends a `Decision(mode="manuel", decision="approuve")`, `mark_edited` (so an export becomes `stale`). Returns the same shape as `DecisionOut`.
- `PUT /api/projects/{id}/points/{point_id}/intervalle` `{start, end}`: only for `source_module == "manuel"` son points (422 otherwise), same bounds; marks the project edited. Linked notes follow the new times (update their `start`/`end`).
- `DELETE /api/projects/{id}/points/{point_id}`: only manual son points; removes linked notes; the decision-log ids stay reserved.
- Export: remove the two `foley` tests above. Passport: a manual son point reads "ajouté par l'auteur·rice", `ia: false`, with no "proposition IA" (check `export/passport.py` ~l.140-156, `source_module` is the discriminator).
- **Scaffold of idea (c)**, `asaru/library/suggest.py`: `SoundSuggestion(sound_id, raison)` model and `suggest_sounds(settings, library, start, end, dialogue, query) -> list[SoundSuggestion]`. In fake mode (`ASARU_FAKE`) it returns `fake_foley_search` hits with a canned French reason (new `fake_sound_suggestions` in `modules/fakes.py`). In real mode it raises `NotImplementedError` like `FasterWhisperASR`, with a short comment on the intended LLM call (all records + dialogue around the range, Pydantic-validated, cached). Route `POST /api/projects/{id}/sons/suggestions` returns 501 `{"detail": "<French message>"}` in real mode. **No UI yet.**

### Web (`apps/web`)

- `lib/sound-search.ts` (moved out of `library-view.tsx`, which then imports it; `/sons` benefits too): accent/case folding, every typed word must match; typos tolerated with a small edit-distance (1 edit for words of 5+ letters, 2 for 9+), no new dependency; ranking title > tags > place > description; stable order when the query is empty.
- `SoundPicker` component (replaces the radio list in `SonDetail`): search field, filters (Tous / Gratuits / Payants, "Mes sons"), results. With no query, the AI's candidates come first under a "Suggérés par l'IA" heading, then the rest. Each row: title, creator, place, price badge (Gratuit / N crédits / Licence achetée / Le vôtre), "Suggéré par l'IA" badge when it is a candidate, the existing player (`SoundPlayer` with `projectId`), the lock message (`isSoundLocked`), and `BuyLicence` for a buyable paying sound. Withdrawn sounds are hidden unless already placed on that point. Empty result: a sentence saying nothing matches, with the way to clear filters.
- Provenance on the point (inspector header and `points-list`): "Détecté par l'IA" / "Ajouté par vous"; for an AI point where the user chose another sound, "Vous avez choisi ce son (l'IA proposait : X)" (data already kept in `proposition_ia`).
- Draft sound in `workspace.tsx`: `draft: {start, end} | null`. Drag starting on an empty spot of the Son lane (not on a marker) draws a ghost range; released at 0.5 s or more it opens the draft in the right panel, below that it is a plain seek (scrub stays on the ruler and the subtitles lane). "Ajouter un son" (in the Son lane label) opens a draft at the playhead, default 5 s clamped to the film end `[à confirmer]`. The draft panel: timecode fields for start and end, `SoundPicker`, a `DecisionBar` ("Placer ce son" / "Annuler") using the existing `data-decision` buttons so A/R keep working. Manual points show "Modifier le moment" and "Supprimer".
- `types` always contains `son`. `lib/api.ts` types and `lib/queries.ts` hooks for the three new routes.

### Docs

`CLAUDE.md`: record the manual add, the removed `foley` dependency, and in "Simulated / stubbed" the `suggest_sounds` scaffold (real mode `NotImplementedError`, route 501, no UI). The reference doc gets the same line (CLAUDE.md says to commit edits to both).

## Tests

API (`TestClient`, inline executor): create (200), no session (401), foreign project (404), bad range (422), unknown sound (404), withdrawn (409), paying sound with only free credits (402), note added and removed with the sound, interval edit and delete only on manual points, export mixes a manual sound in a project without `foley` and charges it once, passport wording, `suggest` route 501 outside fake mode. Tests use the temp library of sine waves. Web: `pnpm typecheck` and `pnpm lint`, then a manual run of both entry points.

## Left to the builder

Exact fuzzy thresholds and ranking weights; the default draft length (5 s is my guess); whether notes' time sync lives in `validation/links.py`; the French wording of messages and badges; keyboard handling of the Son-lane drag (arrow keys to nudge is welcome, not required).

## My calls, to check

Client-side search; manual sound created already placed (the "Placer ce son" click is the decision); only manual points editable in time; delete only for manual points; no visible button for the unbuilt AI suggestions; default draft length; this doc in English.
