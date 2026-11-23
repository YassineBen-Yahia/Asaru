# Validation et sélection des modèles

## En mots simples

Un modèle n'est pas déclaré « meilleur » parce qu'il paraît convaincant sur une vidéo. ASARU conserve les clips, les annotations, les scores et les limites du test. La sélection reste `null` tant que les preuves ne permettent pas de comparer honnêtement plusieurs candidats.

Pour l'ASR, Monta est activé comme essai de prototype : son WER sur les 20 clips LinTO est de 0,0403, contre environ 0,38 pour les deux Whisper Groq testés. Il n'est pas encore le meilleur choix général validé, car un recouvrement entre LinTO et son entraînement n'est pas exclu et la latence CPU est élevée.

Un second banc, hors LinTO, a été passé : 1 h de phrases lues de derja.ninja (290 extraits tirés au hasard parmi 10 160, autres voix et autres conditions d'enregistrement). Sur carte NVIDIA, Monta y fait un WER de 0,30 et un CER de 0,094, à peu près en temps réel. Ce chiffre ne sert pas à sélectionner : chaque enregistrement lit un numéro, le mot trois fois puis la phrase deux fois, donc le score retient la meilleure lecture (optimiste) ; les références sont celles du site, non relues, et une bonne part des « erreurs » sont des variantes d'orthographe de la darija ; les droits ne sont pas confirmés (usage interne, audio non versionné). Il montre surtout que le 0,04 de LinTO était flatteur.

Pour la vision, deux modèles travaillent ensemble sur chaque image clé : Qwen (via Groq ou les machines Ollama) décrit librement la scène, et SigLIP2, en local sur le processeur, repère 18 concepts visuels (mosquée, souk, porte traditionnelle, chott, amphithéâtre romain…). Sur les 26 photos sources de la collection `tunisia_visual_culture_v1`, mesurées concept par concept :

| Modèle | Précision | Rappel | F1 | Concepts trouvés |
|---|---|---|---|---|
| **Vision + SigLIP2 (réglage actuel)** | **0,97** | **0,77** | **0,86** | 30 sur 39, 1 erreur |
| SigLIP2 seul | 0,97 | 0,74 | 0,84 | 29 sur 39, 1 erreur |
| Qwen seul (guidé) | 1,00 | 0,56 | 0,72 | 22 sur 39, aucune erreur |

Un concept compte quand l'un des deux le trouve. Chaque concept a son propre seuil SigLIP2, choisi pour une précision d'au moins 0,9 ; chaque photo est jugée avec des seuils calculés sur les 25 autres. SigLIP2 traite une image en environ 0,2 s sur le processeur (une fois chargé, environ 15 s), sans quota ; Qwen garde son rôle propre : décrire ce qui n'est pas dans la liste (circulation, foule, pluie…), dont dépendent les bruitages. Un petit modèle de vision local (`qwen3-vl:4b` sur Ollama), essayé avec le même guide, ne nommait presque aucun concept : il n'est pas retenu.

## Dans le code et les données

- `scripts/run_asr_benchmark.py` exécute un fournisseur sur le même manifeste et produit WER, CER et latence par clip. `--allow-unreviewed` accepte des références non relues (le résultat le dit), `--best-window` note la suite de mots qui correspond le mieux à la référence quand l'extrait contient plus de parole qu'elle, `--max-audio-hours` limite la durée passée.
- `scripts/acquire_derja_ninja_eval.py` tire (graine fixe) et télécharge les extraits derja.ninja dans `validation/derja_ninja_eval_v1/`.
- `scripts/eval_tunisian_vision_guide.py` compare les concepts détectés aux annotations visibles/négatives. Il sépare 26 images sources indépendantes de 14 variantes dérivées. Le passage de Qwen sur les 40 images est `validation/tunisia_visual_culture_v1/qwen_guided_results_40.json` (les 26 photos sources sont toutes notées).
- `scripts/eval_siglip_concepts.py` mesure SigLIP2 sur les mêmes photos et avec la même notation (`zero-shot` : sans entraînement, seuils par photo laissée de côté ; `cv` : validation croisée sur un ensemble plus grand ; `trained`). Résultats dans `validation/tunisia_visual_culture_v2/results/`. Les seuils retenus pour l'application sont dans `data/vision/concepts.json`.
- `scripts/eval_vlm_concepts.py` passe un modèle de vision local (Ollama) avec le même guide.
- `asaru/evaluation/selection.py` classe les candidats mais refuse une sélection normale lorsqu'il y a moins de deux candidats éligibles.
- `validation/measurements.json` est le registre des mesures reproductibles et des limites connues.
- `validation/selection.json` est généré à partir de ces mesures. L'ASR utilise une `product_override` explicitement motivée ; la vision reste `null`.

## Comment relancer

Depuis `apps/api` :

```powershell
uv run python scripts/run_asr_benchmark.py --provider faster_whisper
uv run python scripts/acquire_derja_ninja_eval.py
uv run python scripts/run_asr_benchmark.py validation/derja_ninja_eval_v1/manifest.json validation/derja_ninja_eval_v1/asr_results_monta_1h.json --allow-unreviewed --best-window --max-audio-hours 1
uv run python scripts/eval_tunisian_vision_guide.py
uv run python scripts/fetch_vision_models.py        # extra vision-local
uv run python scripts/eval_siglip_concepts.py zero-shot
uv run python scripts/select_models.py validation/measurements.json validation/selection.json
```

Une future sélection défendable exige des données séparées de l'entraînement, des références relues et au moins deux modèles terminés sur le même protocole.
