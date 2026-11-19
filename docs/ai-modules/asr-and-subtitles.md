# ASR tunisien et sous-titres

## En mots simples

ASARU extrait le dialogue, le transcrit par segments horodatés, puis produit des sous-titres français lisibles. Le modèle tunisien local de Monta est le réglage actif du prototype : il conserve l'audio sur la machine et a obtenu le meilleur score sur le jeu LinTO disponible. Ce choix reste un essai de prototype, car ce jeu peut recouvrir les données de fine-tuning du modèle.

La traduction ne traduit pas aveuglément mot à mot. Lorsqu'une expression du glossaire est présente, son sens français court est envoyé au modèle de sous-titrage comme indice. Le créateur garde toujours la possibilité de modifier le résultat dans l'éditeur.

## Dans le code

- `asaru/core/asr.py` contient les adaptateurs `GroqWhisper` et `FasterWhisperASR`. Ils ont la même sortie : une liste de segments `{start, end, text}`.
- `FasterWhisperASR` charge le chemin configuré dans `models.faster_whisper.asr`. Il exige `pip install -e ".[local-asr]"` (depuis `apps/api`) et son checkpoint local est ignoré par Git.
- `asaru/modules/transcription/module.py` publie les segments en conservant leurs horodatages.
- `asaru/modules/translation/module.py` cherche les entrées du glossaire par segment avec `glossary_hints`, envoie seulement `forme`, `type` et `sens_fr` au LLM, puis normalise le résultat.
- `normalize_lines` garantit au plus deux lignes, 42 caractères par ligne, 1 à 6 secondes à l'écran et aucun chevauchement.
- `asaru/core/llm.py` gère les réponses JSON structurées et une reprise lorsqu'un fournisseur refuse un format JSON strict.

## Configuration et limites

`asr.language` vaut actuellement `ar`, donc la validation existante couvre de l'arabe écrit, pas encore le mélange français/darija ou la darija latine. Avant une affirmation de qualité générale, il faut un jeu séparé de clips relus, avec différents locuteurs, niveaux de bruit et alternance français/arabe/darija.

Les mesures et la décision sont documentées dans `apps/api/validation/measurements.json` et `selection.json`.
