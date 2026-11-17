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

**Points liés.** Valider un son ne crée jamais de point `sens` tout seul : un son peut n'avoir aucune portée culturelle, ou en avoir une qui ne demande pas de note. Si l'enregistrement du son renvoie à une entrée du glossaire, l'utilisateur peut **demander** une note culturelle : elle devient un point `sens` lié, à valider comme les autres. Demander deux fois ne crée pas de doublon.

**La créatrice choisit ses modules** : `subtitles`, `culture`, `foley`. Les dépendances sont résolues automatiquement et affichées. Avec seulement Sous-titres et Sens, aucun module sonore ne tourne et la vidéo exportée garde sa bande sonore d'origine.

## Schéma du pipeline

```mermaid
flowchart LR
    V[vidéo] --> P[prepare<br/>WAV mono 16 kHz + images clés]
    P --> T[transcription<br/>Whisper large-v3]
    T --> S[subtitles<br/>correction + découpage + français]
    S --> C[culture<br/>glossaire + LLM]
    P --> SA["sound_analysis<br/>(simulé)"]
    SA --> F["foley<br/>(recherche simulée)"]
    C --> SE((sens))
    F --> SO((son))
    SE & SO --> H{décision humaine}
    H -. note culturelle demandée sur un son placé .-> S2((sens lié))
    S2 --> H
    H --> E[export<br/>MP4 + SRT/VTT + passeport]
    S -. sous-titres de tout le clip .-> E
    SO -. SME de la fiche du son .-> E
```

Les modules sélectionnables sont `subtitles`, `culture` et `foley`. `prepare`, `transcription` et `sound_analysis` sont ajoutés quand un module en a besoin.

| Module | Requiert |
|---|---|
| `subtitles` | `transcription` → `prepare` |
| `culture` | `subtitles` |
| `foley` | `sound_analysis` → `prepare` |

## Réel ou simulé dans ce livrable

