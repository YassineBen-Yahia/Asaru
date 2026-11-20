# Comptes, crédits, packs, licences et gains des créateurs

Date : 17/11/2026 · Référence : document de référence de l'équipe v1.2, sections 2.4, 4, 8.3 à 8.6, 9, 11, 13, 20.

## 1. Intention

Aujourd'hui, Asaru n'a ni comptes ni économie : n'importe qui voit tous les projets, retire n'importe quel son, et un son se télécharge propre sans rien payer. Le document de référence prévoit un modèle économique complet (section 13) : une monnaie interne achetée en packs, dépensée pour l'analyse, l'export et les sons sous licence, et qui rémunère les créateurs de sons.

Ce travail construit **le système complet**, de bout en bout : comptes, crédits, packs, coût de l'analyse et de l'export, prix des sons avec commission, licences par projet dans le passeport, gains des créateurs et retrait, aperçus avec marque sonore audible et porte d'export. **Les chiffres ne sont pas tranchés** : tous les montants sont des valeurs provisoires réglables, derrière une seule fonction de coût.

**Terminologie.** La monnaie s'appelle désormais **crédits** (et non plus « pièces ») partout : code, interface, documentation, document de référence.

## 2. Objectifs

1. Créer un compte (e-mail, mot de passe, pseudonyme public), se connecter, se déconnecter. Un seul type de compte (document de référence, 2.4).
2. Chaque projet et chaque son publié appartient à un compte. On ne voit et ne modifie que ses propres projets ; on ne retire et ne modifie que ses propres sons.
3. Deux soldes par compte : **crédits** (achetés ou offerts, dépensés) et **gains** (reçus des ventes de sons, seulement retirables).
4. Packs : Hobbyist offert une fois à l'inscription ; Indie Maker et Professional Studio achetables (achat **simulé**) autant de fois que voulu.
5. L'analyse coûte des crédits, affichés avant le lancement, débités au lancement, **remboursés automatiquement** si l'analyse échoue.
6. L'export coûte des frais (au premier export seulement) et le prix des sons pas encore licenciés dans ce projet. Un récapitulatif est confirmé avant tout débit. Sans assez de crédits, pas d'export.
7. Le créateur fixe le prix de son son (gratuit ou N crédits) et peut le modifier. Le prix affiché inclut la commission d'Asaru, réduite si le créateur consent à l'entraînement.
8. Chaque son exporté reçoit une **licence** par projet, perpétuelle, non exclusive, avec un identifiant qui figure dans le passeport.
9. Le créateur reçoit sa part en gains, bloquée pendant une période de rétention, puis retirable au-delà d'un seuil (retrait **simulé**, converti à un taux fixe).
10. Les aperçus portent une **marque sonore audible** ; seul le créateur accède au fichier propre ; l'export utilise le fichier propre.

## 3. Hors périmètre (pour ce travail)

- **Paiement réel** : aucun prestataire (Stripe, Konnect, Flouci…). L'achat d'un pack et le retrait des gains sont simulés et enregistrés comme tels. Le point d'entrée « pack accordé » est unique pour brancher un prestataire plus tard.
- La formule définitive des coûts et tous les montants (packs, coût par minute, frais d'export, commission, réduction, taux de conversion, seuil, rétention). La « qualité » du clip n'entre pas encore dans la formule.
- Vérification de l'e-mail, mot de passe oublié, changement de mot de passe ou de pseudonyme, suppression de compte, limitation des tentatives de connexion (aucun serveur d'e-mail).
- Application de bureau et postes multiples du pack Professional Studio : il donne seulement plus de crédits.
- Aperçu **mixé avec la scène** : l'aperçu reste le son seul, avec la marque sonore.
- Pistes séparées à l'export (l'export continue de mixer).
- Registre public, embargo, révocation du passeport.
- Son contrefaisant après la sortie d'un film, procédure de retrait juridique, studio qui prépare le film d'un client (la licence appartient au compte propriétaire du projet).
- Expiration des crédits, transferts entre utilisateurs (exclus par le document de référence).
- Reprise des données existantes : `apps/api/storage/` est supprimé (voir 7.12).

## 4. Ce qui serait un échec même si tout fonctionne

