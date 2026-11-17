# Sons de la bibliothèque

Fichiers attendus (voir `../records.yaml`) :

| Fichier | Contenu | État |
|---|---|---|
| `souk_ambiance.wav` | ambiance de souk | **à ajouter** |
| `pas_pierre.wav` | pas sur la pierre | **à ajouter** |
| `youyous.wav` | youyous | **à ajouter** |

Règles : enregistrements réels uniquement, licence CC0 ou enregistrement de l'équipe
avec accord écrit. Jamais de son synthétique présenté comme réel.
Récupération automatique : `python scripts/fetch_freesound.py` (nécessite `FREESOUND_API_KEY`).

Ces trois sons sont ceux de l'équipe : `records.yaml` est importé dans la base SQLite au démarrage de
l'API. Les sons publiés par leurs créateurs depuis l'application ne passent pas par ce dossier : ils sont
rangés dans `apps/api/storage/library/<id>/` (non versionné).
