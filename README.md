# ASARU

> Projet hackathon **IA Éthique 360** — INSAT Tunis, avec l'OIF.
> Livrable : **prototype fonctionnel**, une application web (Next.js, `apps/web`) qui appelle une API (FastAPI, `apps/api`).

## Le problème en une phrase

Un film tunisien indépendant perd une partie de son sens à l'étranger (darija mal sous-titrée, références culturelles opaques, sons absents, public sourd ou malentendant oublié), et la cinéaste n'a ni le temps ni le budget pour repérer tout cela à la main.

## Ce que fait ASARU

ASARU lit la vidéo **une seule fois** et produit des **points de passage** : les moments qui risquent d'être perdus pour un public étranger. Il n'y en a que deux types :

| Type | Ce qui risque d'être perdu | Exemple de proposition |
|---|---|---|
| `sens` | une référence culturelle | « Ya3tik essaha » → note courte (≤ 80 caractères) et note longue |
| `son` | un son absent de la bande sonore | un enregistrement **réel** de la bibliothèque |

La langue et l'accès sont traités, mais **pas sous forme de points** :

- **Langue** : les sous-titres français de **tout** le clip sont générés en un seul traitement. ASARU ne signale pas les lignes douteuses : la relecture revient à l'utilisateur.
- **Accès** : chaque son de la bibliothèque porte **obligatoirement** son sous-titre SME (`sme_fr`). Placer un son ajoute son SME à la couche accessibilité ; l'utilisateur peut le décocher dans l'espace de travail.

Pour chaque point, l'IA **propose** et l'utilisateur **décide** (approuver, réécrire, rejeter). Il n'y a pas de rôles : la même personne tranche tout. ASARU exporte ensuite un **kit** : la vidéo (flux vidéo jamais ré-encodé, sons ajoutés éventuels), des pistes de sous-titres et un **passeport éthique**.

**Note culturelle jointe au son.** Un son de la bibliothèque peut être fourni avec une note culturelle, comme il est fourni avec son SME ; la plupart n'en ont pas. Pour un son publié par son créateur, c'est la note qu'il a décidée à la publication ; pour un son de l'équipe, l'entrée du glossaire désignée par `glossary_ref` sur la fiche du son. Placer un son qui en a une ajoute la note sous forme de point `sens` lié, à décider : l'utilisateur peut la rejeter et garder le son. La note suit le son : si le son est rejeté ou remplacé par un autre, sa note est retirée du projet, même si elle avait été acceptée.

**Bibliothèque ouverte aux créateurs de sons.** Tout utilisateur peut publier un enregistrement réel depuis l'écran « Publier un son ». La fiche exige un titre, une description, des mots-clés, le lieu, un pseudonyme, le **SME** (entre crochets, une ligne de 42 caractères au plus), la présence ou non de voix reconnaissables, une réponse sur le **consentement à l'entraînement** et les **garanties** du créateur (l'enregistrement lui appartient, les voix reconnaissables ont consenti, aucune musique d'un tiers). L'IA peut proposer une note culturelle (d'abord à partir du glossaire, sinon par le LLM, marquée « hors glossaire, à vérifier ») : le créateur l'approuve, la réécrit ou l'écarte avant d'envoyer. Le son est publié aussitôt, sans modération. Le créateur fixe un prix en crédits (0 = gratuit) et peut le changer. Avant l'achat, on n'entend qu'un aperçu marqué d'un bip audible ; placer un son payant et exporter achète une licence par projet, perpétuelle et non exclusive, et le créateur reçoit ses gains. Il peut ensuite retirer le son (il n'est plus proposé, les projets qui l'ont déjà placé le gardent) ou retirer son consentement (définitif ; Asaru n'entraîne aucun modèle aujourd'hui).

**La créatrice choisit ses modules** : `subtitles`, `culture`, `foley`. Les dépendances sont résolues automatiquement et affichées. Sens s'appuie aussi sur l'analyse des images et du son : l'ajouter lance cette analyse. Sans Bruitage, aucun son n'est proposé ni mixé et la vidéo exportée garde sa bande sonore d'origine.

## Schéma du pipeline

```mermaid
flowchart LR
    V[vidéo] --> P[prepare<br/>WAV mono 16 kHz + images clés]
    P --> T[transcription<br/>modèle tunisien local]
    T --> S[subtitles<br/>correction + découpage + français]
    T --> C[culture<br/>glossaire + LLM]
    P --> SA["sound_analysis<br/>vision + concepts SigLIP2 + YAMNet (AudioSet)"]
    SA --> C
    SA --> F["foley<br/>recherche sémantique dans la bibliothèque"]
    C --> SE((sens))
    F --> SO((son))
    SE & SO --> H{décision humaine}
    H -- son placé avec note jointe --> S2((sens lié))
    S2 --> H
    H --> E[export<br/>MP4 + SRT/VTT + passeport]
    S -. sous-titres de tout le clip .-> E
    SO -. SME de la fiche du son .-> E
```

Les modules sélectionnables sont `subtitles`, `culture` et `foley`. `prepare`, `transcription` et `sound_analysis` sont ajoutés quand un module en a besoin (sans frais : seuls les modules choisis sont facturés). `subtitles` et `culture` partagent la transcription ; `culture` lit la transcription (darija), jamais les sous-titres, et s'appuie aussi sur les observations de scène de `sound_analysis` pour étayer ses notes. Sous-titres + Sens lance donc l'analyse de scène, mais jamais `foley` : aucun son n'est proposé.