- Un utilisateur voit, modifie, exporte ou supprime le projet d'un autre, ou retire le son d'un autre.
- Un débit sans contrepartie : crédits débités pour un export qui n'a pas produit de kit, ou pour une analyse échouée non remboursée.
- Un kit obtenu sans que ses sons aient été payés ; un son payé deux fois dans le même projet.
- Un solde qui devient négatif, ou deux dépenses simultanées qui passent alors que le solde ne couvrait qu'une seule.
- Un fichier propre d'un son payant téléchargeable par quelqu'un d'autre que son créateur.
- L'interface laisse croire qu'un vrai paiement a eu lieu, qu'un vrai virement part vers le créateur, ou que les montants sont définitifs.
- Le classement des sons proposés dépend du prix, de la commission ou du consentement (document de référence, 8.3).
- Le flux vidéo est ré-encodé (le test MD5 doit continuer de passer).
- Le passeport affiche un prix (les prix ne sont jamais publics, document de référence, 12).

## 5. Contraintes

- Tout le texte visible, les erreurs (`{"detail": "<message en français>"}`) et la documentation restent en français.
- Python ≥ 3.11, **aucune nouvelle dépendance** côté API : `hashlib.scrypt`, `secrets`, `sqlite3` de la bibliothèque standard.
- Migrations SQLite : **ajouter** une entrée à `MIGRATIONS`, ne jamais modifier une entrée existante.
- Next.js 16 (lire `apps/web/node_modules/next/dist/docs/` en cas de doute), shadcn/ui, TanStack Query, jetons de marque existants.
- Les tests restent hors ligne et sans clé.
- Principe 4 : ne jamais dire plus que ce qui est vrai.
- Les modules du pipeline ne touchent ni à l'API, ni au stockage, ni à la facturation.

## 6. Approches envisagées

**Paiement d'un pack et des gains.**

| Approche | Avantages | Inconvénients |
|---|---|---|
| **A. Simulé des deux côtés** (retenue) | hors ligne, aucun compte externe, honnête si étiqueté | aucun argent réel ne circule |
| B. Paiement réel à l'entrée (Stripe / Konnect en mode test), retrait simulé | montre un vrai parcours de paiement | compte externe, webhooks, URL publique ; questions juridiques ouvertes |
| C. Réel des deux côtés (Stripe Connect) | complet | dépend des vérifications juridiques et du KYC des créateurs |

**Authentification.**

| Approche | Avantages | Inconvénients |
|---|---|---|
| **A. E-mail + mot de passe dans l'API, session en base, cookie HttpOnly** (retenue) | aucun service externe, fonctionne hors ligne, compatible avec le flux SSE (`EventSource` envoie les cookies) | pas de vérification d'e-mail ni de mot de passe oublié |
| B. Connexion Google (OAuth) | pas de mot de passe stocké | projet Google Cloud, secrets, en ligne seulement |
| C. Auth.js dans Next.js, jeton vérifié par l'API | écosystème Next | l'authentification vit dans deux applications |

**Soldes.**

| Approche | Avantages | Inconvénients |
|---|---|---|
| **A. Grand livre en ajout seul, solde = somme des écritures** (retenue) | une seule source de vérité, auditable, aucune dérive | une somme à chaque lecture (négligeable à cette échelle) |
| B. Colonne solde + journal | lecture directe | deux sources qui peuvent diverger |

**Ordre du paiement à l'export.**

| Approche | Avantages | Inconvénients |
|---|---|---|
| **A. Récapitulatif confirmé, construction dans un dossier temporaire, débit, puis publication du kit** (retenue) | rien n'est débité si ffmpeg échoue ; aucun kit sans paiement | calcul perdu si le solde baisse entre la confirmation et le débit (cas rare : dépense parallèle du même compte) |
| B. Débit, construction, remboursement en cas d'échec | plus simple | écritures de remboursement à chaque échec, licences à annuler |

L'équipe a retenu l'approche A pour chaque question. Pour l'ordre du paiement, l'inquiétude était qu'un utilisateur fasse calculer un kit sans payer : ce n'est pas possible avec A, car la confirmation précède la construction et le kit n'est publié qu'après le débit.

**Données existantes.** Supprimées (`apps/api/storage/`), sans migration de reprise.

## 7. Conception

