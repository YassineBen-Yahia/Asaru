# Architecture d'ASARU

## Vue d'ensemble

ASARU a deux applications : un paquet Python (`apps/api/asaru/`) exposé par une API FastAPI, et une interface Next.js (`apps/web/`) qui l'appelle. Il n'y a ni microservice, ni file de tâches externe, ni base de données serveur : projets, points, décisions et sons sont dans un fichier SQLite local (`storage/asaru.db`, module `sqlite3` de Python), derrière une petite couche de stockage ; les médias et les artefacts restent des fichiers. Les chemins de ce document sont relatifs à `apps/api/` sauf mention contraire.

```mermaid
flowchart TD
    WEB[apps/web<br/>Next.js] -- HTTP + SSE --> API[api/routes.py<br/>FastAPI]
    API --> RUN[api/runner.py<br/>analyse en tâche de fond]
    RUN --> PIPE[core/pipeline.py<br/>registre + résolution + exécution]
    PIPE --> CTX[Context<br/>chemins, config, sorties, clients, journal]
    CTX --> M1[prepare] & M2[transcription] & M3[subtitles] & M4[culture] & M5[sound_analysis] & M6[foley]
    M2 -. ASR .-> ASR[core/asr.py<br/>GroqWhisper · bouchons · Fake]
    M3 & M4 -. LLM .-> LLM[core/llm.py<br/>GroqLLM · OllamaLLM · Fake]
    ASR & LLM --> CACHE[(cache disque<br/>par hash d'entrée)]
    PIPE --> REPO[core/storage.py<br/>ProjectRepository]
    API --> VAL[validation/links.py<br/>décisions + notes culturelles liées]
    API --> LIB[library/<br/>publication, note proposée, retraits]
    REPO & LIB --> DB[(storage/asaru.db<br/>SQLite)]
    VAL --> REPO
    API --> EXP[export/kit.py]
    EXP --> MIX[mixdown.py<br/>adelay + amix] & SUB[subtitles.py<br/>SRT / VTT] & MUX[mux.py<br/>MP4 mov_text] & PASS[passport.py<br/>JSON + HTML]
```

## Le contrat (`asaru/core/schemas.py`)

Toute modification du contrat demande l'accord de l'équipe.

- `Point` : `id`, `project_id`, `type` (`son` / `sens`, deux types seulement), `start`, `end`, `risk`, `proposal`, `nature` (`ia` / `humain`), `status`, `linked_to`, `source_module`. Il n'y a pas de rôle de validation : l'utilisateur tranche tout.
- Les formes de `proposal` sont décrites par `SensProposal` et `SonProposal`. Elles sont validées à la création du point. Les clés supplémentaires sont conservées : `label`, `note_source`, `proposition_ia` après une réécriture. `SonProposal.sme_actif` (vrai par défaut) indique si le SME du son choisi rejoint la couche accessibilité.
- La langue et l'accès ne sont pas des points. Les sous-titres couvrent tout le clip (`subtitles_fr.json`) ; le SME est un champ **obligatoire** de chaque son de la bibliothèque (`LibrarySound.sme_fr`).
- `LibrarySound` porte aussi `origine` (`equipe` / `createur`), `description`, `contexte`, `note` (`SoundNote` : la note culturelle décidée par le créateur, avec `redigee_par` = `glossaire`, `ia`, `ia_reecrite` ou `createur`), `consentement_entrainement` et sa date de retrait, `garanties` et leur date, `statut` (`publie` / `retire`) et ses dates.
- `Project`, `Job`, `Decision`, `LibrarySound`, `SoundNote`, `GlossaryEntry`, plus les artefacts intermédiaires `TranscriptSegment`, `SubtitleLine` et `SoundEvent`.

## Protocole de module (`asaru/modules/base.py`)

```python
class Module(Protocol):
    name: str
    requires: list[str]
    def run(self, ctx: Context) -> list[Point]: ...
```

Un module :

- ne touche ni à l'API ni au stockage ;
- renvoie des points et publie ses artefacts avec `ctx.publish(nom, données, fichier)` ;
- crée ses points avec `ctx.make_point(...)`, qui attribue l'identifiant et valide la proposition ;
- peut renvoyer une version mise à jour d'un point existant (même `id`), que le pipeline remplace.

Les clients ASR et LLM sont créés **à la demande** : un projet `--modules foley` n'a besoin d'aucune clé.

## Résolution des dépendances

