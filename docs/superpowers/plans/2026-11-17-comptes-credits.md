# Comptes, crédits, packs, licences et gains — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add accounts (email + password, cookie session), project/sound ownership, a credits ledger with packs (simulated purchase), analysis and export billing, sound prices with commission, per-project licences in the passport, creator gains with simulated withdrawal, and tagged previews.

**Architecture:** Two new packages in `apps/api/asaru/`: `accounts/` (passwords, accounts, sessions) and `billing/` (settings-driven pricing, an append-only `ledger` table, export quote and charge). The API gains a `current_account` dependency on every protected route and ownership checks in `load_project`; export builds the kit in a temp folder, charges in one `BEGIN IMMEDIATE` transaction, then swaps the folder in. The web app sends cookies (`credentials: "include"`, `withCredentials`), guards `(app)` routes and adds login, credits, gains and export-summary UI.

**Tech Stack:** Python 3.11+, FastAPI, stdlib `sqlite3` / `hashlib.scrypt` / `secrets`, ffmpeg; Next.js 16, shadcn/ui, TanStack Query.

**Spec:** `docs/superpowers/specs/2026-11-17-comptes-credits-design.md` (read it with this plan; section numbers below refer to it).

## Global Constraints

- All user-facing text, error messages (`{"detail": "<français>"}`) and docs in French. The currency word is **crédits**, never « pièces ».
- No new Python dependency. Migrations: append to `MIGRATIONS` in `asaru/core/db.py`, never edit entry 1.
- Never claim more than is true: purchases and withdrawals are labelled « simulé », amounts « provisoires ».
- No price ever appears in the passport. Proposal ranking never depends on price, commission or consent.
- Video is never re-encoded (MD5 test keeps passing).
- Pipeline modules never import `accounts`, `billing` or the API.
- Status codes: 401 no session, 402 insufficient credits, 403 creator action on someone else's sound, 404 someone else's project, 409 cost/quote changed.
- Commands run from `apps/api` with its venv python: `python -m pytest -q`, `python -m ruff check asaru scripts tests`. Web from `apps/web`: `pnpm typecheck`, `pnpm lint`.
- Work directly on `main` (no new branch, team decision). Commit after each task; never push.

## Review Focus

1. Cookie not sent by the browser across ports (fetch, `EventSource`, `<audio>`/`<video>`) → the app is all 401 even though pytest passes. Expected: cookie `HttpOnly; SameSite=Lax; Path=/`, no `Secure` by default, CORS `allow_credentials=True`. Pinned in Task 5 (cookie attributes test) and Task 11 (manual browser check).
2. Two spends from the same account at once (two tabs) → balance below zero. Expected: second spend gets 402. Pinned in Task 4 (thread test).
3. A failed analysis refunded twice (runner failure, then start-up recovery) → free credits. Expected: exactly one refund per debit. Pinned in Task 8.
4. A sound price changed between the summary and the confirmation → charged a different total than accepted. Expected: 409 with the new quote, nothing built or debited. Pinned in Task 10.
5. Upload rejected (not a video, ffmpeg import fails) after the debit → user charged with no project. Expected: balance unchanged. Pinned in Task 8.

---

### Task 1: Billing and auth settings

**Files:**
- Modify: `apps/api/asaru/core/config.py`, `apps/api/config/settings.yaml`
- Test: `apps/api/tests/test_billing_config.py`

**Interfaces:**
- Produces: `PackCfg(id: str, nom: str, prix: float, credits: int, offert_a_l_inscription: bool = False)`; `GainsCfg(taux_conversion: float = 0.05, seuil_retrait: int = 100, retention_jours: int = 14)`; `BillingCfg(devise: str = "TND", packs: list[PackCfg], analyse_par_minute: dict[str, int], frais_export: int = 5, prix_max_son: int = 1000, commission: float = 0.10, commission_consentement: float = 0.05, gains: GainsCfg)` with method `pack(pack_id) -> PackCfg | None` and property `signup_pack -> PackCfg`; `AuthCfg(session_jours: int = 30, cookie_secure: bool = False)`; `Settings.billing`, `Settings.auth`.

- [ ] **Step 1: Write failing tests** in `test_billing_config.py`:
  - `test_defaults_match_settings_yaml`: `load_settings().billing` has packs `["hobbyist", "indie", "studio"]`, hobbyist `credits == 50`, `prix == 0`, `offert_a_l_inscription`; `analyse_par_minute == {"subtitles": 3, "culture": 2, "foley": 2}`; `frais_export == 5`; `commission == 0.10`; `commission_consentement == 0.05`; `gains.seuil_retrait == 100`; `gains.retention_jours == 14`.
  - `test_exactly_one_signup_pack`: `BillingCfg.model_validate` with two `offert_a_l_inscription: true` packs raises `ValidationError`; with none raises too.
  - `test_conversion_rate_below_cheapest_paid_credit`: indie `prix=30, credits=400` (0.075/credit) with `taux_conversion=0.08` raises `ValidationError` mentioning « taux de conversion ».
- [ ] **Step 2:** `python -m pytest tests/test_billing_config.py -q` → FAIL (no `billing` attribute).
- [ ] **Step 3: Implement** the models in `config.py` (a `model_validator(mode="after")` on `BillingCfg` for both checks, French messages) and the `billing:` and `auth:` sections in `settings.yaml` with the exact values of spec 7.4 (plus `auth: {session_jours: 30, cookie_secure: false}`), each commented « provisoire ».
- [ ] **Step 4:** `python -m pytest tests/test_billing_config.py -q` → PASS; full suite still passes.
- [ ] **Step 5:** Commit `feat(api): réglages des crédits, packs et sessions`.

