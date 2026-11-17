# Bibliothèque sonore ouverte aux créateurs de sons (marketplace) et passage à SQLite

Date : 17/11/2026 · Référence : document de référence de l'équipe v1.2, sections 7, 8, 18.

## 1. Intention

Aujourd'hui, la bibliothèque sonore est un fichier `records.yaml` rédigé à la main, avec 3 entrées sans fichier audio. Le document de référence prévoit qu'**un utilisateur publie lui-même des sons tunisiens** (section 8.2) : la bibliothèque devient la source des points Son et, à terme, un revenu pour les ingénieurs du son et les bruiteurs.

Ce travail ouvre la publication d'un son dans l'application (API et web) en respectant toutes les règles déjà tranchées : SME obligatoire et guidé par des consignes, garanties du créateur, consentement à l'entraînement, note culturelle proposée par l'IA et décidée par le créateur, retrait du son et retrait du consentement. Il fait en même temps passer le stockage des projets et de la bibliothèque sur **SQLite**, pour préparer la suite (licences, registre).

## 2. Objectifs

1. Publier un son depuis l'interface : fichier audio, fiche complète, SME, note culturelle décidée, consentement, garanties. Le son est **publié aussitôt** (pas de modération, document de référence v1.2).
2. Consulter la bibliothèque (sons de l'équipe et sons publiés), écouter le fichier, ouvrir la fiche d'un son.
3. Retirer un son (il n'est plus proposé, les projets qui l'ont déjà placé le gardent) et retirer le consentement à l'entraînement (définitif, expliqué honnêtement).
4. Les sons publiés entrent dans les propositions du module `foley`, leur SME rejoint la couche accessibilité, et leur note culturelle devient un point `sens` lié, comme aujourd'hui.
5. Projets, points, décisions et sons sont stockés dans une base SQLite unique.
6. Écouter les sons proposés dans l'espace de travail.

## 3. Hors périmètre (pour ce travail)

- Authentification et comptes : le créateur saisit son pseudonyme, n'importe qui peut publier ou retirer.
- Crédits, packs, prix, commission, conversion en argent : **aucun champ prix** sur la fiche.
- Licences par projet et identifiants d'attestation.
- Marque sonore audible sur les aperçus et porte d'export : on écoute le fichier propre.
- Sons générés par IA : seuls les enregistrements réels sont acceptés.
- Modération (retirée du document de référence en v1.2).
- Modifier une fiche après publication (seuls les deux retraits existent).
- Pistes séparées à l'export (l'export continue de mixer, comme aujourd'hui).
- Reprendre les anciens dossiers de projets JSON : ils ne se chargent plus.
- Registre public.

## 4. Ce qui serait un échec même si tout fonctionne

- L'interface ou le passeport laissent croire qu'un son est modéré, licencié, ou qu'un entraînement a lieu.
- Une note proposée par l'IA atteint la bibliothèque sans que le créateur l'ait approuvée, réécrite ou écartée.
- Le classement des sons proposés dépend du consentement à l'entraînement.
- Un son sans SME, sans garanties ou sans fichier audio lisible est publié.
- Un son retiré casse l'export d'un projet qui l'avait déjà placé.
- Le flux vidéo est ré-encodé (le test MD5 doit continuer de passer).

## 5. Contraintes

- Tout le texte visible, les erreurs (`{"detail": "<message en français>"}`) et la documentation restent en français.
- Python ≥ 3.11, `sqlite3` de la bibliothèque standard, **aucune nouvelle dépendance** côté API.
- Next.js 16 (lire `apps/web/node_modules/next/dist/docs/` en cas de doute), shadcn/ui, TanStack Query, jetons de marque existants.
- Les tests restent hors ligne et sans clé ; `ASARU_FAKE=1` donne une réponse figée pour la note proposée.
- Principe 4 : ne jamais dire plus que ce qui est vrai, dans l'interface comme dans le passeport.
- Les modules du pipeline ne touchent toujours ni à l'API ni au stockage directement.
- Le dépôt contient des modifications non commitées (note culturelle jointe au son) : ce travail part de cet état.

## 6. Approches envisagées

**Stockage des sons publiés.**

| Approche | Avantages | Inconvénients |
|---|---|---|
| A. Un dossier par son sous `storage/library/<id>/` (JSON + audio), fusionné avec le YAML | même modèle que les projets, rien d'utilisateur dans git | deux sources de sons, pas de requêtes |
| B. Ajouter au `records.yaml` versionné | une seule source | les envois des utilisateurs finissent dans git, réécriture du YAML (commentaires perdus), écritures concurrentes sur un seul fichier |
| **C. SQLite** (retenue) | requêtes, transactions, prêt pour licences et registre | changement plus large : les projets passent aussi en base |

**Choix de l'équipe :** SQLite, pour **la bibliothèque et les projets** (projets, points, décisions). Les médias et les gros artefacts restent des fichiers. Le `records.yaml` de l'équipe reste la source versionnée des sons de l'équipe et il est **importé en base au démarrage**.

**Note culturelle.** La proposition de l'IA est demandée **avant** la publication, par un appel séparé depuis le formulaire. Le créateur décide sur le formulaire et seule la note décidée est envoyée. Comme la publication est immédiate, produire la note après coup publierait une note IA sans décision humaine (principe 2).

## 7. Conception

### 7.1 Base de données

- Un fichier `storage/asaru.db` (git-ignoré), chemin dans `config/settings.yaml` (`paths.database`).
- Accès par `sqlite3`, une connexion par opération, mode WAL et `busy_timeout`, clés étrangères activées. Le flux SSE relit le projet en base au lieu de `project.json`.
- Schéma versionné par `PRAGMA user_version` et une liste ordonnée de scripts SQL appliqués à l'ouverture.
- Tables :
  - `projects` : les champs de `Project` ; les listes (`modules_*`, `jobs`, `providers_used`) en colonnes JSON.
  - `points` : `project_id`, `id`, `ordre`, `type`, `start`, `end`, `risk`, `nature`, `status`, `source_module`, `proposal` (JSON), `linked_to` (JSON). Le contrat `Point` ne change pas.
  - `decisions` : journal append-only, comme `decisions.json`. Les identifiants de points déjà décidés ne sont jamais réutilisés.
  - `sounds` : la fiche (7.2).
- `ProjectRepository` garde la même interface publique ; seule son implémentation change (`load_project`, `save_points`, `append_decisions`, `list_ids`, `delete`…). `save_artifact` / `load_artifact` et `ProjectPaths` (vidéo, audio, images clés, transcription, sous-titres, cache, export) restent sur disque.
- Supprimer un projet supprime ses lignes et son dossier.
- Les anciens dossiers `storage/projects/<id>/project.json` sont ignorés.

### 7.2 La fiche son

`LibrarySound` est étendu (le contrat reste commun à l'API, au pipeline et au web) :

| Champ | Règle |
|---|---|
| `id` | généré à partir du titre (slug + suffixe si collision) ; fixe pour les sons de l'équipe |
| `origine` | `equipe` (importé du YAML) ou `createur` (publié dans l'application) |
| `fichier` | audio ; pour `createur`, rangé sous `storage/library/<id>/` |
| `titre` | obligatoire |
| `description` | obligatoire pour `createur` |
| `tags` (mots-clés) | au moins un pour `createur` |
| `lieu` | obligatoire pour `createur` (ex. : souk El Attarine) |
| `contexte` | facultatif (ex. : matinée, jour de marché) |
| `auteur` | pseudonyme public, obligatoire pour `createur` |
| `licence` | texte libre pour l'équipe (CC0) ; vide pour `createur` (aucune licence émise, voir 7.7) |
| `nature` | `reel` uniquement par l'API ; `synthetique_test` reste réservé aux fixtures |
| `voix_identifiables` | oui / non, obligatoire pour `createur` |
| `sme_fr` | obligatoire, validé selon les consignes (7.3) |
| `note` | note culturelle décidée par le créateur, ou absente (7.4) |
| `glossary_ref` | conservé pour les sons de l'équipe |
| `consentement_entrainement` | oui / non, obligatoire pour `createur` ; vide (« non renseigné ») pour l'équipe |
| `consentement_retire_le` | date du retrait du consentement, sinon vide |
| `garanties` | liste des garanties cochées et date (7.5) |
| `statut` | `publie` / `retire` ; `retire_le` |
| `publie_le` | date |
| `source_url` | facultatif |

### 7.3 SME et consignes de rédaction

Le formulaire affiche les consignes à côté du champ, avec un aperçu du rendu :

- entre crochets : `[Brouhaha du souk]` ;
- court : une ligne de sous-titre au plus (42 caractères, `subtitles.max_chars_per_line`) ;
- décrire le son et sa source, au présent, sans interpréter une émotion ;
- pas de nom de personne.

L'API **refuse** un SME vide, sans crochets ou trop long, avec un message en français. Les autres consignes sont affichées mais pas vérifiées automatiquement.

### 7.4 Note culturelle proposée par l'IA, décidée par le créateur

- `POST /api/library/note-suggestion` reçoit titre, description, mots-clés, lieu et contexte. Rien n'est enregistré.
  1. Correspondance floue avec le glossaire (le même mécanisme que le module `culture`) : si une entrée correspond, sa note est proposée **sans appel au LLM**, avec `glossary_id` et le statut de l'entrée (`brouillon` aujourd'hui).
  2. Sinon, le LLM configuré dit si le son porte une référence culturelle à expliquer et, si oui, propose `term`, `note_short` (≤ `culture.note_short_max`) et `note_long`. Ces notes sont marquées « hors glossaire, à vérifier ».
  3. La réponse peut être « aucune note ». En `ASARU_FAKE=1`, la réponse est figée. Avec `cloud_allowed: false` et un LLM cloud, l'erreur habituelle est renvoyée et le créateur peut toujours écrire sa note ou n'en mettre aucune.
- Sur le formulaire, le créateur **approuve**, **réécrit** ou **écarte** la proposition. Il peut aussi écrire une note sans demander de proposition.
- La fiche enregistre la note décidée et sa trace : `redigee_par` (`ia`, `ia_reecrite`, `createur`), `glossary_id`, `in_glossary`, le modèle utilisé s'il y en a eu un.
- `sound_note()` reste le seul endroit qui résout la note d'un son : d'abord la note de la fiche, sinon l'entrée du glossaire désignée par `glossary_ref` (sons de l'équipe). Le point `sens` lié est créé comme aujourd'hui (`a_valider`, `source_module: regle_de_lien`, `nature: ia` car il est créé par une règle) ; sa proposition porte en plus `note_source: fiche_du_son` et `redigee_par`, que l'inspecteur et le passeport affichent.

### 7.5 Garanties et consentement

Le créateur coche obligatoirement :

1. « Cet enregistrement m'appartient. »
2. « Les personnes dont la voix est reconnaissable ont donné leur consentement. »
3. « Aucune musique appartenant à un tiers n'y figure (par exemple, une radio dans le souk). »
4. Seulement si voix identifiables **et** consentement à l'entraînement : « Ces personnes ont aussi consenti à l'entraînement. »

Le consentement à l'entraînement est une question oui / non, sans valeur par défaut. Le formulaire affiche les conditions de la section 8.5 (usage limité aux modèles propres à Asaru, ni clonage de voix ni revente, retrait possible mais un entraînement déjà fait ne peut pas être défait). Il précise aussi, pour être exact, qu'**Asaru n'entraîne aucun modèle aujourd'hui** : le consentement vaut pour les entraînements futurs. L'interface ne mentionne pas la réduction de commission, puisque la commission n'existe pas encore.

### 7.6 Fichier audio

- Formats acceptés : WAV, MP3, FLAC, OGG, M4A. Taille maximale réglable (`library.max_upload_mb`, 50 Mo par défaut).
- `ffprobe` doit trouver un flux audio ; sinon refus en français. Le fichier est conservé tel quel (le mixage de l'export passe déjà par ffmpeg).
- `GET /api/library/{id}/audio` sert le fichier avec `Range` (même logique que la vidéo) ; 404 en français si le fichier manque (cas des sons de l'équipe en attente).

### 7.7 Retraits et effets sur les projets

- **Retirer le son** (`POST /api/library/{id}/retirer`) : statut `retire`, date. Il n'est plus proposé par `foley`. Un projet qui l'a **déjà placé** le garde et l'exporte normalement. Le placer de nouveau (approuver ou réécrire un point avec ce son alors qu'il n'y était pas déjà placé) est refusé avec un message. Les listes de candidats l'affichent comme « retiré ». Le retrait est définitif.
- **Retirer le consentement** (`POST /api/library/{id}/retirer-consentement`) : `consentement_entrainement` passe à non, avec la date. Définitif. Le texte de confirmation dit qu'un entraînement déjà fait ne peut pas être défait.
- Un son de l'équipe disparu du YAML est marqué `retire` à l'import, pas supprimé, pour que les projets qui l'ont placé continuent de s'exporter.
- **Passeport :** pour chaque son, l'origine (équipe ou créateur), le pseudonyme du créateur, la nature, le lieu, les voix identifiables, le consentement à l'entraînement (oui / non / retiré le … / non renseigné), et la licence. Pour un son de créateur, la licence s'affiche « aucune licence émise (prototype sans crédits) ». Le SME est indiqué comme « écrit par le créateur du son ».

### 7.8 Recherche de bruitage

La recherche reste simulée (recouvrement de mots-clés), mais elle porte sur tous les sons `publie` de la base (titre, mots-clés, description). Le classement ne dépend que du score ; le consentement et l'origine n'y entrent pas.

### 7.9 API

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/api/library` | tous les sons (y compris retirés, avec leur statut), présence du fichier |
| `GET` | `/api/library/{id}` | une fiche |
| `GET` | `/api/library/{id}/audio` | le fichier, avec `Range` |
| `POST` | `/api/library` | publier (multipart : `audio` + champs de la fiche + garanties) |
| `POST` | `/api/library/note-suggestion` | proposer une note culturelle, sans rien enregistrer |
| `POST` | `/api/library/{id}/retirer` | retirer le son |
| `POST` | `/api/library/{id}/retirer-consentement` | retirer le consentement |

Les écritures sur la bibliothèque passent par un verrou unique, comme les écritures d'un projet.

### 7.10 Interface web

- Barre latérale : « Bibliothèque sonore » (`/sons`) et « Publier un son » (`/sons/publier`).
- `/sons` : recherche par mot, liste des sons (titre, créateur, lieu, badge Équipe / Créateur·rice, SME, consentement, statut, lecteur audio si le fichier existe). Les sons retirés sont masqués par défaut, avec une option pour les afficher.
- `/sons/publier` : un formulaire en sections. Le fichier (dépôt, écoute locale avant envoi), la fiche, le SME (consignes et aperçu), la note culturelle (bouton « Proposer une note », puis approuver / réécrire / écarter, ou écrire), les voix identifiables, le consentement (conditions affichées) et les garanties. L'envoi affiche une barre de progression, puis ouvre la fiche publiée.
- `/sons/[id]` : la fiche complète, le lecteur, et les actions « Retirer le son » et « Retirer le consentement », chacune avec une boîte de confirmation qui dit ce qui se passe.
- Inspecteur d'un point Son : un lecteur pour chaque candidat, le badge « retiré » et l'auteur de la note jointe.
- Les types de `lib/api.ts` suivent les modèles Pydantic ; tous les libellés passent par `lib/labels.ts`.
- Aucun texte ne parle de modération, de prix, de licence émise ou d'entraînement en cours.

### 7.11 Tests

- Dépôt SQLite : création, sauvegarde et rechargement des projets, points et décisions ; suppression ; migration du schéma sur une base vide ; IDs jamais réutilisés.
- Les tests existants (pipeline, API de bout en bout, export, MD5 vidéo) passent sur la base temporaire.
- Bibliothèque : import idempotent du YAML ; publication valide ; refus sans SME, avec un SME mal formé, sans garantie, sans la 4e garantie quand elle est requise, avec un fichier non audio ; un son retiré n'est plus proposé mais un projet qui l'a placé s'exporte encore ; placer un son retiré est refusé ; le retrait du consentement est définitif ; proposition de note (fausse) avec et sans correspondance au glossaire ; la note de la fiche crée le point `sens` lié ; le passeport affiche le consentement et l'absence de licence.

### 7.12 Documentation à mettre à jour (modifications ciblées)

`README.md` (API, stockage, réel / simulé, limites, prochaines étapes), `docs/architecture.md`, `docs/ethique.md` (droits : sons publiés par leur créateur avec garanties ; données : base SQLite locale), `docs/donnees.md`, `apps/api/data/library/sounds/README.md`, `.claude/CLAUDE.md` (« pas de base de données » devient faux).

## 8. Choix faits sans l'équipe, à vérifier

1. `sqlite3` standard sans ORM, migrations par `user_version`.
2. Les sons publiés sont rangés sous `storage/library/<id>/`, la base sous `storage/asaru.db`.
3. Les consignes SME (7.3) et ce que l'API vérifie : crochets et 42 caractères.
4. Champs obligatoires pour un créateur : titre, description, au moins un mot-clé, lieu, pseudonyme, voix identifiables, consentement.
5. Une 4e garantie quand le son contient des voix identifiables et que le créateur consent à l'entraînement (tirée de la section 8.5).
6. La note de la fiche l'emporte sur `glossary_ref`. Le point `sens` lié garde `nature: ia` et porte `redigee_par`.
7. Une correspondance avec le glossaire évite l'appel au LLM.
8. Formats audio et taille maximale de 50 Mo.
9. Placer un son retiré est refusé, sauf s'il était déjà placé sur ce point.
10. Un son de l'équipe disparu du YAML est marqué retiré, pas supprimé.
11. Le passeport dit « aucune licence émise (prototype sans crédits) » pour un son de créateur.

## 9. Laissé au constructeur

Noms exacts des modules et fonctions, découpage des composants React, détails de mise en page dans le cadre des écrans ci-dessus, format exact des colonnes JSON, réglages WAL et délais.