`resolve()` parcourt les modules choisis dans un ordre canonique (`subtitles`, `culture`, `foley`). Elle ajoute leurs prérequis en profondeur et renvoie :

- l'ordre d'exécution ;
- la liste des modules ajoutés, avec le module qui les a demandés.

`GET /api/system` expose, pour chaque analyse, celles qu'elle entraîne : l'interface coche Sous-titres dès que Sens est choisi. Un module interne (`prepare`, `transcription`, `sound_analysis`) ne peut pas être demandé directement.

## Stockage

`core/db.py` ouvre `storage/asaru.db` (mode WAL, une connexion par opération, schéma versionné par `PRAGMA user_version`). Tables : `projects`, `points` (ordre conservé), `decisions` (journal, jamais réécrit), `sounds`. Chaque ligne garde le modèle Pydantic complet en JSON. `ProjectRepository` (`core/storage.py`) garde la même interface qu'avant ; les anciens dossiers avec `project.json` sont ignorés.

```
storage/asaru.db          # projet (modules, jobs, fournisseurs, statut), points, décisions, sons
storage/library/<id>/     # fichier audio d'un son publié par son créateur
storage/projects/<id>/    # apps/api/storage, ignoré par git
  video.mp4           # copie de la vidéo source
  audio.wav           # mono 16 kHz
  keyframes/          # une image toutes les 2 s
  transcript.json     # segments darija horodatés (+ confiance)
  subtitles_fr.json   # lignes de sous-titres darija + français
  sound_events.json   # (simulé) événements sonores
  cache/              # réponses API par hash d'entrée
  export/             # le kit
```

## Adaptateurs de fournisseurs

| Rôle | Choix (`config/settings.yaml`) | Notes |
|---|---|---|
| `asr` | `groq` · `faster_whisper` · `vosk_linto` · `fake` | Groq : `verbose_json`, segments, `avg_logprob` et `no_speech_prob` |
| `llm` | `groq` · `ollama` · `fake` | Endpoint compatible OpenAI, `response_format: json_object` |
| `vision` | `groq` · `ollama` | Bouchon |

- Le JSON renvoyé est validé avec Pydantic. S'il est invalide, l'erreur est renvoyée au modèle et la demande est relancée **une fois**.
- Sur HTTP 429 ou 5xx : attente exponentielle (en respectant `Retry-After`), au plus 4 nouvelles tentatives.
- Les noms de modèles se trouvent **uniquement** dans la configuration.
- `privacy.cloud_allowed: false` fait lever `CloudNotAllowedError` aux adaptateurs Groq.

## Validation et points liés

`validation/links.py` contient :

- `decide()` : approuver, réécrire ou rejeter. Une réécriture garde la proposition de l'IA dans `proposition_ia` et passe `nature` à `humain`. Avec la bibliothèque, placer un son retiré lève `SoundWithdrawnError` (HTTP 409), sauf s'il était déjà placé sur ce point.
- `sound_note()` : la note culturelle fournie avec un son (d'abord la note de la fiche, `note_source: fiche_du_son`, sinon l'entrée du glossaire désignée par `glossary_ref`), ou rien. Seul endroit qui dit d'où vient cette note.
- `sync_sound_notes()`, idempotente, appelée après chaque décision : un `son` placé (approuvé ou réécrit) dont le son choisi a une note reçoit un point `sens` lié (`source_module: regle_de_lien`, `proposal.sound_id`), qui reste `a_valider`. Un son rejeté perd sa note, un son remplacé perd celle de l'ancien son, quelle que soit la décision prise sur la note. Une note rejetée n'est pas reproposée tant que le même son reste placé. Les IDs déjà présents dans le journal des décisions ne sont jamais réutilisés.
- `set_sme()` : coche ou décoche le SME d'un son placé (`sme_actif`), sans changer le statut du point.
- `approve_all()` : preuve uniquement. Elle boucle jusqu'à ce qu'aucune nouvelle note ne soit ajoutée et laisse à valider les sons retirés.

## Bibliothèque sonore (`asaru/library/`)

