# Registre public, embargo et passeport complet

Date : 17/11/2026 · Référence : document de référence de l'équipe v1.3, sections 11.2 et 12 (modifiées par ce travail, voir § 9).

> **Remplacé en partie (18/11/2026)** par `2026-11-18-registre-scellement-design.md` : l'embargo de ce document (§ 2.4, § 3 dernière puce, § 7.3, la règle « 404 avant la date », le plafond de 3 ans) est remplacé par le scellement borné de l'identité. Le reste (passeport, empreinte, instantané public, routes publiques) reste vrai.

## 1. Intention

Le document de référence promet un **passeport** qui retrace l'usage de l'IA dans un film, et un **registre public** où l'on consulte ces passeports. Aujourd'hui le passeport ne contient ni l'empreinte (hash) du kit, ni le statut, ni le « qui a fait quoi » par élément, ni le lien public ; et le registre n'existe pas. Sans lui, le passeport n'est consultable que par la personne qui a exporté : il ne rend rien visible.

Ce travail ajoute :

1. un **passeport complet** (tableau de la section 11.2) ;
2. un **registre public** : une entrée par projet exporté, consultable sans compte ;
3. un **embargo** : l'utilisateur peut différer la date de publication de l'entrée.

Le passeport est celui **de l'œuvre audiovisuelle** : il sert à la traçabilité de l'usage de l'IA et de l'énergie. Il ne parle donc pas du consentement des créateurs de sons à l'entraînement (relation entre le créateur et Asaru, déjà visible sur la fiche du son dans la bibliothèque).

## 2. Objectifs

1. `passport.json` et `passport.html` portent : l'empreinte du kit, le statut (`valide`), le « qui a fait quoi » (sous-titres, notes, sons, SME), l'énergie (« non mesurée »), l'identifiant de licence de chaque son (déjà présent), un lien et un QR code vers la page publique.
2. Un export (payé) crée ou met à jour **l'entrée unique du projet** dans le registre.
3. `/registre` (recherche) et `/registre/[id]` (passeport public) sont ouverts sans session et n'exposent que ce que le document autorise.
4. À l'export, l'utilisateur peut fixer une **date de publication différée**, au plus **3 ans** après le premier export. Avant cette date, l'entrée est invisible.
5. Le consentement à l'entraînement disparaît du passeport et du registre.

## 3. Hors périmètre

- **Estimation énergétique** : aucune mesure n'existe, le passeport écrit « non mesurée ». Si l'équipe fournit un jour un modèle de calcul, le champ `energie` est prévu pour le recevoir.
- **Révocation** : le champ `statut` existe (valeur unique `valide`), aucune action ni écran pour révoquer.
- **« Marquer comme relus »** et l'édition ligne par ligne des sous-titres (non construits) : le passeport dit « générés par IA, aucune relecture enregistrée ».
- Page de **vérification d'un kit** par téléversement. L'empreinte et le manifeste sont dans le passeport ; une commande de vérification est documentée, pas d'écran.
- Publier un son, modération, vrai paiement, sons en pistes séparées, suppression du clip source après export.
- Reprendre les entrées d'exports déjà faits : un projet exporté avant ce travail entre au registre à son prochain export.
- Option « ne jamais publier » (exclue par le document).

## 4. Ce qui serait un échec même si tout fonctionne

- Une donnée privée (prix, sous-titres, notes, film, `owner_id`, id du projet, nom du fichier source, e-mail) apparaît sur une route publique.
- Le registre ou le passeport laissent croire qu'un film est « sans IA », « certifié », « validé » ou que l'énergie a été mesurée (principe 4).
- Un export non payé, annulé ou échoué crée ou modifie une entrée du registre.
- Une entrée sous embargo est visible ou révèle son existence (la route répond 404, comme pour un id inconnu).
- L'embargo permet de ne jamais publier de fait (au-delà de 3 ans).
- Le flux vidéo est ré-encodé (le test MD5 doit continuer de passer).

## 5. Contraintes

