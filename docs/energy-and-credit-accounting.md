# Énergie, empreinte et crédits par vidéo

## Objectif

Chaque analyse ASARU doit produire deux informations différentes et lisibles :

1. un **devis en crédits**, connu et accepté avant l'envoi de la vidéo ;
2. une **estimation d'empreinte carbone par vidéo**, calculée après le pipeline à partir des mesures énergétiques réellement observées.

Les crédits sont une unité de facturation du produit. Les watt-heures (Wh) sont une unité physique. Ils ne doivent pas être confondus : une estimation environnementale imparfaite ne doit pas créer une dette surprise pour la créatrice.

## État du prototype

Le pipeline enregistre maintenant, pour chaque module exécuté **et pour l'export**, la durée et une mesure GPU locale lorsque `nvidia-smi` est disponible. La mesure est étiquetée `mesure_locale_partielle` : elle couvre la puissance GPU au-dessus du repos, pas encore CPU, RAM, écran, réseau ou cloud. Si la mesure est indisponible, l'artefact indique `non_mesure` au lieu d'inventer un nombre.

Les Wh restent dans le journal technique du projet. L'éditeur ne les affiche pas. Le passeport affiche seulement les grammes de CO₂e, le facteur utilisé et les étapes couvertes.

## Décisions produit

| Décision | Règle | Pourquoi |
|---|---|---|
| Prix prévisible | Le créateur accepte le devis avant l'import ; le débit est ce montant, jamais davantage. | Une vidéo longue ou une panne ne doit pas donner lieu à un prix inconnu. |
| Empreinte après exécution | Le passeport éthique affiche le CO₂e estimé par module et au total, export inclus. | Les mesures nécessitent la durée réelle, le matériel et les appels réellement effectués. |
| Mesuré ≠ estimé | Chaque valeur porte `mesure_locale`, `profil_cloud` ou `non_mesure`. | Ne pas présenter une approximation cloud comme une mesure physique. |
| Modules choisis seulement | Un module non choisi ne consomme ni crédits d'analyse ni énergie attribuée. Les dépendances internes sont comptées dans le module qui les demande. | Récompenser un usage proportionné : sous-titres seuls ne lancent pas AudioSet ni la vision. |
| Échec | Une analyse échouée est remboursée ; son énergie éventuellement mesurée reste dans le journal technique, mais n'est pas attribuée comme un service rendu. | Le crédit paie le résultat utilisable, pas l'échec technique. |
| Données cloud | Sans métrique publique du fournisseur, ASARU donne une fourchette ou `non_mesure`, jamais une valeur prétendue exacte. | Un nombre très précis sans télémétrie est trompeur. |

## Ce qui est mesuré localement

Sur une machine locale, la méthode est l'intégration de la puissance au cours du temps. C'est la même famille de méthode que CodeCarbon : il échantillonne CPU, GPU et RAM puis additionne `puissance × durée`, avec des compteurs matériels lorsque disponibles et des estimations de repli autrement.[^codecarbon-method]

Pour un projet `p`, à l'intervalle d'échantillonnage `Δt` :

```text
E_IT,p (Wh) = Σt [
  max(0, P_GPU(t) − P_GPU,repos)
  + max(0, P_CPU(t) − P_CPU,repos)
  + P_RAM,attribuée(t)
] × Δt / 3600
```

- `P_GPU(t)` : watts GPU lus via NVML pour une carte NVIDIA ;
- `P_CPU(t)` : compteur matériel Windows/Linux quand disponible, sinon puissance estimée selon charge ;
- `P_RAM,attribuée(t)` : RAM attribuée au processus ; c'est généralement une estimation ;
- `P_* ,repos` : moyenne mesurée avant le travail. La soustraire évite d'attribuer au projet la consommation de base d'un ordinateur déjà allumé.

Le résultat doit conserver les composantes séparées :

```text
E_IT,p = E_GPU,p + E_CPU,p + E_RAM,p
```

### Infrastructure

La consommation totale d'un datacenter inclut refroidissement et infrastructure. Elle s'exprime avec le PUE :

```text
E_total,p = E_IT,p × PUE
```