### 7.1 Base de données (migration 2)

Nouvelles tables (noms indicatifs) :

- `accounts` : `id`, `email` (unique, en minuscules), `pseudonyme` (unique sans tenir compte de la casse), `password_hash` (scrypt : sel, paramètres et empreinte dans une même chaîne), `created_at`.
- `sessions` : `token_hash` (SHA-256 du jeton, clé), `account_id`, `created_at`, `expires_at`. Le jeton en clair n'est jamais stocké.
- `ledger` : grand livre en **ajout seul**. `id`, `account_id`, `wallet` (`credits` | `gains`), `amount` (entier signé), `kind`, `project_id`, `sound_id`, `licence_id`, `pack_id`, `refunds` (identifiant de l'écriture remboursée, **unique** : un débit n'est remboursé qu'une fois), `label` (texte français affiché dans l'historique), `available_at` (gains : date de fin de rétention), `created_at`.
  - `kind` : `pack_offert`, `achat_pack`, `analyse`, `remboursement_analyse`, `export`, `licence` (débit du cinéaste), `vente` (gain du créateur), `retrait` (débit des gains).
- `licences` : `id` (ex. `LIC-` + 10 caractères aléatoires), `project_id`, `sound_id`, `buyer_id`, `creator_id` (nul pour un son de l'équipe), `prix_createur`, `commission`, `total`, `created_at`. **`UNIQUE(project_id, sound_id)`**. Pas de suppression en cascade : la ligne reste pour la comptabilité si le projet est supprimé.
- `purchases` : `id`, `account_id`, `pack_id`, `credits`, `prix` (montant en argent, texte), `devise`, `mode` (`simule`), `created_at`.
- `withdrawals` : `id`, `account_id`, `credits`, `montant` (texte), `devise`, `taux`, `statut` (`simule`), `created_at`.
- Colonnes ajoutées : `projects.owner_id`, `sounds.owner_id` (nulles autorisées, pour les sons de l'équipe ; une ligne sans propriétaire n'est visible par personne).

Toute écriture qui vérifie un solde puis écrit (lancement d'analyse, export, retrait) passe par une transaction `BEGIN IMMEDIATE` : deux dépenses simultanées sont sérialisées et la seconde voit le solde après la première. `Database` gagne un moyen d'ouvrir une telle transaction.

Un solde = `SUM(amount)` des écritures du compte et du portefeuille. Gains **disponibles** = somme des écritures de gains dont `available_at` est passé (ou nul pour les retraits) ; gains **en attente** = le reste.

### 7.2 Comptes et sessions

- **Inscription** : e-mail (format vérifié, unique), mot de passe (8 caractères au moins), pseudonyme public (2 à 40 caractères, unique). Crée le compte, accorde le pack Hobbyist (écriture `pack_offert`, une seule fois par compte) et ouvre une session.
- **Connexion** : e-mail + mot de passe ; message unique « E-mail ou mot de passe incorrect. » dans les deux cas d'échec.
- **Session** : jeton aléatoire (`secrets.token_urlsafe(32)`), cookie `asaru_session` `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` réglable (désactivé en local), durée 30 jours (réglable). `localhost:3000` et `localhost:8000` sont le même site : le cookie part avec les requêtes de l'interface, y compris `EventSource` et les balises `<audio>` / `<video>`.
- **Déconnexion** : supprime la session et le cookie.
- CORS : `allow_credentials=True` avec les origines déjà configurées (`ASARU_CORS_ORIGINS`, jamais `*`).
- Une dépendance FastAPI `current_account` protège **toutes** les routes sauf `GET /api/system` et les routes d'inscription / connexion. Sans session valide : 401 « Connectez-vous pour continuer. ».
- Le mot de passe et son empreinte ne sortent jamais de l'API.

### 7.3 Propriété

- `Project` gagne `owner_id`. `load_project` vérifie le propriétaire : le projet d'un autre répond **404** (on ne révèle pas son existence). La liste ne contient que les projets du compte. Le flux SSE, la vidéo, les sous-titres, les points, les décisions, l'export et le passeport passent tous par cette vérification.
- `LibrarySound` gagne `owner_id`. `auteur` n'est plus saisi : c'est le pseudonyme du compte au moment de la publication. La bibliothèque reste **visible par tous les comptes connectés**. Retirer un son, retirer le consentement et modifier le prix : seulement le propriétaire, sinon 403 « Seul le créateur de ce son peut faire cela. ». Les sons de l'équipe n'ont pas de propriétaire (inchangé : gérés dans le YAML).
- La réponse d'un son indique `est_a_moi` pour que l'interface montre les actions du créateur.

### 7.4 Packs et crédits

Réglages dans `config/settings.yaml`, section `billing` (valeurs provisoires) :

```yaml
billing:
  devise: TND                  # devise des prix en argent (provisoire)
  packs:
    - {id: hobbyist, nom: Hobbyist, prix: 0, credits: 50, offert_a_l_inscription: true}
    - {id: indie, nom: Indie Maker, prix: 30, credits: 400}
    - {id: studio, nom: Professional Studio, prix: 150, credits: 2500}
  analyse_par_minute: {subtitles: 3, culture: 2, foley: 2}
  frais_export: 5
  prix_max_son: 1000           # borne haute du prix fixé par un créateur
  commission: 0.10             # part ajoutée au prix du créateur
  commission_consentement: 0.05  # taux réduit si le créateur consent à l'entraînement
  gains:
    taux_conversion: 0.05      # montant en argent pour 1 crédit de gains (inférieur au prix du crédit le moins cher)
    seuil_retrait: 100         # en crédits
    retention_jours: 14
```

- Le chargement des réglages vérifie la cohérence : un seul pack offert à l'inscription, le taux de conversion strictement inférieur au prix du crédit le moins cher parmi les packs payants (document de référence, 8.6).
- **Acheter un pack** (Indie, Studio) : écriture `achat_pack` + ligne `purchases` en mode `simule`. Le pack offert ne s'achète pas (409).
- L'interface affiche partout que **l'achat est simulé, aucun paiement réel n'a lieu**, et que **les montants sont provisoires**.

### 7.5 Coût de l'analyse

- Une seule fonction de coût (`billing/pricing.py` ou équivalent) : `cout_analyse(duree_s, modules_resolus) = ceil(duree_s / 60) × somme des tarifs des modules sélectionnables présents dans la liste résolue` (un module ajouté par dépendance, comme `subtitles` pour `culture`, compte). C'est le seul endroit à changer quand la formule sera tranchée.
- `GET /api/billing/devis-analyse?duree_s=…&modules=…` renvoie le coût, le détail par module et le solde : le formulaire l'appelle dès que le navigateur a lu la durée du clip (élément `<video>` local, avant l'envoi).
- `POST /api/projects` reçoit en plus `cout_accepte`. Après `ffprobe`, le serveur recalcule ; si le coût diffère, 409 avec le nouveau coût (l'interface l'affiche et redemande). Puis, dans une transaction : solde suffisant, sinon **402** « Crédits insuffisants : il manque N crédits. » ; création du projet ; écriture `analyse`. Si le débit est refusé, rien n'est créé.
- **Échec** : quand une analyse finit en échec (exception dans le runner, ou analyse interrompue marquée en échec au démarrage), son débit est remboursé (`remboursement_analyse`, `refunds` = l'écriture débitée, donc jamais deux fois).
- **Relancer** une analyse en échec coûte de nouveau le coût de l'analyse, affiché avant (`cout_accepte` dans le corps de `POST /projects/{id}/analyse`).
- Supprimer un projet ne rembourse pas une analyse terminée.

### 7.6 Prix des sons et commission

- `LibrarySound` gagne `prix` (entier ≥ 0, en crédits, fixé par le créateur ; 0 = gratuit). Les sons de l'équipe : 0.
- Prix affiché = `ceil(prix × (1 + taux))`, avec `taux` = `commission_consentement` si le consentement à l'entraînement est actif, sinon `commission`. Commission = prix affiché − prix du créateur. Un son gratuit reste gratuit (pas de commission). Si le créateur retire son consentement, le taux normal s'applique aux ventes suivantes.
- Les réponses de la bibliothèque donnent `prix: {createur, commission, total}` : l'interface affiche le total et « dont N crédits de commission Asaru ».
- **Publication** : le formulaire demande le prix (gratuit ou N crédits, entier, borne haute réglable) et montre le prix affiché et la commission en direct, y compris la réduction si le créateur consent.
- **Modifier le prix** : `PUT /api/library/{id}/prix`, propriétaire seulement, son `publie` seulement. Les licences déjà vendues ne changent pas. Le prix appliqué à un export est celui **du moment de l'export**.
- Le classement des propositions `foley` ne change pas (score de pertinence seul).

### 7.7 Aperçus avec marque sonore et fichier propre

- `GET /api/library/{id}/audio` sert désormais **l'aperçu marqué** : le son avec un bip court superposé à intervalles réguliers (généré par ffmpeg, filtre `sine` + mixage, sans fichier externe). L'aperçu est produit à la première demande et mis en cache sous `storage/library/apercus/` ; il est refait si le fichier source change. Réponse avec `Range`, comme aujourd'hui.
- `GET /api/library/{id}/fichier` sert le fichier propre, **au créateur seulement** (403 sinon ; les sons de l'équipe n'ont pas de propriétaire, donc personne ne passe par cette route ; leurs fichiers sont CC0 de toute façon).
- L'export continue d'utiliser le fichier propre.
- L'interface dit « Aperçu avec marque sonore : le fichier propre est livré à l'export ».

### 7.8 Export : récapitulatif, porte et licences

**Ce qui est facturé.** Les sons des points `son` approuvés ou réécrits dont le fichier existe (ceux qui seront réellement mixés), une fois par son et par projet. Un son déjà licencié dans ce projet n'est plus facturé, quel que soit son prix actuel. Un son dont le créateur est l'acheteur : licence à 0, sans commission. Un son de l'équipe : licence à 0. Un son **retiré** par son créateur alors qu'il était déjà placé reste vendu à l'export (décision de l'équipe) : le récapitulatif affiche « son retiré par son créateur » à côté de son prix, et la licence est émise comme pour un son publié. Les frais d'export s'ajoutent au **premier** export du projet seulement (aucune écriture `export` antérieure pour ce projet).

**Récapitulatif** : `GET /api/projects/{id}/export/devis` renvoie les frais d'export (0 si déjà payés), chaque son (titre, créateur, total, `deja_licencie`, `est_a_moi`), le total, le solde, le solde après, et `suffisant`.

**Export** : `POST /api/projects/{id}/export` reçoit `total_accepte`. Sous le verrou du projet :

1. Recalculer le devis. S'il diffère de `total_accepte` (un prix a changé), 409 avec le nouveau devis. Si le solde ne suffit pas, 402 avec le manque. Rien n'est construit.
2. Générer les identifiants des licences à créer.
3. Construire le kit dans un **dossier temporaire** (`export.tmp/`), passeport compris avec les identifiants de licence. Si ffmpeg échoue, supprimer le dossier : rien n'est débité.
4. Transaction `BEGIN IMMEDIATE` : revérifier le devis et le solde ; insérer les licences ; écrire `export` (frais) et `licence` (un débit par son payant) pour le cinéaste ; écrire `vente` dans les gains de chaque créateur (prix du créateur, disponible après la rétention). La commission reste dans la ligne `licences`. Une licence à 0 crée sa ligne `licences` mais aucune écriture de 0 dans le grand livre. Si la transaction échoue (solde devenu insuffisant), supprimer le dossier temporaire et répondre 402.
5. Remplacer `export/` par le dossier temporaire, puis passer le projet au statut `exporte`.

`kit.py` est découpé pour construire dans un dossier donné sans changer le statut du projet ; la route orchestre le paiement. `export_project` reste disponible pour les tests du pipeline (sans facturation).

### 7.9 Passeport

- Chaque son : `licence: {id, type: "par projet, perpétuelle, non exclusive", gratuite: bool}`, pour les sons de créateurs comme pour ceux de l'équipe (qui gardent aussi leur licence d'origine, CC0). `LICENCE_NON_EMISE` disparaît.
- `projet.cineaste` : le pseudonyme du propriétaire.
- **Aucun prix** dans le passeport.
- Le gabarit HTML suit.