- Tout le texte visible, les erreurs (`{"detail": "<message en français>"}`) et la documentation restent en français.
- Une seule nouvelle dépendance : **`segno`** (QR code en SVG, Python pur) côté API. Aucune côté web.
- Migrations SQLite : **ajouter** une entrée à `MIGRATIONS`, ne jamais en modifier une.
- Toute lecture-puis-écriture qui dépend d'un état se fait dans `db.connect(immediate=True)`.
- Next.js 16 : lire `apps/web/node_modules/next/dist/docs/` en cas de doute (`params` est une Promise ; pages client avec `use(params)`).
- Tests hors ligne, sans clé ; ceux qui ont besoin de ffmpeg se sautent sans lui, comme aujourd'hui.
- Le passeport ne porte jamais de prix (règle existante).

## 6. Approches envisagées

**Source de données du registre.**

| Approche | Avantages | Inconvénients |
|---|---|---|
| **A. Instantané en base** (retenue) : table `registre`, une ligne par projet, copie publique du passeport écrite dans la transaction d'export | suit le document (seul un export crée une entrée) ; survit à la suppression du projet ; les champs privés sont écartés **à l'écriture**, la route publique ne peut pas les fuir | l'instantané est rafraîchi à chaque ré-export (un upsert dans la même transaction) |
| B. Lire `passport.json` sur disque, table seulement pour l'embargo | moins de code | la route publique ouvrirait les dossiers privés et filtrerait à la lecture (un oubli = une fuite) ; l'entrée disparaît avec le dossier |

**Ré-export** : une entrée par projet, mise à jour (empreinte et passeport = dernier export) ; l'alternative « une entrée par export » est écartée (encombre le registre, complique l'embargo).

## 7. Conception

### 7.1 Passeport (`export/passport.py`, `templates/passport.html.j2`)

Clés ajoutées à `passport.json` (noms en français, comme le reste) :

- `empreinte` : `{"algorithme": "sha256", "valeur": <hex>, "fichiers": {<nom>: <sha256 du fichier>}}`. **Portée** : tous les fichiers du kit **sauf `passport.json` et `passport.html`** (le passeport ne peut pas se hacher lui-même). `valeur` = SHA-256 de la liste triée `nom:hash` (une ligne par fichier, `\n`). Calculée dans `build_kit` après l'écriture du MP4, des pistes et de `notes.json`, avant celle du passeport.
- `statut` : `"valide"`.
- `qui_a_fait_quoi` : liste d'éléments `{element, mention, detail}` :
  - sous-titres : « générés par IA » + « aucune relecture enregistrée » (si le module `subtitles` a tourné) ;
  - notes culturelles : par point `sens` gardé, « brouillon IA, approuvé par l'auteur·rice » (nature `ia`) ou « réécrit par l'auteur·rice » (nature `humain`) ; mention du statut glossaire (brouillon/validé) ;
  - sons : par point `son` gardé, « proposé par IA, choisi par l'auteur·rice » (nature `ia`) ou « choisi par l'auteur·rice hors proposition » (nature `humain`) ;
  - SME : « écrits par le créateur du son » ou « rédigés par l'équipe » (déjà calculé aujourd'hui).
- `energie` : `{"estimation": null, "mention": "non mesurée"}`.
- `public` : `{"id": <id public>, "lien": <url>, "publie_le": <AAAA-MM-JJ>}`.
- `sons[].licence.id` : déjà présent (non facturé = `null`, cas des tests sans API). Le passeport affiche l'identifiant.

