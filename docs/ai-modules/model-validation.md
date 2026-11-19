# Validation et sélection des modèles

## En mots simples

Un modèle n'est pas déclaré « meilleur » parce qu'il paraît convaincant sur une vidéo. ASARU conserve les clips, les annotations, les scores et les limites du test. La sélection reste `null` tant que les preuves ne permettent pas de comparer honnêtement plusieurs candidats.

Pour l'ASR, Monta est activé comme essai de prototype : son WER sur les 20 clips LinTO est de 0,0403, contre environ 0,38 pour les deux Whisper Groq testés. Il n'est pas encore le meilleur choix général validé, car un recouvrement entre LinTO et son entraînement n'est pas exclu et la latence CPU est élevée.

Pour la vision, Qwen est le modèle actif disponible mais n'est pas déclaré gagnant : le test complet des 40 images est soumis à la limite Groq et il faut un second candidat mesuré.

## Dans le code et les données

- `scripts/run_asr_benchmark.py` exécute un fournisseur sur le même manifeste et produit WER, CER et latence par clip.
- `scripts/eval_tunisian_vision_guide.py` compare les concepts détectés aux annotations visibles/négatives. Il sépare 26 images sources indépendantes de 14 variantes dérivées.
- `asaru/evaluation/selection.py` classe les candidats mais refuse une sélection normale lorsqu'il y a moins de deux candidats éligibles.
- `validation/measurements.json` est le registre des mesures reproductibles et des limites connues.
- `validation/selection.json` est généré à partir de ces mesures. L'ASR utilise une `product_override` explicitement motivée ; la vision reste `null`.

## Comment relancer

Depuis `apps/api` :

```powershell
uv run python scripts/run_asr_benchmark.py --provider faster_whisper
uv run python scripts/eval_tunisian_vision_guide.py
uv run python scripts/select_models.py validation/measurements.json validation/selection.json
```

Une future sélection défendable exige des données séparées de l'entraînement, des références relues et au moins deux modèles terminés sur le même protocole.
