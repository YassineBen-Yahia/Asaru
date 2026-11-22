# Modèles et données

Ce document liste chaque modèle et chaque jeu de données utilisés ou prévus, avec sa licence et sa source. À tenir à jour à chaque ajout.

## Modèles

| Rôle | Modèle | Fournisseur | Licence | Source | Statut |
|---|---|---|---|---|---|
| ASR tunisien | `montachouig/whisperX-tunisian` (checkpoint large-v3), moteur faster-whisper | local (carte NVIDIA ou processeur) | à vérifier sur la fiche du modèle | https://huggingface.co/montachouig/whisperX-tunisian | **utilisé** (réglage actuel, essai de prototype motivé) |
| ASR de repli | `whisper-large-v3-turbo` (et `whisper-large-v3` mesuré) | Groq (cloud) | MIT | https://github.com/openai/whisper · https://console.groq.com/docs/speech-to-text | repli et banc de mesure |
| LLM | `qwen/qwen3.8-27b` | Groq (cloud) | à vérifier (conditions du fournisseur) | https://console.groq.com/docs/models | **utilisé** (configurable) |
| LLM local | `qwen2.5:7b-instruct` | Ollama | Apache 2.0 | https://ollama.com/library/qwen2.5 | optionnel |
| Vision | `qwen/qwen3.8-27b` | Groq (cloud) | à vérifier (conditions du fournisseur) | https://console.groq.com/docs/models | **utilisé** ; remplace Llama 4 Scout, retiré par le fournisseur |
| Vision locale | `llava:7b` | Ollama | Apache 2.0 (poids LLaVA, selon base) | https://ollama.com/library/llava | optionnel, non mesuré |
| Reconnaissance audio | YAMNet, conversion ONNX (`niobures/YAMNet`) | local (ONNX Runtime) | à vérifier (YAMNet : Apache 2.0 chez TensorFlow) | https://huggingface.co/niobures/YAMNet | **utilisé** (réglage actuel) |
| Reconnaissance audio | `MIT/ast-finetuned-audioset-10-10-0.4593` (AST) | local (PyTorch) | BSD-3-Clause | https://huggingface.co/MIT/ast-finetuned-audioset-10-10-0.4593 | candidat de comparaison |
| ASR darija | modèle Vosk de LINTO | local | à vérifier | https://linto.ai | bouchon (`NotImplementedError`) |
| Audio-texte | CLAP (seuils, recherche) | local | à vérifier | notebook 04 | prévu |

Les noms de modèles sont définis uniquement dans `apps/api/config/settings.yaml`. Les mesures qui ont guidé ces choix sont dans `apps/api/validation/` (voir `docs/ai-modules/model-validation.md`).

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
| faster-whisper (CTranslate2) | transcription locale | MIT |
| ONNX Runtime | YAMNet en local | MIT |
| soundfile | lecture audio pour la reconnaissance | BSD-3-Clause |
| nvidia-cublas-cu12, nvidia-cudnn-cu12 | transcription sur carte NVIDIA (extra `gpu`) | licence NVIDIA |

## Jeux de données

