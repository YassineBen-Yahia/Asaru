# Architecture d'ASARU

## Vue d'ensemble

ASARU a deux applications : un paquet Python (`apps/api/asaru/`) exposé par une API FastAPI, et une interface Next.js (`apps/web/`) qui l'appelle. Il n'y a ni microservice, ni file de tâches externe, ni base de données serveur : comptes, projets, points, décisions, sons et grand livre des crédits sont dans un fichier SQLite local (`storage/asaru.db`, module `sqlite3` de Python), derrière une petite couche de stockage ; les médias et les artefacts restent des fichiers. Les chemins de ce document sont relatifs à `apps/api/` sauf mention contraire.

```mermaid
flowchart TD
    WEB[apps/web<br/>Next.js] -- HTTP + SSE --> API[api/routes.py<br/>FastAPI]
    API --> RUN[api/runner.py<br/>analyse en tâche de fond]
    RUN --> PIPE[core/pipeline.py<br/>registre + résolution + exécution]
    PIPE --> CTX[Context<br/>chemins, config, sorties, clients, journal]
    CTX --> M1[prepare] & M2[transcription] & M3[subtitles] & M4[culture] & M5[sound_analysis] & M6[foley]
    M2 -. ASR .-> ASR[core/asr.py<br/>FasterWhisper tunisien · GroqWhisper · Fake]
    M3 & M4 & M5 -. LLM .-> LLM[core/llm.py<br/>GroqLLM · OllamaLLM · Fake]
    M5 -. vision + audio .-> VIS[core/vision.py · core/audio.py · core/concepts.py<br/>vision Groq/Ollama · YAMNet/AST · SigLIP2 local]
    ASR & LLM & VIS --> CACHE[(cache disque<br/>par hash d'entrée)]
    PIPE --> REPO[core/storage.py<br/>ProjectRepository]
    API --> VAL[validation/links.py<br/>décisions + notes culturelles liées]
    API --> LIB[library/<br/>publication, note proposée, retraits, aperçu marqué]
    API --> ACC[accounts/<br/>comptes, mots de passe, sessions]
    API --> BILL[billing/<br/>grand livre, tarifs, devis d'export, licences]
    REPO & LIB & ACC & BILL --> DB[(storage/asaru.db<br/>SQLite)]
    VAL --> REPO
    API --> EXP[export/kit.py]
    EXP --> MIX[mixdown.py<br/>adelay + amix] & SUB[subtitles.py<br/>SRT / VTT] & MUX[mux.py<br/>MP4 mov_text] & PASS[passport.py<br/>JSON + HTML]
```

## Le contrat (`asaru/core/schemas.py`)

Toute modification du contrat demande l'accord de l'équipe.