Clés **retirées** : `sons[].consentement_entrainement` (et la colonne du gabarit). Le texte « `--approve-all` » du gabarit devient « tout accepter » (il n'y a plus de CLI).

`passport.html` ajoute : le QR (SVG inline, généré par `segno` vers `public.lien`), l'empreinte (valeur + commande de vérification en une ligne), le statut, l'énergie, le tableau « qui a fait quoi », la date de publication (« visible dans le registre à partir du … »).

`build_kit(...)` reçoit en plus l'`id` public et la date `publie_le` (déjà résolus, voir 7.2). `export_project` (chemin des tests, sans facturation ni registre) en génère de factices stables et ne touche pas au registre.

### 7.2 Registre (migration 4, `asaru/registry/`)

Table `registre` :

| Colonne | Contenu |
|---|---|
| `project_id` | TEXT PRIMARY KEY, **sans** `ON DELETE CASCADE` : l'entrée survit à la suppression du projet |
| `public_id` | TEXT UNIQUE NOT NULL, jeton aléatoire (`secrets.token_urlsafe(9)` ou équivalent), distinct de l'id du projet, stable au ré-export |
| `publie_le` | TEXT NOT NULL, date `AAAA-MM-JJ` (UTC) |
| `premier_export_le`, `mis_a_jour_le` | TEXT NOT NULL |
| `statut` | TEXT NOT NULL, `valide` |
| `data` | TEXT NOT NULL, JSON : l'instantané **public** |

Instantané public (`data`) : `titre`, `cineaste` (pseudonyme au moment de l'export ; un changement de pseudonyme ne réécrit pas l'instantané, comme pour les kits déjà exportés), `exporte_le`, `asaru_version`, `sons` (`titre`, `nature`, `auteur`, `licence_id`), `qui_a_fait_quoi`, `energie`, `empreinte` (valeur seule), `statut`. Rien d'autre : ni durée, ni nom de fichier, ni prix, ni `owner_id`, ni modèles, ni consentement.

**Écriture.** Dans `POST /projects/{id}/export`, la ligne est écrite (upsert) **dans la même transaction `BEGIN IMMEDIATE`** que `charge_export`, après lui. Si le débit échoue, rien n'est écrit ; si la transaction échoue, rien n'est débité. Avant la construction du kit : lecture de la ligne existante, résolution de `public_id` et de `publie_le`, validation de l'embargo (7.3).

**Si `publish_kit` échoue après le paiement** (cas déjà géré : « relancez l'export, il ne vous sera pas facturé ») : la ligne existe déjà ; la relance la met à jour avec l'empreinte du nouveau kit.

### 7.3 Embargo

- `ExportIn` gagne `publication_differee: date | None` (défaut `None` = publication immédiate, `publie_le` = aujourd'hui UTC).
- **Premier export seulement.** S'il existe déjà une entrée, un `publication_differee` non nul répond **422** « La date de publication est fixée au premier export et ne peut plus changer. » Une date identique n'est pas un cas particulier : tout non-nul est refusé.
- Règles de la date (422 avec message français) : pas dans le passé (aujourd'hui accepté) ; au plus **3 ans** après aujourd'hui, valeur dans `settings.yaml` → `registre.embargo_max_annees: 3`.
- Visible si et seulement si `publie_le <= aujourd'hui (UTC)`, évalué **à la lecture** : pas de planificateur. L'horloge est injectable pour les tests.
- Avant la date : `GET /api/registre/{id}` répond 404 (même message qu'un id inconnu) et l'entrée est absente de la liste. Le propriétaire voit la date dans son kit (7.5).
- Supprimer le projet ne change rien : l'entrée reste et se publie à sa date.

### 7.4 Routes publiques (sans session, `registre_routes.py`, montées comme `public_routes`)

- `GET /api/registre?q=&page=` : entrées visibles, plus récentes d'abord, 20 par page. `q` filtre (insensible à la casse et aux accents) sur le titre, le pseudonyme du cinéaste et ceux des créateurs de sons. Réponse : cartes (`id`, `titre`, `cineaste`, `publie_le`, nombre de sons, mention IA).
- `GET /api/registre/{id}` : l'instantané public + `limite` (texte du document : « Le registre atteste uniquement de ce qu'Asaru a fait. Il ne prouve pas qu'un film n'utilise pas d'IA ailleurs. »).
- Modèles Pydantic dédiés dans `api/models.py` ; `extra="forbid"` pour que l'ajout d'un champ privé casse un test.
- `GET /api/projects/{id}/export` (`ExportOut`) gagne `registre: {id, lien, publie_le, publie: bool} | null` ; `ExportQuote` gagne de quoi afficher le champ de date (`embargo_possible: bool`, `embargo_max: date`).
- Nouveaux réglages (`settings.yaml`) : `registre.embargo_max_annees`, `registre.public_base_url` (défaut `http://localhost:3000`, pour le lien et le QR).

### 7.5 Web (`apps/web`)

- `/registre` et `/registre/[id]` : pages **publiques** (vérifier comment le shell actuel impose la session, et en exempter ces deux routes). Liste avec recherche ; fiche : titre, cinéaste, date de publication, « qui a fait quoi », sons (créateur, nature, identifiant de licence), énergie « non mesurée », statut, empreinte, et la limite affichée.
- Lien « Registre public » accessible sans compte (en-tête et page d'accueil).
- Boîte d'export (`export-summary-dialog.tsx`) : champ « Publication au registre » : « Dès l'export » par défaut, ou une date (`<input type="date">`, `min` aujourd'hui, `max` +3 ans), visible seulement au premier export. Texte : la publication est automatique, la date ne peut plus changer ensuite, la date maximale.
- `/projets/[id]/kit` : état de l'entrée (« Publiée » + lien, ou « Publication le … ») ; message de confirmation de suppression de projet : « L'entrée du registre public reste. »
- `lib/api.ts` (types miroirs), `lib/queries.ts`, `lib/labels.ts` (tout libellé français d'un identifiant backend).
- Aucune formulation qui dit plus que le backend : pas « certifié », « vérifié », « sans IA ».

## 8. Tests (côté API ; ffmpeg requis pour les exports réels)

- Empreinte : change si un fichier change, exclut `passport.*`, valeur recalculable à partir de `fichiers`.
- Passeport : `qui_a_fait_quoi` pour sons `ia`/`humain`, notes, sous-titres ; `energie.mention == "non mesurée"` ; plus aucune clé `consentement_entrainement` (adapter `test_library.py` lignes ~93 et ~99) ; `licence.id` présent après un export facturé.
- Registre : une ligne par projet, `public_id` stable au ré-export, `publie_le` inchangé ; export échoué ou devis changé (409/402) → aucune ligne ; la ligne est écrite dans la transaction de facturation.
- Embargo : passé → 422 ; > 3 ans → 422 ; ré-export avec date → 422 ; 404 avant la date, visible le jour même (horloge injectée) ; l'entrée reste après `DELETE` du projet.
- Public : routes sans cookie → 200 ; réponses sans `prix`, `owner_id`, `project_id`, `video_source`, sous-titres, notes ; modèles `extra="forbid"`.
- Web : `pnpm typecheck` et `pnpm lint` ; vérification manuelle des pages publiques sans session.

## 9. Documentation à mettre à jour (modifications ciblées, pas de réécriture)

- `.claude/Asaru_reference_doc.md` : § 11.2 (ligne « Sons ajoutés » : retirer le statut de consentement), § 12 (retirer la puce « le statut de consentement à l'entraînement de chaque son » de la liste publique), § 8.5 (ligne « Transparence » : le consentement est visible sur la fiche du son, pas dans le registre), table des versions (1.4).
- `.claude/CLAUDE.md` : retirer « public registry and embargo » de la liste « Missing », décrire le registre, l'embargo et l'empreinte dans « Export » et « Architecture », nouvelle dépendance `segno`.
- `docs/ethique.md`, `docs/architecture.md`, `docs/donnees.md` : vérifier les passages sur le passeport et le registre.

## 10. Ce que je tranche (à relire)

1. `segno` pour le QR (la seule dépendance ajoutée).
2. Le registre ne publie **pas** les modèles utilisés (le document ne les liste pas) ; ils restent dans le passeport du kit.
3. `public_id` aléatoire distinct de l'id du projet.
4. Date d'embargo en UTC, comparée à la date du jour, sans heure.
5. Un 422, pas un silence, quand une date est envoyée après le premier export.
6. Recherche filtrée en Python sur les entrées visibles (suffisant à cette échelle, gère les accents).
7. Un export sans facturation (tests) ne touche pas au registre.
