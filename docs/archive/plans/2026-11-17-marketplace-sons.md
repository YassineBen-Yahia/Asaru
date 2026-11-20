# Bibliothèque sonore ouverte aux créateurs + SQLite — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Publier, consulter, écouter et retirer des sons dans l'application, avec SME, garanties, consentement et note culturelle décidée par le créateur ; projets et sons stockés dans SQLite.

**Architecture:** Un module `asaru/core/db.py` (sqlite3 standard, WAL, migrations par `user_version`) porte projets, points, décisions et sons. `ProjectRepository` garde son interface. Un nouveau paquet `asaru/library/` (store, publication, note proposée) alimente `load_library()` ; les routes `/api/library*` l'exposent. Côté web, trois écrans sous `/sons` et un lecteur dans l'inspecteur.

**Tech Stack:** Python 3.11+, FastAPI, sqlite3, Pydantic, ffprobe ; Next.js 16, shadcn/ui, TanStack Query.

**Spec:** `docs/superpowers/specs/2026-11-17-marketplace-sons-design.md`

## Global Constraints

- Tout texte visible, erreur (`{"detail": "<français>"}`) et doc en français.
- Aucune nouvelle dépendance Python ; `sqlite3` de la bibliothèque standard.
- Tests hors ligne, sans clé ; `ASARU_FAKE` / `providers.llm = "fake"` donne une note figée.
- Jamais de texte sur la modération, un prix, une licence émise ou un entraînement en cours.
- Le classement des candidats ne dépend que du score de recherche.
- SME : entre crochets, ≤ `subtitles.max_chars_per_line` (42) caractères.
- Note courte ≤ `culture.note_short_max` (80) caractères.
- Audio : `.wav .mp3 .flac .ogg .m4a`, ≤ `library.max_upload_mb` (50) Mo, un flux audio selon ffprobe.
- Vidéo jamais ré-encodée (test MD5 existant).
- `ruff` (ligne 120), `pnpm typecheck`, `pnpm lint` propres.

## Review Focus