- `Point` : `id`, `project_id`, `type` (`son` / `sens`, deux types seulement), `start`, `end`, `risk`, `proposal`, `nature` (`ia` / `humain`), `status`, `linked_to`, `source_module`. Il n'y a pas de rôle de validation : l'utilisateur tranche tout.
- Les formes de `proposal` sont décrites par `SensProposal` et `SonProposal`. Elles sont validées à la création du point. Les clés supplémentaires sont conservées : `label`, `note_source`, `proposition_ia` après une réécriture. `SonProposal.sme_actif` (vrai par défaut) indique si le SME du son choisi rejoint la couche accessibilité.
- La langue et l'accès ne sont pas des points. Les sous-titres couvrent tout le clip (`subtitles_fr.json`) ; le SME est un champ **obligatoire** de chaque son de la bibliothèque (`LibrarySound.sme_fr`).
- `LibrarySound` porte aussi `origine` (`equipe` / `createur`), `description`, `contexte`, `note` (`SoundNote` : la note culturelle décidée par le créateur, avec `redigee_par` = `glossaire`, `ia`, `ia_reecrite` ou `createur`), `consentement_entrainement` et sa date de retrait, `garanties` et leur date, `statut` (`publie` / `retire`) et ses dates, `prix` (entier en crédits, 0 = gratuit) et `owner_id` (compte du créateur ; jamais envoyé par l'API, qui expose `est_a_moi`). `Project` porte `owner_id`.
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

Les clients ASR et LLM sont créés **à la demande** : un projet sans Sous-titres ni Sens ne charge pas le modèle de transcription.

## Résolution des dépendances

`resolve()` parcourt les modules choisis dans un ordre canonique (`subtitles`, `culture`, `foley`). Elle ajoute leurs prérequis en profondeur et renvoie :

- l'ordre d'exécution ;
- la liste des modules ajoutés, avec le module qui les a demandés.

`GET /api/system` expose, pour chaque analyse, les autres analyses sélectionnables qu'elle entraîne : aujourd'hui aucune. Les dépendances internes : `subtitles → transcription → prepare`, `culture → transcription + sound_analysis → prepare` (Sens lit la transcription et les observations de scène), `foley → sound_analysis → prepare`. Aucune analyse n'est obligatoire : sans module, l'import extrait seulement l'audio (forme d'onde) et le projet prend le statut `importe`. Un module interne (`prepare`, `transcription`, `sound_analysis`) ne peut pas être demandé directement.

## Stockage

`core/db.py` ouvre `storage/asaru.db` (mode WAL, une connexion par opération, schéma versionné par `PRAGMA user_version`). Tables : `projects`, `points` (ordre conservé), `decisions` (journal, jamais réécrit), `sounds`, puis (migration 2) `accounts`, `sessions`, `ledger` (grand livre en ajout seul), `licences` (une par projet et par son, `UNIQUE`), `purchases` et `withdrawals` (achats et retraits simulés). `Database.connect(immediate=True)` ouvre une transaction `BEGIN IMMEDIATE` : toute écriture qui vérifie un solde puis écrit passe par elle. Chaque ligne garde le modèle Pydantic complet en JSON. `ProjectRepository` (`core/storage.py`) garde la même interface qu'avant ; les anciens dossiers avec `project.json` sont ignorés.

```
storage/asaru.db          # comptes, sessions, grand livre, licences ; projet (modules, jobs, fournisseurs, statut), points, décisions, sons
storage/library/<id>/     # fichier audio d'un son publié par son créateur
storage/library/apercus/  # aperçus marqués, générés à la demande (cache)
storage/projects/<id>/    # apps/api/storage, ignoré par git
  video.mp4           # copie de la vidéo source
  audio.wav           # mono 16 kHz
  keyframes/          # une image toutes les 8 s au plus, plus les coupures de plan
  transcript.json     # segments darija horodatés (+ confiance)
  subtitles_fr.json   # lignes de sous-titres darija + français
  sound_events.json   # événements sonores (vision + YAMNet + LLM ; figés en mode simulé)
  cache/              # réponses API par hash d'entrée
  export/             # le kit
```

## Adaptateurs de fournisseurs

| Rôle | Choix (`config/settings.yaml`) | Notes |
|---|---|---|
| `asr` | `faster_whisper` (réglage actuel : modèle tunisien local) · `groq` · `vosk_linto` (bouchon) · `fake` | Segments horodatés ; scores `avg_logprob` et `no_speech_prob` pour écarter ou signaler un segment douteux ; carte NVIDIA ou processeur (`core/gpu.py`) |
| `llm` | `groq` · `ollama` · `fake` | Endpoint compatible OpenAI, `response_format: json_object` |
| `vision` | `groq` · `ollama` | Images clés par lots (`distributed.vision_batch_size`, 3 par défaut, 3 au plus chez Groq), en cache |
| `audio` | `yamnet` (réglage actuel, ONNX local) · `ast` · `fake` | Classes AudioSet sur une courte fenêtre autour de chaque image clé |
| `concepts` | `siglip` (réglage actuel) · `off` | Concepts visuels repérés en local par SigLIP2 sur les images clés (`core/concepts.py`, seuils dans `data/vision/concepts.json`), **à côté** de la vision, jamais à sa place ; extra `vision-local`, sinon absent |
| `sound_search` | `semantic` (réglage actuel) · `keyword` | Recherche des sons pour un bruitage : par le sens (modèle de texte multilingue local, `core/text_embed.py`) ou par mots communs ; sans l'extra `vision-local` ou en mode simulé, par mots communs |