### Task 2: Schema migration 2, owners, immediate transactions, storage reset

**Files:**
- Modify: `apps/api/asaru/core/db.py`, `apps/api/asaru/core/schemas.py` (`Project.owner_id`, `LibrarySound.owner_id`, `LibrarySound.prix`), `apps/api/asaru/core/storage.py`, `apps/api/asaru/library/store.py`
- Test: `apps/api/tests/test_storage.py`
- Delete: `apps/api/storage/` (git-ignored; contains `asaru.db` and `projects/` from earlier local runs)

**Interfaces:**
- Produces: `Database.connect(immediate: bool = False)` (issues `BEGIN IMMEDIATE` when true); tables `accounts`, `sessions`, `ledger`, `licences`, `purchases`, `withdrawals` (columns per spec 7.1; `ledger.refunds INTEGER UNIQUE`, `licences UNIQUE(project_id, sound_id)`, `accounts.email UNIQUE`, `accounts.pseudonyme UNIQUE COLLATE NOCASE`); columns `projects.owner_id`, `sounds.owner_id` (nullable); `Project.owner_id: str | None = None`; `LibrarySound.owner_id: str | None = None`, `LibrarySound.prix: int = Field(0, ge=0)`; `ProjectRepository.list_ids(owner_id: str | None = None) -> list[str]` (filters when given); `save_project` and `SoundStore.save` write the `owner_id` column.

- [ ] **Step 1: Write failing tests** in `test_storage.py`:
  - `test_migration_2_creates_billing_tables`: on a fresh `Database(tmp_path/"x.db")`, `PRAGMA user_version == 2` and the six tables exist.
  - `test_migration_2_on_a_version_1_database`: create a DB with only `MIGRATIONS[0]` applied (`user_version = 1`) holding one project row, reopen with `Database` → version 2, the row is kept with `owner_id IS NULL`.
  - `test_list_ids_filters_by_owner`: two projects with `owner_id="a"` and `"b"` → `repo.list_ids("a") == [id_a]`; `repo.list_ids()` returns both.
  - `test_immediate_transaction_serialises_writers`: inside `db.connect(immediate=True)`, a second `sqlite3.connect(db.path, timeout=0.1)` doing `BEGIN IMMEDIATE` raises `sqlite3.OperationalError` ("locked").
- [ ] **Step 2:** run them → FAIL.
- [ ] **Step 3: Implement** migration 2 (append only), `connect(immediate=...)`, the schema fields and the repository/store changes.
- [ ] **Step 4:** run the whole suite → PASS.
- [ ] **Step 5: Reset local data.** Stop any running API, list `apps/api/storage/` to confirm it only holds `asaru.db*`, `projects/` and possibly `library/`, then `rm -rf apps/api/storage`.
- [ ] **Step 6:** Commit `feat(api): migration 2 (comptes, grand livre, licences) et propriétaires`.

### Task 3: Accounts, passwords and sessions

**Files:**
- Create: `apps/api/asaru/accounts/__init__.py`, `passwords.py`, `store.py`
- Create (stub used here, filled in Task 4): `apps/api/asaru/billing/__init__.py`, `apps/api/asaru/billing/ledger.py` with `grant_signup_pack`
- Test: `apps/api/tests/test_accounts.py`