- `store.py` : `SoundStore` (table `sounds`) ; `sound_store(settings)` importe `data/library/records.yaml` une fois par processus (`origine: equipe` ; un son de l'équipe disparu du YAML passe `retire`, jamais supprimé ; un identifiant déjà pris par un créateur n'est pas écrasé).
- `publish.py` : `publish_sound()` vérifie la fiche (SME entre crochets et ≤ 42 caractères, garanties requises, note courte ≤ 80), puis le fichier (WAV, MP3, FLAC, OGG, M4A, `library.max_upload_mb`, flux audio selon ffprobe) ; l'identifiant vient du titre. `withdraw_sound()` et `withdraw_consent()` sont définitifs et réservés aux sons de créateurs. Toutes les écritures passent par `library_lock`.
- `note.py` : `suggest_note()` cherche d'abord dans le glossaire (sans appel au modèle), sinon demande au LLM (tâche `sound_note`, cache disque) ; rien n'est enregistré.
- `modules/foley/library.py` : `load_library()` lit la base (retirés compris, pour l'export) ; `searchable()` ne garde que les sons publiés pour la recherche ; `sound_path()` résout le fichier selon l'origine.

## Export

| Étape | Comportement |
|---|---|
| Mixage | Seulement si `foley` a tourné. Pour chaque son : `atrim` à la durée du point, fondu de sortie, gain, `adelay`. Puis `amix` avec `normalize=0` et `duration=first`, pour que la piste d'origine garde son niveau. |
| Sous-titres | `fr.srt` et `fr.vtt` ; `sme.srt` (dialogue + SME de chaque son réellement mixé dont `sme_actif` est vrai ; absent si aucun) ; `fr_contexte.srt`. Dans ce dernier, chaque note `<i>ℹ …</i>` commence à la fin de la réplique, dure 3,5 s, s'arrête avant la réplique suivante et est omise s'il reste moins de 1 s. |
| MP4 | `-c:v copy` (jamais de ré-encodage). Pistes `mov_text` titrées « Français », « SME », « Français + contexte », langue `fre`. |
| Passeport | `passport.json` et `passport.html` (Jinja2) : modules, IA ou humain, modèles, mode cloud, local ou simulé, sons, glossaire, temps mesurés, avertissements. |

## API (`asaru/api/`)

- `app.py` : `create_app(settings, executor)`. Au démarrage, `recover_interrupted()` marque en échec les analyses coupées par un arrêt du serveur. CORS ouvert aux origines de `ASARU_CORS_ORIGINS`.
- `routes.py` : toutes les routes sous `/api` (liste dans le README). Les erreurs ont toujours la forme `{"detail": "message en français"}`.
- `runner.py` : `AnalysisRunner`. L'import (`POST /api/projects`) crée le projet et copie la vidéo de façon synchrone, puis `analyse_project()` tourne dans un pool de deux threads. Un verrou par projet sérialise les écritures (décisions, SME, export, suppression).
- Progression : `analyse_project()` enregistre le projet en base après chaque module ; `GET /api/projects/{id}/events` le relit et envoie un événement SSE `project` à chaque changement, puis `done`. Le flux survit donc à un rechargement de la page.
- Mode simulé : `ASARU_FAKE=1` force les fournisseurs `fake` (réglage serveur, jamais choisi par l'interface).
- Toute décision après un export repasse le projet en `valide` : le kit est alors signalé comme périmé (`stale`). Un nouvel export vide d'abord le dossier `export/`.

## Interface (`apps/web/`)

- Next.js 16 (App Router), shadcn/ui sur Radix, Tailwind v4, TanStack Query. Tout le texte est en français.
- `lib/api.ts` : client typé (types alignés sur les modèles Pydantic) ; l'URL de l'API vient de `NEXT_PUBLIC_API_URL`.
- `lib/queries.ts` : requêtes et mutations ; `useProjectEvents` suit l'analyse en SSE et met à jour le cache.
- Écrans : `/projets` (liste), `/projets/nouveau` (import), `/projets/[id]` (analyse en direct, puis espace de travail), `/projets/[id]/kit` (export, fichiers, passeport), `/sons` (bibliothèque, recherche, écoute), `/sons/publier` (publication), `/sons/[id]` (fiche, retraits).
- Espace de travail : liste des points (filtres type et statut), lecteur avec couches (sous-titres, SME, notes acceptées), ligne de temps des points (une piste par type ; creux = à traiter, plein = accepté, pointillé = rejeté), panneau de décision. Raccourcis : `J`/`K`, `Espace`, `A`, `E`, `R`.
- Thème : jetons de couleur dans `app/globals.css` (teal, encre, papier de la marque ; bleu pour Son, ocre pour Sens), clair et sombre, contrastes vérifiés AA.
