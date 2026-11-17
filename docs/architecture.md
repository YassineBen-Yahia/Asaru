# Architecture d'ASARU

## Vue d'ensemble

ASARU est un seul paquet Python (`asaru/`), lancé en ligne de commande. Il n'y a ni microservice, ni file de tâches, ni base de données serveur : un projet est un dossier, et les points de passage sont un fichier JSON derrière une petite couche de stockage, remplaçable par SQLite.

```mermaid
flowchart TD
    CLI[scripts/run_pipeline.py] --> PIPE[core/pipeline.py<br/>registre + résolution + exécution]
    PIPE --> CTX[Context<br/>chemins, config, sorties, clients, journal]
    CTX --> M1[prepare] & M2[transcription] & M3[subtitles] & M4[culture] & M5[sound_analysis] & M6[foley]
    M2 -. ASR .-> ASR[core/asr.py<br/>GroqWhisper · bouchons · Fake]
    M3 & M4 -. LLM .-> LLM[core/llm.py<br/>GroqLLM · OllamaLLM · Fake]
    ASR & LLM --> CACHE[(cache disque<br/>par hash d'entrée)]
    PIPE --> REPO[core/storage.py<br/>ProjectRepository]
    CLI --> VAL[validation/links.py<br/>décisions + règles de lien]
    VAL --> REPO
    CLI --> EXP[export/kit.py]
    EXP --> MIX[mixdown.py<br/>adelay + amix] & SUB[subtitles.py<br/>SRT / VTT] & MUX[mux.py<br/>MP4 mov_text] & PASS[passport.py<br/>JSON + HTML]
```

## Le contrat (`asaru/core/schemas.py`)

Toute modification du contrat demande l'accord de l'équipe.

- `Point` : `id`, `project_id`, `type` (`son` / `sens`, deux types seulement), `start`, `end`, `risk`, `proposal`, `nature` (`ia` / `humain`), `status`, `linked_to`, `source_module`. Il n'y a pas de rôle de validation : l'utilisateur tranche tout.
- Les formes de `proposal` sont décrites par `SensProposal` et `SonProposal`. Elles sont validées à la création du point. Les clés supplémentaires sont conservées : `label`, `note_source`, `proposition_ia` après une réécriture. `SonProposal.sme_actif` (vrai par défaut) indique si le SME du son choisi rejoint la couche accessibilité.
- La langue et l'accès ne sont pas des points. Les sous-titres couvrent tout le clip (`subtitles_fr.json`) ; le SME est un champ **obligatoire** de chaque son de la bibliothèque (`LibrarySound.sme_fr`).
- `Project`, `Job`, `Decision`, `LibrarySound`, `GlossaryEntry`, plus les artefacts intermédiaires `TranscriptSegment`, `SubtitleLine` et `SoundEvent`.

## Protocole de module (`asaru/modules/base.py`)

```python
class Module(Protocol):
    name: str
    requires: list[str]
    def run(self, ctx: Context) -> list[Point]: ...
```

Un module :

- ne touche ni à la CLI ni au stockage ;
- renvoie des points et publie ses artefacts avec `ctx.publish(nom, données, fichier)` ;
- crée ses points avec `ctx.make_point(...)`, qui attribue l'identifiant et valide la proposition ;
- peut renvoyer une version mise à jour d'un point existant (même `id`), que le pipeline remplace.

Les clients ASR et LLM sont créés **à la demande** : un projet `--modules foley` n'a besoin d'aucune clé.

## Résolution des dépendances

`resolve()` parcourt les modules choisis dans un ordre canonique (`subtitles`, `culture`, `foley`). Elle ajoute leurs prérequis en profondeur et renvoie :

- l'ordre d'exécution ;
- la liste des modules ajoutés, avec le module qui les a demandés.

La CLI l'affiche en français. Un module interne (`prepare`, `transcription`, `sound_analysis`) ne peut pas être demandé directement.

## Dossier projet

```
storage/projects/<id>/
  project.json        # modules, jobs (temps mesurés), fournisseurs utilisés, statut
  video.mp4           # copie de la vidéo source
  audio.wav           # mono 16 kHz
  keyframes/          # une image toutes les 2 s
  transcript.json     # segments darija horodatés (+ confiance)
  subtitles_fr.json   # lignes de sous-titres darija + français
  sound_events.json   # (simulé) événements sonores
  points.json         # points de passage
  decisions.json      # journal des décisions humaines (horodatage, mode)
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

## Validation et règles de lien

`validation/links.py` contient :

- `decide()` : approuver, réécrire ou rejeter. Une réécriture garde la proposition de l'IA dans `proposition_ia` et passe `nature` à `humain`.
- `apply_link_rules()`, idempotente : un `son` approuvé ou réécrit dont l'enregistrement a `glossary_ref` crée un point `sens` lié, qui reste `a_valider`.
- `set_sme()` : coche ou décoche le SME d'un son placé (`sme_actif`), sans changer le statut du point.
- `approve_all()` : preuve uniquement. Elle boucle jusqu'à ce qu'aucun nouveau point ne soit créé.

## Export

| Étape | Comportement |
|---|---|
| Mixage | Seulement si `foley` a tourné. Pour chaque son : `atrim` à la durée du point, fondu de sortie, gain, `adelay`. Puis `amix` avec `normalize=0` et `duration=first`, pour que la piste d'origine garde son niveau. |
| Sous-titres | `fr.srt` et `fr.vtt` ; `sme.srt` (dialogue + SME de chaque son réellement mixé dont `sme_actif` est vrai ; absent si aucun) ; `fr_contexte.srt`. Dans ce dernier, chaque note `<i>ℹ …</i>` commence à la fin de la réplique, dure 3,5 s, s'arrête avant la réplique suivante et est omise s'il reste moins de 1 s. |
| MP4 | `-c:v copy` (jamais de ré-encodage). Pistes `mov_text` titrées « Français », « SME », « Français + contexte », langue `fre`. |
| Passeport | `passport.json` et `passport.html` (Jinja2) : modules, IA ou humain, modèles, mode cloud, local ou simulé, sons, glossaire, temps mesurés, avertissements. |