| Module | Requiert |
|---|---|
| `subtitles` | `transcription` → `prepare` |
| `culture` | `transcription` + `sound_analysis` → `prepare` |
| `foley` | `sound_analysis` → `prepare` |

## Réel ou simulé dans ce livrable

| Partie | Statut |
|---|---|
| Orchestrateur, choix des modules, résolution des dépendances | **réel** |
| Préparation média (ffmpeg : WAV mono 16 kHz, images clés) | **réel** |
| Transcription (modèle tunisien local `faster_whisper` par défaut, Groq Whisper en repli ; horodatage par segment, découpage > 24 Mo) | **réel** |
| Correction, découpage en sous-titres (2 × 42 caractères, 1–6 s), traduction française (LLM) | **réel** |
| Culture : correspondance floue avec le glossaire (rapidfuzz) + notes LLM | **réel**, glossaire de 5 850 entrées **en brouillon** (967 cherchées dans les répliques) |
| Analyse sonore, propositions de bruitage | **réel hors mode simulé (`ASARU_FAKE=1`)** : descriptions de plans par vision, concepts visuels repérés en local par SigLIP2 (mosquée, souk, porte traditionnelle…), labels AudioSet locaux sur la piste originale, fusion prudente par intervalle, puis sons de la bibliothèque cherchés par le sens (modèle de texte multilingue local) |
| SME | **réel** : une proposition IA produit un brouillon court, éditable, seulement pour un bruitage absent ; le SME de la fiche du son est ajouté à l'export et reste décochable |
| Validation et points liés | **réel** |
| Export : mixage, SRT/VTT, MP4 avec sous-titres activables, passeport | **réel** |
| Fichiers audio de la bibliothèque | **réels** : 11 enregistrements, dont 3 de l'équipe (marchés, rue, adhan ; auteur et licence à compléter) et 8 CC0 de Freesound (auteur et lien dans `records.yaml`), voir `apps/api/data/library/sounds/README.md` |
| Publication de sons par leurs créateurs (fiche, SME, garanties, consentement, note proposée, retraits, prix, écoute) | **réel** ; sans modération |
| Comptes (e-mail, mot de passe, session par cookie), propriété des projets et des sons | **réel** ; ni vérification d'e-mail, ni mot de passe oublié |
| Crédits : solde, grand livre, coût de l'analyse (débit, remboursement si elle échoue), frais d'export, prix des sons avec commission, licences par projet, gains des créateurs | **réel** ; **tous les montants sont provisoires** (`config/settings.yaml`, section `billing`) |
| Achat d'un pack de crédits et retrait des gains | **simulés** : aucun paiement ni virement réel, l'interface et le grand livre le disent |
| Aperçus des sons avec marque sonore audible, fichier propre réservé au créateur et à l'export | **réel** |
| Stockage (projets, points, décisions, sons) | **réel** : SQLite local (`storage/asaru.db`) ; médias et artefacts en fichiers |

Le réglage serveur `ASARU_FAKE=1` remplace l'ASR et le LLM par des réponses figées : il sert aux tests et à une démonstration hors ligne. L'interface affiche alors « Mode simulé » et le passeport l'indique.

## Organisation du dépôt

```
apps/api/              API FastAPI + pipeline Python (paquet asaru/, config/, data/, tests/, scripts/, notebooks/)
apps/api/validation/   jeux d'évaluation des modèles (LinTO, images tunisiennes), mesures et sélection
apps/web/              interface Next.js (App Router, shadcn/ui, Tailwind, TanStack Query)
docs/                  architecture, éthique, données, énergie, modules IA ; docs/archive/ : anciens plans et specs
.claude/               CLAUDE.md, document de référence de l'équipe et skills (versionnés, figés par skills-lock.json)
```

## Lancer le projet

