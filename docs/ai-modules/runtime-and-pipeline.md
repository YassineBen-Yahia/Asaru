# Préparation et orchestration

## En mots simples

Quand une vidéo arrive, ASARU prépare une version audio légère et sélectionne quelques images importantes. Il ne demande pas à la vision de regarder toutes les images du film : il prend une image environ toutes les huit secondes et ajoute les changements de plan. Cela rend l'analyse plus rapide sans oublier les moments visuellement nouveaux.

Le créateur choisit Sous-titres, Culture et/ou Foley. Le pipeline ajoute automatiquement les étapes indispensables. Par exemple, Foley entraîne la préparation, l'analyse des images et l'analyse audio.

## Dans le code

- `asaru/core/pipeline.py` est le registre des modules et résout leurs dépendances dans un ordre stable.
- `asaru/modules/prepare/module.py` crée un WAV mono 16 kHz avec FFmpeg et enregistre les images retenues et leurs horodatages.
- `asaru/core/media.py` sélectionne les images régulières et les changements de scène ; `keyframe_interval_s`, `scene_change_threshold` et `detail_window_s` vivent dans `config/settings.yaml`.
- `asaru/modules/base.py` fournit le `Context` partagé. Les adaptateurs (ASR, LLM, vision, audio) sont créés à la demande et les artefacts sont enregistrés après chaque module.

Les résultats intermédiaires sont conservés dans le projet : `prepare.json`, transcription, sous-titres et `sound_events.json`. Le cache disque évite de refaire un appel identique à un fournisseur.

## Dépendances

```text
foley -> sound_analysis -> prepare
subtitles -> transcription -> prepare
culture -> transcription + sound_analysis -> prepare
```

Les fournisseurs utilisés sont inscrits dans le projet afin que le passeport d'export puisse indiquer ce qui a réellement tourné.

Les modules tournent l'un après l'autre. À l'intérieur d'un module, les appels indépendants au LLM ou à la vision (lots d'images, lots de sous-titres, les deux appels de la culture) peuvent partir en même temps sur plusieurs PC : voir [Calcul réparti](../calcul-reparti.md).
