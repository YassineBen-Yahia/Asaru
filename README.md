# ASARU

> Projet hackathon **IA Éthique 360** — INSAT Tunis, avec l'OIF.
> Livrable : **preuve de fonctionnement** en ligne de commande (pas encore d'interface web).

## Le problème en une phrase

Un film tunisien indépendant perd une partie de son sens à l'étranger (darija mal sous-titrée, références culturelles opaques, sons absents, public sourd ou malentendant oublié), et la cinéaste n'a ni le temps ni le budget pour repérer tout cela à la main.

## Ce que fait ASARU

ASARU lit la vidéo **une seule fois** et produit des **points de passage** : les moments qui risquent d'être perdus pour un public étranger. Il y en a quatre types :

| Type | Ce qui risque d'être perdu | Exemple de proposition |
|---|---|---|
| `langue` | une réplique en darija mal transcrite ou mal traduite | darija corrigée + traduction française |
| `sens` | une référence culturelle | « Ya3tik essaha » → note courte (≤ 80 caractères) et note longue |
| `son` | un son absent de la bande sonore | un enregistrement **réel** de la bibliothèque |
| `acces` | une information sonore pour le public sourd ou malentendant (SME) | `[Youyous au loin]` |

Pour chaque point, l'IA **propose** et un humain **décide** (approuver, réécrire, rejeter), selon son rôle : réalisatrice, ingénieur·e son, sous-titreuse, relecteur·rice SME. ASARU exporte ensuite un **kit** : la vidéo (flux vidéo jamais ré-encodé, sons ajoutés éventuels), des pistes de sous-titres et un **passeport éthique**.

**Points liés.** Valider un point `son` dont l'enregistrement a un texte SME crée automatiquement un point `acces` ; si l'enregistrement renvoie à une entrée du glossaire, un point `sens` est aussi créé. Un point rejeté ne crée rien, et appliquer les règles deux fois ne crée pas de doublon.

**La créatrice choisit ses modules** : `subtitles`, `culture`, `foley`, `sme`. Les dépendances sont résolues automatiquement et affichées. Avec `--modules subtitles,culture`, aucun module sonore ne tourne et la vidéo exportée garde sa bande sonore d'origine.

## Schéma du pipeline

```mermaid
flowchart LR
    V[vidéo] --> P[prepare<br/>WAV mono 16 kHz + images clés]
    P --> T[transcription<br/>Whisper large-v3]
    T --> S[subtitles<br/>correction + découpage + français]
    S --> C[culture<br/>glossaire + LLM]
    P --> SA["sound_analysis<br/>(simulé)"]
    SA --> F["foley<br/>(recherche simulée)"]
    SA --> SME[sme]
    T -. faible confiance .-> L((langue))
    C --> SE((sens))
    F --> SO((son))
    SME --> A((acces))
    L & SE & SO & A --> H{validation humaine}
    H -- son validé --> R[règles de lien] --> A2((acces + sens liés))
    H --> E[export<br/>MP4 + SRT/VTT + passeport]
    A2 --> H
```

Les modules sélectionnables sont `subtitles`, `culture`, `foley` et `sme`. `prepare`, `transcription` et `sound_analysis` sont ajoutés quand un module en a besoin.

| Module | Requiert |
|---|---|
| `subtitles` | `transcription` → `prepare` |
| `culture` | `subtitles` |
| `foley` | `sound_analysis` → `prepare` |
| `sme` | `sound_analysis` |

## Réel ou simulé dans ce livrable

| Partie | Statut |
|---|---|
| Orchestrateur, choix des modules, résolution des dépendances | **réel** |
| Préparation média (ffmpeg : WAV mono 16 kHz, images clés) | **réel** |
| Transcription (Groq `whisper-large-v3`, horodatage par segment, découpage > 24 Mo) | **réel** |
| Correction, découpage en sous-titres (2 × 42 caractères, 1–6 s), traduction française (LLM) | **réel** |
| Culture : correspondance floue avec le glossaire (rapidfuzz) + notes LLM | **réel**, glossaire de 10 entrées **en brouillon** |
| Analyse sonore, propositions de bruitage | **simulé** : événements fixes, 3 sons de bibliothèque |
| SME | logique **réelle** (règles de lien), entrées simulées |
| Validation et règles de lien | **réel** |
| Export : mixage, SRT/VTT, MP4 avec sous-titres activables, passeport | **réel** |
| Fichiers audio de la bibliothèque | **à fournir** : entrées en attente, voir `data/library/sounds/README.md` |

L'option `--fake` remplace l'ASR et le LLM par des réponses figées : elle sert aux tests et à une démonstration hors ligne. Le passeport indique alors « mode simulé ».

## Installation

Prérequis : Python 3.11, ffmpeg (avec ffprobe) et une clé API Groq.

```bash
sudo apt install ffmpeg          # ou : brew install ffmpeg
```

```bash
make setup                       # crée .venv, installe asaru[dev], copie .env.example en .env
```

Ouvrez ensuite `.env` et renseignez `GROQ_API_KEY` (et `FREESOUND_API_KEY` si vous voulez récupérer des sons CC0).

Sans `make` :

```bash
python3.11 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]" && cp .env.example .env
```

Les fournisseurs, les modèles et le mode de confidentialité se règlent dans `config/settings.yaml`. Avec `privacy.cloud_allowed: false`, les fournisseurs cloud refusent de s'exécuter et l'expliquent.

## Les 3 commandes

```bash
python scripts/run_pipeline.py samples/scene1.mp4 --modules subtitles,culture
```

```bash
python scripts/run_pipeline.py --project <id> --approve-all
```

```bash
python scripts/run_pipeline.py --project <id> --export
```

`--approve-all` approuve tout en bloc. Il sert **uniquement à la preuve**, et le passeport le signale. Pour une vraie validation :

```bash
python scripts/run_pipeline.py --project <id> --list
```

```bash
python scripts/run_pipeline.py --project <id> --approve pp_002,pp_008 --reject pp_007
```

```bash
python scripts/run_pipeline.py --project <id> --rewrite pp_001 --proposal '{"fr": "Bismillah, mange ta brik tant qu’elle est chaude"}'
```

Démonstration hors ligne complète sur une vidéo de test de 5 s :

```bash
make run-example
```

Le kit est écrit dans `storage/projects/<id>/export/` :

- `<id>_asaru.mp4` : pistes « Français », « SME », « Français + contexte », langue `fre`
- `fr.srt`, `fr.vtt`, `sme.srt`, `fr_contexte.srt`
- `notes.json`, `passport.json`, `passport.html`

## Exemple de sortie

Les extraits ci-dessous viennent de `make run-example` (fournisseurs **simulés** sur la vidéo de test). Ce ne sont pas des résultats de modèles.

Extrait de `points.json` : un son validé et les deux points qu'il a créés.

```json
{
  "id": "pp_010", "type": "son", "start": 4.0, "end": 5.0,
  "risk": "Son absent de la bande sonore (youyous au loin) : le public perd une partie de l'atmosphère de la scène.",
  "proposal": {"query": "youyous zgharit fete", "candidates": [{"library_id": "youyous", "score": 1.0}],
               "chosen": "youyous", "gain_db": -6.0, "label": "Youyous au loin"},
  "nature": "ia", "validator_role": "ingenieur_son", "status": "approuve",
  "linked_to": ["pp_014", "pp_015"], "source_module": "foley"
}
{
  "id": "pp_014", "type": "acces", "proposal": {"text_fr": "[Youyous au loin]", "library_id": "youyous"},
  "validator_role": "relecteur_sme", "linked_to": ["pp_010"], "source_module": "regle_de_lien"
}
{
  "id": "pp_015", "type": "sens",
  "proposal": {"glossary_id": "zgharit", "term": "zgharit",
               "note_short": "Youyous : cris de joie des femmes lors des fêtes et des mariages.",
               "in_glossary": true, "glossary_statut": "brouillon"},
  "validator_role": "realisatrice", "linked_to": ["pp_010"], "source_module": "regle_de_lien"
}
```

Extrait de `passport.json` :

```json
{
  "modules": {
    "selectionnes": ["subtitles", "culture", "foley", "sme"],
    "executes": ["prepare", "transcription", "subtitles", "culture", "sound_analysis", "foley", "sme"],
    "ajoutes_automatiquement": [{"module": "transcription", "required_by": "subtitles"},
                                {"module": "prepare", "required_by": "transcription"},
                                {"module": "sound_analysis", "required_by": "foley"}]
  },
  "traitement": {
    "mode": "simulé (fournisseurs factices, aucun modèle appelé)",
    "cloud_autorise": true,
    "modeles": [{"role": "asr", "provider": "fake", "model": "simule", "cloud": false},
                {"role": "llm", "provider": "fake", "model": "simule", "cloud": false}],
    "temps_par_module_s": {"prepare": 0.224, "transcription": 0.072, "...": "..."}
  },
  "points": {"total": 15, "par_type": {"langue": 1, "sens": 7, "son": 3, "acces": 4}},
  "validation_complete_par_approve_all": true
}
```

Les temps sont mesurés, jamais estimés. Sur `samples/scene1.mp4` avec Groq : **[à mesurer]**.

`passport.html` présente les mêmes informations sous une forme lisible : modules, modèles, mode cloud ou local, rôle de chaque validateur, sons avec auteur et licence, statut des entrées du glossaire, avertissements.

## Démarche éthique

Le détail se trouve dans [`docs/ethique.md`](docs/ethique.md).

- **Créateurs.** L'œuvre n'est jamais modifiée : le flux vidéo est copié tel quel, les sous-titres sont activables et les sons ajoutés sont des propositions. Chaque point est tranché par un humain selon son rôle. La réalisatrice choisit les modules et peut tout refuser.
- **Droits.** Les sons sont des enregistrements réels sous CC0 ou de l'équipe, avec leur auteur, leur licence et leur source dans le passeport. ASARU ne synthétise **jamais** un son présenté comme réel. Le champ `voix_identifiables` est vérifié avant tout usage.
- **Données.** La vidéo reste dans `storage/` en local. Le mode cloud se coupe avec `privacy.cloud_allowed` et le mode utilisé est inscrit dans le passeport. Les secrets restent dans `.env`. Le cache disque évite de renvoyer les données aux API.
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
| Glossaire | `data/glossary/tn_culture.yaml` | équipe | rédigé par l'équipe, à valider |
| Sons | `data/library/records.yaml` | Freesound (CC0) ou équipe | CC0 uniquement |

## Limites connues

- L'analyse sonore et la recherche de bruitage sont **simulées** (événements fixes, classement par mots-clés).
- Les 3 fichiers audio de la bibliothèque sont **absents** tant qu'on n'a pas lancé `scripts/fetch_freesound.py` ou ajouté nos propres enregistrements. L'export ignore alors les sons et le signale.
- Le glossaire (10 entrées) est en **brouillon** : aucune entrée n'est encore validée par un membre tunisien de l'équipe.
- Le WER de la transcription darija n'est pas encore mesuré : **[à mesurer]** avec `scripts/eval_asr.py` et une référence humaine.
- Une réécriture de point `langue` n'est reportée dans les sous-titres que si elle couvre une seule ligne.
- La note de contexte n'est pas affichée si l'espace avant la réplique suivante est inférieur à 1 s, ni au-delà de deux notes par réplique. Elle est alors signalée dans `notes.json`.
- Rejeter un son déjà validé ne supprime pas les points liés déjà créés.
- `faster_whisper`, `vosk_linto` et la vision sont des bouchons.
- Stockage en fichiers JSON (une couche `ProjectRepository` permettra de passer à SQLite).

## Organisation du code

| Domaine | Périmètre | Fichiers principaux |
|---|---|---|
| Langue et contexte | transcription, sous-titres, culture, glossaire, WER | `asaru/modules/{transcription,translation,culture}`, `data/glossary/`, `scripts/eval_asr.py`, notebooks 01–02 |
| Son et accessibilité | analyse sonore, bruitage, SME, bibliothèque, mixage | `asaru/modules/{sound,foley,sme}`, `data/library/`, `scripts/fetch_freesound.py`, `asaru/export/mixdown.py`, notebooks 03–05 |
| Pipeline et export | contrats, pipeline, stockage, adaptateurs, validation, export, CLI, tests, future interface web | `asaru/core/`, `asaru/validation/`, `asaru/export/`, `scripts/run_pipeline.py`, `tests/`, `web/`, notebook 06 |

## Prochaines étapes

1. Faire valider le glossaire par un membre tunisien de l'équipe (`valide_par`, `statut: valide`).
2. Ajouter les 3 sons réels (Freesound CC0 ou enregistrements de l'équipe) et vérifier les voix identifiables.
3. Mesurer le WER de Whisper sur des scènes annotées en darija (**[à mesurer]**).
4. Remplacer l'analyse sonore simulée (images clés + vision, CLAP pour les seuils et la recherche, notebooks 03–04).
5. Passer le stockage sur SQLite et construire l'interface web de validation.
6. Mesurer les temps et la consommation sur des films réels.

## Tests

```bash
make test
```

Les tests tournent hors ligne et sans clé API. Ils couvrent :

- la résolution des dépendances ;
- les règles de lien ;
- le format SRT/VTT et le non-chevauchement des notes de contexte ;
- l'adaptateur HTTP (429, nouvelles tentatives) ;
- le refus du cloud ;
- le pipeline complet sur une vidéo ffmpeg de 5 s, avec vérification par ffprobe des pistes et de la copie du flux vidéo.

Les sons du test de bout en bout sont des sinusoïdes **générées pour le test**. Elles vivent dans un dossier temporaire, sont marquées `synthetique_test` et n'entrent jamais dans la bibliothèque.