### 7.10 Gains et retrait

- `GET /api/compte/gains` : disponibles, en attente (avec la date de disponibilité la plus proche), seuil, taux de conversion, devise, historique des ventes (le son, la date et le montant ; le projet de l'acheteur n'est pas révélé) et des retraits.
- `POST /api/compte/gains/retrait` avec `credits` : au moins le seuil, au plus les gains disponibles, sinon 422. Transaction : écriture `retrait` (négative) + ligne `withdrawals` en mode `simule` avec le montant converti. L'interface dit qu'**aucun virement n'est effectué** dans le prototype.

### 7.11 API (nouvelles routes et changements)

| Méthode | Route | Rôle |
|---|---|---|
| `POST` | `/api/auth/inscription` | créer un compte, accorder Hobbyist, ouvrir la session |
| `POST` | `/api/auth/connexion` | ouvrir une session |
| `POST` | `/api/auth/deconnexion` | fermer la session |
| `GET` | `/api/auth/moi` | compte connecté + soldes (crédits, gains disponibles, gains en attente) |
| `GET` | `/api/compte/historique` | écritures du grand livre (crédits et gains), les plus récentes d'abord |
| `GET` | `/api/packs` | packs et leurs montants (provisoires) |
| `POST` | `/api/packs/{id}/achat` | achat simulé |
| `GET` | `/api/billing/devis-analyse` | coût d'une analyse avant l'envoi |
| `GET` | `/api/compte/gains` | gains, seuil, taux, historique |
| `POST` | `/api/compte/gains/retrait` | retrait simulé |
| `PUT` | `/api/library/{id}/prix` | modifier le prix (créateur) |
| `GET` | `/api/library/{id}/fichier` | fichier propre (créateur) |
| `GET` | `/api/projects/{id}/export/devis` | récapitulatif avant export |

