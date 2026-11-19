# Rapport : géographie (culture matérielle / géographie)

## Fichiers produits

Une entrée par ligne de chaque CSV, toutes au format YAML du pipeline, avec `type: lieu`.

| Fichier | Entrées | Source |
|---|---|---|
| `regions.yaml` | 7 | regions.csv |
| `districts.yaml` | 5 | districts.csv |
| `gouvernorats.yaml` | 24 | governorates.csv |
| `delegations.yaml` | 279 | delegations.csv |
| `municipalites.yaml` | 338 | municipalities.csv |
| `villes.yaml` | 284 | cities.csv |
| `secteurs.yaml` | 2 083 | sectors.csv |
| `plans_eau.yaml` | 67 | water.csv |
| **Total** | **3 087** | |

- Les `id` reprennent l'identifiant du CSV : `gouvernorat_tn_61`, `delegation_3451`, `city_n287001619`, `water_r3969167`… Ils sont uniques, et on peut toujours retrouver la ligne d'origine.
- Les `formes` réunissent les noms en français, en anglais et en arabe (ainsi que `name_fr_ins` et `label_latin` quand ils existent). Les graphies latines sont en minuscules.
- Les notes sont **générées à partir des colonnes** : type de lieu, rattachement administratif, région, population de 2014 et 2024. Elles n'ajoutent aucun fait extérieur.

## Point d'attention pour le pipeline : les homonymes

Beaucoup de noms de lieux sont aussi **des mots courants**, ou reviennent dans plusieurs gouvernorats. Par exemple :
- **البساتين** (« les vergers ») : 11 entrées ;
- **القصر** (« le palais ») : 10 ;
- **المدينة** (« la ville », « la médina ») : 9 ;
- **الزهور**, **العين**, **النور**, **الجديدة**, **فرحات حشاد**…

Si le pipeline cherche toutes ces formes dans les sous-titres, il produira beaucoup de faux points Sens.

Le fichier `_homonymes.txt` liste les 536 formes partagées par au moins 3 entrées.

**Ma recommandation pour la démo :** charger seulement `gouvernorats`, `regions`, `villes` et `plans_eau` pour la détection. Garder `delegations`, `municipalites` et surtout `secteurs` comme référentiel, sans en faire des points Sens.

## Doublons présents dans les sources (conservés tels quels)

Vous avez demandé une entrée par ligne : ces doublons sont donc gardés, à dédoublonner éventuellement à la fusion.
- `municipalities.csv` : **Ben Arous** (municipality-7209941 et municipality-7304421) et **Fouchana** (municipality-7209947 et municipality-7209948) apparaissent deux fois.
- `water.csv` : **Sebkhet Boujmel**, dans le gouvernorat de Sfax, apparaît deux fois (w31831861 et w37293505). Deux sebkhas portent aussi le même nom à Médenine.
- **Lignes incomplètes** :
  - `water-w22741868` n'a qu'un nom arabe (بحيرة غدير القلة) ;
  - la ville `city-n12635329133` n'a qu'un nom arabe (رحال) ;
  - trois plans d'eau n'ont pas de nom arabe.