Sur l'ordinateur de la créatrice, ASARU affiche `PUE = 1,00` et appelle le résultat **énergie informatique locale** : nous ne connaissons pas la consommation du logement, de l'écran ou du réseau. Pour un fournisseur cloud, un PUE ne peut être appliqué que s'il est publié par ce fournisseur et pour une période identifiable. À titre d'exemple méthodologique, Google publie un PUE moyen 2025 de 1,09 ; cette valeur ne doit pas être réutilisée pour Groq ou un autre fournisseur.[^google-pue]

## Étapes du pipeline

Chaque module est mesuré indépendamment afin que le passeport puisse expliquer l'impact d'une décision.

| Module ASARU | Unité de travail à journaliser | Attribution |
|---|---|---|
| `prepare` | secondes vidéo, images clés extraites | CPU local ; fait une fois |
| `transcription` | secondes audio réellement transcrites | GPU/CPU local avec Monta ; profil cloud si Groq |
| `subtitles` | segments et tokens entrée/sortie | profil cloud LLM ou mesure locale |
| `culture` | segments, observations et tokens | profil cloud LLM ou mesure locale |
| `sound_analysis` | fenêtres audio et images analysées | GPU/CPU local + vision/LLM selon fournisseur |
| `foley` | nombre de suggestions et recherche locale | généralement CPU ; pas de modèle si recherche par mots-clés |

Le traitement sparse déjà en place (images clés et fenêtres ciblées) réduit directement le nombre d'images et de secondes audio dans cette table.

## Modèles cloud : formule de profil, pas fausse mesure

Un fournisseur d'API ne donne généralement pas les watts de la machine qui a traité une requête. Lorsque des profils calibrés sont disponibles, ASARU utilise :

```text
E_cloud,p (Wh) = Σm PUE_m × (
  e_audio,m × secondes_audio,m
  + e_image,m × images,m
  + e_in,m × tokens_entrée,m
  + e_out,m × tokens_sortie,m
)
```

Les coefficients `e_*` sont stockés avec : modèle, version, région, date, jeu de calibration, médiane, P10, P90 et source. Ils ne sont valides que pour ce contexte. Sans coefficient validé, la sortie est :

```text
energie_wh: null
statut: "non_mesure"
raison: "Le fournisseur ne publie pas la télémétrie d'inférence nécessaire."
```

Cette prudence suit les limites explicitement décrites par CodeCarbon : les compteurs matériels donnent de meilleures mesures, tandis que les estimations dépendent des données disponibles.[^codecarbon-accuracy]

## Conversion carbone du passeport

L'énergie est mesurée en interne ; le CO₂e est l'indicateur public du passeport :

```text
CO2e_p (g) = E_total,p (kWh) × intensité_carbone (gCO2e/kWh)
```

Pour cette première version locale tunisienne, ASARU utilise le facteur national annuel moyen **560 gCO₂e/kWh (2025)**.[^tunisia-grid] Il est enregistré dans chaque passeport avec le pays, l'année et la méthode, afin que le calcul reste vérifiable. Il ne représente ni un facteur horaire, ni une mesure du cloud. La formule est celle documentée par CodeCarbon.[^codecarbon-method]

## Formule de crédits par vidéo

### Devis avant l'analyse

Pour une vidéo de durée `D` et un module sélectionnable `m` :

```text
minutes(D) = max(1, ceil(D / 60))
crédits_base,p = Σm [ minutes(D) × tarif_m ]
```

`tarif_m` est configuré dans `billing.analyse_par_minute`. Les étapes internes (`prepare`, transcription partagée, analyse audio partagée) ne sont jamais facturées deux fois.

Quand ASARU disposera de profils énergétiques validés, un facteur d'efficacité documenté pourra être ajouté, sans modifier le prix déjà accepté :

```text
facteur_énergie,p = clamp(0,5 ; E_estimée,p / E_référence,p ; 2,0)
crédits_estimés,p = max(1, ceil(crédits_base,p × facteur_énergie,p))
```

- `E_référence,p` : médiane mesurée sur le jeu de calibration pour la même durée, les mêmes modules, le même matériel et la même version de modèle ;
- `clamp(0,5 ; x ; 2,0)` : borne l'effet pour qu'une incertitude de mesure ne divise pas ou ne double pas brutalement le prix ;
- avant validation des profils, `facteur_énergie = 1`, donc la formule actuelle de crédits reste la source de vérité.