- Le JSON renvoyé est validé avec Pydantic. S'il est invalide, l'erreur est renvoyée au modèle et la demande est relancée **une fois**.
- Sur HTTP 429 ou 5xx : attente exponentielle (en respectant `Retry-After`), au plus 4 nouvelles tentatives.
- **Groq puis modèle local** (`core/fallback.py`, `fallback.provider: ollama`, réglage actuel) : un appel Groq du LLM ou de la vision n'attend pas sur une limite. Au premier 429 (limite par minute ou par jour), l'appel part aussitôt au modèle local du même rôle (`models.ollama`), et Groq est laissé tranquille pendant l'attente qu'il a annoncée (`Retry-After` ou ses en-têtes de remise à zéro) : jusque-là, le LLM et la vision passent directement au modèle local (même modèle Groq, donc même quota). Si le modèle local ne répond pas (Ollama éteint, modèle absent : vérifié en 3 s, retenu 60 s), l'appel attend Groq comme avant. Une réponse locale n'est jamais mise en cache sous le nom de Groq ; le passeport cite les deux modèles. `fallback.provider: off` = l'ancien comportement.
- Les noms de modèles se trouvent **uniquement** dans la configuration.
- `privacy.cloud_allowed: false` fait lever `CloudNotAllowedError` aux adaptateurs Groq.
- **Calcul réparti** ([calcul-reparti.md](calcul-reparti.md)) : plusieurs PC Ollama (même modèle) se partagent les appels du LLM et de la vision. Tous les appels HTTP de ces deux rôles passent par `core/workers.py::post` : sans machine déclarée, l'adresse unique comme avant ; avec des machines (`ASARU_OLLAMA_URLS` ou `distributed.workers`), une file commune au serveur, une requête à la fois par machine, une machine en panne sautée. Les lots d'images, les lots de sous-titres et les deux appels de la culture partent en même temps (`core/parallel.py`) ; les modules tournent toujours l'un après l'autre.

## Validation et points liés

`validation/links.py` contient :

- `decide()` : approuver, réécrire ou rejeter. Une réécriture garde la proposition de l'IA dans `proposition_ia` et passe `nature` à `humain`. Avec la bibliothèque, placer un son retiré lève `SoundWithdrawnError` (HTTP 409), sauf s'il était déjà placé sur ce point.
- `sound_note()` : la note culturelle fournie avec un son (d'abord la note de la fiche, `note_source: fiche_du_son`, sinon l'entrée du glossaire désignée par `glossary_ref`), ou rien. Seul endroit qui dit d'où vient cette note.
- `sync_sound_notes()`, idempotente, appelée après chaque décision : un `son` placé (approuvé ou réécrit) dont le son choisi a une note reçoit un point `sens` lié (`source_module: regle_de_lien`, `proposal.sound_id`), qui reste `a_valider`. Un son rejeté perd sa note, un son remplacé perd celle de l'ancien son, quelle que soit la décision prise sur la note. Une note rejetée n'est pas reproposée tant que le même son reste placé. Les IDs déjà présents dans le journal des décisions ne sont jamais réutilisés.
- `set_sme()` : coche ou décoche le SME d'un son placé (`sme_actif`), sans changer le statut du point.
- `approve_all()` : preuve uniquement. Elle boucle jusqu'à ce qu'aucune nouvelle note ne soit ajoutée et laisse à valider les sons retirés.

## Comptes (`asaru/accounts/`)