| Données | Contenu | Licence | Source | Statut |
|---|---|---|---|---|
| `data/glossary/` (manifeste `index.yaml`) | 5 850 entrées en fichiers thématiques : expressions, proverbes, fêtes et Ramadan, croyances, sujets sensibles, culture matérielle (monuments, plats, vêtements, 3 087 lieux), cinéma, médias, sons culturels, 2 178 personnalités. 967 entrées sont cherchées dans les répliques ; les lieux détaillés et les personnalités restent un référentiel (`detection: false` dans l'index) | rédaction de l'équipe, sources citées dans chaque entrée ; géographie et personnalités générées à partir de tableaux fournis | **brouillon**, à valider par un membre tunisien |
| `data/library/records.yaml` + `sounds/` | 11 enregistrements réels : 3 de l'équipe (`ambiance_marches`, `street_tone`, `adhan_tunis`) et 8 de Freesound (`*_cc0`) | CC0 (Freesound) ou équipe | Freesound (https://freesound.org) via `scripts/fetch_freesound.py`, auteur et lien dans `records.yaml` ; équipe | importés en base au démarrage ; auteur, licence et lieu des 3 sons de l'équipe **à compléter**, voix identifiables **à vérifier** |
| `apps/api/validation/linto_eval*` | 20 extraits audio tunisiens avec transcription humaine (écriture arabe) | CC-BY-4.0 | LinTO, https://huggingface.co/datasets/linagora/linto-dataset-audio-ar-tn | banc ASR ; recouvrement avec l'entraînement du modèle tunisien **non exclu** |
| `apps/api/validation/derja_ninja_eval_v1/` | 1 300 phrases lues en darija (écriture arabe) tirées de derja.ninja, avec leur transcription par le site | **aucune indiquée** (ni le dépôt du scraper, ni derja.ninja) | derja.ninja via https://github.com/ArmelVidali/derja_ninja_scraper, `scripts/acquire_derja_ninja_eval.py` | banc ASR **interne uniquement**, droits à confirmer auprès de derja.ninja ; audio non versionné ; références non relues |
| `apps/api/validation/tunisia_visual_culture_v1/` | 40 images annotées (26 photos indépendantes, 14 variantes), guide de détection, résultats | CC0 et licences Wikimedia Commons, source par image dans `labels.json` | Wikimedia Commons, équipe | banc vision |
| `apps/api/validation/datasets.json` | registre des sources d'évaluation et de leur licence | — | — | TUNIFRA écarté (CC-BY-NC) ; TunSwitch en attente (licence non indiquée) |
| `storage/asaru.db` + `storage/library/` | sons publiés par leurs créateurs dans l'application | licence par projet émise à l'export (identifiant dans le passeport) ; garanties du créateur | créateurs (pseudonymes) | non versionné |
| `storage/asaru.db` (comptes, grand livre) | adresses e-mail, pseudonymes, empreintes de mots de passe, écritures de crédits, licences, achats et retraits **simulés** | données des utilisateurs | les utilisateurs | non versionné ; à supprimer avec `storage/` après la mise à jour qui a introduit les comptes |
| `storage/asaru.db` (registre public) | pour chaque projet exporté : titre, pseudonyme du cinéaste, sons avec pseudonyme du créateur et identifiant de licence, « qui a fait quoi », empreintes du kit, empreinte d'engagement salée, statut, date de révélation de l'identité (scellée jusque-là : ni titre, ni cinéaste, ni sons n'apparaissent) ; en privé : propriétaire, motif de l'embargo, journal d'événements, signalements | instantané des seules données publiques du passeport (jamais prix, sous-titres, notes, film, consentement à l'entraînement) | l'export du projet | non versionné ; l'entrée **reste** si le projet est supprimé |
| `samples/scene1.mp4` | scène de test fournie par l'équipe | droits de l'équipe | équipe | non versionné |
| Références de transcription darija (WER) | transcriptions humaines de scènes | à définir | à constituer | **[à mesurer]** |

## Mesures

| Mesure | Valeur |
|---|---|
| WER / CER sur 20 extraits LinTO, modèle tunisien local (processeur, int8) | 0,0403 / 0,0183 ; 25,9 s par extrait |
| WER / CER sur 20 extraits LinTO, Groq `whisper-large-v3` / `-turbo` | 0,384 / 0,133 ; 0,389 / 0,118 |
| WER / CER sur 1 h de phrases derja.ninja (290 extraits), modèle tunisien local (carte NVIDIA, float16) | 0,302 / 0,094 ; 12,1 s par extrait de 12,4 s en moyenne. Meilleure fenêtre (optimiste : chaque phrase est lue deux fois), références non relues, variantes d'orthographe comptées comme erreurs ; hors `measurements.json` |
| Vision Qwen, guide de détection, sur les 8 images du résultat versionné | précision 0,75, rappel 0,75 (6 justes, 2 fausses, 2 manquées) ; 19,0 s par image |
| Vision Qwen sur les 40 images annotées | [à mesurer] : aucun résultat versionné |
| WER sur des scènes de film en darija, alternance avec le français | [à mesurer] |
| Latence du modèle tunisien sur carte NVIDIA, sur le banc LinTO | [à mesurer] |
| Temps de traitement d'un film | mesuré par module à chaque analyse, dans `passport.json` |
| Énergie | Wh GPU locaux mesurés par module quand `nvidia-smi` est disponible, convertis en gCO₂e dans le passeport ; processeur, mémoire et cloud [à mesurer] |
