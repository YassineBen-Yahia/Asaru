# Sons de la bibliothèque

Enregistrements réels (voir `../records.yaml`). Trois sont de l'équipe :

| Fichier | Contenu |
|---|---|
| `ambiance_marches.mp3` | ambiance des marchés |
| `street_tone.mp3` | ambiance de rue |
| `adhan_tunis.mp3` | adhan (appel à la prière) à Tunis |

Pour ces trois-là, auteur, licence et lieu sont à compléter dans `records.yaml` quand on les connaît : rien n'est inventé.
Les huit fichiers `*_cc0.mp3` viennent de Freesound sous licence CC0 1.0 ; auteur et lien de chacun sont dans `records.yaml`.

Règles : enregistrements réels uniquement, licence CC0 ou enregistrement de l'équipe
avec accord écrit. Jamais de son synthétique présenté comme réel.
Récupération automatique d'autres sons : `python scripts/fetch_freesound.py` (nécessite `FREESOUND_API_KEY`).

`records.yaml` est importé dans la base SQLite au démarrage de l'API ; un son de l'équipe qui n'y figure plus
est retiré (jamais supprimé : les projets qui l'ont placé continuent d'exporter). Les sons publiés par leurs
créateurs depuis l'application ne passent pas par ce dossier : ils sont rangés dans
`apps/api/storage/library/<id>/` (non versionné).
