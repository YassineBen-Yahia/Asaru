# Registre public, embargo et passeport complet : plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** Compléter le passeport (empreinte, statut, « qui a fait quoi », énergie, lien et QR), ajouter un registre public d'une entrée par projet exporté, et un embargo de publication (3 ans maximum).

**Architecture :** `build_kit` calcule l'empreinte et écrit un passeport enrichi. La route d'export résout l'`id` public et la date de publication avant la construction du kit, puis écrit l'instantané public (table `registre`, SQLite) dans la même transaction `BEGIN IMMEDIATE` que `charge_export`. Des routes publiques lisent seulement cet instantané ; l'embargo se juge à la lecture (`publie_le <= aujourd'hui UTC`).

**Tech Stack :** Python 3.11, FastAPI, Pydantic, SQLite (`core/db.py`), Jinja2, `segno` (nouveau, QR en SVG) ; Next.js 16, TanStack Query, shadcn/ui.

**Spec :** `docs/superpowers/specs/2026-11-17-registre-embargo-passeport-design.md` (lire avant de commencer ; ce plan y renvoie par section).

## Global Constraints

- Tout texte visible, toute erreur (`{"detail": "<message en français>"}`) et toute documentation restent en **français**.
- Une seule nouvelle dépendance : **`segno`** (API). Rien côté web.
- Migrations : **ajouter** la n° 4 à `MIGRATIONS`, ne jamais modifier une entrée existante.
- Lecture-puis-écriture dépendant d'un état : dans `db.connect(immediate=True)`.
- Embargo : date `AAAA-MM-JJ` en UTC, maximum **3 ans** (`registre.embargo_max_annees`), premier export seulement, jamais d'option « ne jamais publier ».
- Le passeport et le registre ne portent **jamais** de prix, de `owner_id`, ni de statut de consentement à l'entraînement.
- Principe 4 : aucune formulation qui dit plus que le backend (pas « certifié », « vérifié », « sans IA » ; énergie = « non mesurée »).
- Next.js 16 : lire `apps/web/node_modules/next/dist/docs/` avant d'utiliser une API incertaine (`params` est une Promise ; pages client avec `use(params)`).
- Commandes API depuis `apps/api` avec le Python du venv (`.venv/Scripts/python -m pytest -q`, `.venv/Scripts/python -m ruff check asaru scripts tests`). Les tests qui ont besoin de ffmpeg se sautent sans lui.
- Commits : **seulement si l'utilisateur en a demandé dans la session** (il ne l'a pas fait jusqu'ici) ; sinon, sauter les étapes « Commit ». Format : `feat(api): …`, terminé par `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

Cas que la spec suppose sans que les tâches les couvrent d'office ; chacun a son test dans la tâche indiquée.

1. Une entrée sous embargo ne doit pas apparaître dans la **recherche** même quand `q` correspond à son titre (tâche 6).
2. Recherche avec accents et casse : « marche » trouve « Marché du soir » (tâche 6).
3. Titre ou pseudonyme contenant du HTML (`<script>`) : échappé dans `passport.html` et dans les pages web (tâches 3 et 7).
4. Bornes de l'embargo : aujourd'hui accepté, exactement +3 ans accepté, +3 ans +1 jour refusé, 29 février + 3 ans ne plante pas (tâche 4).
5. Export sans aucun son (pas de `foley`) et ré-export : l'entrée existe avec `sons: []`, et l'empreinte du registre suit celle du nouveau kit (tâche 5).

## Structure des fichiers

| Fichier | Rôle |
|---|---|
| `apps/api/asaru/core/config.py`, `config/settings.yaml`, `pyproject.toml` | réglages `registre`, dépendance `segno` |
| `apps/api/asaru/export/fingerprint.py` (nouveau) | `kit_fingerprint` |
| `apps/api/asaru/export/qr.py` (nouveau) | `qr_svg` |
| `apps/api/asaru/export/passport.py`, `templates/passport.html.j2`, `export/kit.py` | passeport enrichi |
| `apps/api/asaru/core/db.py` | migration 4 (`registre`) |
| `apps/api/asaru/registry/__init__.py`, `store.py` (nouveaux) | instantané, embargo, lecture |
| `apps/api/asaru/api/routes.py`, `models.py`, `app.py` | export + embargo, gestionnaire d'erreur |
| `apps/api/asaru/api/registre_routes.py` (nouveau) | routes publiques |
| `apps/web/lib/api.ts`, `queries.ts` | types, appels, hooks |
| `apps/web/app/(public)/…`, `components/registry/…` (nouveaux) | pages publiques |
| `apps/web/components/kit/…`, `projects/delete-project-dialog.tsx` | champ d'embargo, état de l'entrée, avertissement |
| `.claude/Asaru_reference_doc.md`, `.claude/CLAUDE.md`, `docs/*.md` | documentation |

