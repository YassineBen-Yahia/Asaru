# Calcul réparti : plusieurs PC pour une analyse

## En une minute

Avec Ollama, l'analyse est lente parce que presque tout le temps passe dans **un seul modèle** (`qwen3-vl:4b-instruct`, le modèle de `models.ollama` dans `settings.yaml`), qui sert à la fois au LLM (sous-titres, notes culturelles) et à la vision (description des images). Sur une seule carte de 4 à 6 Go qui garde aussi Whisper, ce modèle déborde sur le processeur et chaque appel est long.

**Pour le mettre en place, suivez [« Pas à pas : 3 PC »](#pas-à-pas--3-pc) ci-dessous.**

Le calcul réparti ne rend **aucun appel plus rapide**. Il fait **plusieurs appels en même temps, sur plusieurs PC**, qui ont tous le même modèle :

- la vision décrit les images clés **par lots de 3** ; chaque lot part sur une machine libre ;
- les sous-titres sont traduits **par lots de 40 répliques** ; chaque lot part sur une machine libre ;
- les notes culturelles font **deux appels indépendants** (notes du glossaire, détection d'autres références) : ils partent en même temps.

Le PC principal (celui qui lance l'API) garde la transcription (Whisper tunisien), la reconnaissance des sons (YAMNet, sur le processeur) et, avec l'extra `vision-local`, les concepts visuels SigLIP2 et la recherche des sons par le sens (sur le processeur aussi) : ils sont rapides et les fichiers sont déjà là. Les concepts SigLIP2 sont calculés **pendant** que les machines Ollama décrivent les images, ils n'allongent donc pas l'analyse.

**Avec une seule machine, rien ne change**, sauf un détail : sans machine déclarée, ASARU appelle l'adresse unique d'Ollama comme avant, un appel à la fois. Le détail : la vision envoie maintenant ses images à Ollama par lots de 3, au lieu de toutes en une requête (réglable, voir « Limites »).

## Schéma

```mermaid
flowchart LR
    subgraph P1["PC principal (Louay)"]
        WEB[Interface web<br/>apps/web] --> API[API + pipeline<br/>apps/api]
        API --> ASR[Transcription<br/>Whisper tunisien, local]
        API --> YAM[Reconnaissance des sons<br/>YAMNet, processeur]
        API --> SIG[Concepts visuels SigLIP2<br/>et recherche des sons, processeur]
        API --> REP["Répartiteur<br/>core/workers.py"]
        REP --> O1[Ollama · qwen3-vl:4b-instruct]
    end
    REP == "réseau privé chiffré (Tailscale)<br/>port 11434 seulement" ==> O2
    REP ==> O3
    REP ==> O4
    subgraph P2["PC 2"]
        O2[Ollama · même modèle]
    end
    subgraph P3["PC 3"]
        O3[Ollama · même modèle]
    end
    subgraph P4["PC 4 (le plus lent, en dernier)"]
        O4[Ollama · même modèle]
    end
```

Ce que fait le répartiteur, pour chaque appel au LLM ou à la vision :

```mermaid
flowchart TD
    A[Un module a des appels indépendants<br/>lots d'images, lots de répliques, 2 appels culture] --> B{Une machine libre ?}
    B -- "oui : la moins chargée,<br/>la première de la liste à égalité" --> C[Appel envoyé à cette machine<br/>une seule requête à la fois par carte]
    B -- non --> W[Attendre qu'une machine se libère] --> B
    C --> D{Réponse ?}
    D -- oui --> E[Résultat remis à sa place<br/>l'ordre ne change jamais]
    D -- "éteinte, injoignable en 10 s,<br/>erreur, modèle absent" --> F[Machine évitée 60 s<br/>même appel sur la suivante]
    F --> B
```

Si toutes les machines échouent, l'appel est retenté après une courte attente (comme avant avec une seule machine), puis l'analyse échoue avec le message de chaque machine.

## Ce qui a été fait

| Fichier | Rôle |
|---|---|
| `apps/api/asaru/core/workers.py` | **nouveau** : le répartiteur. Une file commune à tout le serveur : une requête à la fois par machine, la première machine de la liste est préférée, une machine en panne est sautée. |
| `apps/api/asaru/core/parallel.py` | **nouveau** : lance des appels indépendants en même temps et rend les résultats dans l'ordre. Avec une machine : un par un, comme avant. |
| `apps/api/asaru/core/llm.py`, `core/vision.py` | passent par le répartiteur. La vision découpe les images en lots (`vision_batch_size`). |
| `apps/api/asaru/modules/translation/module.py` | lots de sous-titres en parallèle. |
| `apps/api/asaru/modules/culture/module.py` | les deux appels en parallèle ; les points sont créés après, dans le même ordre (mêmes identifiants). |
| `apps/api/asaru/core/config.py`, `config/settings.yaml`, `.env.example` | la configuration (section `distributed`, variable `ASARU_OLLAMA_URLS`). |
| `apps/api/asaru/core/worker_check.py`, `scripts/check_workers.py` | **nouveau** : vérifie chaque machine en 30 secondes. |
| `apps/api/scripts/bench_distributed.py` | **nouveau** : mesure une analyse complète avec 1, 2, 3… machines et affiche le tableau comparatif. |
| `apps/api/tests/test_distributed.py` | **nouveau** : 23 tests, avec de vrais petits serveurs HTTP qui jouent les machines (lente, en panne, sans le modèle, modèle qui déborde sur le processeur). Ils vérifient aussi qu'une analyse donne **exactement le même résultat** avec 1 ou 3 machines. |

Rien n'a changé dans l'API web, la base de données, le passeport ou l'interface.

## Pas à pas : 3 PC

Trois PC : le **PC principal** (le vôtre : il lance l'API, l'interface, la transcription et SigLIP2) et **deux PC
d'aide** (PC 2 et PC 3), qui prêtent leur carte graphique par Ollama. Comptez 30 minutes de préparation, dont le
téléchargement du modèle (3,3 Go par PC), puis une heure de mesures si vous voulez le tableau comparatif.

### Étape 1 : sur PC 2 et PC 3

**Raccourci :** une fois Tailscale installé et connecté (point 2), le script
[`apps/api/scripts/preparer_pc_aide.ps1`](../apps/api/scripts/preparer_pc_aide.ps1) fait les points 1, 3, 4 et 5 et
affiche la ligne à donner au PC principal. Copiez-le sur le PC, puis dans PowerShell **administrateur** :

```powershell
powershell -ExecutionPolicy Bypass -File preparer_pc_aide.ps1
```

(Sans Tailscale : ajoutez `-Adresse <adresse de ce PC> -PcPrincipal <adresse du PC principal>`.) Il reste le point 6,
depuis le PC principal. Le détail, si vous préférez le faire à la main :

1. **Installer [Ollama](https://ollama.com)** (version 0.40 ou plus récente : `ollama --version`), puis télécharger
   **le même modèle que le PC principal** :
   ```powershell
   ollama pull qwen3-vl:4b-instruct
   ```
   Prenez bien la variante `-instruct` : `qwen3-vl:4b` (sans suffixe) raisonne avant de répondre et a renvoyé
   des réponses vides pendant nos essais. Tous les PC doivent avoir le modèle écrit dans `models.ollama` de
   `apps/api/config/settings.yaml` (aujourd'hui `qwen3-vl:4b-instruct` pour le LLM et la vision).

2. **Relier les PC par un réseau privé.** Deux possibilités :
   - **Tailscale (recommandé)** : installer [Tailscale](https://tailscale.com) **sur les trois PC** et rejoindre le
     même réseau (une personne le crée et invite les autres). `tailscale ip -4` donne l'adresse de chaque PC
     (`100.x.y.z`). Fonctionne même si les PC ne sont pas sur le même Wi-Fi.
   - **Même Wi-Fi, sans Tailscale** : seulement sur un réseau à vous (le partage de connexion d'un téléphone),
     jamais sur le Wi-Fi d'un lieu public. `ipconfig` donne l'adresse IPv4 de chaque PC (`192.168.x.y`).

3. **Faire écouter Ollama sur cette adresse seulement** (PowerShell, adresse du PC lui-même) :
   ```powershell
   setx OLLAMA_HOST "100.x.y.z:11434"
   setx OLLAMA_KEEP_ALIVE "-1"
   setx OLLAMA_CONTEXT_LENGTH "8192"
   ```
   (`OLLAMA_CONTEXT_LENGTH` : 4 096 jetons par défaut, trop court pour un lot de 40 répliques ou les notes d'un long
   extrait.) Puis **quitter Ollama** depuis son icône près de l'horloge, et le relancer (les variables ne sont lues qu'au
   démarrage). Avec Tailscale, Tailscale doit être connecté **avant** de lancer Ollama, sinon Ollama ne trouve pas
   l'adresse. `OLLAMA_KEEP_ALIVE=-1` garde le modèle sur la carte entre deux analyses (sans lui, Ollama le décharge
   après 5 minutes sans appel et l'analyse suivante attend qu'il se recharge).

4. **Ouvrir le port 11434 au réseau privé seulement** (PowerShell **administrateur**) :
   ```powershell
   New-NetFirewallRule -DisplayName "Ollama via Tailscale" -Direction Inbound -Protocol TCP -LocalPort 11434 -RemoteAddress 100.64.0.0/10 -Action Allow
   ```
   Sans Tailscale, mettez l'adresse du PC principal à la place de `100.64.0.0/10`. Si Windows propose d'autoriser
   Ollama sur les réseaux **publics**, refusez. **Ne redirigez jamais le port 11434 sur une box** : Ollama n'a pas
   de mot de passe (voir « Sécurité »).

5. **Empêcher la mise en veille** pendant les essais (Paramètres → Système → Alimentation, ou
   `powercfg /change standby-timeout-ac 0` sur secteur) : un PC en veille est sauté au bout de 10 s.

6. **Vérifier depuis le PC principal** que chaque PC répond :
   ```powershell
   curl.exe http://100.x.y.z:11434/api/version
   ```
   Une ligne `{"version":"…"}` = c'est bon. Sinon, voir « Dépannage » en bas.

### Étape 2 : sur le PC principal

1. **Le même modèle**, pour que votre PC serve aussi : `ollama pull qwen3-vl:4b-instruct`. Ollama reste sur
   `localhost`, rien d'autre à régler pour lui.

2. **Déclarer les machines** dans `apps/api/.env`, **la plus rapide en premier**. Mettez votre PC en dernier : sa
   carte garde déjà Whisper pour la transcription (≈ 5 Go en float16), il reste peu de place pour le modèle :
   ```bash
   ASARU_OLLAMA_URLS=pc2=100.a.b.c,pc3=100.d.e.f,moi=localhost
   ```

3. **Choisir le rôle des PC** dans `apps/api/config/settings.yaml`, section `providers` :
   - **Toute l'analyse sur les 3 PC** (rien ne part vers Groq) : `llm: ollama` et `vision: ollama`.
   - **Groq d'abord** (réglage actuel, `llm: groq`, `vision: groq`, `fallback.provider: ollama`) : les 3 PC ne
     servent que quand Groq demande d'attendre (voir plus bas, « Groq d'abord »).

   Les deux scripts de l'étape 3 n'ont pas besoin de ce réglage : leur option `--ollama <modèle>` passe leur propre
   passage sur Ollama, sans toucher au fichier.

### Étape 3 : vérifier les machines (1 minute)

Depuis `apps/api`, avec le venv (`.venv\Scripts\python` sous Windows) :

```powershell
.venv\Scripts\python scripts\check_workers.py --ollama qwen3-vl:4b-instruct
```

Pour chaque machine : joignable, version d'Ollama, modèle présent, temps d'une petite réponse et **part du modèle
sur la carte graphique**. Moins de 100 % = le modèle déborde sur le processeur, cette machine sera lente (mettez-la
plus loin dans la liste). Code de sortie 1 si une machine n'est pas prête.

### Étape 4 : mesurer le gain (facultatif, environ 1 heure)

Voir [« Le test »](#le-test-environ-40-minutes-dont-30-où-lordinateur-travaille-seul) : le même clip avec 1, 2 puis
3 machines, et le tableau qui les compare.

### Étape 5 : s'en servir

Lancez l'API et l'interface comme d'habitude, puis analysez un film : les mêmes machines servent. Le journal de
l'API affiche chaque appel et la machine qui l'a fait (`ollama/vision -> pc2 : 12.3 s`).

**Avant de montrer le film d'un vrai utilisateur** : les autres PC voient ses images clés et le texte de ses
dialogues, et l'interface dit encore qu'Ollama « reste sur cet ordinateur » (voir « Limites »).

## Configurer : 1, 2, 3 ou 4 machines

Tout se règle sur le **PC principal**, dans `apps/api/.env`, en **une ligne** :

```bash
# une machine (comme avant) : laisser vide
ASARU_OLLAMA_URLS=

# deux machines
ASARU_OLLAMA_URLS=pc2=100.64.0.2,louay=localhost

# quatre machines : les deux cartes de 6 Go d'abord, le PC principal (4 Go), puis le plus lent
ASARU_OLLAMA_URLS=pc2=100.64.0.2,pc3=100.64.0.3,louay=localhost,pc4=100.64.0.4
```

- `nom=adresse` ou l'adresse seule. Le port `11434` et `/v1` sont ajoutés si on ne les écrit pas. Les adresses `100.x.y.z` sont des exemples : chaque PC donne la sienne avec `tailscale ip -4`.
- **L'ordre compte** : à égalité, la première machine est choisie. Mettez la plus rapide en tête et la plus lente à la fin. Le PC principal n'est pas forcément le premier : sa carte garde aussi Whisper pour la transcription, il reste donc moins de place pour le modèle.
- Les mêmes machines servent au LLM et à la vision. Pour des listes différentes par rôle (par exemple la vision sur deux PC seulement), écrivez-les dans `config/settings.yaml`, section `distributed.workers.ollama.llm` / `.vision` (laissez alors `ASARU_OLLAMA_URLS` vide).
- **Toutes les machines d'un rôle doivent avoir le même modèle**, celui de `models.ollama` dans `settings.yaml`. Les noms de modèles restent là, nulle part ailleurs.

Pour que l'**application** (l'interface web) utilise Ollama, `config/settings.yaml` doit dire `providers.llm: ollama`, `providers.vision: ollama`, et `models.ollama.llm` / `models.ollama.vision` = le modèle (aujourd'hui `qwen3-vl:4b-instruct` pour les deux). Les deux scripts de test n'en ont pas besoin : leur option `--ollama qwen3-vl:4b-instruct` fait ce réglage pour leur propre passage, sans toucher au fichier. Pour changer de modèle, changez-le dans `settings.yaml` **et** faites `ollama pull` du nouveau sur chaque PC.

Réglages fins (dans `settings.yaml`, rarement utiles) :

| Réglage | Par défaut | Effet |
|---|---|---|
| `distributed.vision_batch_size` | 3 | images par requête de vision. `0` = toutes en une requête (l'ancien comportement avec Ollama). |
| `distributed.cooldown_s` | 60 | temps pendant lequel une machine en échec est évitée. |
| `http.connect_timeout_s` | 10 | délai au-delà duquel un PC injoignable est sauté. |
| `subtitles.batch_size` | 40 | répliques par appel de sous-titres. Plus petit = plus de lots à répartir, mais moins de contexte par lot. |
| `http.timeout_s` | 120 | temps maximum d'une réponse. À monter (300) si un modèle trop gros pour la carte dépasse ce délai. |
| `parallel` d'une machine (`{url, name, parallel}`) | 1 | requêtes envoyées en même temps à cette machine. Garder 1 avec une seule carte. |

Un 4ᵉ PC (ou plus) se prépare exactement comme PC 2 et PC 3 (« Pas à pas », étape 1) et s'ajoute à la liste.

## Le test (environ 40 minutes, dont 30 où l'ordinateur travaille seul)

Depuis `apps/api` sur le PC principal, avec le venv (`.venv\Scripts\python` sous Windows). **Arrêtez l'API web pendant les mesures** : elle garde Whisper sur la carte et fausserait le temps de transcription.

1. **Vérifier les machines** (1 minute) :
   ```powershell
   .venv\Scripts\python scripts\check_workers.py --ollama qwen3-vl:4b-instruct
   ```
   Pour chaque machine : joignable, version d'Ollama, modèle présent, temps d'une petite réponse et **part du modèle sur la carte graphique**. Moins de 100 % = le modèle déborde sur le processeur, cette machine sera lente. Code de sortie 1 si une machine n'est pas prête.

2. **Mesurer** avec 1, 2 puis 3 machines, sur le même clip (n'importe quelle vidéo : par exemple celle d'un projet déjà importé, `storage\projects\<id>\video.mp4`, ou `make test-video`). `--machines N` garde les N premières de la liste, donc « 1 PC » mesure la meilleure machine seule :
   ```powershell
   .venv\Scripts\python scripts\bench_distributed.py <video.mp4> --ollama qwen3-vl:4b-instruct --machines 1 --label "1 PC"
   .venv\Scripts\python scripts\bench_distributed.py <video.mp4> --ollama qwen3-vl:4b-instruct --machines 2 --label "2 PC"
   .venv\Scripts\python scripts\bench_distributed.py <video.mp4> --ollama qwen3-vl:4b-instruct --machines 3 --label "3 PC"
   ```
   Avec un 4ᵉ PC dans la liste, ajoutez `--machines 4 --label "4 PC"`. La durée d'un passage dépend du clip et des cartes : les chiffres ci-dessous ont été mesurés avec l'ancien modèle (gemma4), à refaire avec `qwen3-vl:4b-instruct`.
   Si le temps le permet, un dernier passage avec `--machines 3 --lots-sous-titres 3 --label "3 PC, lots de 3"` montre ce que le découpage des sous-titres ajoute (voir « Ce qu'on peut attendre »). `--lots-images N` fait de même pour les images par requête.

   Chaque passage charge d'abord le modèle sur chaque machine (non compté), puis lance l'analyse complète dans un dossier à part (`storage/bench/`). Les comptes, les projets et les crédits ne sont pas touchés. Le cache est neuf, donc le LLM et la vision sont vraiment appelés. Seule la transcription est reprise du passage précédent, puisqu'elle ne dépend pas des machines (`--asr-neuf` pour la refaire). Pendant l'analyse, le journal affiche chaque appel et la machine qui l'a fait (`ollama/vision -> pc2 : 12.3 s`).

3. **Lire le tableau** : il s'affiche à la fin de chaque passage et compare tous les passages faits sur cette vidéo (`--tableau` pour le revoir). Voici celui de la vérification du 22 novembre (voir plus bas) :
   ```text
   passage                    machines  prép.  transcr.  sous-titres  images+son  culture  foley  total  hors transcr.  × durée du film
   essai 1 machine (e2b)      1         1 s    37 s      19 s         76 s        16 s     0 s    149 s  113 s          5.3
   essai 2 adresses, 1 carte  2         1 s    0 s*      17 s         58 s        16 s     1 s    92 s   92 s           3.3
   * transcription reprise du passage précédent (elle ne dépend pas des machines).
   ```
   **Comparez la colonne « hors transcr. »** : seul le premier passage transcrit vraiment, donc le « total » n'est pas comparable d'un passage à l'autre. `× durée du film` = combien de fois la durée du clip l'analyse prend. Les sous-titres, notes et descriptions produits restent dans le dossier du passage, pour comparer leur qualité. Le modèle a une part de hasard : deux passages peuvent proposer un son ou une note de plus ou de moins, même sur une seule machine.

4. **Essayer l'application** (facultatif) : relancer l'API, faire une analyse depuis l'interface. Les mêmes machines servent.

## Mesuré le 23 novembre : 3 PC de l'équipe

Mesure fiable, faite sur les trois PC réels de l'équipe reliés par Tailscale, avec `bench_distributed.py`, le
modèle actuel (`qwen3-vl:4b-instruct`) et une vraie analyse complète (sous-titres, culture, bruitage) du clip
`asaru-demo` (109,5 s de dialogue tunisien) :

| Machine | Carte | Part du modèle sur la carte | Réponse à chaud (texte court) |
|---|---|---|---|
| medamine | — | 100 % | 0,17 s |
| PC principal (Yassine) | RTX 3050 Laptop 6 Go | 100 % (80 % quand Whisper est chargé) | 2,2 s |
| louay | 4 Go | 40 à 46 % | 0,55 s |

| Passage | Sous-titres | Images + son | Culture | Bruitage | **Total hors transcription** | × durée du film |
|---|---|---|---|---|---|---|
| 1 PC (PC principal) | 61 s | 582 s | 32 s | 1 s | **683 s** | 6,2 |
| **3 PC** (medamine, PC principal, louay) | **3 s** | **78 s** | **19 s** | 1 s | **105 s** | **1,0** |

La transcription (105 s, sur le PC principal) est la même dans les deux cas : mesurée au premier passage, reprise
ensuite. Résultats complets (sous-titres, notes, descriptions) : `apps/api/storage/bench/passages/`.

**Ce que montre la mesure :**

- **Avec 3 PC, l'analyse prend la durée du film** (1,0 fois), contre 6,2 fois avec le PC principal seul.
- **Les images sont l'étape qui gagne le plus** : 6 lots de 3 images clés répartis (4 sur le PC principal, 8 s
  chacun ; 1 sur louay, 26 s ; 1 sur medamine, 75 s). L'étape dure ce que dure son lot le plus lent.
- Seul, le PC principal garde Whisper sur sa carte pendant l'analyse : le modèle de vision déborde sur le
  processeur, et trois lots d'images y ont dépassé le délai de 120 s (`http.timeout_s`) avant d'être relancés.
  Réparties, les images n'attendent plus ce PC.
- **Les mêmes résultats** : 8 notes culturelles proposées dans les deux passages.
- **Aucun appel en échec avec 3 PC**, une fois `OLLAMA_CONTEXT_LENGTH=8192` réglé sur chaque PC d'aide (sans lui,
  un PC refusait les longs appels du LLM, renvoyés aux autres machines).
- **Ordre conseillé** : medamine est la plus rapide sur le texte (sous-titres en 3 s), mais lente sur les images
  (75 s le lot) ; une carte qui tient tout le modèle passe en tête, celle de 4 Go (40 %) en dernier.

## Vérifié le 22 novembre (une seule machine, ancien modèle)

Les PC de l'équipe n'étaient pas là : tout a été vérifié sur le PC principal (RTX 3050 Laptop 4 Go, Ollama 0.40.17, clip de 28 s `test-clip-2`), avec `gemma4:e2b`, le modèle Ollama de l'époque (remplacé depuis par `qwen3-vl:4b-instruct`).

- `check_workers.py` : la machine est prête, le modèle est à 100 % sur la carte. Une adresse Tailscale inexistante est déclarée injoignable en 10 s (code de sortie 1).
- `bench_distributed.py` avec une machine : l'analyse complète tourne (vrai Whisper tunisien, vraie vision, vrai LLM), 149 s.
- Le même PC déclaré deux fois (`localhost` et `127.0.0.1`) : les lots d'images partent bien sur les deux « machines » en même temps, et les résultats reviennent complets et dans l'ordre. Le gain mesuré (113 s → 92 s hors transcription) ne dit **rien** de plusieurs PC : c'est une seule carte, qui a traité deux requêtes à la fois.
- Les 23 tests de `tests/test_distributed.py` passent, ainsi que le reste de la suite (457 tests). Deux tests existants de la transcription échouent sur ce PC, avant comme après ce travail : `load_settings()` y relit `ASARU_ASR_DEVICE=cuda` dans `apps/api/.env`.

Le gain avec 3 PC, Tailscale et le pare-feu ont été mesurés le 23 novembre (section précédente). **Reste à voir** :
le comportement quand un PC se met en veille pendant une analyse, et un film plus long (plus de lots à répartir).

## Ce qu'on peut attendre (estimation, à mesurer)

Mesure du 20 novembre, clip de 69 s, tout en local sur une machine, avec l'ancien modèle Ollama (`gemma4:12b`, plus gros que `qwen3-vl:4b-instruct`, et toutes les images en une requête) : **607 s**, soit 8,8 fois la durée du clip. Ces durées sont à refaire avec le modèle actuel ; la répartition entre modules, elle, garde son sens :

| prép. | transcription | sous-titres | images + son | culture | foley |
|---|---|---|---|---|---|
| 2 s | 58 s | 109 s | 300 s | 139 s | 0 s |

Ce que la répartition change sur ce clip, module par module :

- **images + son (300 s)** : c'est là que se fait le gain. Ce clip a 15 images clés, soit 5 lots de 3 : avec 3 PC, deux tours au lieu de cinq.
- **sous-titres (109 s)** : ce clip n'a que 7 répliques transcrites, qui tiennent en **un seul lot** (40 répliques par lot), donc aucun gain. Avec `subtitles.batch_size: 3` (au banc : `--lots-sous-titres 3`, sans toucher au fichier), cela fait 3 lots répartis, mais chaque lot a moins de contexte : comparer la qualité des sous-titres avant de garder ce réglage.
- **culture (139 s)** : deux appels en même temps, seulement si le glossaire a trouvé quelque chose dans le dialogue. Sinon il n'y a qu'un appel.
- **transcription (58 s)** : ne change pas (PC principal).

Estimation pour ce clip avec 3 PC : environ **1,4 à 1,9 fois plus rapide** (de 607 s à environ 320–430 s), selon les sous-titres et la culture. Ce n'est qu'une estimation, que le banc doit mesurer.

- Un **film plus long** a beaucoup plus de lots (images, répliques), donc se répartit mieux : le gain s'approche du nombre de machines, sans jamais le dépasser.
- Le gain plus large (2 à 3 fois même sur un clip court) demande que les modules tournent **en même temps** (images pendant la transcription et les sous-titres) : c'est l'étape 3, pas encore faite.
- Un module attend son dernier lot. Si le PC le plus faible ralentit la fin, retirez-le (`--machines 3`).
- Un modèle qui déborde sur le processeur reste lent sur chaque machine. Le script de vérification le montre (part sur la carte).
- Astuce à mesurer : le même PC déclaré deux fois (`localhost,127.0.0.1`) envoie deux requêtes à la fois à la même carte. Le 22 novembre, avec `gemma4:e2b` qui tenait entièrement sur la carte, l'analyse des images est passée de 76 s à 58 s. Avec un modèle qui déborde sur le processeur, c'est sans doute inutile.

## Sécurité

- **Aucun port ouvert sur Internet** : les PC se parlent par Tailscale (réseau privé chiffré de bout en bout, WireGuard, qui traverse les box sans redirection de port). Ne jamais rediriger le port 11434 sur la box, ne jamais utiliser un tunnel public (ngrok, etc.) : **Ollama n'a pas de mot de passe** et des dizaines de milliers d'Ollama ouverts sur Internet ont été trouvés et utilisés par des inconnus.
- Ollama n'écoute que sur l'adresse Tailscale, et le pare-feu n'accepte que les adresses Tailscale.
- **Pour aller plus loin** (recommandé) : dans la console Tailscale (Access controls), n'autoriser que le PC principal à joindre le port 11434 des autres :
  ```json
  {
    "hosts": {"pc-louay": "100.x.y.z", "pc2": "100.a.b.c", "pc3": "100.d.e.f"},
    "acls": [
      {"action": "accept", "src": ["pc-louay"], "dst": ["pc2:11434", "pc3:11434"]}
    ]
  }
  ```
  Attention : cette règle remplace « tout est permis » et bloque tout le reste entre les PC du réseau. Vérifier ensuite : depuis le PC principal, `curl http://100.a.b.c:11434/api/version` répond ; depuis un autre PC, non.
- Gardez Ollama à jour (une faille d'Ollama, corrigée depuis, permettait de prendre la main sur un serveur exposé).
- **Ce que voient les PC de l'équipe** : les images clés et le texte des dialogues des clips analysés. C'est acceptable pour nos clips de test. Ce ne l'est pas pour le film d'un vrai utilisateur (voir les limites).
- Sans Tailscale (même Wi-Fi) : seulement sur un réseau à vous (partage de connexion d'un téléphone), jamais sur le Wi-Fi d'un lieu public. Dans ce cas `OLLAMA_HOST` = l'adresse locale du PC et `-RemoteAddress` = l'adresse du PC principal seulement.

## Groq d'abord, modèle local quand Groq demande d'attendre

Avec Groq comme fournisseur (`providers.llm` / `providers.vision: groq`) et `fallback.provider: ollama` (réglage actuel), une limite Groq ne fait plus attendre : dès que Groq répond « attendez » (par minute ou par jour), l'appel part au modèle Ollama (`models.ollama`, `qwen3-vl:4b-instruct`), jusqu'à la fin de l'attente annoncée. Si des machines sont déclarées (`ASARU_OLLAMA_URLS`), ces appels de relais passent par elles comme les autres ; sinon, par l'Ollama du PC principal. Sur une carte de 6 Go qui garde déjà Whisper (≈ 5 Go), le modèle local déborde sur le processeur : il reste plus lent qu'une machine dédiée, mais sans attente. Détails : [architecture.md](architecture.md), « Fournisseurs ».

## Limites (pas encore fait)

- **Les modules tournent toujours l'un après l'autre.** Par exemple, l'analyse des images n'attend pas la transcription, mais ne démarre qu'après. Les faire tourner en même temps (étape 3) touche à l'attribution des identifiants et au retour en arrière en cas d'échec, et demande l'accord de l'équipe.
- **L'interface dit encore qu'Ollama « reste sur cet ordinateur »** (`apps/web/lib/privacy.ts`). Avec les PC de l'équipe, c'est faux : images et dialogues vont sur ces PC (chiffrés en route, non enregistrés par ASARU là-bas, mais Ollama les voit). À corriger avant de montrer le film d'un vrai utilisateur (étape 4).
- **L'énergie du passeport ne compte que la carte du PC principal.** Avec d'autres machines, l'estimation (déjà marquée « partielle ») sous-estime davantage. Le passeport nomme le modèle, pas les machines (étape 4).
- La transcription, YAMNet, les concepts SigLIP2 et la recherche des sons ne sont pas répartis (rapides, et les fichiers sont sur le PC principal).
- `vision_batch_size: 3` change un peu le comportement **même avec une seule machine** Ollama : avant, toutes les images partaient en une requête. Des lots de 3 sont plus faciles pour un petit modèle (une phrase par image, moins de mélanges), mais à comparer dans les résultats du banc. `0` revient à l'ancien comportement.

## Dépannage

| Message | Cause probable |
|---|---|
| `injoignable (ConnectTimeout …)` | PC éteint ou en veille, Tailscale déconnecté, `OLLAMA_HOST` pas réglé (Ollama pas relancé), pare-feu. |
| `modèle « … » absent` | `ollama pull <modèle>` sur cette machine. |
| `requires a newer version of Ollama` au `ollama pull` | Ollama trop ancien pour ce modèle : le mettre à jour (`winget upgrade Ollama.Ollama`, ou [ollama.com/download](https://ollama.com/download)). |
| `request (… tokens) exceeds the available context size (4096 tokens)` | requête trop longue pour le contexte d'Ollama : images clés trop grandes (`prepare.keyframe_max_px`, 1024 par défaut) ou long texte. `setx OLLAMA_CONTEXT_LENGTH "8192"` puis relancer Ollama. |
| Descriptions ou notes vides, réponses très lentes | la variante « thinking » du modèle (`qwen3-vl:4b`) : prendre `qwen3-vl:4b-instruct`. |
| `curl` vers un PC ne répond pas, mais Ollama tourne | Ollama écoute encore sur `localhost` : `setx OLLAMA_HOST …` puis **quitter et relancer** Ollama (étape 1.3). |
| `n'est qu'à X % sur la carte graphique` | le modèle est trop gros pour la carte : la machine sera lente. Modèle plus petit, ou la mettre en dernier. |
| `ReadTimeout` pendant l'analyse | une réponse a dépassé `http.timeout_s` (120 s) : le monter à 300 dans `settings.yaml`. |
| `Aucune machine n'a répondu (ollama/llm) : …` | toutes les machines ont échoué ; le message donne l'erreur de chacune. |
| `CUDA … out of memory` à la transcription | l'API web tourne encore et garde Whisper sur la carte : l'arrêter pendant le banc. |