Prérequis : Python 3.11 ou plus, [uv](https://docs.astral.sh/uv/), ffmpeg (avec ffprobe) et Node.js 20 ou plus avec pnpm. Les dépendances Python sont figées par `apps/api/uv.lock` et installées dans `apps/api/.venv`.

**1. Installer** (une fois) :

```bash
make setup                                   # mode simulé et tests
make setup EXTRAS="dev local-asr gpu yamnet vision-local" # + modèles locaux (voir plus bas)
```

Sans `make` (Windows, PowerShell) :

```powershell
cd apps/api; uv sync --extra dev; copy .env.example .env
cd ../web; pnpm install
```

Sous Linux ou macOS : `cp` à la place de `copy`. **Attention :** `uv sync` retire les extras qu'on ne lui demande pas. Passez-les toujours tous ensemble, par exemple `uv sync --extra dev --extra local-asr --extra gpu --extra yamnet --extra vision-local`.

**2. Lancer** (deux terminaux) :

```bash
make demo       # API sur http://localhost:8000, mode simulé : aucune clé, aucun modèle
make web        # interface sur http://localhost:3000
```

Sans `make` : `cd apps/api` puis `ASARU_FAKE=1 .venv/Scripts/python -m uvicorn asaru.api.main:app --port 8000` (PowerShell : `$env:ASARU_FAKE=1` avant la commande), et `cd apps/web` puis `pnpm dev`.

Ouvrez http://localhost:3000, créez un compte (aucune vérification d'e-mail), puis **Nouveau projet**. `make test-video` crée un clip de test de 30 s (`apps/api/samples/test30s.mp4`). Le mode simulé répond avec des analyses figées ; l'interface affiche « Mode simulé ».

**Vrais modèles (facultatif).** `make api` à la place de `make demo`, après avoir préparé ce que l'analyse réelle demande (réglages dans `apps/api/config/settings.yaml`, section `providers`) :

| Pour | Il faut | Comment |
|---|---|---|
| Sous-titres, notes culturelles, bruitages (LLM et vision) | une clé Groq | `GROQ_API_KEY` dans `apps/api/.env` |
| Transcription locale (réglage actuel) | le paquet, le dossier du modèle tunisien et, pour une carte NVIDIA, les bibliothèques CUDA | deux commandes depuis `apps/api`, voir « Transcription locale » ci-dessous. Sans cela : `asr: groq` dans `settings.yaml` |
| Reconnaissance audio (bruitages et notes culturelles) | YAMNet ONNX local, léger, 521 classes AudioSet | l'extra `yamnet`, puis télécharger les deux fichiers ci-dessous dans `apps/api/models/yamnet/` |
| Concepts visuels et recherche des sons par le sens | SigLIP2 et un modèle de texte multilingue (E5), locaux, sur le processeur | l'extra `vision-local`, puis `python scripts/fetch_vision_models.py` (≈ 2 Go, une fois). Sans lui, l'analyse continue sans concepts et cherche les sons par mots communs |

Toutes les commandes se lancent **depuis `apps/api`**. Pour tout installer d'un coup (carte NVIDIA comprise) : `uv sync --extra dev --extra local-asr --extra gpu --extra yamnet --extra vision-local` ; sans carte NVIDIA, retirez `--extra gpu`.

**Concepts visuels et recherche des sons (SigLIP2, E5).** Après le `uv sync` ci-dessus, depuis `apps/api` : `.venv\Scripts\python scripts/fetch_vision_models.py` télécharge les deux modèles nommés dans `settings.yaml` (`models.siglip`, `models.text_embedding`) dans le cache Hugging Face, en affichant l'avancement. Ils tournent sur le processeur du PC principal (la carte reste à Whisper et Ollama) : environ 15 s de chargement à la première analyse, puis environ 0,2 s par image clé.

**Reconnaissance audio YAMNet (réglage actuel).** Après le `uv sync` ci-dessus, depuis `apps/api` :

```powershell
New-Item -ItemType Directory -Force models\yamnet
curl.exe -L --fail --output models\yamnet\yamnet.onnx https://huggingface.co/niobures/YAMNet/resolve/main/yamnetonnx/yamnet.onnx
curl.exe -L --fail --output models\yamnet\yamnet_class_map.csv https://huggingface.co/niobures/YAMNet/resolve/main/yamnetonnx/yamnet_class_map.csv
```

Les poids (16 Mo) restent locaux et sont ignorés par Git. La conversion ONNX provient de [`niobures/YAMNet`](https://huggingface.co/niobures/YAMNet/tree/main/yamnetonnx) ; SHA-256 attendu : `04e27fca08e7a3aea2630d1a63a51e6b437c803e0ff6e26399f80870ac251dda`. YAMNet est un filtre rapide AudioSet ; ses labels généraux doivent être confrontés à l'image et restent une preuve insuffisante à eux seuls pour proposer un son culturel.

**Transcription locale (modèle tunisien).** Depuis `apps/api` (sous Linux, `.venv/bin/hf`) :

```powershell
uv sync --extra dev --extra local-asr --extra gpu --extra yamnet --extra vision-local
.venv\Scripts\hf download montachouig/whisperX-tunisian --local-dir "Tunisian asr model"
```

La première commande installe le moteur local et les bibliothèques CUDA 12 (≈ 1,2 Go) ; la seconde télécharge le modèle (3,1 Go, non versionné) dans `apps/api/Tunisian asr model/`. **Sans carte NVIDIA**, retirez `--extra gpu`. Rien d'autre à régler :

- **Carte ou processeur** : par défaut (`device: auto`), la carte NVIDIA est prise si elle sert vraiment (carte détectée et bibliothèques CUDA chargeables), sinon le processeur, en `int8`. Si la carte échoue en cours de route (mémoire pleine par exemple), l'analyse reprend sur le processeur. Le journal de l'API dit lequel est utilisé (« Transcription locale sur la carte NVIDIA (float16) »).
- **Précision et mémoire** : par défaut `compute_type: float16`, le plus précis, pour une carte de 6 Go ou plus. Avec une carte de **4 Go**, ajoutez `ASARU_ASR_COMPUTE_TYPE=int8_float16` dans `apps/api/.env` : plus léger et plus rapide (mesuré sur une carte de 4 Go : 14 s contre 34 s pour le `float16`, sur 10 s d'audio de bruit, chargement du modèle compris ; pas encore comparé sur de la parole réelle). `ASARU_ASR_DEVICE=cpu` dans le même fichier force le processeur. Ces deux variables ne changent que votre machine ; les valeurs communes restent dans `config/settings.yaml`.
- Si l'analyse échoue avec « expected an input with shape (1, 128, 3000), but got (1, 80, 3000) », il manque `preprocessor_config.json` dans `Tunisian asr model/` : le modèle large-v3 attend 128 bandes mel, et sans ce fichier le moteur en suppose 80.
- Le chargement des bibliothèques CUDA (`core/gpu.py`) est vérifié sous Windows ; le préchargement prévu pour Linux n'a pas été testé.

**Groq puis modèle local.** Quand Groq demande d'attendre (limite par minute ou par jour), le LLM et la vision passent aussitôt au modèle local d'Ollama, sans attendre, jusqu'à la fin de l'attente annoncée (`fallback.provider: ollama` dans `settings.yaml`, réglage actuel ; `off` pour attendre Groq). Il faut [Ollama](https://ollama.com) et le modèle : `ollama pull qwen3-vl:4b-instruct` (3,3 Go, un seul modèle pour les deux rôles). Sans eux, ASARU attend Groq comme avant.

Avec `privacy.cloud_allowed: false`, les fournisseurs cloud refusent de s'exécuter et l'expliquent.

**Plusieurs PC (calcul réparti).** Les PC de l'équipe peuvent se partager les appels d'Ollama (LLM et vision) : une ligne `ASARU_OLLAMA_URLS` dans `apps/api/.env`, puis `scripts/check_workers.py` pour vérifier les machines et `scripts/bench_distributed.py` pour mesurer. Préparation des PC, sécurité et test : [docs/calcul-reparti.md](docs/calcul-reparti.md).

### Lancer avec Docker

Sans rien installer d'autre que Docker, depuis la racine du dépôt :

```bash
ASARU_FAKE=1 docker compose up --build    # mode simulé : aucune clé, aucun modèle
docker compose up --build                 # vrais modèles (apps/api/.env, voir ci-dessous)
```

L'interface répond sur http://localhost:3000 et l'API sur http://localhost:8000. La base et les projets restent sur la machine, dans `apps/api/storage`. Pour les vrais modèles, préparez comme plus haut `apps/api/.env`, le dossier `apps/api/Tunisian asr model` et les deux fichiers de `apps/api/models/yamnet` : ils sont montés dans le conteneur, jamais copiés dans l'image. Les extras installés se choisissent au build (`ASARU_EXTRAS="local-asr yamnet vision-local" docker compose build api` ; `vision-local` rend l'image bien plus grosse). Le conteneur tourne sur le processeur : la carte NVIDIA demanderait le NVIDIA Container Toolkit, non configuré ici. Le modèle local de relais : l'Ollama de la machine hôte, ou celui du conteneur avec `docker compose --profile ollama up` (`ASARU_OLLAMA_URLS=ollama=ollama`).

**Derrière un proxy (HTTPS, nom de domaine).** L'API limite les tentatives de connexion et les inscriptions par adresse IP : derrière un proxy, elle doit recevoir l'adresse du vrai client (`uvicorn … --proxy-headers --forwarded-allow-ips <adresse du proxy>`), sinon tous les visiteurs partagent celle du proxy. Passez aussi `auth.cookie_secure` à `true` dans `settings.yaml`.

## L'API

La documentation interactive est servie sur http://localhost:8000/docs.

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/api/system` | mode simulé, cloud, fournisseurs, analyses disponibles et leurs dépendances, taux de commission (public, sans session) |
| `POST` | `/api/auth/inscription`, `/api/auth/connexion`, `/api/auth/deconnexion` | créer un compte (le pack Hobbyist est offert une fois) ; ouvrir ou fermer la session (cookie `asaru_session`) |
| `GET` | `/api/auth/moi` | compte connecté et soldes (crédits, gains disponibles, gains en attente) |
| `PUT` | `/api/compte/profil`, `/api/compte/mot-de-passe` | changer le pseudonyme (réécrit l'auteur des sons publiés) ; changer le mot de passe (mot de passe actuel exigé, ferme les autres sessions) |
| `GET`, `POST` | `/api/packs`, `/api/packs/{id}/achat` | packs de crédits ; achat **simulé** |
| `GET` | `/api/compte/historique`, `/api/compte/gains` | grand livre du compte ; gains, seuil, taux, ventes et retraits |
| `POST` | `/api/compte/gains/retrait` | retrait des gains, **simulé** (aucun virement) |
| `GET` | `/api/billing/devis-analyse` | coût d'une analyse avant l'envoi du clip |
| `GET`, `POST` | `/api/library` | lister les sons (retirés compris, avec présence du fichier audio) ; publier (multipart : `audio`, fiche, `prix`, `tags` et `garanties` répétés, `note` en JSON) |
| `POST` | `/api/library/note-suggestion` | proposer une note culturelle pour un son en cours de publication (rien n'est enregistré) |
| `GET` | `/api/library/{id}`, `/api/library/{id}/audio` | fiche d'un son ; aperçu **avec marque sonore** toutes les 2 s (lecture avec `Range`) ; avec `?projet=<id>`, le son propre si le projet en détient la licence |
| `GET`, `PUT` | `/api/library/{id}/fichier`, `/api/library/{id}/prix` | fichier propre, **réservé au créateur** ; modifier le prix (créateur) |
| `POST` | `/api/library/{id}/retirer`, `/api/library/{id}/retirer-consentement` | retirer le son ; retirer le consentement à l'entraînement (définitifs, créateur) |
| `GET`, `POST` | `/api/projects/{id}/licences`, `/api/projects/{id}/sons/{sound_id}/licence` | sons dont le projet détient la licence ; acheter la licence d'un son depuis l'éditeur (l'export ne la refacture pas) |
| `POST` | `/api/projects/{id}/sons/suggestions` | classer les sons de la bibliothèque pour un moment (LLM ; aucune interface ne l'utilise encore) |
| `GET`, `POST` | `/api/projects` | lister les projets du compte ; importer (multipart : `video`, `modules`, `rights_declared`, `title`, `cout_accepte`), sans analyse ou avec, débitée |
| `GET`, `DELETE` | `/api/projects/{id}` | projet et statistiques ; supprimer |
| `GET` | `/api/projects/{id}/events` | progression de l'analyse en direct (SSE) |
| `POST` | `/api/projects/{id}/analyse` | relancer une analyse en échec, ou ajouter des analyses (`modules`) à un projet qui a déjà du travail ; débité (`cout_accepte`), remboursé en cas d'échec |
| `GET` | `/api/projects/{id}/video`, `/api/projects/{id}/waveform`, `/api/projects/{id}/transcript` | vidéo (lecture avec `Range`) ; forme d'onde du film (un octet par 1/20 s) ; transcription |
| `GET`, `POST` | `/api/projects/{id}/subtitles` | sous-titres ; ajouter une ligne (ou en remettre une supprimée, `restaurer`) |
| `PUT`, `DELETE` | `/api/projects/{id}/subtitles/{index}` | réécrire une ligne et/ou ses horaires ; la supprimer |
| `GET`, `POST` | `/api/projects/{id}/points` | propositions (points) ; ajouter un son à la main (créé déjà approuvé) |
| `POST` | `/api/projects/{id}/notes` | ajouter une note culturelle à la main (créée déjà approuvée) |
| `POST` | `/api/projects/{id}/points/{pid}/decision` | `approuve`, `reecrit` (avec `proposal`) ou `rejete` ; ajoute ou retire la note culturelle jointe au son (`created`, `removed`) |
| `PUT` | `/api/projects/{id}/points/{pid}/intervalle` | déplacer ou raccourcir un son ou une note |
| `DELETE` | `/api/projects/{id}/points/{pid}` | supprimer un son ou une note ajouté à la main |
| `PUT` | `/api/projects/{id}/points/{pid}/sme` | cocher ou décocher le SME d'un son, ou le réécrire pour ce projet |
| `POST` | `/api/projects/{id}/approve-all` | tout accepter (preuve technique, signalé dans le passeport) |
| `GET` | `/api/projects/{id}/export/devis` | récapitulatif avant export : frais, sons à licencier, total, solde |
| `GET`, `POST` | `/api/projects/{id}/export` | lire ; produire le kit et payer (`total_accepte`, 409 si un prix a changé, 402 si le solde ne suffit pas) |
| `GET` | `/api/projects/{id}/export/files/{nom}`, `/api/projects/{id}/export/zip`, `/api/projects/{id}/passport` | télécharger un fichier du kit ; **tous les fichiers du kit en un zip** ; passeport |
| `GET` | `/api/registre?q=&page=`, `/api/registre/{id}` | **public (sans session)** : chercher dans le registre des passeports ; lire une entrée (scellée, révélée ou révoquée ; 404 si inconnue) |
| `POST` | `/api/registre/signalements` | **public** : signaler qu'un film scellé est devenu public (sans effet seul) |
| `GET` | `/api/compte/registre` | ses entrées du registre et leurs échéances |
| `POST` | `/api/compte/registre/{id}/lever`, `/api/compte/registre/{id}/renouveler`, `/api/compte/registre/{id}/declarer`, `/api/compte/registre/{id}/date-prevue` | lever le scellement, le renouveler, déclarer « non rendu public », avancer la date prévue |
| `GET` | `/api/admin/signalements` | comptes `is_admin` (`scripts/make_admin.py`) : signalements et entrées scellées candidates |
| `POST` | `/api/admin/signalements/{id}/confirmer`, `/api/admin/signalements/{id}/classer` | confirmer (révèle, révoque, suspend l'embargo du compte) ou classer un signalement |

La liste est vérifiée par `tests/test_readme_routes.py` : une route ajoutée ou retirée sans mettre ce tableau à jour fait échouer les tests.

L'export accepte aussi `embargo` (`motif`, `date_prevue`, `conditions_acceptees` ; premier export seulement) : il scelle l'identité du film dans l'entrée du registre, qui existe dans tous les cas dès l'export. L'embargo est borné (12 mois, renouvelable par pas de 6 mois, 24 mois au plus ; réglages `registre.*`, provisoires) et le silence révèle l'identité.

Toutes les routes, sauf `/api/system`, les trois routes d'authentification et `/api/registre*`, demandent une session ; le projet d'un autre compte répond 404.

Le kit est écrit dans `apps/api/storage/projects/<id>/export/` :

- `<id>_asaru.mp4` : image non modifiée (flux copié), pistes « Français », « SME » (seulement si un son est placé), « Français + contexte », langue `fre` ; beaucoup de lecteurs (navigateurs, lecteur de Windows) n'affichent pas ces pistes
- `<id>_asaru_incruste.mp4` : copie de visionnage, sous-titres, SME et notes dessinés dans l'image (image ré-encodée, son copié), lisible dans tous les lecteurs
- Quatre jeux de sous-titres, **chacun en `.srt`, `.vtt` et `.ttml`** (IMSC1.1, non validé contre un processeur de référence) : `fr` (sous-titres), `sme` (sous-titres + SME des sons placés ; absent sans son placé), `fr_contexte` (sous-titres + notes culturelles ; chaque note dans le sous-titre de sa réplique en SRT, en cue à part petite en haut à gauche en VTT et TTML), `sme_contexte` (sous-titres + SME + notes ; seulement avec un son placé et une note acceptée). Le MP4 porte une piste douce par jeu.
- `notes.json`, `passport.json`, `passport.html`

## Exemple de sortie

Les extraits ci-dessous viennent d'une analyse en mode simulé sur une vidéo de test, avec tout accepté en bloc. Ce ne sont pas des résultats de modèles.

Extrait des points (`GET /api/projects/{id}/points`) : un son validé et le point `sens` qu'il a créé. Son SME (`[Youyous au loin]`) n'est pas un point : il vient de la fiche du son et rejoint la piste SME à l'export tant que `sme_actif` vaut `true`.

```json
{
  "id": "pp_009", "type": "son", "start": 4.0, "end": 5.0,
  "risk": "Son absent de la bande sonore (youyous au loin) : le public perd une partie de l'atmosphère de la scène.",
  "proposal": {"query": "youyous zgharit fete", "candidates": [{"library_id": "youyous", "score": 1.0}],
               "chosen": "youyous", "gain_db": -6.0, "label": "Youyous au loin", "sme_actif": true},
  "nature": "ia", "status": "approuve", "linked_to": ["pp_010"], "source_module": "foley"
}
{
  "id": "pp_010", "type": "sens",
  "proposal": {"glossary_id": "zgharit", "term": "zgharit",
               "note_short": "Youyous : cris de joie des femmes lors des fêtes et des mariages.",
               "in_glossary": true, "glossary_statut": "brouillon"},
  "linked_to": ["pp_009"], "source_module": "regle_de_lien"
}
```

Extrait de `passport.json` :

```json
{
  "modules": {
    "selectionnes": ["subtitles", "culture", "foley"],
    "executes": ["prepare", "transcription", "subtitles", "culture", "sound_analysis", "foley"],
    "ajoutes_automatiquement": [{"module": "transcription", "required_by": "subtitles"},
                                {"module": "prepare", "required_by": "transcription"},
                                {"module": "sound_analysis", "required_by": "foley"}]
  },
  "traitement": {
    "mode": "simulé (fournisseurs factices, aucun modèle appelé)",
    "cloud_autorise": true,
    "modeles": [{"role": "asr", "provider": "fake", "model": "simule", "cloud": false},
                {"role": "llm", "provider": "fake", "model": "simule", "cloud": false}],
    "temps_par_module_s": {"prepare": 0.142, "transcription": 0.031, "...": "..."}
  },
  "points": {"total": 10, "par_type": {"sens": 7, "son": 3}},
  "validation_complete_par_approve_all": true
}
```

Les temps sont mesurés, jamais estimés. Sur `samples/scene1.mp4` avec Groq : **[à mesurer]**.

`passport.html` présente les mêmes informations sous une forme lisible : modules, modèles, mode cloud ou local, nature (IA ou humain) et statut de chaque point, sons avec auteur et identifiant de licence (jamais leur prix), statut des entrées du glossaire, avertissements.

## Démarche éthique

Le détail se trouve dans [`docs/ethique.md`](docs/ethique.md).

- **Créateurs.** L'œuvre n'est jamais modifiée : le flux vidéo est copié tel quel, les sous-titres sont activables et les sons ajoutés sont des propositions. Chaque point est tranché par l'utilisateur. La réalisatrice choisit les modules et peut tout refuser.
- **Droits.** Les sons sont des enregistrements réels : CC0, de l'équipe, ou publiés par leur créateur qui en garantit la propriété, le consentement des voix reconnaissables et l'absence de musique d'un tiers, avec leur auteur, leur licence et leur source dans le passeport. Chaque son placé dans un film reçoit une licence par projet, perpétuelle et non exclusive, dont l'identifiant figure dans le passeport ; le créateur est rémunéré en gains à chaque licence vendue, hors commission d'Asaru, affichée dans le prix. ASARU ne synthétise **jamais** un son présenté comme réel. Le champ `voix_identifiables` est vérifié avant tout usage.
- **Données.** La vidéo reste dans `apps/api/storage/` en local. Le mode cloud se coupe avec `privacy.cloud_allowed` et le mode utilisé est inscrit dans le passeport. Les secrets restent dans `.env`. Le cache disque évite de renvoyer les données aux API.
- **Cultures et langues.** Le darija est traité comme une langue : transcription en écriture arabe, glossaire tunisien rédigé et **validé par des Tunisien·nes** (les entrées sont pour l'instant `brouillon`). Les notes hors glossaire sont marquées « hors glossaire, à vérifier ».
- **Transparence.** Chaque point indique s'il vient de l'IA ou d'un humain, qui l'a validé et par quel module il est passé. Le passeport liste les modèles, les fournisseurs et les temps de traitement. L'approbation en bloc y est signalée.
- **Planète.** Le travail est modulaire : on ne calcule que ce qui est demandé. Chaque réponse d'API est mise en cache et une relance ne rappelle pas l'API. Il n'y a ni GPU obligatoire ni infrastructure lourde (pas de Docker, de file de tâches ou de base vectorielle). Le pipeline enregistre les Wh GPU locaux par module et pour l'export quand `nvidia-smi` est disponible, et le passeport en déduit des grammes de CO₂e (facteur moyen de la Tunisie, 560 gCO₂e/kWh, inscrit dans le passeport) ; CPU, RAM et cloud ne sont pas mesurés, donc le chiffre est un minorant, étiqueté comme tel. La formule, l'incertitude et le lien avec les crédits sont documentés dans [`docs/energy-and-credit-accounting.md`](docs/energy-and-credit-accounting.md).

## Licence

Le code d'ASARU est publié sous licence **MIT** (fichier [LICENSE](LICENSE)), © 2026 L'équipe Asaru. Cette licence couvre le code seulement : les données gardent la leur, indiquée pour chaque élément (photos Wikimedia Commons dans `apps/api/validation/`, sons de la bibliothèque dans `apps/api/data/library/records.yaml`, modèles dans le tableau ci-dessous).

## Modèles et licences

Le détail se trouve dans [`docs/donnees.md`](docs/donnees.md).

| Rôle | Modèle | Fournisseur | Licence du modèle |
|---|---|---|---|
| ASR (réglage actuel) | `montachouig/whisperX-tunisian` via faster-whisper | local (carte NVIDIA ou processeur) | voir la fiche du modèle sur Hugging Face |
| ASR de repli | `whisper-large-v3-turbo` | Groq (cloud) | MIT (OpenAI Whisper) |
| LLM | `qwen/qwen3.8-27b` (configurable) | Groq (cloud) | voir les conditions du fournisseur |
| LLM et vision locaux (relais quand Groq demande d'attendre, ou `providers: ollama`) | `qwen3-vl:4b-instruct` (configurable) | Ollama | Apache 2.0 |
| Vision | `qwen/qwen3.8-27b` (configurable) ; `qwen3-vl:4b-instruct` en local | Groq ; Ollama | voir les conditions du fournisseur |
| Reconnaissance audio | `YAMNet` ONNX (réglage actuel) ; AST (`MIT/ast-finetuned-audioset`) en comparaison | local (ONNX Runtime ; PyTorch pour AST) | modèles AudioSet, 521 classes ; à valider sur les scènes tunisiennes |
| Concepts visuels (à côté de la vision) | `google/siglip2-base-patch16-224` | local (processeur) | Apache 2.0 |
| Recherche des sons par le sens | `intfloat/multilingual-e5-small` | local (processeur) | MIT |
| Glossaire | `apps/api/data/glossary/` (un fichier par thème, manifeste `index.yaml`) | équipe | rédigé par l'équipe, à valider |
| Sons de l'équipe | `apps/api/data/library/records.yaml` | Freesound (CC0) ou équipe | CC0 uniquement |
| Sons publiés | base SQLite + `apps/api/storage/library/` | leurs créateurs | licence par projet, perpétuelle et non exclusive, émise à l'export (identifiant dans le passeport) ; garanties du créateur |

## Limites connues

- Sur les 26 photos sources de la collection de validation, la vision (Qwen) et les concepts SigLIP2 réunis ont trouvé 77 % des concepts culturels présents avec une précision de 0,97 (Qwen seul : 56 %, précision 1,00). Les concepts SigLIP2 se limitent aux 18 de `apps/api/data/vision/concepts.json`. Détails : [docs/ai-modules/model-validation.md](docs/ai-modules/model-validation.md).
- La détection vision + audio est une aide prudente, pas une vérité : AudioSet reconnaît des classes générales et la vision ne doit pas déduire un lieu, une identité ou une pratique culturelle hors champ. Toute proposition et tout SME restent modifiables et soumis à la décision humaine.
- L'analyse réelle des images et du son (bruitages, et notes culturelles qui s'en servent) demande l'extra `yamnet` et ses deux fichiers (l'extra `audio-recognition` seulement pour comparer avec AST), et l'extra `vision-local` pour les concepts visuels et la recherche des sons par le sens ; la transcription locale demande `local-asr` et le dossier du modèle. Voir « Lancer le projet » ; le mode simulé n'a besoin de rien.
- Le glossaire (5 850 entrées) est en **brouillon** : aucune entrée n'est encore validée par un membre tunisien de l'équipe.
- WER mesuré sur 20 clips LinTO : 0,0403 pour le modèle tunisien local, contre environ 0,38 pour Groq Whisper (`apps/api/validation/`, `docs/ai-modules/model-validation.md`). Un recouvrement avec les données d'entraînement n'est pas exclu. Sur 1 h de phrases lues de derja.ninja (290 extraits, autres voix et autres enregistrements), le même modèle fait un WER de 0,30 et un CER de 0,094 : score optimiste (meilleure des deux lectures de chaque phrase), références non relues, beaucoup d'« erreurs » qui sont des variantes d'orthographe ; usage interne, droits non confirmés. Rien n'est mesuré sur des scènes de film : **[à mesurer]**.
- Les sous-titres se corrigent, se retiment, s'ajoutent et se suppriment dans l'éditeur, mais le bouton « marquer comme relus » n'existe pas encore : le passeport dit « aucune relecture enregistrée » ou compte les lignes modifiées.
- Les sons placés sont mixés dans la bande-son du MP4 exporté (au niveau d'origine), alors que le document de référence demande des pistes séparées. Le clip importé, lui, n'est jamais modifié.
- La marque sonore décourage l'usage gratuit des aperçus, mais n'empêche pas d'enregistrer l'écran. L'aperçu est le son seul : l'aperçu mixé avec la scène n'existe pas encore.
- **Aucun argent réel ne circule** : l'achat d'un pack de crédits et le retrait des gains sont simulés, et tous les montants (packs, coût de l'analyse, frais d'export, commission, taux de conversion, seuil et rétention des gains) sont **provisoires**. La « qualité » du clip n'entre pas encore dans le coût de l'analyse. Les points juridiques du document de référence (conversion en argent, rédaction de la licence) restent à vérifier.
- Comptes : pas de vérification d'e-mail, pas de mot de passe oublié, pas de limitation des tentatives de connexion. L'application de bureau et les postes multiples du pack Professional Studio n'existent pas : ce pack donne seulement plus de crédits.
- Les crédits n'expirent jamais et ne circulent pas entre comptes. Un film préparé pour un client appartient au compte qui l'a importé : la licence aussi.
- La recherche de sons est un simple recouvrement de mots-clés (titre, mots-clés, description).
- Supprimer un projet ne rembourse pas son analyse, et les licences déjà émises restent enregistrées.
- Les sons déjà présents dans le film ne reçoivent pas de SME (hors périmètre pour l'instant).
- La note de contexte n'est pas affichée si l'espace avant la réplique suivante est inférieur à 1 s, ni au-delà de deux notes par réplique. Elle est alors signalée dans `notes.json`.
- `vosk_linto` est un bouchon.
- `apps/api/data/library/sounds/street_tone.mp3` (enregistrement de l'équipe, 29 min) pèse 54 Mo dans l'historique Git : chaque clone le télécharge. Le réduire, le couper ou passer les sons à Git LFS reste une décision d'équipe.
- Les projets créés avant le passage à SQLite (dossiers avec `project.json`) ne se chargent plus. Ceux créés avant les comptes n'ont pas de propriétaire et personne ne les voit : après avoir récupéré cette version, supprimez `apps/api/storage/` (la base et les projets locaux) et repartez de zéro.

## Organisation du code

| Domaine | Périmètre | Fichiers principaux |
|---|---|---|
| Langue et contexte | transcription, sous-titres, culture, glossaire, WER | `apps/api/asaru/modules/{transcription,translation,culture}`, `apps/api/data/glossary/`, `apps/api/scripts/eval_asr.py`, notebooks 01–02 |
| Son et accessibilité | analyse sonore, bruitage, SME, bibliothèque, mixage | `apps/api/asaru/modules/{sound,foley}`, `apps/api/data/library/`, `apps/api/scripts/fetch_freesound.py`, `apps/api/asaru/export/mixdown.py`, notebooks 03–05 |
| Pipeline, API et export | contrats, pipeline, stockage, adaptateurs, validation, export, API, tests | `apps/api/asaru/{core,validation,export,api}/`, `apps/api/tests/`, notebook 06 |
| Interface | écrans, espace de travail, ligne de temps, kit | `apps/web/` |

## Prochaines étapes

1. Faire valider le glossaire par un membre tunisien de l'équipe (`valide_par`, `statut: valide`).
2. Compléter auteur et licence des 3 sons de l'équipe et vérifier les voix identifiables.
3. Mesurer le WER du modèle tunisien sur des scènes de film annotées en darija, tenues à l'écart de son entraînement, avec alternance français/darija (**[à mesurer]**). Sa latence sur carte NVIDIA est mesurée sur le banc derja.ninja (environ le temps réel sur une RTX 3050 6 Go), pas encore sur le banc LinTO.
4. Classer les sons de la bibliothèque par un modèle (CLAP) plutôt que par mots-clés.
5. Ajouter le bouton « marquer comme relus », l'aperçu mixé avec la scène, les sons en pistes séparées et un vrai prestataire de paiement ; fixer les montants définitifs (formule du coût de l'analyse, packs, commission).
6. Mesurer les temps et la consommation sur des films réels.

## Tests

```bash
make test       # pytest (apps/api) + vérification des types et tests unitaires (apps/web)
make lint       # ruff + eslint
```

Sans `make`, depuis `apps/api` : `uv run ruff check asaru scripts tests`, `uv run mypy` (types) et `uv run pytest -q --cov` (tests et couverture du code). La **CI** (`.github/workflows/ci.yml`) lance tout cela, et `pnpm typecheck`, `pnpm lint`, `pnpm test` et `pnpm build` côté interface, à chaque push et pull request sur `main`. Les hooks `pre-commit` (`.pre-commit-config.yaml`) en vérifient une partie avant chaque commit : voir [CONTRIBUTING.md](CONTRIBUTING.md).

**Contrat entre l'API et l'interface.** `apps/web/lib/openapi.json` est le schéma OpenAPI de l'API et `apps/web/lib/api-schema.ts` les types qui en sont générés. Après un changement de route ou de modèle d'API : `python scripts/export_openapi.py` (depuis `apps/api`), puis `pnpm gen:api` (depuis `apps/web`). `tests/test_openapi_contract.py` échoue tant que le schéma est périmé, et `pnpm typecheck` (`lib/api-contract.ts`) nomme chaque type écrit à la main dans `lib/api.ts` dont les champs ne correspondent plus au modèle de l'API.

Les tests Python tournent hors ligne et sans clé API. Ils couvrent :

- la résolution des dépendances ;
- la note culturelle jointe aux sons (ajoutée au placement, retirée avec le son) ;
- le format SRT/VTT et le non-chevauchement des notes de contexte ;
- l'adaptateur HTTP (429, nouvelles tentatives) ;
- le calcul réparti, avec de petits serveurs HTTP qui jouent les PC (lent, éteint, sans le modèle) : répartition, une requête à la fois par machine, bascule sur la suivante, ordre des résultats, et le même résultat d'analyse avec une ou trois machines ;
- le refus du cloud ;
- le pipeline complet sur une vidéo ffmpeg de 5 s, avec vérification par ffprobe des pistes et de la copie du flux vidéo ;
- l'API de bout en bout : import, déclaration de droits, progression SSE, décisions, SME, export, téléchargements, lecture avec `Range`, relance d'une analyse en échec, reprise après arrêt du serveur ;
- le stockage SQLite : projets, points, décisions, suppression, lecture pendant une écriture ;
- la bibliothèque : import du YAML de l'équipe, publication et ses refus (SME, garanties, fichier non audio, taille), identifiants, note proposée, retraits, son retiré refusé ailleurs mais encore exporté là où il était placé ;
- les crédits, les licences et l'export payant, le registre public et son scellement, la provenance IA/humain du passeport ;
- la documentation : le tableau de l'API de ce README liste exactement les routes servies (`tests/test_readme_routes.py`).

Côté interface, `pnpm test` couvre les parties pures : planification audio, glisser et aimantation sur la frise, zoom, recherche de sons, engagement du registre.

Les sons du test de bout en bout sont des sinusoïdes **générées pour le test**. Elles vivent dans un dossier temporaire, sont marquées `synthetique_test` et n'entrent jamais dans la bibliothèque.