**Interfaces:**
- Consumes: `Database.connect`, `Settings.billing.signup_pack`, `Settings.auth.session_jours`.
- Produces:
  - `hash_password(password: str) -> str` (format `scrypt$<n>$<r>$<p>$<salt_hex>$<hash_hex>`, n=2**14, r=8, p=1, 16-byte salt), `verify_password(password: str, stored: str) -> bool` (`hmac.compare_digest`).
  - `Account(BaseModel)`: `id: str`, `email: str`, `pseudonyme: str`, `created_at: str`.
  - `AccountError(ValueError)` (→ 422), `AuthError(Exception)` (→ 401).
  - `AccountStore(db)`: `register(email, password, pseudonyme, settings) -> Account` (one transaction: insert account + `grant_signup_pack(con, account_id, settings.billing)`); `authenticate(email, password) -> Account` (raises `AuthError("E-mail ou mot de passe incorrect.")`); `get(account_id) -> Account | None`; `open_session(account_id, days: int) -> str` (returns the clear token; stores `sha256` hex); `account_for_token(token: str | None) -> Account | None` (None if unknown or expired); `close_session(token: str) -> None`.
  - `account_store(settings) -> AccountStore`.
  - `billing/ledger.py`: `grant_signup_pack(con, account_id: str, cfg: BillingCfg) -> None` (inserts `kind="pack_offert"`, `wallet="credits"`, `amount=pack.credits`, `pack_id`, label « Pack Hobbyist offert à l'inscription »).

- [ ] **Step 1: Write failing tests:**
  - `test_password_hash_roundtrip`: `verify_password("motdepasse", hash_password("motdepasse"))` true; wrong password false; two hashes of the same password differ.
  - `test_register_normalises_and_grants_signup_pack`: `register(" Amel@Test.TN ", "motdepasse", "Amel")` → `email == "amel@test.tn"`; one ledger row `kind="pack_offert"`, `amount=50`.
  - `test_register_rejects` (parametrised): bad email `"amel"`, password of 7 chars, pseudonym of 1 char or 41 chars, duplicate email in another case (`"AMEL@test.tn"`), duplicate pseudonym in another case (`"amel"`) → `AccountError` with a French message (e-mail / mot de passe / pseudonyme).
  - `test_authenticate`: right password → account; wrong password and unknown email → same `AuthError` message.
  - `test_sessions`: `open_session` returns a token; `account_for_token(token)` gives the account; DB holds no row whose `token_hash == token`; after `close_session` → None; a session with `expires_at` in the past → None.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3: Implement.** Email check: one `@`, a dot after it, ≤ 254 chars. Password ≥ 8 chars. Pseudonym 2–40 chars after whitespace collapse. Account id `uuid4().hex`. Map `sqlite3.IntegrityError` on email/pseudonym to `AccountError` (« Cet e-mail est déjà utilisé. » / « Ce pseudonyme est déjà pris. »).
- [ ] **Step 4:** run → PASS.
- [ ] **Step 5:** Commit `feat(api): comptes, mots de passe et sessions`.

### Task 4: Ledger, pricing, packs and gains (domain)

**Files:**
- Create: `apps/api/asaru/billing/errors.py`, `apps/api/asaru/billing/pricing.py`
- Modify: `apps/api/asaru/billing/ledger.py`
- Test: `apps/api/tests/test_billing.py`

**Interfaces:**
- Produces:
  - `errors.py`: `InsufficientCredits(Exception)` with `manque: int` (message « Crédits insuffisants : il manque N crédits. »); `QuoteChanged(Exception)` with `quote: dict`; `BillingError(ValueError)` (→ 422); `BillingConflict(Exception)` (→ 409).
  - `pricing.py`: `AnalysisQuote(BaseModel)`: `minutes: int`, `detail: dict[str, int]`, `total: int`; `analysis_cost(duration_s: float, modules_resolved: list[str], cfg: BillingCfg) -> AnalysisQuote` (spec 7.5: `ceil(duration/60)` with a minimum of 1, × sum of `analyse_par_minute` of the selectable modules present); `SoundPrice(BaseModel)`: `createur: int`, `commission: int`, `total: int`; `sound_price(rec: LibrarySound, cfg: BillingCfg) -> SoundPrice` (spec 7.6: `total = ceil(prix × (1 + rate))`, reduced rate while `consentement_entrainement` is true, free stays 0; compute with `Decimal` so `ceil(20 × 1.10) == 22`).
  - `ledger.py`: `LedgerEntry(BaseModel)` (row fields); `balance(con, account_id: str) -> int` (credits wallet); `gains_available(con, account_id: str, now: str) -> int`; `gains_pending(con, account_id: str, now: str) -> tuple[int, str | None]` (amount, next availability); `add_entry(con, *, account_id, wallet, amount, kind, label, project_id=None, sound_id=None, licence_id=None, pack_id=None, refunds=None, available_at=None) -> int`; `debit(con, account_id, amount, kind, label, **refs) -> int` (raises `InsufficientCredits` if `balance < amount`; must be called inside `connect(immediate=True)`); `purchase_pack(db, account_id, pack_id, cfg) -> dict` (`achat_pack` entry + `purchases` row `mode="simule"`, price as decimal text; `BillingConflict` for the signup pack, `BillingError` for an unknown pack); `history(db, account_id, limit=200) -> list[LedgerEntry]` newest first; `withdraw_gains(db, account_id, credits: int, cfg, now) -> dict` (`BillingError` below `seuil_retrait` or above available; `retrait` entry in `gains` wallet + `withdrawals` row `statut="simule"`, `montant = Decimal(credits) × taux` as text).

- [ ] **Step 1: Write failing tests:**
  - `test_analysis_cost`: 5 s with `["prepare","transcription","subtitles","culture","sound_analysis","foley"]` → `minutes=1, total=7`; 61 s with `["prepare","sound_analysis","foley"]` → `minutes=2, total=4`; detail keys only selectable modules.
  - `test_sound_price` (parametrised): `prix=20`, no consent → `(20, 2, 22)`; consent → `(20, 1, 21)`; consent withdrawn (`consentement_entrainement=False`, `consentement_retire_le` set) → `(20, 2, 22)`; `prix=0` → `(0, 0, 0)`; `prix=1` → `(1, 1, 2)`.
  - `test_purchase_pack_and_history`: after register (50) + `purchase_pack("indie")` → balance 450; `purchases` row `mode="simule"`; history newest first `["achat_pack", "pack_offert"]`; buying `"hobbyist"` → `BillingConflict`; `"inconnu"` → `BillingError`.
  - `test_debit_refuses_overdraft`: balance 50, `debit(…, 51, …)` → `InsufficientCredits` with `manque == 1`, no row written.
  - `test_concurrent_debits_never_overdraw` (Review Focus 2): balance 50; two threads each open `db.connect(immediate=True)` and `debit(40)`; exactly one succeeds, final balance 10.
  - `test_gains_retention_and_withdrawal`: insert a `vente` of 150 with `available_at` = now + 14 days → available 0, pending 150; with `available_at` in the past → available 150; `withdraw_gains(99)` → `BillingError` (seuil); `withdraw_gains(151)` → `BillingError`; `withdraw_gains(100)` → available 50, withdrawal `montant == "5.00"` (taux 0.05), `statut == "simule"`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3: Implement** per the signatures.
- [ ] **Step 4:** run → PASS.
- [ ] **Step 5:** Commit `feat(api): grand livre, tarifs, packs et gains`.

### Task 5: Auth API, protection of every route, project ownership

**Files:**
- Create: `apps/api/asaru/api/deps.py` (move `get_settings`, `get_repo`, `get_runner` and the `*Dep` aliases here; add `current_account`, `AccountDep`, `SESSION_COOKIE = "asaru_session"`), `apps/api/asaru/api/public_routes.py` (`/api/system` moved here, `/api/auth/inscription`, `/api/auth/connexion`, `/api/auth/deconnexion`), `apps/api/asaru/api/account_routes.py` (`GET /api/auth/moi` for now)
- Modify: `apps/api/asaru/api/routes.py` (router-level `dependencies=[Depends(current_account)]`; `load_project(project_id, repo, account)`; `list_projects` filters by owner; `create` sets `owner_id`), `apps/api/asaru/core/pipeline.py` (`create_project(..., owner_id: str | None = None)`), `apps/api/asaru/api/app.py` (include the three routers, `allow_credentials=True`, handlers: `AccountError`→422, `AuthError`→401, `InsufficientCredits`→402, `BillingError`→422, `BillingConflict`→409, `QuoteChanged`→409 with body `{"detail": msg, "devis": quote}`), `apps/api/asaru/api/models.py` (`RegisterIn`, `LoginIn`, `MeOut`)
- Modify tests: `apps/api/tests/conftest.py` (helper `register(client, email="amel@test.tn", pseudonyme="Amel", password="motdepasse") -> dict`), `tests/test_api.py` and `tests/test_library_api.py` (`client` fixtures register before yielding)
- Test: `apps/api/tests/test_auth_api.py`

**Interfaces:**
- Consumes: Task 3 `AccountStore`, Task 4 `balance`, `gains_available`, `gains_pending`.
- Produces: `current_account(request) -> Account` (reads cookie `asaru_session`; 401 « Connectez-vous pour continuer. »); `MeOut`: `account: Account`, `credits: int`, `gains_disponibles: int`, `gains_en_attente: int`; register/login set the cookie (`httponly=True`, `samesite="lax"`, `path="/"`, `secure=settings.auth.cookie_secure`, `max_age=session_jours×86400`) and return `MeOut`; logout deletes it (204). `load_project` returns 404 « Projet introuvable » for a project owned by someone else or without owner.

- [ ] **Step 1: Write failing tests** in `test_auth_api.py`:
  - `test_register_sets_session_cookie_and_returns_balance`: 201, `credits == 50`, `set-cookie` header contains `asaru_session=`, `HttpOnly`, `SameSite=lax` (case-insensitive), `Path=/` and no `Secure` (Review Focus 1).
  - `test_login_logout`: logout → 204 then `GET /api/auth/moi` → 401; login with right password → 200; wrong → 401 « E-mail ou mot de passe incorrect. ».
  - `test_protected_routes_require_session` (parametrised over `GET /api/projects`, `GET /api/library`, `POST /api/library/note-suggestion`): fresh client → 401; `GET /api/system` → 200.
  - `test_cors_allows_credentials`: an `OPTIONS` preflight from `http://localhost:3000` → `access-control-allow-credentials: true`.
  - `test_other_accounts_project_is_404` (needs_ffmpeg): A uploads; B (second `TestClient` on the same app) gets 404 on `GET /projects/{id}`, `/events`, `/video`, `/points`, `POST /points/{pid}/decision`, `POST /export`, `DELETE`; B's `GET /api/projects` is `[]`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3: Implement.** Thread `account` into every `load_project` call (including SSE `project_events` and `retry_analysis`).
- [ ] **Step 4:** full suite → PASS (existing tests now log in through their fixture).
- [ ] **Step 5:** Commit `feat(api): authentification et propriété des projets`.

### Task 6: Sound ownership, price, clean file

**Files:**
- Modify: `apps/api/asaru/library/publish.py` (`SoundSubmission.prix: int | None = None`, drop `auteur` input: `publish_sound(upload, filename, sub, settings, owner: Account)` sets `owner_id` and `auteur = owner.pseudonyme`; `withdraw_sound(sound_id, settings, account_id)` and `withdraw_consent(...)` raise `NotOwner`; new `set_price(sound_id, prix: int, settings, account_id) -> LibrarySound`), `apps/api/asaru/library/store.py` (`LICENCE_NON_EMISE` stays until Task 10), `apps/api/asaru/api/routes.py`, `apps/api/asaru/api/models.py`, `apps/api/asaru/api/app.py` (`NotOwner` → 403)
- Test: `apps/api/tests/test_library_api.py`

**Interfaces:**
- Consumes: Task 4 `sound_price`, `SoundPrice`.
- Produces: `NotOwner(Exception)` in `publish.py` (« Seul le créateur de ce son peut faire cela. »); `LibrarySoundOut` gains `prix_detail: SoundPrice` (field name `prix_detail` so `prix` stays the creator's integer) and `est_a_moi: bool`; `sound_out(rec, settings, account)`; routes `PUT /api/library/{id}/prix` (body `PriceIn(prix: int)`) and `GET /api/library/{id}/fichier` (clean file, owner only).
- Price validation (`PublishError`, 422): required on publish (« Indiquez le prix : gratuit ou un nombre de crédits. »), integer `0 ≤ prix ≤ prix_max_son`. `set_price` on a `retire` sound → `LibraryConflict`.

- [ ] **Step 1: Write failing tests:**
  - `test_publish_uses_account_pseudonym_and_price`: form without `auteur`, `prix=20`, consent true → `auteur == "Amel"`, `prix == 20`, `prix_detail == {"createur": 20, "commission": 1, "total": 21}`, `est_a_moi` true; seen by B: `est_a_moi` false.
  - `test_publish_price_rules` (parametrised): missing, `-1`, `1001`, `"abc"` → 422 French message.
  - `test_only_owner_can_withdraw_or_change_price_or_download`: B gets 403 on `/retirer`, `/retirer-consentement`, `PUT /prix`, `GET /fichier`; A gets 200 and `GET /fichier` bytes equal the uploaded file.
  - `test_change_price`: A `PUT /prix {"prix": 40}` → `prix_detail.total == 44`; after withdrawal → 409.
  - Update existing `test_publish_ok` (no `auteur` in the form; `licence` still None).
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4:** full suite → PASS.
- [ ] **Step 5:** Commit `feat(api): prix des sons, propriété et fichier propre`.

### Task 7: Tagged preview

**Files:**
- Create: `apps/api/asaru/library/preview.py`
- Modify: `apps/api/asaru/api/routes.py` (`GET /api/library/{id}/audio` serves the preview)
- Test: `apps/api/tests/test_library_api.py`

**Interfaces:**
- Produces: `tagged_preview(rec: LibrarySound, settings: Settings) -> Path`. Cache file `settings.resolve(paths.library_uploads) / "apercus" / f"{rec.id}-{st_mtime_ns}-{st_size}.m4a"` (a changed source gives a new name; remove older files of that id). ffmpeg: source mixed with a beep generated by `aevalsrc=0.35*sin(2*PI*1000*t)*lt(mod(t\,3)\,0.25):s=44100`, `amix=inputs=2:duration=first:normalize=0`, AAC. Raises `FileNotFoundError` when the source file is missing (route keeps its 404 message).

- [ ] **Step 1: Write failing tests** (needs_ffmpeg):
  - `test_audio_serves_tagged_preview`: `GET /audio` → 200, `audio/` content type, bytes differ from the source file; a second call does not regenerate (cache file mtime unchanged).
  - `test_preview_contains_the_beep`: decode the preview with ffmpeg to raw PCM (`-f s16le -ac 1 -ar 44100`) for the test sine `souk_ambiance` (300 Hz); the RMS of samples 0–0.25 s is greater than the RMS of the same window of the clean file (the tag adds energy).
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4:** run → PASS.
- [ ] **Step 5:** Commit `feat(api): aperçus avec marque sonore audible`.

### Task 8: Analysis billing (quote, debit, refund, relaunch)

**Files:**
- Modify: `apps/api/asaru/billing/ledger.py` (`debit_analysis`, `refund_analysis`), `apps/api/asaru/api/account_routes.py` (`GET /api/billing/devis-analyse`), `apps/api/asaru/api/routes.py` (`create`, `retry_analysis`), `apps/api/asaru/api/runner.py` (refund on failure), `apps/api/asaru/api/app.py` (lifespan refunds recovered projects)
- Test: `apps/api/tests/test_api.py` (+ `upload` helper gains `cost` param, default computed by calling the quote route)

**Interfaces:**
- Consumes: `analysis_cost`, `debit`, `resolve`, `build_registry`.
- Produces: `debit_analysis(con, account_id, project_id, amount) -> int` (`kind="analyse"`, label « Analyse du projet <titre> »); `refund_analysis(db, project_id) -> int | None` (refunds every `analyse` debit of the project that has no `remboursement_analyse` pointing to it via `refunds`; returns refunded amount or None; idempotent thanks to `UNIQUE(refunds)`). `GET /api/billing/devis-analyse?duree_s=&modules=` → `AnalysisQuoteOut(quote: AnalysisQuote, solde: int, suffisant: bool)`. `POST /api/projects` form field `cout_accepte: int` (required); `POST /api/projects/{id}/analyse` JSON body `RelaunchIn(cout_accepte: int)`.
- Flow in `create` (spec 7.5): probe → `analysis_cost(duration, order)`; mismatch → `QuoteChanged` (409, `devis` = quote); pre-check balance (402, before import); `create_project(..., owner_id=account.id)`; `with db.connect(immediate=True)`: `debit_analysis`; on `InsufficientCredits` → `repo.delete(pid)` then re-raise; then `runner.start`. `AnalysisRunner._run` calls `refund_analysis` when `analyse_project` raises; lifespan calls it for every id from `recover_interrupted`.

- [ ] **Step 1: Write failing tests:**
  - `test_analysis_quote_route`: `duree_s=5&modules=culture&modules=foley` → total 7, `suffisant` true.
  - `test_upload_debits_the_accepted_cost` (needs_ffmpeg): balance 50 → 43 after a 5 s upload with all modules and `cout_accepte=7`.
  - `test_upload_refuses_a_different_cost`: `cout_accepte=3` → 409, body `devis.total == 7`, no project, balance 50.
  - `test_upload_refuses_when_balance_is_short`: an account drained to 5 (debit directly through the ledger) → 402 « il manque 2 crédits », no project, no folder under storage.
  - `test_non_video_upload_costs_nothing` (Review Focus 5): existing `test_upload_rejects_non_video` also asserts balance 50.
  - `test_failed_analysis_is_refunded_once_and_relaunch_is_charged` (extends `test_failed_analysis_can_be_relaunched`): after failure balance back to 50 and history has `remboursement_analyse`; relaunch with `cout_accepte` → balance 47 (subtitles only: 3); a second `refund_analysis` call returns None.
  - `test_interrupted_analysis_is_refunded_at_startup` (extends the existing start-up test; project now has an owner and an `analyse` debit): after app start balance restored; restarting the app again does not refund twice (Review Focus 3).
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4:** full suite → PASS.
- [ ] **Step 5:** Commit `feat(api): coût de l'analyse, débit et remboursement`.

### Task 9: Packs, history and gains API

**Files:**
- Modify: `apps/api/asaru/api/account_routes.py`, `apps/api/asaru/api/models.py`
- Test: `apps/api/tests/test_account_api.py`

**Interfaces:**
- Consumes: Task 4 `purchase_pack`, `history`, `withdraw_gains`, `gains_available`, `gains_pending`.
- Produces: `GET /api/packs` → `list[PackOut]` (`id, nom, prix, devise, credits, offert_a_l_inscription, prix_par_credit`); `POST /api/packs/{id}/achat` → `MeOut`; `GET /api/compte/historique` → `list[LedgerEntry]`; `GET /api/compte/gains` → `GainsOut(disponibles, en_attente, prochaine_disponibilite, seuil_retrait, taux_conversion, devise, ventes: list[{sound_id, titre, credits, le, disponible_le}], retraits: list[{credits, montant, devise, le, statut}])` (no project id in `ventes`); `POST /api/compte/gains/retrait` body `WithdrawIn(credits: int)` → `GainsOut`.

- [ ] **Step 1: Write failing tests:** packs listed in order with `prix_par_credit` for indie `0.075`; buying indie → `credits == 450`; buying hobbyist → 409; history newest first; gains of a fresh account all 0; retrait 100 with no gains → 422; `ventes` items have no `project_id` key.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4:** run → PASS.
- [ ] **Step 5:** Commit `feat(api): packs, historique et gains`.

### Task 10: Export quote, charge, licences and passport

**Files:**
- Create: `apps/api/asaru/billing/export.py`
- Modify: `apps/api/asaru/export/kit.py` (split), `apps/api/asaru/export/passport.py`, `apps/api/asaru/export/templates/passport.html.j2`, `apps/api/asaru/library/store.py` (remove `LICENCE_NON_EMISE`), `apps/api/asaru/api/routes.py`, `apps/api/asaru/api/models.py`
- Test: `apps/api/tests/test_export_billing.py`, update `tests/test_library.py` (passport test) and `tests/test_api.py` (export calls)

**Interfaces:**
- Consumes: `sound_price`, `debit`, `add_entry`, `QuoteChanged`, `InsufficientCredits`, `sound_path`, `KEPT`.
- Produces (`billing/export.py`):
  - `placed_sounds(project, points, library, settings) -> list[LibrarySound]`: only if `"foley" in project.modules_resolved`; kept `son` points whose `proposal["chosen"]` exists in `library` and whose file exists; unique, in point order. **This is the same rule `build_kit` uses to mix**: `build_kit` calls it.
  - `QuoteSound(BaseModel)`: `sound_id, titre, auteur, createur, commission, total, deja_licencie, est_a_moi, retire`; `ExportQuote(BaseModel)`: `frais_export, sons: list[QuoteSound], total, solde, solde_apres, suffisant`.
  - `quote_export(con, project, sounds: list[LibrarySound], account_id, cfg) -> ExportQuote`: `deja_licencie` from `licences`; own sound (`owner_id == account_id`) and team sound (`owner_id is None`) total 0; withdrawn sounds priced normally with `retire=True`; `frais_export` 0 if a `kind="export"` entry exists for the project.
  - `licences_for_project(con, project_id) -> dict[str, str]` (sound_id → licence id); `new_licence_id() -> str` (`"LIC-" + secrets.token_hex(5).upper()`).
  - `charge_export(con, project, account_id, quote: ExportQuote, licence_ids: dict[str, str], cfg, now: str) -> None`: inserts a `licences` row for every not-yet-licensed sound (including 0-priced), an `export` debit if `frais_export > 0`, a `licence` debit per paying sound, a `vente` gains entry for the creator with `available_at = now + retention_jours` when `createur > 0` and the creator is not the buyer. No ledger row of 0.
- Produces (`export/kit.py`): `build_kit(project_id, settings, repo, out_dir: Path, licences: dict[str, str], cineaste: str | None) -> dict` (current body, writing into `out_dir`, uses `placed_sounds`, does **not** change project status); `publish_kit(project_id, repo, built: Path, info: dict) -> None` (replace `paths.export` by `built`, set `status="exporte"` and `export_duration_s`); `export_project(project_id, settings, repo, echo=print)` keeps its signature = `build_kit` into a temp dir + `publish_kit` (no billing; used by pipeline tests).
- Produces (passport): `build_passport(..., licences: dict[str, str], cineaste: str | None)`; each sound has `licence: {"id", "type": "par projet, perpétuelle, non exclusive", "gratuite": bool}` and team sounds also `licence_origine: rec.licence`; `projet.cineaste`; no price key anywhere.
- Routes: `GET /api/projects/{id}/export/devis` → `ExportQuote`; `POST /api/projects/{id}/export` body `ExportIn(total_accepte: int)`. Order under the project lock (spec 7.8): quote in a plain connection → mismatch `QuoteChanged` / short `InsufficientCredits` → licence ids for unlicensed sounds (existing ids reused) → `build_kit` into `paths.root / "export.tmp"` (removed first if left over; removed on any exception) → `connect(immediate=True)`: re-quote, re-check total and balance, `charge_export` → `publish_kit`.

- [ ] **Step 1: Write failing tests** (needs_ffmpeg; helper publishes a priced creator sound from account B whose tags match a foley event, A places it):
  - `test_quote_lists_fees_and_sound_prices`: total = 5 + 22; `solde_apres` = balance − 27.
  - `test_export_charges_and_issues_licences`: A pays 27; B's gains pending 20 with `disponible_le` ≈ now + 14 days; a `licences` row with `commission == 2`; passport sound has `licence.id` starting `LIC-`, `projet.cineaste == "Amel"`, and `"prix"` / `"total"` / `"commission"` appear nowhere in `passport.json` text.
  - `test_reexport_pays_only_new_sounds`: second export → quote total 0, balance unchanged, same licence id in the new passport.
  - `test_price_change_between_quote_and_confirm` (Review Focus 4): quote 27, B changes price to 40, `POST export {"total_accepte": 27}` → 409 with `devis.total == 49`; no `export/` folder created, balance unchanged.
  - `test_insufficient_credits_blocks_export`: drained balance → 402, no kit, no licence row.
  - `test_ffmpeg_failure_charges_nothing`: monkeypatch `asaru.export.kit.mux` to raise `MediaError` → 422, balance unchanged, no `export.tmp` left.
  - `test_own_and_team_sounds_are_free_but_licensed`: A places its own priced sound and a team sound → total = frais only; two `licences` rows with `total == 0`; no `vente` entry.
  - `test_withdrawn_placed_sound_is_still_sold`: B withdraws after A placed it → quote item `retire == true`, export succeeds, B earns.
  - Update `test_library.py` passport test (new `licences`/`cineaste` args) and existing export calls in `test_api.py` (`POST export` with `total_accepte` from the quote). MD5 video test still passes.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4:** full suite + ruff → PASS.
- [ ] **Step 5:** Commit `feat(api): récapitulatif d'export, licences et gains des créateurs`.

### Task 11: Web — API client, auth pages, guard, sidebar

**Files:**
- Modify: `apps/web/lib/api.ts` (`credentials: "include"` in `request`; `ApiError` keeps `status` and optional `devis`; types `Account`, `Me`, `SoundPrice`, `AnalysisQuote`, `ExportQuote`, `Pack`, `LedgerEntry`, `Gains`; `LibrarySound` gains `prix`, `prix_detail`, `est_a_moi`, `owner_id`; `Project.owner_id`; new `api.*` methods for every route of Tasks 5–10; `createProject` sends `cout_accepte`, `retryAnalysis(id, cout)`, `runExport(id, total)`), `apps/web/lib/queries.ts` (`keys.me`, `useMe`, login/register/logout mutations; `EventSource(url, { withCredentials: true })`; global 401 handling: a `QueryCache`/`MutationCache` `onError` in `components/providers.tsx` that redirects to `/connexion?suite=<path>` on `ApiError.status === 401`), `apps/web/lib/labels.ts` (ledger kinds, « simulé », « provisoire »), `apps/web/components/app-shell/app-sidebar.tsx` (balance chip → `/credits`, « Mes gains » → `/gains`, account menu with pseudonym + « Se déconnecter »), `apps/web/app/(app)/layout.tsx` (client guard component rendering children only once `useMe` succeeds)
- Create: `apps/web/app/(auth)/layout.tsx`, `apps/web/app/(auth)/connexion/page.tsx`, `apps/web/app/(auth)/inscription/page.tsx`, `apps/web/components/auth/auth-form.tsx`, `apps/web/components/app-shell/account-guard.tsx`

**Interfaces:** Types mirror Tasks 5–10 Pydantic models field for field. `suite` param is only followed when it starts with `/` and not `//`.

- [ ] **Step 1:** Read `apps/web/node_modules/next/dist/docs/` on route groups, `useSearchParams` and redirects before writing pages.
- [ ] **Step 2: Implement.** Registration page states: « Pas de vérification d'e-mail ni de mot de passe oublié dans ce prototype. » After login/register → `suite` or `/projets`.
- [ ] **Step 3:** `pnpm typecheck && pnpm lint` → no errors.
- [ ] **Step 4: Browser check** (Review Focus 1): run API (`ASARU_FAKE=1`) and `pnpm dev`; register, reload `/projets` (stays logged in), log out (redirected to `/connexion`), log in again. In devtools, requests to `:8000` carry the `asaru_session` cookie.
- [ ] **Step 5:** Commit `feat(web): connexion, inscription et garde des pages`.

### Task 12: Web — credits and gains pages

**Files:**
- Create: `apps/web/app/(app)/credits/page.tsx`, `apps/web/components/billing/credits-view.tsx`, `apps/web/app/(app)/gains/page.tsx`, `apps/web/components/billing/gains-view.tsx`
- Modify: `apps/web/lib/queries.ts` (`usePacks`, `useLedger`, `useGains`, `useBuyPack`, `useWithdrawGains`; each success invalidates `keys.me`)

- [ ] **Step 1: Implement** spec 7.13 `/credits` (balance, pack cards, Hobbyist « offert à l'inscription », « Acheter (simulé) » with an `AlertDialog` saying « Aucun paiement réel n'a lieu. », history table with French kind labels, banner « Montants provisoires ») and `/gains` (available / pending with next date, threshold and rate, withdrawal form disabled below threshold, banner « Aucun virement n'est effectué dans ce prototype. », sales and withdrawals tables).
- [ ] **Step 2:** `pnpm typecheck && pnpm lint` → clean. Browser: buy Indie → balance +400 in sidebar and history.
- [ ] **Step 3:** Commit `feat(web): pages crédits et gains`.

### Task 13: Web — analysis cost, relaunch cost, export summary

**Files:**
- Modify: `apps/web/components/projects/new-project-view.tsx`, `apps/web/components/projects/video-drop-zone.tsx` (read duration with a hidden `<video>` + `URL.createObjectURL`, `loadedmetadata`), `apps/web/components/workspace/analysis-view.tsx` (failed state: « Crédits remboursés », relaunch button shows the cost from `devis-analyse` with the project's duration and selected modules), `apps/web/components/kit/kit-view.tsx`
- Create: `apps/web/components/kit/export-summary-dialog.tsx`

- [ ] **Step 1: Implement:**
  - New project: quote fetched when duration and modules are known; detail per module; button « Lancer l'analyse (N crédits) », disabled with a link to `/credits` when `suffisant` is false; unknown duration → « Coût calculé après l'envoi »; a 409 updates the shown cost from `error.devis` and asks to confirm.
  - Export: the export button opens `export-summary-dialog` (fees or « déjà payés », each sound with total, badges « déjà licencié », « votre son », « retiré par son créateur », total, balance after); « Confirmer et payer N crédits »; 402 and 409 shown inside the dialog (409 refreshes the quote).
- [ ] **Step 2:** `pnpm typecheck && pnpm lint` → clean. Browser (fake mode): create a project, see the cost, balance drops; export through the dialog, balance drops by the shown total.
- [ ] **Step 3:** Commit `feat(web): coût de l'analyse et récapitulatif d'export`.

### Task 14: Web — prices in the library, publish form, sound page, inspector

**Files:**
- Modify (API): `apps/api/asaru/api/models.py` (`SystemInfo.billing: BillingInfo(commission: float, commission_consentement: float, prix_max_son: int, devise: str)`), `apps/api/asaru/api/public_routes.py` (`system_info` fills it), test in `apps/api/tests/test_auth_api.py`
- Modify (web): `apps/web/lib/api.ts` (`SystemInfo.billing`), `apps/web/components/library/publish-sound-view.tsx` (remove the pseudonym field and show « Publié sous le pseudonyme <pseudonyme> »; add price: « Gratuit » / « N crédits » with live « prix affiché » and commission, using the reduced rate when consent is yes; rates and `prix_max_son` from `useSystem().data.billing`), `apps/web/components/library/sound-detail-view.tsx` (owner: edit price dialog, « Télécharger le fichier propre »), `apps/web/components/library/library-view.tsx` (price column, « Mes sons » filter), `apps/web/components/library/sound-badges.tsx` (price badge), `apps/web/components/workspace/point-inspector.tsx` (candidate price, « votre son », preview caption « Aperçu avec marque sonore : le fichier propre est livré à l'export »)

- [ ] **Step 1:** API: add `billing` to `SystemInfo` + test `test_system_exposes_commission_rates` → run, FAIL, implement, PASS.
- [ ] **Step 2:** Implement the web changes; the client-side price preview uses the same formula as `sound_price` (ceil of `prix × (1 + rate)`, free stays 0).
- [ ] **Step 3:** `pnpm typecheck && pnpm lint` → clean. Browser: publish a priced sound as B; A sees the price with commission, the preview has the beep; B edits the price and downloads the clean file.
- [ ] **Step 4:** Commit `feat(web): prix des sons, aperçus marqués et actions du créateur`.

### Task 15: Documentation

**Files:**
- Modify: `.claude/Asaru_reference_doc.md`, `README.md`, `docs/architecture.md`, `docs/ethique.md`, `docs/donnees.md`, `docs/superpowers/specs/2026-11-17-marketplace-sons-design.md`, `docs/superpowers/plans/2026-11-17-marketplace-sons.md`, `.claude/CLAUDE.md`, `apps/api/.env.example` (nothing new unless a variable was added)

- [ ] **Step 1: Terminology.** Replace « pièce(s) » meaning the currency with « crédit(s) » in every file above (targeted edits, keep grammar: « des pièces » → « des crédits », « la pièce » → « le crédit », agreements). `grep -rni "pièce" README.md docs .claude/*.md` afterwards shows no currency use.
- [ ] **Step 2: Reference doc.** Move the settled section 20 cases into their sections (insufficient balance at export → 9/13.2; failed analysis refund → 4.2/13.2; price change → price at export with confirmation, 8.3; creator buying own sound → licence at 0, 8.4; withdrawn but placed sound sold at that project's export → 8.4; Hobbyist once at sign-up, 13.1; two balances crédits / gains, 8.6) and remove them from section 20; add version **1.3** (17/11/2026) to the log listing these changes and the terminology. Leave the « chiffres » list in section 20.
- [ ] **Step 3: README / docs / CLAUDE.md.** Targeted edits: accounts and cookie session; new routes; real vs simulated (payment and withdrawal simulated, amounts provisoires, tagged preview real); limits (no email verification, no password reset, no rate limiting); remove « pas d'authentification / ni prix, ni licence » limits; passport now carries licence ids; `docs/ethique.md` (licences, commission shown, gains); `docs/donnees.md` (accounts in local DB, `storage/` reset instruction for teammates: « supprimez `apps/api/storage/` après avoir récupéré cette version »); CLAUDE.md « Code still lags » gotcha no longer lists auth/coins/licences/preview tag/export gate.
- [ ] **Step 4:** Commit `docs: comptes, crédits et licences ; « pièces » devient « crédits »`.