1. Deux requêtes concurrentes (SSE qui lit pendant que l'analyse écrit) : pas de `database is locked` → WAL + `timeout` ; test : lecture pendant une transaction d'écriture ouverte.
2. Titre accentué ou non latin (« Youyous à la fête », « زغاريد ») : un ID valide et unique → slug ASCII avec repli `son` ; test.
3. Fichier renommé en `.wav` mais qui n'est pas de l'audio : refus en français, rien n'est écrit dans `storage/library/` → test.
4. Retirer deux fois un son ou retirer le consentement deux fois : 409 en français, la date d'origine n'est pas écrasée → test.
5. « Tout accepter » sur un projet dont un son proposé a été retiré : les autres points sont acceptés, celui-ci reste à valider → test.

---

### Task 1: Base SQLite et `ProjectRepository`

**Files:**
- Create: `apps/api/asaru/core/db.py`, `apps/api/tests/test_storage.py`
- Modify: `apps/api/asaru/core/storage.py`, `apps/api/asaru/core/config.py` (`Paths.database = storage/asaru.db`, `Paths.library_uploads = storage/library`, `LibraryCfg.max_upload_mb = 50`), `apps/api/config/settings.yaml`, `apps/api/asaru/api/app.py`, `apps/api/tests/conftest.py`, `apps/api/scripts/eval_asr.py`

**Interfaces:**
- Produces: `Database(path: Path)` (crée le dossier, applique les migrations) ; `Database.connect() -> ContextManager[sqlite3.Connection]` (commit / rollback / close) ; `database_for(settings) -> Database` (mis en cache par chemin résolu) ; `ProjectRepository(root: Path, db: Database)` — même API publique qu'avant ; `open_repository(settings) -> ProjectRepository`.
- Tables : `projects(id PK, created_at, data JSON)`, `points(project_id FK ON DELETE CASCADE, id, ordre, type, status, data JSON, PK(project_id,id))`, `decisions(rowid, project_id FK CASCADE, point_id, data JSON)`, `sounds(id PK, origine, statut, data JSON)`.

- [ ] Écrire `tests/test_storage.py` : `test_roundtrip_project_points_decisions` (sauver / relire, ordre des points conservé), `test_delete_removes_rows_and_folder`, `test_list_ids_ignores_old_json_folders` (un dossier avec `project.json` mais sans ligne n'apparaît pas), `test_read_while_write_transaction_open` (une connexion garde une transaction d'écriture ouverte, `load_project` répond quand même), `test_migrations_idempotent` (deux `Database` sur le même fichier, `user_version` == nombre de migrations).
- [ ] Lancer `python -m pytest tests/test_storage.py -q` → échec (module absent).
- [ ] Implémenter `db.py` et réécrire `ProjectRepository` sur la base ; retirer `project_json`, `points`, `decisions` de `ProjectPaths` ; `save_points` = suppression + insertion dans une transaction ; `new_id` évite les IDs présents en base ou sur disque.
- [ ] Brancher `app.py`, `conftest.py` (`paths.database = tmp_path/"asaru.db"`, `paths.library_uploads = tmp_path/"library"`), `eval_asr.py` sur `open_repository`.
- [ ] `python -m pytest -q` → tout passe ; `python -m ruff check asaru scripts tests` → propre.
- [ ] Commit `feat(api): stockage SQLite des projets, points et décisions`.

### Task 2: Fiche son étendue, store et import du YAML

**Files:**
- Create: `apps/api/asaru/library/__init__.py`, `apps/api/asaru/library/store.py`, `apps/api/tests/test_library.py`
- Modify: `apps/api/asaru/core/schemas.py`, `apps/api/asaru/modules/foley/library.py`, `apps/api/asaru/modules/foley/module.py`, `apps/api/asaru/modules/fakes.py` (`fake_foley_search` lit aussi `description`), `apps/api/asaru/export/passport.py`, `apps/api/asaru/export/templates/passport.html.j2`

**Interfaces:**
- Consumes: `database_for(settings)`.
- Produces (`schemas.py`): `SoundNote(term, note_short, note_long="", redigee_par: Literal["glossaire","ia","ia_reecrite","createur"], glossary_id: str|None=None, in_glossary=False, modele: str|None=None)` ; `LibrarySound` + `origine: Literal["equipe","createur"]="equipe"`, `description`, `contexte`, `note: SoundNote|None`, `consentement_entrainement: bool|None`, `consentement_retire_le`, `garanties: list[str]`, `garanties_le`, `statut: Literal["publie","retire"]="publie"`, `publie_le`, `retire_le` (tous facultatifs).
- Produces (`store.py`): `SoundStore(db)` avec `all() -> dict[str, LibrarySound]`, `get(id) -> LibrarySound|None`, `exists(id) -> bool`, `save(rec)`, `seed_from_yaml(path: Path) -> None` ; `sound_store(settings) -> SoundStore` (mis en cache par base, importe le YAML une fois par processus) ; `consent_label(rec) -> str` (« oui », « non », « retiré le … », « non renseigné ») ; `LICENCE_NON_EMISE = "aucune licence émise (prototype sans crédits)"`.
- `load_library(settings)` renvoie tous les sons (retirés compris) ; `sound_path(rec, settings)` résout `fichier` sous `library_uploads` pour `origine == "createur"`, sous `library_sounds` sinon ; `searchable(library) -> dict` = sons `publie`.

- [ ] Écrire dans `tests/test_library.py` : `test_seed_is_idempotent` (deux imports → 3 sons, `origine == "equipe"`), `test_seed_marks_missing_team_sound_retire` (YAML réduit à 2 entrées → le 3e `retire`, toujours présent), `test_foley_ignores_retired` (pipeline foley sur un son retiré → absent des candidats), `test_passport_lists_consent_and_licence` (un son `createur` dans `build_passport` → `consentement_entrainement == "oui"`, `licence == LICENCE_NON_EMISE`, `origine == "createur"`, `sme == "écrit par le créateur du son"`).
- [ ] Lancer → échec.
- [ ] Implémenter ; le passeport ajoute `origine`, `consentement_entrainement` (`consent_label`), `sme`, licence remplacée par `LICENCE_NON_EMISE` pour `createur` ; colonnes ajoutées au gabarit HTML.
- [ ] `python -m pytest -q` → tout passe.
- [ ] Commit `feat(api): fiche son étendue et bibliothèque en base`.

### Task 3: Publication, note proposée, retraits, routes

**Files:**
- Create: `apps/api/asaru/library/publish.py`, `apps/api/asaru/library/note.py`, `apps/api/tests/test_library_api.py`
- Modify: `apps/api/asaru/validation/links.py`, `apps/api/asaru/modules/fakes.py` (tâche `sound_note`), `apps/api/asaru/api/routes.py`, `apps/api/asaru/api/models.py`, `apps/api/asaru/api/app.py` (`PublishError` → 422, `LibraryConflict` → 409), `apps/api/tests/test_links.py`

**Interfaces:**
- Produces (`publish.py`): `GARANTIES: dict[str, str]` — clés `proprietaire`, `voix_consentement`, `pas_de_musique_tiers`, `voix_entrainement`, textes exacts du spec 7.5 ; `required_guarantees(voix: bool, consent: bool) -> list[str]` ; `class SoundSubmission(BaseModel)` (titre, description, tags ≥1, lieu, contexte?, auteur, sme_fr, voix_identifiables, consentement_entrainement, garanties, note?) ; `check_sme(text, max_chars) -> str` ; `new_sound_id(titre, exists: Callable[[str], bool]) -> str` ; `publish_sound(upload: Path, filename: str, sub: SoundSubmission, settings) -> LibrarySound` ; `withdraw_sound(id, settings) -> LibrarySound` ; `withdraw_consent(id, settings) -> LibrarySound` ; `PublishError(ValueError)`, `LibraryConflict(Exception)`, `library_lock: threading.Lock`.
- Produces (`note.py`): `NoteRequest(titre, description="", tags=[], lieu="", contexte="")` ; `NoteSuggestion(note: SoundNote|None, source: Literal["glossaire","llm","aucune"], glossary_statut: str|None, avertissement: str|None)` ; `suggest_note(req, settings) -> NoteSuggestion` (glossaire d'abord, sans LLM ; sinon LLM tâche `sound_note`, cache disque sous `library_uploads/.cache`).
- `links.py` : `sound_note()` lit d'abord `record.note` (`note_source = "fiche_du_son"`, `redigee_par`, `in_glossary` de la note), sinon `glossary_ref` ; `decide(..., library=None)` lève `ValueError` en français si le son à placer est `retire` et n'était pas déjà placé sur ce point ; `approve_all` laisse ces points `a_valider`.
- Routes : `GET /api/library`, `GET /api/library/{id}`, `GET /api/library/{id}/audio`, `POST /api/library` (multipart : `audio`, champs, `tags` et `garanties` répétés, `note` en JSON), `POST /api/library/note-suggestion`, `POST /api/library/{id}/retirer`, `POST /api/library/{id}/retirer-consentement`. ID de son : `^[a-z0-9][a-z0-9_-]{0,80}$`.

- [ ] Écrire `tests/test_library_api.py` (TestClient comme `test_api.py`) : `test_publish_ok` (201, `statut == "publie"`, fichier sous `library_uploads/<id>/`, `GET /audio` → 200), `test_publish_refuses_missing_sme`, `test_publish_refuses_sme_without_brackets`, `test_publish_refuses_sme_too_long` (43 caractères), `test_publish_refuses_missing_guarantee`, `test_publish_requires_voice_training_guarantee` (voix + consentement sans `voix_entrainement` → 422), `test_publish_refuses_non_audio` (texte renommé `.wav` → 422 et dossier `library_uploads` vide), `test_publish_refuses_note_short_too_long`, `test_sound_id_from_accented_and_arabic_titles` (« Youyous à la fête » → `youyous-a-la-fete` ; « زغاريد » → `son`, puis `son-2`), `test_withdraw_twice_conflicts` (2e appel 409, `retire_le` inchangé), `test_withdraw_consent_twice_conflicts`, `test_note_suggestion_glossary` (titre « Youyous, zgharit » → `source == "glossaire"`, `glossary_id == "zgharit"`), `test_note_suggestion_llm_fake` (pas de correspondance → `source` `llm` ou `aucune`, rien d'écrit en base), `test_audio_missing_404` (son de l'équipe sans fichier → 404 en français).
- [ ] Ajouter à `tests/test_links.py` : `test_note_from_sound_fiche` (son avec `note` → point `sens` lié, `note_source == "fiche_du_son"`, `redigee_par` conservé), `test_cannot_place_retired_sound`, `test_retired_sound_already_placed_still_exports` (dans `test_api.py` si ffmpeg), `test_approve_all_skips_retired_sound`.
- [ ] Lancer → échec.
- [ ] Implémenter ; écritures sous `library_lock` ; envoi temporaire dans `library_uploads/.uploads/<uuid>` supprimé dans tous les cas.
- [ ] `python -m pytest -q` et `ruff` → propres.
- [ ] Commit `feat(api): publication de sons, note proposée et retraits`.

### Task 4: Interface web

**Files:**
- Create: `apps/web/app/(app)/sons/page.tsx`, `apps/web/app/(app)/sons/publier/page.tsx`, `apps/web/app/(app)/sons/[id]/page.tsx`, `apps/web/components/library/library-view.tsx`, `apps/web/components/library/publish-sound-view.tsx`, `apps/web/components/library/sound-detail-view.tsx`, `apps/web/components/library/sound-badges.tsx`, `apps/web/components/library/sound-note-field.tsx`
- Modify: `apps/web/lib/api.ts`, `apps/web/lib/queries.ts`, `apps/web/lib/labels.ts`, `apps/web/components/app-shell/app-sidebar.tsx`, `apps/web/components/workspace/point-inspector.tsx`

**Interfaces:**
- Consumes: routes de la tâche 3.
- Produces : types `LibrarySound` (champs de la tâche 2), `SoundNote`, `NoteSuggestion`, `PublishSoundInput` ; `api.sound(id)`, `api.suggestNote(req)`, `api.withdrawSound(id)`, `api.withdrawConsent(id)`, `publishSound(input, onProgress, signal)` (XHR comme `createProject`), `urls.soundAudio(id)` ; hooks `useSound`, `useSuggestNote`, `useWithdrawSound`, `useWithdrawConsent` (invalident `keys.library`).

- [ ] Types, client et hooks ; libellés dans `labels.ts` (origine, statut, consentement, `redigee_par`, garanties, consignes SME).
- [ ] Barre latérale : « Bibliothèque sonore » (`/sons`), « Publier un son » (`/sons/publier`).
- [ ] `/sons` : recherche, liste, badges, lecteur `<audio controls preload="none">` si `file_available`, option « Afficher les sons retirés ».
- [ ] `/sons/publier` : sections du spec 7.10 ; validation côté client identique à l'API (crochets, 42, 80) ; consentement sans valeur par défaut ; conditions 8.5 + « Asaru n'entraîne aucun modèle aujourd'hui » ; 4e garantie affichée seulement si voix + consentement ; progression d'envoi ; redirection vers `/sons/[id]`.
- [ ] `/sons/[id]` : fiche, lecteur, deux actions avec `AlertDialog` qui disent leur effet.
- [ ] Inspecteur : lecteur par candidat, badge « retiré », auteur de la note jointe (`redigee_par`).
- [ ] `pnpm typecheck` et `pnpm lint` → propres ; lancer API (`ASARU_FAKE=1`) + web et publier un son de bout en bout.
- [ ] Commit `feat(web): bibliothèque sonore, publication et écoute`.

### Task 5: Documentation

**Files:** `README.md`, `docs/architecture.md`, `docs/ethique.md`, `docs/donnees.md`, `apps/api/data/library/sounds/README.md`, `.claude/CLAUDE.md`

- [ ] Modifications ciblées (pas de réécriture) : API, stockage SQLite, réel / simulé, limites (pas de licence, pas de marque sonore, recherche simulée), prochaines étapes ; éthique (sons publiés par leur créateur, garanties, consentement) ; CLAUDE.md (« no DB » devient faux, nouvelles routes et paquet `asaru/library`).
- [ ] Commit `docs: bibliothèque ouverte aux créateurs et stockage SQLite`.