- `passwords.py` : `hash_password()` / `verify_password()` (scrypt de la bibliothèque standard, sel propre à chaque mot de passe, comparaison à temps constant).
- `store.py` : `AccountStore.register()` crée le compte et accorde le pack offert à l'inscription dans la même transaction ; le pseudonyme est unique sans tenir compte de la casse ni des accents (NFC + `casefold`, vérifié dans le code car `COLLATE NOCASE` ne plie que l'ASCII). `open_session()` renvoie un jeton aléatoire dont seule l'empreinte SHA-256 est stockée.
- Session : cookie `asaru_session` (`HttpOnly`, `SameSite=Lax`, `Secure` réglable). `api/deps.py` : `current_account` protège toutes les routes sauf `/api/system` et les trois routes d'authentification. CORS avec cookies : `ASARU_CORS_ORIGINS` ne peut pas contenir `*`.
- Propriété : `load_project()` répond 404 pour le projet d'un autre compte (ou sans propriétaire). Retirer un son, retirer le consentement, changer le prix et télécharger le fichier propre sont réservés au créateur (403).

## Crédits (`asaru/billing/`)

Deux soldes par compte, calculés comme la somme des écritures du grand livre (`ledger`, jamais modifié) : les **crédits** (offerts, achetés, dépensés) et les **gains** (reçus des licences vendues, seulement retirables).