La mise en production d'un facteur différent de 1 exige une validation produit et une mise à jour visible des tarifs. Cette règle empêche de transformer des estimations environnementales encore fragiles en tarification arbitraire.

### Rapport au solde initial

Au moment où le créateur voit le devis, ASARU calcule :

```text
solde_initial = crédits disponibles avant le débit
reste_après = solde_initial − crédits_estimés,p
part_du_solde (%) = 100 × crédits_estimés,p / solde_initial
```

Le devis ne peut être accepté que si `reste_après ≥ 0`. Si `solde_initial = 0`, le pourcentage est affiché comme indisponible, jamais comme une division par zéro. Les crédits gratuits du pack d'inscription suivent les règles existantes : ils paient le traitement, mais pas l'achat d'un son payant.

Exemple : 50 crédits initiaux, vidéo de 92 s, sous-titres (3 crédits/minute) et culture (2 crédits/minute).

```text
minutes = ceil(92 / 60) = 2
crédits_base = 2 × (3 + 2) = 10
facteur_énergie = 1 tant que les profils ne sont pas validés
crédits_estimés = 10
reste_après = 50 − 10 = 40
part_du_solde = 10 / 50 = 20 %
```

## Format de passeport par vidéo

Après analyse, le passeport doit inclure une structure de ce type :

```json
{
  "energie": {
    "emissions_gco2e": 1.9152,
    "facteur_gco2e_kwh": 560.0,
    "pays": "Tunisie",
    "annee": 2025,
    "modules": [
      {"module": "transcription", "emissions_gco2e": 1.176, "duration_s": 24.2, "status": "mesure_locale_partielle"},
      {"module": "export", "emissions_gco2e": 0.7392, "duration_s": 8.1, "status": "mesure_locale_partielle"}
    ],
    "mention": "estimation partielle : GPU local mesuré, converti avec le facteur moyen tunisien 2025"
  }
}
```

Les Wh n'apparaissent pas dans le passeport. Une absence de mesure produit `emissions_gco2e: null`, avec la mention `non mesurée`.

## Calibration obligatoire avant tarification énergétique

Les valeurs de référence ne sont pas inventées. Pour chaque combinaison matériel/modèle :

1. constituer un jeu indépendant d'au moins 30 vidéos, réparties par durée, dialogue seul, musique, bruit urbain et plusieurs locuteurs ;
2. exécuter chaque vidéo au moins cinq fois dans les mêmes conditions ;
3. enregistrer Wh GPU/CPU/RAM, durée, version de modèle, pilote, température et charge concurrente ;
4. publier médiane, P10, P90 et taux d'échec ;
5. invalider le profil après changement de GPU, pilote, modèle, précision (`float16`, `int8`) ou fournisseur.

Le rapport doit distinguer mesure locale, estimation de profil cloud et valeur inconnue. Une moyenne seule masque l'incertitude ; P10/P90 permettent de la présenter honnêtement.

## Références

[^codecarbon-method]: [CodeCarbon — Methodology](https://docs.codecarbon.io/3.3/explanation/methodology/), consulté le 19 novembre 2026. Décrit l'intégration CPU/GPU/RAM, l'échantillonnage de puissance, le PUE et la formule énergie × intensité carbone.
[^codecarbon-accuracy]: [CodeCarbon — Accuracy and validation](https://docs.codecarbon.io/latest/explanation/accuracy/), consulté le 19 novembre 2026. Distingue compteurs matériels et estimations de repli.
[^google-pue]: [Google Data Centers — Power Usage Effectiveness](https://www.datacenters.google/efficiency/), consulté le 19 novembre 2026. Publie un PUE moyen annuel mondial de 1,09 pour 2025 ; cette valeur est spécifique à Google.
[^green-algorithms]: [Lannelongue et al., Green Algorithms](https://doi.org/10.1002/advs.202100707), *Advanced Science*, 2021. Méthode évaluée par les pairs combinant matériel, durée, PUE et intensité électrique.
[^tunisia-grid]: [Africa API — Tunisia grid carbon intensity](https://africa-api.com/data/tunisia/grid-carbon-intensity), consulté le 19 novembre 2026. Source du facteur national annuel tunisien 2025 repris ici ; il doit être revu à chaque nouvelle année de référence.
