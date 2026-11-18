# Modules IA d'ASARU

Cette documentation décrit les ajouts IA du prototype avec deux niveaux de lecture : d'abord le parcours en mots simples, puis les détails nécessaires pour maintenir le code.

| Partie | Rôle | Document |
|---|---|---|
| Orchestration et préparation | transforme une vidéo en audio et images utiles | [runtime-and-pipeline.md](runtime-and-pipeline.md) |
| Transcription et sous-titres | transcrit le dialogue tunisien et le traduit sans perdre les expressions | [asr-and-subtitles.md](asr-and-subtitles.md) |
| Vision, audio et bruitage | comprend les scènes, vérifie les sons et propose des enregistrements | [vision-audio-and-foley.md](vision-audio-and-foley.md) |
| Validation des modèles | mesure les modèles et empêche une sélection arbitraire | [model-validation.md](model-validation.md) |

## Règle de sécurité produit

L'IA ne modifie jamais silencieusement le film. Elle crée un point à valider : le créateur peut écouter le son proposé, le remplacer, le placer ou le rejeter. Seuls les points placés sont exportés.

## Où configurer les modèles

Les fournisseurs et les noms de modèles sont centralisés dans `apps/api/config/settings.yaml`. Les clés restent dans `apps/api/.env`, qui est ignoré par Git. Les poids locaux, notamment `apps/api/Tunisian asr model/`, sont également ignorés : le dépôt conserve le code de chargement et la configuration, jamais plusieurs gigaoctets de poids.