- `pricing.py` : `analysis_cost()` (minutes entamées × tarifs des analyses sélectionnables présentes) et `sound_price()` (prix du créateur + commission, arrondi au crédit supérieur, taux réduit tant que le créateur consent à l'entraînement, un son gratuit reste gratuit). Seul endroit à changer quand la formule définitive sera fixée ; tous les montants viennent de `config/settings.yaml` (section `billing`, valeurs provisoires).
- `ledger.py` : `debit()` refuse un solde négatif et exige une transaction immédiate ; `purchase_pack()` et `withdraw_gains()` sont **simulés** ; `refund_analysis()` rembourse une seule fois (`refunds` est unique).
- Analyse : le coût est affiché avant l'envoi (`GET /api/billing/devis-analyse`), débité au lancement (409 si le coût accepté n'est plus le bon, 402 si le solde manque), remboursé si l'analyse échoue, y compris au démarrage du serveur pour toute analyse restée débitée.
- `export.py` : `quote_export()` (frais au premier export seulement, sons pas encore licenciés dans le projet ; un son du créateur ou de l'équipe coûte 0), `charge_export()` (licences, débit du cinéaste, gains des créateurs avec rétention, dans une seule transaction).

## Bibliothèque sonore (`asaru/library/`)

- `store.py` : `SoundStore` (table `sounds`) ; `sound_store(settings)` importe `data/library/records.yaml` une fois par processus (`origine: equipe` ; un son de l'équipe disparu du YAML passe `retire`, jamais supprimé ; un identifiant déjà pris par un créateur n'est pas écrasé).
- `publish.py` : `publish_sound()` vérifie la fiche (SME entre crochets et ≤ 42 caractères, garanties requises, note courte ≤ 80), puis le fichier (WAV, MP3, FLAC, OGG, M4A, `library.max_upload_mb`, flux audio selon ffprobe) ; l'identifiant vient du titre. `withdraw_sound()` et `withdraw_consent()` sont définitifs et réservés aux sons de créateurs. Toutes les écritures passent par `library_lock`.
- `preview.py` : `tagged_preview()` mélange un bip audible au son (ffmpeg, mis en cache sous `storage/library/apercus/`, écriture atomique). `GET /api/library/{id}/audio` ne sert que cet aperçu ; le fichier propre sort par `/fichier` (créateur) et par l'export.
- `note.py` : `suggest_note()` cherche d'abord dans le glossaire (sans appel au modèle), sinon demande au LLM (tâche `sound_note`, cache disque) ; rien n'est enregistré.
- `modules/foley/library.py` : `load_library()` lit la base (retirés compris, pour l'export) ; `searchable()` ne garde que les sons publiés pour la recherche ; `sound_path()` résout le fichier selon l'origine.

## Export

| Étape | Comportement |
|---|---|
| Mixage | Tous les sons placés, qu'ils viennent de l'IA ou d'un ajout manuel (plus de condition sur `foley`). Pour chaque son : `atrim` à la durée du point, fondu de sortie, gain, `adelay`. Puis `amix` avec `normalize=0` et `duration=first`, pour que la piste d'origine garde son niveau. |
| Sous-titres | quatre jeux, chacun en `.srt`, `.vtt` et `.ttml` : `fr`, `sme`, `fr_contexte` et `sme_contexte` (dialogue + SME + notes, seulement si un son et une note sont placés) ; détail ci-dessous. Avant : `fr.srt` et `fr.vtt` ; `sme.srt` (dialogue + SME de chaque son réellement mixé dont `sme_actif` est vrai ; absent si aucun) ; `fr_contexte.srt`. Dans ce dernier, chaque note `<i>ℹ …</i>` est écrite **dans le même sous-titre que sa réplique** (mêmes minutes de début et de fin), car les cues qui se chevauchent ne sont pas portables en SRT ni dans le MP4 ; au plus deux notes par réplique. Dans `fr_contexte.vtt`, la note est une cue à part, simultanée, positionnée en haut à gauche (`line:0 position:2% align:start`). `fr_contexte.ttml` (et `sme.ttml`, avec le SME juste au-dessus du dialogue) est le fichier de référence au format **IMSC1.1 (profil texte de TTML)**, le format d'échange de l'industrie : régions et tailles dans le fichier, dialogue en bas, notes petites en haut à gauche (`export/ttml.py`, bibliothèque standard seule). Le XML est vérifié (bien formé, régions et styles référencés) par les tests, **pas validé contre un processeur IMSC de référence**. Dans la copie `_incruste.mp4`, la note est dessinée petite en haut à gauche, comme dans l'éditeur. |
| MP4 | `-c:v copy` (jamais de ré-encodage). Pistes `mov_text` titrées « Français », « SME », « Français + contexte », langue `fre`. |
| Passeport | `passport.json` et `passport.html` (Jinja2) : modules, IA ou humain, modèles, mode cloud, local ou simulé, sons avec leur identifiant de licence (jamais leur prix), pseudonyme du cinéaste, glossaire, temps mesurés, avertissements. S'y ajoutent `qui_a_fait_quoi` (par élément, avec un indicateur `ia`), `statut` (`valide`), `energie` (grammes de CO₂e par module et au total, export compris, à partir des Wh GPU mesurés par `nvidia-smi` et du facteur 560 gCO₂e/kWh ; chaque valeur porte `mesure_locale_partielle`, `profil_cloud` ou `non_mesure`, voir `docs/energy-and-credit-accounting.md`), `public` (identifiant, lien et date de publication ; QR code en SVG inline, `export/qr.py`) et `empreinte`. Plus de statut de consentement à l'entraînement. |
| Empreinte | `export/fingerprint.py` : SHA-256 de chaque fichier du kit **sauf `passport.*`**, puis SHA-256 de la liste triée `nom:hash` (une ligne par fichier). Calculée dans `build_kit` avant l'écriture du passeport. |

**Ordre d'un export payant** (`POST /api/projects/{id}/export`, sous le verrou du projet) : devis recalculé (409 s'il diffère du total accepté, 402 si le solde manque) → kit construit dans `export.tmp/` → `export/` mis de côté (`export.old`) → transaction immédiate qui revérifie le devis puis écrit licences, débit et gains → `export.tmp/` devient `export/`. Rien n'est débité si ffmpeg ou une opération sur les fichiers échoue avant la transaction, et le kit payé n'est jamais supprimé après elle ; un nouvel export, alors gratuit, le reconstruit. Les sons mixés et les sons facturés suivent la même règle (`billing.export.placed_sounds`).

**Registre public** (`asaru/registry/store.py`, table `registre`, migrations 4 et 5). Chaque export crée son entrée, sans exception ; seule l'identité peut être scellée, pour une durée bornée. Avant le devis, la route d'export résout l'identifiant public et le scellement (`resolve_publication` : 422 pour un embargo envoyé après le premier export, un compte suspendu, un motif absent, une date passée ou des conditions non cochées). L'instantané public du passeport est écrit (`upsert_entry`) **dans la transaction immédiate qui débite l'export** : pas d'entrée sans export payé. Au ré-export, seuls `data`, `statut` et `mis_a_jour_le` changent (identifiant, date de publication et premier export sont fixes). Pas de clé étrangère : l'entrée survit à la suppression du projet. Le détail des lignes « Note culturelle » est remplacé par « — » dans l'instantané (il nommerait un mot du dialogue : les notes ne sont jamais publiques). L'état se juge à la lecture, sans planificateur : `publie_le` est le jour à partir duquel l'identité est publique, et `store.state_of` rend `scellee`, `revelee` ou `revoquee` (`store.today_utc()` est remplaçable dans les tests). Une entrée scellée est publique (liste et détail) mais sans titre, cinéaste ni sons, et ne se trouve pas par la recherche. Le silence révèle. Renouvellement, déclaration de non-sortie, levée anticipée : `registre_compte_routes.py` (par identifiant public et `owner_id` privé, donc aussi après suppression du projet). Un engagement salé (`store.commitment`) est publié scellé, le sel à la révélation. Signalements : `POST /api/registre/signalements` (public, sans effet seul), traitement par les comptes `is_admin` (`admin_routes.py`, `registry/reports.py`) ; `store.revoke` révèle, révoque et suspend l'embargo du compte en une transaction, sans toucher aux licences. Journal à ajout seul : `registre_evenements`.

## API (`asaru/api/`)

- `app.py` : `create_app(settings, executor)`. Au démarrage, `recover_interrupted()` marque en échec les analyses coupées par un arrêt du serveur, puis toute analyse en échec encore débitée est remboursée. CORS avec cookies, ouvert aux origines de `ASARU_CORS_ORIGINS` (jamais `*`).
- `public_routes.py` (système, inscription, connexion, déconnexion), `account_routes.py` (compte, packs, historique, gains, devis d'analyse) puis un routeur par domaine : `library_routes.py` (bibliothèque, licences achetées depuis l'éditeur), `project_routes.py` (import, analyses et leur progression, vidéo, forme d'onde, transcription), `subtitle_routes.py`, `point_routes.py` (décisions, sons et notes ajoutés à la main, horaires, SME, tout accepter) et `export_routes.py` (devis, kit payé, fichiers, passeport), qui partagent `project_access.py` (charger un projet ou un son que le compte a le droit de voir) : toutes les routes sous `/api` (liste dans le README). Codes : 401 sans session, 402 crédits insuffisants, 403 action de créateur sur le son d'un autre, 404 projet d'un autre compte, 409 coût ou récapitulatif changé. Les erreurs ont toujours la forme `{"detail": "message en français"}`.
- `registre_routes.py` : `GET /api/registre?q=&page=` (20 par page, recherche insensible à la casse et aux accents sur le titre, le cinéaste et les créateurs de sons des seules entrées révélées), `GET /api/registre/{id}` et `POST /api/registre/signalements`, **sans session**. Les modèles de réponse (`RegistreScelleeOut`, `RegistreEntryOut`, `RegistreCard…`) refusent tout champ en trop (`extra="forbid"`) : ajouter un champ privé par erreur fait échouer au lieu de fuiter.
- `runner.py` : `AnalysisRunner`. L'import (`POST /api/projects`) crée le projet et copie la vidéo de façon synchrone, puis `analyse_project()` tourne dans un pool de deux threads. Un verrou par projet sérialise les écritures (décisions, SME, export, suppression).
- Progression : `analyse_project()` enregistre le projet en base après chaque module ; `GET /api/projects/{id}/events` le relit et envoie un événement SSE `project` à chaque changement, puis `done`. Le flux survit donc à un rechargement de la page.
- Mode simulé : `ASARU_FAKE=1` force les fournisseurs `fake` (réglage serveur, jamais choisi par l'interface).
- Toute décision après un export repasse le projet en `valide` : le kit est alors signalé comme périmé (`stale`). Un nouvel export vide d'abord le dossier `export/`.

## Interface (`apps/web/`)

- Next.js 16 (App Router), shadcn/ui sur Radix, Tailwind v4, TanStack Query. Tout le texte est en français.
- `lib/api.ts` : client typé (types alignés sur les modèles Pydantic) ; l'URL de l'API vient de `NEXT_PUBLIC_API_URL`.
- `lib/queries.ts` : requêtes et mutations ; `useProjectEvents` suit l'analyse en SSE et met à jour le cache. Le cookie de session part avec chaque appel (`credentials: "include"`, `withCredentials` pour le flux SSE) ; un 401 renvoie vers `/connexion?suite=…` (`components/providers.tsx`).
- Écrans : `/connexion` et `/inscription`, `/credits` (solde, packs, historique) et `/gains` (retrait simulé), `/projets` (liste), `/projets/nouveau` (import), `/projets/[id]` (analyse en direct, puis espace de travail), `/projets/[id]/kit` (récapitulatif d'export à confirmer, fichiers, passeport), `/sons` (bibliothèque, recherche, écoute), `/sons/publier` (publication), `/sons/[id]` (fiche, retraits). Pages **publiques**, hors de la coque connectée (groupe `app/(public)`, aucune route privée appelée) : `/registre` (recherche) et `/registre/[id]` (passeport public). La boîte d'export propose, au premier export, de sceller l'identité du film (motif, date de sortie prévue, conditions). `/projets` affiche un bandeau quand une échéance approche, la page du kit un panneau (lever, renouveler, déclarer), et `/admin/signalements` (comptes `is_admin`) le traitement des signalements.
- Page d'accueil publique `/` et `/profil` (pseudonyme, mot de passe). Le formulaire d'import ne coche aucune analyse : « Importer » seul ne coûte rien, et « Analyser » dans l'espace de travail ajoute des analyses plus tard.
- Espace de travail (`components/workspace/`) : lecteur avec couches (sous-titres, SME, notes acceptées), liste des propositions, panneau de décision, et une frise de montage écrite à la main (`components/workspace/timeline/`) : lignes Sous-titres, Son, Sens et Film (forme d'onde), zoom et défilement, déplacer et rogner chaque élément (aimantation, `Maj` l'inverse), ajouter un sous-titre, un son ou une note en traçant son intervalle, annuler et rétablir (`lib/edit-history.ts`). Les sons placés sont joués avec la vidéo par Web Audio (`lib/sound-mixer.ts`), planifiés comme le mixage de l'export. L'heure de lecture vit hors de l'état React (`useVideoClock`) et seuls les clips proches de l'écran sont montés, pour qu'un film de deux heures reste fluide. Les raccourcis pressent les boutons de décision visibles, donc clavier et souris font la même chose.
- Contrat avec l'API : `lib/openapi.json` (exporté par `scripts/export_openapi.py`) génère `lib/api-schema.ts` (`pnpm gen:api`), et `lib/api-contract.ts` fait échouer `pnpm typecheck` si un type de `lib/api.ts` n'a plus les champs du modèle de l'API.
- Thème : jetons de couleur dans `app/globals.css` (teal, encre, papier de la marque ; bleu pour Son, ocre pour Sens), clair et sombre, contrastes vérifiés AA.