Changements : `POST /api/projects` et `POST /api/projects/{id}/analyse` exigent `cout_accepte` ; `POST /api/projects/{id}/export` exige `total_accepte` ; `POST /api/library` demande `prix` et ne demande plus `auteur` ; `GET /api/library/{id}/audio` sert l'aperçu marqué. Codes : 401 sans session, 402 crédits insuffisants, 404 projet d'un autre, 403 action de créateur sur le son d'un autre, 409 devis ou coût changé.

### 7.12 Données existantes

`apps/api/storage/` est supprimé avant la migration (projets, base, sons publiés). La documentation dit aux membres de l'équipe de faire de même. La migration 2 ajoute des colonnes nullables : une ligne ancienne sans propriétaire ne serait visible par personne, sans casser le démarrage.

### 7.13 Interface web

- **Pages publiques** : `/connexion` et `/inscription`, hors du groupe `(app)`. L'inscription rappelle qu'il n'y a ni vérification d'e-mail ni mot de passe oublié dans le prototype.
- **Garde** : le groupe `(app)` lit `GET /api/auth/moi` ; sur 401 (ici ou sur n'importe quelle requête), redirection vers `/connexion?suite=<page>`. `fetch` envoie `credentials: "include"`, `EventSource` `withCredentials: true`.
- **Barre latérale** : solde de crédits (lien vers `/credits`), « Mes gains » (`/gains`), menu du compte (pseudonyme, déconnexion).
- **`/credits`** : solde, packs (Hobbyist marqué « offert à l'inscription »), bouton « Acheter (simulé) » avec confirmation, historique des écritures. Bandeau : achat simulé, montants provisoires.
- **`/gains`** : disponibles, en attente, seuil, taux, formulaire de retrait simulé, historique des ventes et des retraits.
- **Nouveau projet** : coût affiché dès que la durée est lue, détail par module ; bouton « Lancer l'analyse (N crédits) » désactivé si le solde ne suffit pas, avec un lien vers `/credits`. Un 409 de coût met à jour l'affichage.
- **Analyse en échec** : « Crédits remboursés » et la relance affiche son coût.
- **Kit** : le bouton d'export ouvre le récapitulatif (frais, sons, total, solde après) ; « Confirmer et payer N crédits » ; 402 et 409 affichés dans la boîte.
- **Bibliothèque et inspecteur** : prix total (« gratuit » ou N crédits, dont commission), badges « déjà licencié dans ce projet » et « votre son », mention de la marque sonore sur le lecteur. Filtre « Mes sons ».
- **Publier un son** : champ prix avec aperçu du prix affiché et de la commission ; le pseudonyme vient du compte.
- **Fiche d'un son** (créateur) : modifier le prix, télécharger le fichier propre.
- Les types de `lib/api.ts` suivent les modèles Pydantic ; tous les libellés dans `lib/labels.ts`.

### 7.14 Tests

- Comptes : inscription, unicité de l'e-mail et du pseudonyme, connexion, mauvais mot de passe, déconnexion, session expirée, 401 sans cookie, empreinte scrypt vérifiée.
- Propriété : 404 sur le projet d'un autre (lecture, SSE, décision, export, suppression) ; 403 sur le son d'un autre (retrait, consentement, prix, fichier propre).
- Grand livre : Hobbyist accordé une seule fois ; achat simulé ; le pack offert ne s'achète pas ; soldes ; deux dépenses concurrentes ne font jamais passer le solde sous zéro.
- Analyse : coût calculé, 409 si le coût accepté diffère, 402 si le solde manque (rien n'est créé), remboursement à l'échec et à la reprise au démarrage, jamais deux fois, relance débitée de nouveau.
- Export : devis ; frais au premier export seulement ; un son déjà licencié n'est plus facturé ; son de l'acheteur et son de l'équipe à 0 ; 409 si un prix a changé ; 402 sans rien construire ; échec de ffmpeg sans débit ; licences uniques par projet et son ; gains du créateur avec rétention ; passeport avec identifiants de licence et sans prix ; MD5 vidéo inchangé.
- Prix : commission et taux réduit, arrondi, son gratuit, modification par le créateur seulement.
- Aperçu : la réponse diffère du fichier propre ; fichier propre réservé au créateur.
- Gains : seuil, disponibilité après rétention, conversion, retrait au-delà du disponible refusé.
- Les tests existants passent avec un compte de test.

### 7.15 Documentation (modifications ciblées)

- **« pièces » → « crédits »** partout : document de référence (avec une entrée 1.3 au journal des versions), `README.md`, `docs/*.md`, la spec et le plan de la marketplace, `.claude/CLAUDE.md`.
- `README.md` : comptes, crédits, réel / simulé (paiement et retrait simulés, montants provisoires), limites, prochaines étapes.
- `docs/architecture.md`, `docs/ethique.md` (droits : licences ; transparence : prix affiché avec commission ; données : comptes en base locale), `docs/donnees.md`, `.claude/CLAUDE.md` (« no auth » / « coins » deviennent faux, nouvelles routes et paquets).

## 8. Choix faits sans l'équipe, à vérifier

1. Pseudonyme unique, non modifiable dans ce travail ; il remplace le champ `auteur` des sons.
2. Le projet d'un autre répond 404 ; le son d'un autre, 403 (la bibliothèque est publique entre comptes connectés).
3. 402 pour « crédits insuffisants », 409 pour « coût ou prix changé ».
4. Arrondi au crédit supérieur pour le prix affiché ; un son gratuit ne porte pas de commission.
5. Formule provisoire de l'analyse : minutes entamées × somme des tarifs des modules sélectionnables résolus.
6. Les sons dont le fichier manque ne sont ni mixés ni facturés.
7. Pas de remboursement à la suppression d'un projet ; licences conservées.
8. L'historique des ventes du créateur ne révèle pas le projet de l'acheteur.
9. Les montants en argent sont stockés en texte décimal pour éviter les erreurs d'arrondi.
10. Si le navigateur ne sait pas lire la durée du clip (format non pris en charge), le formulaire indique « coût calculé après l'envoi » : le premier envoi reçoit 409 avec le coût, et l'utilisateur confirme en renvoyant le clip.
11. Mettre à jour le document de référence : terminologie, **et** reporter les cas limites tranchés (section 20) dans les sections concernées, y compris l'exception à la section 8.4 : un son retiré mais déjà placé dans un projet reste vendu à l'export de ce projet.

## 9. Laissé au constructeur

Noms exacts des modules et fonctions (un paquet `asaru/accounts` et un paquet `asaru/billing` sont suggérés), forme exacte des modèles de réponse, paramètres scrypt raisonnables, intervalle et fréquence du bip de la marque sonore, découpage des composants React, mise en page dans le cadre des écrans ci-dessus.