---

### Task 1 : Réglages `registre` et dépendance `segno`

**Files :**
- Modify : `apps/api/asaru/core/config.py`, `apps/api/config/settings.yaml`, `apps/api/pyproject.toml`
- Test : `apps/api/tests/test_registry_config.py` (nouveau)

**Interfaces :**
- Produces : `Settings.registre: RegistreCfg` avec `embargo_max_annees: int` (défaut 3, `ge=1`) et `public_base_url: str` (défaut `"http://localhost:3000"`).

- [ ] **Step 1 : test qui échoue**

```python
from asaru.core.config import load_settings

def test_registre_defaults():
    s = load_settings()
    assert s.registre.embargo_max_annees == 3
    assert s.registre.public_base_url == "http://localhost:3000"
```

- [ ] **Step 2 :** `.venv/Scripts/python -m pytest tests/test_registry_config.py -q` → échec (`registre` absent).
- [ ] **Step 3 :** ajouter `class RegistreCfg(BaseModel)` et le champ `registre: RegistreCfg = Field(default_factory=RegistreCfg)` à `Settings` (même style que `AuthCfg`) ; ajouter la section `registre:` à `settings.yaml` avec ses deux valeurs et un commentaire français ; ajouter `"segno>=1.6"` aux `dependencies` de `pyproject.toml` ; `.venv/Scripts/python -m pip install "segno>=1.6"`.
- [ ] **Step 4 :** relancer le test → PASS ; `.venv/Scripts/python -m pytest -q` → rien de cassé.
- [ ] **Step 5 : Commit** `feat(api): réglages du registre et dépendance segno`.

---

### Task 2 : Empreinte du kit

**Files :**
- Create : `apps/api/asaru/export/fingerprint.py`
- Modify : `apps/api/asaru/export/kit.py` (dans `build_kit`, juste avant `build_passport`)
- Test : `apps/api/tests/test_fingerprint.py` (nouveau)

**Interfaces :**
- Produces : `kit_fingerprint(out_dir: Path, names: list[str]) -> dict` renvoyant `{"algorithme": "sha256", "valeur": <hex>, "fichiers": {<nom>: <sha256 hex>}}`. `valeur` = SHA-256 (UTF-8) de `"\n".join(f"{nom}:{hash}")` sur les noms **triés**, sans saut de ligne final. Lève `ValueError("Le passeport ne peut pas se hacher lui-même.")` si `names` contient `passport.json` ou `passport.html`.
- Task 3 consomme : le dict est passé à `build_passport(..., empreinte=...)`.

- [ ] **Step 1 : tests qui échouent** (`tmp_path`, sans ffmpeg) :
  - `test_fingerprint_values` : fichiers `a.txt`=`b"x"`, `b.txt`=`b"y"` → `fichiers == {"a.txt": sha256(b"x").hexdigest(), "b.txt": sha256(b"y").hexdigest()}` et `valeur == sha256(f"a.txt:{ha}\nb.txt:{hb}".encode()).hexdigest()`.
  - `test_fingerprint_ignores_input_order` : `["b.txt","a.txt"]` donne la même `valeur`.
  - `test_fingerprint_changes_with_content` : modifier `a.txt` change `valeur`.
  - `test_fingerprint_refuses_passport_files` : `pytest.raises(ValueError)` pour `passport.json` puis `passport.html`.
- [ ] **Step 2 :** lancer → échec (module absent).
- [ ] **Step 3 :** implémenter `kit_fingerprint` (lecture par blocs de 1 Mo, les MP4 sont gros). Dans `build_kit`, appeler `kit_fingerprint(out, files)` après l'ajout de `notes.json` à `files` et passer le résultat à `build_passport` (paramètre ajouté en tâche 3 : pour que cette tâche reste verte, ajouter dès maintenant `empreinte: dict | None = None` à `build_passport` qui la range sous la clé `"empreinte"`).
- [ ] **Step 4 :** tests → PASS ; ajouter à `tests/test_pipeline_e2e.py` (ffmpeg) une assertion : `set(passport["empreinte"]["fichiers"]) == set(export_info_files) - {"passport.json", "passport.html"}` ; suite complète verte.
- [ ] **Step 5 : Commit** `feat(api): empreinte SHA-256 du kit dans le passeport`.

---

### Task 3 : Contenu du passeport (qui a fait quoi, statut, énergie, public, QR, sans consentement)