| Partie | Statut |
|---|---|
| Orchestrateur, choix des modules, résolution des dépendances | **réel** |
| Préparation média (ffmpeg : WAV mono 16 kHz, images clés) | **réel** |
| Transcription (Groq `whisper-large-v3`, horodatage par segment, découpage > 24 Mo) | **réel** |
| Correction, découpage en sous-titres (2 × 42 caractères, 1–6 s), traduction française (LLM) | **réel** |
| Culture : correspondance floue avec le glossaire (rapidfuzz) + notes LLM | **réel**, glossaire de 10 entrées **en brouillon** |
| Analyse sonore, propositions de bruitage | **simulé** : événements fixes, 3 sons de bibliothèque |
| SME | logique **réelle** (SME obligatoire de chaque son, ajouté à l'export, décochable) ; les sons placés viennent du bruitage simulé |
| Validation et points liés | **réel** |
| Export : mixage, SRT/VTT, MP4 avec sous-titres activables, passeport | **réel** |
| Fichiers audio de la bibliothèque | **à fournir** : entrées en attente, voir `apps/api/data/library/sounds/README.md` |

Le réglage serveur `ASARU_FAKE=1` remplace l'ASR et le LLM par des réponses figées : il sert aux tests et à une démonstration hors ligne. L'interface affiche alors « Mode simulé » et le passeport l'indique.

## Organisation du dépôt

```
apps/api/   API FastAPI + pipeline Python (paquet asaru/, config/, data/, tests/, scripts/, notebooks/)
apps/web/   interface Next.js (App Router, shadcn/ui, Tailwind, TanStack Query)
docs/       architecture, éthique, données
```

## Installation

Prérequis : Python 3.11 ou plus, ffmpeg (avec ffprobe), Node.js 20 ou plus avec pnpm, et une clé API Groq pour les vrais modèles.

```bash
make setup      # venv dans apps/api/.venv, asaru[dev], apps/api/.env, pnpm install dans apps/web
```

Sans `make` (Windows) :

```bash
cd apps/api && python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]" && copy .env.example .env
cd apps/web && pnpm install
```

Sous Linux ou macOS, remplacez `.venv/Scripts/python` par `.venv/bin/python` et `copy` par `cp`.

Renseignez `GROQ_API_KEY` dans `apps/api/.env`. Les fournisseurs, les modèles et le mode de confidentialité se règlent dans `apps/api/config/settings.yaml`. Avec `privacy.cloud_allowed: false`, les fournisseurs cloud refusent de s'exécuter et l'expliquent.

## Lancer l'application

Deux terminaux :

```bash
make api        # API sur http://localhost:8000  (ou : make demo, en mode simulé, sans clé)
make web        # interface sur http://localhost:3000
```

Sans `make` : `cd apps/api && .venv/Scripts/python -m uvicorn asaru.api.main:app --reload --port 8000` (avec `ASARU_FAKE=1` dans `apps/api/.env` pour le mode simulé), puis `cd apps/web && pnpm dev`.

Dans l'interface : **Nouveau projet** (clip, analyses, déclaration de droits), suivi de l'analyse en direct, puis l'espace de travail (vidéo avec couches, ligne de temps des points, décision point par point), puis **Kit de voyage** pour exporter et télécharger.

`make test-video` crée une vidéo de test de 30 s (`apps/api/samples/test30s.mp4`) à importer.

## L'API

La documentation interactive est servie sur http://localhost:8000/docs.

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/api/system` | mode simulé, cloud, fournisseurs, analyses disponibles et leurs dépendances |
| `GET` | `/api/library` | sons de la bibliothèque (avec présence du fichier audio) |
| `GET`, `POST` | `/api/projects` | lister ; créer (multipart : `video`, `modules`, `rights_declared`, `title`) et lancer l'analyse |
| `GET`, `DELETE` | `/api/projects/{id}` | projet et statistiques ; supprimer |
| `GET` | `/api/projects/{id}/events` | progression de l'analyse en direct (SSE) |
| `POST` | `/api/projects/{id}/analyse` | relancer une analyse en échec |
| `GET` | `/api/projects/{id}/video`, `/subtitles`, `/transcript`, `/points` | vidéo (lecture avec `Range`), sous-titres, transcription, points |
| `POST` | `/api/projects/{id}/points/{pid}/decision` | `approuve`, `reecrit` (avec `proposal`) ou `rejete` |
| `POST` | `/api/projects/{id}/points/{pid}/cultural-note` | sur demande : crée la note culturelle (point `sens` lié) d'un son placé dont la fiche a un `glossary_ref` |
| `PUT` | `/api/projects/{id}/points/{pid}/sme` | cocher ou décocher le SME d'un son |
| `POST` | `/api/projects/{id}/approve-all` | tout accepter (preuve technique, signalé dans le passeport) |
| `GET`, `POST` | `/api/projects/{id}/export` | lire ; produire le kit |
| `GET` | `/api/projects/{id}/export/files/{nom}`, `/passport` | télécharger un fichier du kit ; passeport |

Le kit est écrit dans `apps/api/storage/projects/<id>/export/` :

- `<id>_asaru.mp4` : pistes « Français », « SME » (seulement si un son est placé), « Français + contexte », langue `fre`
- `fr.srt`, `fr.vtt`, `sme.srt` (dialogue + SME des sons placés), `fr_contexte.srt`
- `notes.json`, `passport.json`, `passport.html`

## Exemple de sortie

Les extraits ci-dessous viennent d'une analyse en mode simulé sur une vidéo de test, avec tout accepté en bloc. Ce ne sont pas des résultats de modèles.

Extrait de `points.json` : un son validé et le point `sens` qu'il a créé. Son SME (`[Youyous au loin]`) n'est pas un point : il vient de la fiche du son et rejoint la piste SME à l'export tant que `sme_actif` vaut `true`.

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

`passport.html` présente les mêmes informations sous une forme lisible : modules, modèles, mode cloud ou local, nature (IA ou humain) et statut de chaque point, sons avec auteur et licence, statut des entrées du glossaire, avertissements.

## Démarche éthique

Le détail se trouve dans [`docs/ethique.md`](docs/ethique.md).

- **Créateurs.** L'œuvre n'est jamais modifiée : le flux vidéo est copié tel quel, les sous-titres sont activables et les sons ajoutés sont des propositions. Chaque point est tranché par l'utilisateur. La réalisatrice choisit les modules et peut tout refuser.
- **Droits.** Les sons sont des enregistrements réels sous CC0 ou de l'équipe, avec leur auteur, leur licence et leur source dans le passeport. ASARU ne synthétise **jamais** un son présenté comme réel. Le champ `voix_identifiables` est vérifié avant tout usage.
- **Données.** La vidéo reste dans `apps/api/storage/` en local. Le mode cloud se coupe avec `privacy.cloud_allowed` et le mode utilisé est inscrit dans le passeport. Les secrets restent dans `.env`. Le cache disque évite de renvoyer les données aux API.
- **Cultures et langues.** Le darija est traité comme une langue : transcription en écriture arabe, glossaire tunisien rédigé et **validé par des Tunisien·nes** (les entrées sont pour l'instant `brouillon`). Les notes hors glossaire sont marquées « hors glossaire, à vérifier ».
- **Transparence.** Chaque point indique s'il vient de l'IA ou d'un humain, qui l'a validé et par quel module il est passé. Le passeport liste les modèles, les fournisseurs et les temps de traitement. L'approbation en bloc y est signalée.
- **Planète.** Le travail est modulaire : on ne calcule que ce qui est demandé. Chaque réponse d'API est mise en cache et une relance ne rappelle pas l'API. Il n'y a ni GPU obligatoire ni infrastructure lourde (pas de Docker, de file de tâches ou de base vectorielle). Consommation : **[à mesurer]**.

## Modèles et licences

Le détail se trouve dans [`docs/donnees.md`](docs/donnees.md).

| Rôle | Modèle | Fournisseur | Licence du modèle |
|---|---|---|---|
| ASR | `whisper-large-v3` | Groq (cloud) | MIT (OpenAI Whisper) |
| LLM | `llama-3.3-70b-versatile` (configurable) | Groq (cloud) | Llama 3.3 Community License |
| LLM local | `qwen2.5:7b-instruct` (configurable) | Ollama | Apache 2.0 |
| Vision (bouchon) | `meta-llama/llama-4-scout-17b-16e-instruct` | Groq | Llama 4 Community License |
| Glossaire | `apps/api/data/glossary/tn_culture.yaml` | équipe | rédigé par l'équipe, à valider |
| Sons | `apps/api/data/library/records.yaml` | Freesound (CC0) ou équipe | CC0 uniquement |

## Limites connues

- L'analyse sonore et la recherche de bruitage sont **simulées** (événements fixes, classement par mots-clés).
- Les 3 fichiers audio de la bibliothèque sont **absents** tant qu'on n'a pas lancé `scripts/fetch_freesound.py` ou ajouté nos propres enregistrements. L'export ignore alors les sons et le signale.
- Le glossaire (10 entrées) est en **brouillon** : aucune entrée n'est encore validée par un membre tunisien de l'équipe.
- Le WER de la transcription darija n'est pas encore mesuré : **[à mesurer]** avec `scripts/eval_asr.py` et une référence humaine.
- Les sous-titres sont en lecture seule dans l'interface : la correction ligne par ligne et le bouton « marquer comme relus » n'existent pas encore.
- Les sons placés sont mixés dans la bande-son du MP4 exporté (au niveau d'origine), alors que le document de référence demande des pistes séparées. Le clip importé, lui, n'est jamais modifié.
- Pas encore d'écoute des sons proposés dans l'interface (aperçu avec marque sonore).
- Les sons déjà présents dans le film ne reçoivent pas de SME (hors périmètre pour l'instant).
- La note de contexte n'est pas affichée si l'espace avant la réplique suivante est inférieur à 1 s, ni au-delà de deux notes par réplique. Elle est alors signalée dans `notes.json`.
- Rejeter un son déjà validé ne supprime pas les points liés déjà créés.
- `faster_whisper`, `vosk_linto` et la vision sont des bouchons.
- Stockage en fichiers JSON (une couche `ProjectRepository` permettra de passer à SQLite).

## Organisation du code

| Domaine | Périmètre | Fichiers principaux |
|---|---|---|
| Langue et contexte | transcription, sous-titres, culture, glossaire, WER | `apps/api/asaru/modules/{transcription,translation,culture}`, `apps/api/data/glossary/`, `apps/api/scripts/eval_asr.py`, notebooks 01–02 |
| Son et accessibilité | analyse sonore, bruitage, SME, bibliothèque, mixage | `apps/api/asaru/modules/{sound,foley}`, `apps/api/data/library/`, `apps/api/scripts/fetch_freesound.py`, `apps/api/asaru/export/mixdown.py`, notebooks 03–05 |
| Pipeline, API et export | contrats, pipeline, stockage, adaptateurs, validation, export, API, tests | `apps/api/asaru/{core,validation,export,api}/`, `apps/api/tests/`, notebook 06 |
| Interface | écrans, espace de travail, ligne de temps, kit | `apps/web/` |

## Prochaines étapes

1. Faire valider le glossaire par un membre tunisien de l'équipe (`valide_par`, `statut: valide`).
2. Ajouter les 3 sons réels (Freesound CC0 ou enregistrements de l'équipe) et vérifier les voix identifiables.
3. Mesurer le WER de Whisper sur des scènes annotées en darija (**[à mesurer]**).
4. Remplacer l'analyse sonore simulée (images clés + vision, CLAP pour les seuils et la recherche, notebooks 03–04).
5. Passer le stockage sur SQLite ; ajouter l'édition des sous-titres et l'écoute des sons dans l'interface.
6. Mesurer les temps et la consommation sur des films réels.

## Tests

```bash
make test       # pytest (apps/api) + vérification des types (apps/web)
make lint       # ruff + eslint
```

Les tests Python tournent hors ligne et sans clé API. Ils couvrent :

- la résolution des dépendances ;
- les points liés (note culturelle sur demande, jamais automatique) ;
- le format SRT/VTT et le non-chevauchement des notes de contexte ;
- l'adaptateur HTTP (429, nouvelles tentatives) ;
- le refus du cloud ;
- le pipeline complet sur une vidéo ffmpeg de 5 s, avec vérification par ffprobe des pistes et de la copie du flux vidéo ;
- l'API de bout en bout : import, déclaration de droits, progression SSE, décisions, SME, export, téléchargements, lecture avec `Range`, relance d'une analyse en échec, reprise après arrêt du serveur.

Les sons du test de bout en bout sont des sinusoïdes **générées pour le test**. Elles vivent dans un dossier temporaire, sont marquées `synthetique_test` et n'entrent jamais dans la bibliothèque.
