# Modèles et données

Ce document liste chaque modèle et chaque jeu de données utilisés ou prévus, avec sa licence et sa source. À tenir à jour à chaque ajout.

## Modèles

| Rôle | Modèle | Fournisseur | Licence | Source | Statut |
|---|---|---|---|---|---|
| ASR | `whisper-large-v3` | Groq (cloud) | MIT | https://github.com/openai/whisper · https://console.groq.com/docs/speech-to-text | utilisé |
| LLM | `llama-3.3-70b-versatile` | Groq (cloud) | Llama 3.3 Community License | https://www.llama.com/llama3_3/license/ | utilisé (configurable) |
| LLM local | `qwen2.5:7b-instruct` | Ollama | Apache 2.0 | https://ollama.com/library/qwen2.5 | optionnel |
| Vision | `meta-llama/llama-4-scout-17b-16e-instruct` | Groq | Llama 4 Community License | https://www.llama.com/llama4/license/ | bouchon |
| Vision locale | `llava:7b` | Ollama | Apache 2.0 (poids LLaVA, selon base) | https://ollama.com/library/llava | bouchon |
| ASR local | faster-whisper `large-v3` | local | MIT | https://github.com/SYSTRAN/faster-whisper | bouchon |
| ASR darija | modèle Vosk de LINTO | local | à vérifier | https://linto.ai | bouchon |
| Audio-texte | CLAP (seuils, recherche) | local | à vérifier | notebook 04 | prévu |

Les noms de modèles sont définis uniquement dans `apps/api/config/settings.yaml`.

## Bibliothèques logicielles

| Bibliothèque | Usage | Licence |
|---|---|---|
| FFmpeg | extraction, mixage, multiplexage | LGPL 2.1+ / GPL selon la compilation |
| pydantic | contrats | MIT |
| httpx | appels API | BSD-3-Clause |
| rapidfuzz | correspondance floue avec le glossaire | MIT |
| Jinja2 | passeport HTML | BSD-3-Clause |
| segno | QR code du passeport (SVG) | BSD (classifieur de la distribution ; licence exacte à vérifier) |
| PyYAML | configuration, glossaire, bibliothèque | MIT |
| python-dotenv | secrets | BSD-3-Clause |
| jiwer | WER / CER | Apache 2.0 |

## Jeux de données

| Données | Contenu | Licence | Source | Statut |
|---|---|---|---|---|
| `data/glossary/` (manifeste `index.yaml`) | 5 850 entrées en fichiers thématiques : expressions, proverbes, fêtes et Ramadan, croyances, sujets sensibles, culture matérielle (monuments, plats, vêtements, 3 087 lieux), cinéma, médias, sons culturels, 2 178 personnalités. 967 entrées sont cherchées dans les répliques ; les lieux détaillés et les personnalités restent un référentiel (`detection: false` dans l'index) | rédaction de l'équipe, sources citées dans chaque entrée ; géographie et personnalités générées à partir de tableaux fournis | **brouillon**, à valider par un membre tunisien |
| `data/library/records.yaml` + `sounds/` | 3 sons : souk, pas sur la pierre, youyous | CC0 uniquement (ou équipe) | Freesound (https://freesound.org) via `scripts/fetch_freesound.py`, ou enregistrements de l'équipe | **fichiers à ajouter** ; importés en base au démarrage |
| `storage/asaru.db` + `storage/library/` | sons publiés par leurs créateurs dans l'application | licence par projet émise à l'export (identifiant dans le passeport) ; garanties du créateur | créateurs (pseudonymes) | non versionné |
| `storage/asaru.db` (comptes, grand livre) | adresses e-mail, pseudonymes, empreintes de mots de passe, écritures de crédits, licences, achats et retraits **simulés** | données des utilisateurs | les utilisateurs | non versionné ; à supprimer avec `storage/` après la mise à jour qui a introduit les comptes |
| `storage/asaru.db` (registre public) | pour chaque projet exporté : titre, pseudonyme du cinéaste, sons avec pseudonyme du créateur et identifiant de licence, « qui a fait quoi », empreintes du kit, empreinte d'engagement salée, statut, date de révélation de l'identité (scellée jusque-là : ni titre, ni cinéaste, ni sons n'apparaissent) ; en privé : propriétaire, motif de l'embargo, journal d'événements, signalements | instantané des seules données publiques du passeport (jamais prix, sous-titres, notes, film, consentement à l'entraînement) | l'export du projet | non versionné ; l'entrée **reste** si le projet est supprimé |
| `samples/scene1.mp4` | scène de test fournie par l'équipe | droits de l'équipe | équipe | non versionné |
| Références de transcription darija (WER) | transcriptions humaines de scènes | à définir | à constituer | **[à mesurer]** |

## Mesures

| Mesure | Valeur |
|---|---|
| WER Whisper large-v3 sur darija (`scene1`) | [à mesurer] |
| Temps de traitement `scene1` (Groq) | [à mesurer] — voir `passport.json` après exécution |
| Consommation énergétique | [à mesurer] |