**Files :**
- Create : `apps/api/asaru/export/qr.py`
- Modify : `apps/api/asaru/export/passport.py`, `apps/api/asaru/export/templates/passport.html.j2`, `apps/api/asaru/export/kit.py`
- Modify (tests existants) : `apps/api/tests/test_library.py` (lignes ~84-102 : retirer les assertions `consentement_entrainement`, renommer en `test_passport_lists_licence`)
- Test : `apps/api/tests/test_passport.py` (nouveau)

**Interfaces :**
- Produces dans `passport.py` : `class PublicInfo(NamedTuple): id: str; lien: str; publie_le: str` ; `build_passport(project, points, decisions, sounds_used, glossary, export_info, licences, cineaste, public: PublicInfo | None = None, empreinte: dict | None = None) -> dict` (les 8 premiers paramètres inchangés : les appels existants restent valides).
- Produces dans `qr.py` : `qr_svg(url: str) -> str` (SVG inline commençant par `<svg`, via `segno.make(url, error="m").svg_inline(scale=4, border=2)`).
- `build_kit(project_id, settings, repo, out_dir, licences, cineaste, public: PublicInfo | None = None) -> dict` (nouveau dernier paramètre ; `export_project` ne le passe pas : `public` reste `None`, le passeport n'a alors ni QR ni lien).
- Clés du passeport : `statut` = `"valide"` ; `energie` = `{"estimation": None, "mention": "non mesurée"}` ; `public` = `{"id", "lien", "publie_le"}` ou `None` ; `qui_a_fait_quoi` = liste de `{"element", "mention", "detail", "ia": bool}` ; **plus de** `sons[].consentement_entrainement`.
- `qui_a_fait_quoi` (ordre : sous-titres, notes, sons, SME) :
  - `Sous-titres` / « générés par IA » / « aucune relecture enregistrée » / `ia=True`, si `"subtitles" in project.modules_resolved`.
  - une ligne `Note culturelle` par point `sens` dans `PLACED` : nature `ia` → « brouillon IA, approuvé par l'auteur·rice » (`ia=True`) ; nature `humain` → « réécrite par l'auteur·rice » (`ia=False`) ; détail `f"{p.id} : « {p.proposal['term']} »"`.
  - une ligne `Son` par point `son` dans `PLACED` dont `proposal["chosen"]` est dans `sounds_used` : nature `ia` → « proposé par IA, choisi par l'auteur·rice » (`ia=True`) ; sinon « choisi par l'auteur·rice hors proposition » (`ia=False`) ; détail = titre du son.
  - une ligne `SME` par son placé avec `proposal.get("sme_actif", True)` : « écrits par le créateur du son » (origine `createur`) ou « rédigés par l'équipe » ; `ia=False` ; détail = titre.

- [ ] **Step 1 : tests qui échouent** dans `test_passport.py` (objets `Point`/`Project`/`LibrarySound` construits comme dans `test_links.py` et `test_library.py`, sans ffmpeg) :
  - `test_passport_who_did_what_ia_and_humain` : un point `son` nature `ia` approuvé et un `sens` nature `humain` réécrit → les mentions exactes ci-dessus, `ia` True/False.
  - `test_passport_sme_skipped_when_sme_actif_false`.
  - `test_passport_subtitles_line_only_with_subtitles_module`.
  - `test_passport_static_fields` : `statut == "valide"`, `energie == {"estimation": None, "mention": "non mesurée"}`, `public is None` sans `PublicInfo`, aucune clé `consentement_entrainement` dans `sons[]`.
  - `test_passport_has_no_price_or_consent_text` : `"consentement"` absent de `json.dumps(passport)` pour un son `createur` avec consentement.
  - `test_write_passport_html_has_qr_hash_and_escapes` : avec `PublicInfo("abc", "http://x/registre/abc", "2026-12-01")`, un titre `<script>alert(1)</script>` et une empreinte factice → `passport.html` contient `<svg`, la valeur de l'empreinte, « non mesurée », « 2026-12-01 », **ne contient pas** `<script>alert(1)</script>` ; sans `PublicInfo` : pas de `<svg`.
  - `test_qr_svg_starts_with_svg`.
- [ ] **Step 2 :** lancer → échecs.
- [ ] **Step 3 :** implémenter (`passport.py` : retirer l'import `consent_label` et la clé `consentement_entrainement` ; ajouter `_who_did_what(project, points, sounds_used) -> list[dict]` ; `write_passport` calcule `qr = qr_svg(lien)` si `passport["public"]` et le passe au gabarit). Gabarit : retirer la colonne « Consentement à l'entraînement » (et mettre `colspan` à 7), remplacer « (--approve-all) » par « (« tout accepter ») », ajouter les sections **Qui a fait quoi** (tableau), **Empreinte du kit** (valeur, fichiers couverts, une commande de vérification : `sha256sum <fichier>` par fichier, rappel que `passport.*` n'est pas couvert), **Énergie** (« non mesurée »), **Statut**, **Registre public** (lien + `qr|safe` + « visible à partir du {{ publie_le }} »), et la phrase de limite du document (§ 12). `qr|safe` est sûr : le SVG vient de `segno` à partir d'une URL construite par le serveur. `kit.py` : `build_kit` reçoit `public` et le transmet.
- [ ] **Step 4 :** `.venv/Scripts/python -m pytest -q` → tout PASS (adapter les assertions de `test_library.py`).
- [ ] **Step 5 : Commit** `feat(api): passeport complet (qui a fait quoi, statut, énergie, QR) sans consentement`.

---

### Task 4 : Registre : migration, embargo et instantané

**Files :**
- Modify : `apps/api/asaru/core/db.py` (migration 4)
- Create : `apps/api/asaru/registry/__init__.py` (vide), `apps/api/asaru/registry/store.py`
- Test : `apps/api/tests/test_registry_store.py` (nouveau)

**Interfaces :**
- Migration 4 : `CREATE TABLE registre (project_id TEXT PRIMARY KEY, public_id TEXT NOT NULL UNIQUE, publie_le TEXT NOT NULL, premier_export_le TEXT NOT NULL, mis_a_jour_le TEXT NOT NULL, statut TEXT NOT NULL, data TEXT NOT NULL);` **sans** clé étrangère ni `ON DELETE CASCADE`.
- Produces dans `registry/store.py` :
  - `class RegistryError(ValueError)` (messages français ; la tâche 5 l'enregistre en 422) ;
  - `class Entry(NamedTuple): project_id: str; public_id: str; publie_le: str; premier_export_le: str; mis_a_jour_le: str; statut: str; data: dict` ;
  - `today_utc() -> date` (les tests la remplacent par `monkeypatch.setattr("asaru.registry.store.today_utc", …)` ; tout appelant l'invoque via `store.today_utc()` ou depuis ce module, jamais par une copie importée) ;
  - `add_years(d: date, years: int) -> date` (29 février → 28 février si l'année cible n'est pas bissextile) ;
  - `max_publication_date(today: date, cfg: RegistreCfg) -> date` = `add_years(today, cfg.embargo_max_annees)` ;
  - `get_entry(con, project_id: str) -> Entry | None` ;
  - `resolve_publication(con, project_id: str, requested: date | None, today: date, cfg: RegistreCfg) -> tuple[str, str]` → `(public_id, publie_le)` ; entrée existante : renvoie ses valeurs, et lève `RegistryError("La date de publication est fixée au premier export et ne peut plus changer.")` si `requested is not None` ; sinon nouvel `public_id = secrets.token_urlsafe(9)`, `publie_le = (requested or today).isoformat()`, avec `RegistryError("La date de publication ne peut pas être dans le passé.")` si `requested < today` et `RegistryError(f"La date de publication ne peut pas dépasser {cfg.embargo_max_annees} ans après l'export.")` si `requested > max_publication_date(today, cfg)` ;
  - `public_snapshot(passport: dict) -> dict` : `{"titre": passport["projet"]["titre"], "cineaste": passport["projet"]["cineaste"], "exporte_le": passport["genere_le"], "asaru_version": passport["asaru_version"], "sons": [{"titre", "nature", "auteur", "licence_id"}], "qui_a_fait_quoi": passport["qui_a_fait_quoi"], "usage_ia": any(f["ia"] for f in …), "energie": passport["energie"], "empreinte": passport["empreinte"]["valeur"], "statut": passport["statut"]}` (`licence_id` = `licence["id"]` ou `None`) ;
  - `upsert_entry(con, project_id: str, public_id: str, publie_le: str, passport: dict, now: str) -> None` : insère, ou met à jour seulement `data`, `statut`, `mis_a_jour_le` (jamais `public_id`, `publie_le`, `premier_export_le`) ; lève `RuntimeError` hors transaction (`con.in_transaction`) comme `charge_export` ;
  - `is_visible(entry: Entry, today: date) -> bool` (`entry.publie_le <= today.isoformat()`) ;
  - `visible_entries(con, today: date) -> list[Entry]` (plus récentes d'abord, tri par `publie_le` puis `mis_a_jour_le` décroissants) ;
  - `find_visible(con, public_id: str, today: date) -> Entry | None`.

- [ ] **Step 1 : tests qui échouent** (base temporaire via `database_for(settings)` ; `settings` de `conftest`) :
  - `test_migration_creates_registre_without_cascade` : la table existe ; `PRAGMA foreign_key_list(registre)` est vide.
  - `test_resolve_new_entry_defaults_to_today_and_random_id` : deux appels donnent des `public_id` différents ≥ 12 caractères, `publie_le == today.isoformat()`.
  - `test_embargo_bounds` : demain accepté ; `today` accepté ; `max_publication_date` accepté ; +1 jour → `RegistryError` ; hier → `RegistryError`.
  - `test_add_years_leap_day` : `add_years(date(2028, 2, 29), 3) == date(2031, 2, 28)` et `add_years(date(2028, 2, 29), 4) == date(2032, 2, 29)`.
  - `test_resolve_existing_keeps_values_and_refuses_date` : après `upsert_entry`, `resolve_publication(..., None, ...)` renvoie les mêmes valeurs ; avec une date → `RegistryError` (message exact ci-dessus).
  - `test_upsert_updates_data_only` : second `upsert_entry` avec un autre passeport change `data` et `mis_a_jour_le`, pas `public_id`, `publie_le`, `premier_export_le`.
  - `test_upsert_requires_transaction`.
  - `test_snapshot_keeps_only_public_fields` : `set(public_snapshot(p)) == {"titre","cineaste","exporte_le","asaru_version","sons","qui_a_fait_quoi","usage_ia","energie","empreinte","statut"}` ; chaque son a exactement les 4 clés ; un passeport contenant `traitement`, `projet.id`, `projet.video_source`, `points`, `export` n'en laisse rien filtrer (`"video_source" not in json.dumps(snapshot)`).
  - `test_visibility_by_date_and_order` : trois entrées (hier, aujourd'hui, demain) → `visible_entries` en renvoie deux, la plus récente d'abord ; `find_visible` sur la future → `None`.
- [ ] **Step 2 :** lancer → échecs.
- [ ] **Step 3 :** implémenter la migration (entrée n° 4, commentaire français) et `store.py`.
- [ ] **Step 4 :** tests → PASS ; suite complète verte.
- [ ] **Step 5 : Commit** `feat(api): table du registre, règles d'embargo et instantané public`.

---

### Task 5 : L'export crée ou met à jour l'entrée du registre

**Files :**
- Modify : `apps/api/asaru/api/routes.py` (route `export`, `_export_out`, `export_quote`), `apps/api/asaru/api/models.py`, `apps/api/asaru/api/app.py`
- Test : `apps/api/tests/test_registry_export.py` (nouveau, ffmpeg ; réutiliser les fixtures et helpers de `test_export_billing.py` : importer `app`, `client`, `other`, `wav`, `foley_project`, `place`, `priced_setup`, `quote`, `export`, `no_kit`, `rows`)

**Interfaces :**
- Consumes : tâches 2-4.
- Produces dans `models.py` : `ExportIn.publication_differee: date | None = None` ; `RegistreStatut(BaseModel): id: str; lien: str; publie_le: str; publie: bool` ; `ExportOut.registre: RegistreStatut | None = None` ; `ExportQuoteOut(ExportQuote)` avec `embargo_possible: bool` et `embargo_max: date` (sous-classe de la devis, **uniquement** pour `GET …/export/devis` : la comparaison `again.model_dump(exclude=BALANCE_FIELDS)` du POST reste sur `ExportQuote`).
- `_export_out(project, repo, settings)` (paramètre `settings` ajouté aux deux appelants) renseigne `registre` depuis `get_entry` (`publie = is_visible(...)`, `lien = f"{settings.registre.public_base_url.rstrip('/')}/registre/{public_id}"`).
- `app.py` : gestionnaire `RegistryError` → 422 `{"detail": …}`.

Flux de la route `export` (sous `runner.lock`), dans cet ordre : `load_project`, `ensure_editable` ; **ouvrir une connexion, appeler `resolve_publication(con, project_id, body.publication_differee, store.today_utc(), settings.registre)`** (422 avant toute facturation et avant le devis) ; devis et `_accept_export_quote` comme aujourd'hui ; `build_kit(..., public=PublicInfo(public_id, lien, publie_le))` ; lire `passport = read_json(built / "passport.json")` ; dans la transaction immédiate, **après** `charge_export`, `upsert_entry(con, project_id, public_id, publie_le, passport, utcnow())`.

- [ ] **Step 1 : tests qui échouent** :
  - `test_first_export_creates_entry_published_today` : après `export(client, pid)`, `rows(settings, "SELECT * FROM registre")` a une ligne ; `publie_le` = aujourd'hui UTC ; `passport["public"]["id"]` du kit = `public_id` de la ligne ; `GET /api/projects/{pid}/export` renvoie `registre.publie is True`.
  - `test_embargo_sets_future_date_and_hides_entry` : `POST … {"total_accepte": t, "publication_differee": <demain>}` → ligne `publie_le == demain`, `registre.publie is False`.
  - `test_embargo_rejected_cases` : date passée → 422 ; `max+1 jour` → 422 ; dans les deux cas **aucune ligne**, aucun débit (`credits(client)` inchangé), `no_kit(repo, pid)`.
  - `test_reexport_with_date_is_422_and_keeps_entry` : second export sans date → 200, même `public_id` et `publie_le`, `mis_a_jour_le` change ; avec date → 422 (« fixée au premier export »).
  - `test_failed_export_creates_no_entry` : export avec un `total_accepte` périmé (409) puis avec solde insuffisant (402) → table `registre` vide.
  - `test_quote_exposes_embargo_fields` : `embargo_possible` vrai avant le premier export, faux après ; `embargo_max` = aujourd'hui + 3 ans.
  - `test_export_without_sounds_then_reexport_updates_hash` (Review Focus 5) : projet sans `foley` (`upload(client, test_video, modules=["subtitles"])` ; terminer par l'export), entrée avec `sons == []` ; après une décision qui rend le kit `stale` puis un ré-export, `data["empreinte"]` = nouveau `passport["empreinte"]["valeur"]` du kit.
  - `test_entry_survives_project_deletion` : `DELETE /api/projects/{pid}` → la ligne `registre` reste.
- [ ] **Step 2 :** lancer → échecs.
- [ ] **Step 3 :** implémenter comme décrit ci-dessus.
- [ ] **Step 4 :** `.venv/Scripts/python -m pytest -q` → tout PASS ; `.venv/Scripts/python -m ruff check asaru scripts tests` propre.
- [ ] **Step 5 : Commit** `feat(api): l'export alimente le registre, avec embargo au premier export`.

---

### Task 6 : Routes publiques du registre

**Files :**
- Create : `apps/api/asaru/api/registre_routes.py`
- Modify : `apps/api/asaru/api/models.py`, `apps/api/asaru/api/app.py` (monter le routeur **sans** dépendance de session, comme `public_routes`)
- Test : `apps/api/tests/test_registry_api.py` (nouveau ; les cas qui n'exportent pas peuvent insérer des lignes avec `upsert_entry` sans ffmpeg)

**Interfaces :**
- Produces dans `models.py` (tous `ConfigDict(extra="forbid")`) : `RegistreSon{titre, nature, auteur: str|None, licence_id: str|None}`, `RegistreFait{element, mention, detail, ia: bool}`, `RegistreCard{id, titre, cineaste: str|None, publie_le, nb_sons: int, usage_ia: bool}`, `RegistreListOut{items: list[RegistreCard], page: int, pages: int, total: int}`, `RegistreEntryOut{id, titre, cineaste, publie_le, exporte_le, asaru_version, sons, qui_a_fait_quoi, energie: dict, empreinte: str, statut: str, limite: str}`.
- Routes : `GET /api/registre?q=&page=1` (20 par page, `page >= 1`, sinon 422) et `GET /api/registre/{id}` (404 `"Cette entrée n'existe pas."` pour un id inconnu **et** pour une entrée sous embargo). `q` : filtre en Python sur titre, cinéaste et auteurs des sons, insensible à la casse et aux accents (`unicodedata.normalize("NFKD", s)` sans les caractères combinants, puis `casefold()`). `limite` = « Le registre atteste uniquement de ce qu'Asaru a fait. Il ne prouve pas qu'un film n'utilise pas d'IA ailleurs. »

- [ ] **Step 1 : tests qui échouent** (client sans cookie ; entrées créées via `upsert_entry` avec des passeports minimaux) :
  - `test_public_routes_need_no_session` : 200 sur `/api/registre` et sur une entrée visible, sans inscription.
  - `test_entry_response_has_exactly_the_public_keys` : `set(json)` égal à la liste de `RegistreEntryOut` ; `json.dumps` ne contient ni `prix`, `owner_id`, `project_id`, `video_source`, `consentement`.
  - `test_embargoed_entry_is_404_and_absent_from_list_and_search` (Review Focus 1) : entrée au titre « Secret » publiée demain → `GET /api/registre/{id}` 404 ; absente de la liste ; `?q=Secret` renvoie `total == 0` ; avec `monkeypatch` de `today_utc` au lendemain, elle apparaît.
  - `test_search_ignores_case_and_accents` (Review Focus 2) : « Marché du soir » trouvé par `q=marche`, `q=MARCHÉ`, par le cinéaste et par l'auteur d'un son ; `q=zzz` → vide.
  - `test_pagination` : 25 entrées → page 1 a 20 éléments, page 2 en a 5, `pages == 2`, `page=0` → 422.
  - `test_unknown_id_404`.
- [ ] **Step 2 :** lancer → échecs.
- [ ] **Step 3 :** implémenter (lecture via `database_for(settings).connect()`, `store.today_utc()`).
- [ ] **Step 4 :** suite complète + ruff verts.
- [ ] **Step 5 : Commit** `feat(api): routes publiques du registre`.

---

### Task 7 : Web : types, appels et pages publiques du registre

**Files :**
- Modify : `apps/web/lib/api.ts`, `apps/web/lib/queries.ts`
- Create : `apps/web/app/(public)/layout.tsx`, `apps/web/app/(public)/registre/page.tsx`, `apps/web/app/(public)/registre/[id]/page.tsx`, `apps/web/components/registry/registry-list.tsx`, `apps/web/components/registry/registry-entry-view.tsx`
- Lire d'abord : `components/app-shell/account-guard.tsx`, `components/providers.tsx`, `app/(auth)/layout.tsx`, `node_modules/next/dist/docs/` (routes, groupes de routes)

**Interfaces :**
- `api.ts` : types miroirs de la tâche 6 (`RegistryCard`, `RegistryList`, `RegistryEntry`) et de la tâche 5 (`RegistryStatus {id, lien, publie_le, publie}` ; `ExportOut.registre: RegistryStatus | null` ; `ExportQuote.embargo_possible: boolean`, `embargo_max: string`) ; `Passport` : retirer `consentement_entrainement`, ajouter `statut`, `energie`, `empreinte`, `qui_a_fait_quoi`, `public` ; `api.registry(q: string, page: number)`, `api.registryEntry(id: string)` ; `api.runExport(id, total, publicationDifferee?: string)` envoie `publication_differee` (omis si absent).
- `queries.ts` : `useRegistry(q, page)`, `useRegistryEntry(id)` (clés `keys.registry(q, page)`, `keys.registryEntry(id)`) ; `useRunExport` prend `{ total: number; publicationDifferee?: string }` (adapter l'appelant dans `export-summary-dialog.tsx` à la tâche 8).
- Les pages `(public)` sont **hors** de `AccountGuard` (le groupe `(public)` a son propre layout : en-tête avec le logo, un lien « Registre public » et un lien « Se connecter » vers `/connexion`). Elles ne déclenchent jamais la redirection 401 : aucune route privée n'y est appelée.
- Pages (texte français, composants shadcn existants, jetons de marque ; pas de nouveau composant `ui/`) :
  - `/registre` : champ de recherche (état d'URL `?q=&page=`), cartes (titre, cinéaste, date, « N sons », badge « Usage d'IA déclaré » si `usage_ia`), pagination, état vide, état d'erreur.
  - `/registre/[id]` (`use(params)`) : titre, cinéaste, date de publication, « Qui a fait quoi » (tableau), sons (créateur, nature, identifiant de licence), énergie (« non mesurée »), statut, empreinte (valeur en police mono, copiable), et la `limite` en bas ; 404 → message « Cette entrée n'existe pas ou n'est pas encore publiée. »
- Texte libre venant de l'API (titre, pseudonymes) : toujours rendu comme texte React (jamais `dangerouslySetInnerHTML`).

- [ ] **Step 1 :** écrire les types, appels et hooks ; `pnpm typecheck` d'abord en échec là où `Passport`/`useRunExport` changent, puis corriger les appelants **sans** encore ajouter le champ d'embargo (tâche 8).
- [ ] **Step 2 :** créer le layout `(public)` et les deux pages.
- [ ] **Step 3 : vérification** : `pnpm typecheck` et `pnpm lint` propres ; lancer l'API (`ASARU_FAKE=1`, venv) et `pnpm dev`, créer une entrée par l'API (inscription, import, export, en copiant le flux de `tests/test_registry_export.py`), puis, **déconnecté** (navigation privée), vérifier `/registre`, la recherche avec un accent, `/registre/<id>`, une entrée inexistante, et une entrée sous embargo (404). Dire explicitement ce qui a été vérifié dans le navigateur et ce qui ne l'a pas été.
- [ ] **Step 4 : Commit** `feat(web): pages publiques du registre`.

---

### Task 8 : Web : champ d'embargo, état de l'entrée, avertissement à la suppression

**Files :**
- Modify : `apps/web/components/kit/export-summary-dialog.tsx`, `apps/web/components/kit/kit-view.tsx`, `apps/web/components/projects/delete-project-dialog.tsx`, `apps/web/components/app-shell/app-sidebar.tsx` (lien « Registre public »)

**Interfaces :**
- Consumes : tâche 7 (`ExportQuote.embargo_possible/embargo_max`, `ExportOut.registre`, `useRunExport({ total, publicationDifferee })`).

- [ ] **Step 1 :** boîte d'export : quand `q.embargo_possible`, bloc « Publication au registre public » avec deux choix, « Dès l'export » (défaut) et « À une date » (`<input type="date">`, `min` = aujourd'hui, `max` = `q.embargo_max`) ; texte : « La publication au registre est automatique. La date se fixe maintenant et ne pourra plus changer ; elle ne peut pas dépasser le {date max}. » ; confirmer envoie `publicationDifferee` seulement pour « À une date » avec une date valide (bouton désactivé si « À une date » sans date). Quand `embargo_possible` est faux, aucun champ.
- [ ] **Step 2 :** `kit-view.tsx` : afficher `kit.data.registre` : « Publié dans le registre public » + lien vers `/registre/{id}` si `publie`, sinon « Publication au registre le {publie_le} » (pas de lien) ; ajouter l'empreinte (raccourcie à 12 caractères, valeur complète en `title`) et le statut aux lignes de `PassportSummary`.
- [ ] **Step 3 :** `delete-project-dialog.tsx` : ajouter « Si ce projet a été exporté, son entrée du registre public reste. » à la description.
- [ ] **Step 4 :** `app-sidebar.tsx` : lien « Registre public » vers `/registre` (même style que les liens existants).
- [ ] **Step 5 : vérification** : `pnpm typecheck`, `pnpm lint` ; dans le navigateur connecté : première exportation avec date (le champ apparaît, le kit affiche « Publication au registre le … »), ré-export (le champ n'apparaît plus), `/registre` sans l'entrée avant la date. Dire ce qui a été vérifié.
- [ ] **Step 6 : Commit** `feat(web): embargo à l'export, état du registre dans le kit`.

---

### Task 9 : Documentation

**Files :**
- Modify (modifications **ciblées**, jamais de réécriture) : `.claude/Asaru_reference_doc.md`, `.claude/CLAUDE.md`, `docs/ethique.md`, `docs/architecture.md`, `docs/donnees.md`

- [ ] **Step 1 :** `Asaru_reference_doc.md` : § 11.2 ligne « Sons ajoutés » (retirer « et le statut de consentement à l'entraînement ») ; § 12 retirer la puce « le statut de consentement à l'entraînement de chaque son » ; § 8.5 ligne « Transparence » (« le statut de consentement de chaque son est visible sur sa fiche dans la bibliothèque ») ; table des versions : ligne **1.4** (date du jour, résumé : consentement retiré du passeport et du registre ; embargo plafonné à 3 ans ; une entrée par projet ; l'entrée reste après suppression du projet ; énergie « non mesurée » tant qu'aucune mesure n'existe).
- [ ] **Step 2 :** `CLAUDE.md` : retirer « public registry and embargo » de la liste « Missing » du chapitre Gotchas, nuancer « the passport carries licence ids » si besoin ; ajouter dans **Export** l'empreinte (portée, exclusion de `passport.*`) et le passeport enrichi ; ajouter un paragraphe **Registre** (table `registre`, instantané public, écriture dans la transaction d'export, embargo premier export seulement / 3 ans / lecture avec `today_utc`, entrée conservée à la suppression, routes publiques `/api/registre*`, pages `/registre*`) ; noter la dépendance `segno` et les réglages `registre.*` ; mettre à jour la ligne « Real vs simulated » (énergie non mesurée).
- [ ] **Step 3 :** `docs/ethique.md`, `docs/architecture.md`, `docs/donnees.md` : chercher « passeport », « registre », « consentement » (`Grep`) et corriger seulement les passages devenus faux.
- [ ] **Step 4 : vérification finale** : `.venv/Scripts/python -m pytest -q` et `ruff` (API), `pnpm typecheck` et `pnpm lint` (web) ; les deux fichiers `.claude/` sont committés avec le reste (consigne de `CLAUDE.md`) si l'utilisateur demande des commits.
- [ ] **Step 5 : Commit** `docs: registre public, embargo et passeport complet`.
