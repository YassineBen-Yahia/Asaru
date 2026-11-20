# Registre public : entrée toujours créée, identité scellée à durée bornée

Date : 18/11/2026 · Remplace l'embargo de `2026-11-17-registre-embargo-passeport-design.md` (§ 7.3 et la règle « 404 avant la date »). Le reste de ce document-là (passeport, empreinte, instantané public) reste vrai.

## 1. Intention

L'embargo actuel cache l'entrée **entière** : un film peut sortir publiquement pendant que son usage de l'IA reste invisible (délai généreux), ou, avec un délai court, obliger à lister un travail privé. Un projet d'amateur est forcé dans une liste publique. Rendre l'inscription optionnelle ruinerait le registre.

Principe : **l'entrée existe dès l'export, sans exception ; l'embargo ne cache que l'identité du film**, pour une durée **bornée**. L'usage de l'IA reste donc toujours listé.

## 2. Objectifs

1. Chaque export crée une entrée publique immédiatement. Pas d'option « ne jamais publier » pour l'existence de l'entrée.
2. Entrée **scellée** : id opaque, mois d'export, statut « scellée », contributions IA (sous-titres / notes / sons, oui/non), énergie, empreinte du kit, empreinte d'engagement du passeport, échéance de révélation, dates des déclarations de non-sortie. Ni titre, ni cinéaste, ni sons, ni créateurs.
3. Entrée **révélée** : passeport public complet, comme aujourd'hui. L'empreinte d'engagement + le sel publiés à la révélation permettent à quiconque de vérifier que le passeport n'a pas changé.
4. Embargo : motif + date de sortie prévue. 12 mois, renouvelable par pas de 6 mois, 24 mois au plus (valeurs dans `settings.yaml`).
5. Révélation automatique à la première de : date prévue, levée anticipée, échéance de la période. **Le silence révèle** (décision de l'équipe).
6. Au plafond (24 mois), si le film n'est pas sorti : révéler, ou **déclarer « ce film n'a pas été rendu public »**. L'entrée reste scellée, la date de la déclaration est publique, la déclaration se répète à chaque période de 12 mois.
7. Signalement public (formulaire), vérification interne des licences, confirmation par un·e admin : l'entrée est révélée à la date réelle de sortie, statut « révoqué » avec le motif public « fausse déclaration de non-sortie », option d'embargo suspendue pour ce compte. Les licences de sons ne changent pas.
8. À l'export avec embargo, l'utilisateur accepte une clause (case à cocher, acceptation enregistrée).
9. Brouillons, essais, analyses : aucune entrée. Seul l'export en crée une (inchangé).

## 3. Hors périmètre (politique seulement, rien n'est construit)

- Procédure de notification et délai de réponse (proposition : 14 jours) : l'admin décide à la main, aucun e-mail n'existe.
- Relecture juridique de la clause.
- Exigence future d'un passeport valide par les festivals.
- Limitation de débit / anti-spam du formulaire de signalement, vérification de l'identité du signalant.
- Annulation d'une révocation, modification des fichiers d'un kit déjà remis.

## 4. Ce qui serait un échec même si tout fonctionne

- Un champ identifiant (titre, cinéaste, sons, créateurs, détail du « qui a fait quoi », motif, `owner_id`, id du projet) sur une route publique pour une entrée scellée.
- Une entrée scellée qui répond 404 (elle doit exister publiquement) ou une option qui permet de ne pas en avoir.
- Un embargo qui dépasse le plafond sans déclaration datée et publique.
- Une promesse de plus que le backend : « film sans IA », « certifié », « vérifié ». Le passeport d'un kit déjà remis dit « statut à jour dans le registre ».
- Les licences de sons touchées par une révocation, ou un créateur de son puni.
- Principes inchangés : l'œuvre n'est jamais modifiée (MD5 vidéo), l'IA propose / l'humain décide, créateurs payés et nommés.

## 5. Limites honnêtes (mots à utiliser dans l'interface et les docs)

> Le registre atteste uniquement de ce qu'Asaru a fait. Il ne peut pas prouver qu'un film n'utilise pas d'IA ailleurs, et Asaru ne peut pas détecter à lui seul une sortie en dehors de la plateforme.

Conséquence de « le silence révèle » : un·e amateur·rice qui ne se connecte plus voit son identité révélée à l'échéance. Le seul avertissement est dans l'application (pas d'e-mail) ; la boîte d'export le dit en toutes lettres.

## 6. Approches envisagées

| Approche | Pour | Contre |
|---|---|---|
| **A. État dérivé à la lecture + journal d'événements** (retenue) : `publie_le` reste « date à partir de laquelle l'identité est publique », tenue à jour à chaque action ; scellée ⇔ `publie_le > aujourd'hui` | aucun planificateur (le projet n'en a pas), même modèle que l'embargo actuel, testable avec `today_utc` | chaque action doit recalculer `publie_le` (une seule fonction) |
| B. Tâche planifiée qui bascule les états | états explicites | infrastructure inexistante, une révélation manquée = fuite d'état |
| C. Deux tables (scellées / révélées) | séparation nette | migrations et jointures pour rien |

**Empreinte du passeport.** L'empreinte du kit exclut `passport.*` : elle ne prouve pas le passeport. On ajoute un **engagement salé** : `sha256(sel + JSON canonique des champs du passeport public)`, calculé à l'export, publié scellé ; le **sel n'est publié qu'à la révélation** (sinon un dictionnaire de titres confirmerait une supposition). Alternative écartée : hash non salé du passeport (vérifiable par force brute sur les titres).

## 7. Conception

### 7.1 Données (migration 5, on **ajoute**, on ne modifie pas la 4)

`registre` gagne : `owner_id` (privé ; repris de `projects.owner_id` pour les lignes existantes), `scelle` (0/1), `echeance` (fin de la période en cours), `plafond_le` (premier export + 24 mois), `date_prevue` (nullable), `motif` (privé), `derniere_declaration_le`, `engagement`, `sel`, `conditions_version`, `conditions_acceptees_le`, `revoque_motif` (nul = non révoqué). Lignes existantes : `publie_le <= aujourd'hui` → `scelle=0` ; `> aujourd'hui` → `scelle=1`, `echeance = date_prevue = publie_le`, motif « repris de l'ancien embargo », `plafond_le` = premier export + 24 mois.

Tables nouvelles : `registre_evenements` (journal à ajout seul : `scelle`, `date_prevue`, `renouvele`, `declare_non_sorti`, `leve`, `reexport` (empreinte), `revoque`) ; `registre_signalements` (id, date, lien, date publique, `son_id` optionnel, `public_id` optionnel, précisions, statut `ouvert|confirme|classe`, traité le).
`accounts` gagne `is_admin` (0/1) et `embargo_suspendu_le` (nullable).

### 7.2 Règles (`asaru/registry/embargo.py`, dates UTC, mois avec repli du 29-31)

- `publie_le` : pas d'embargo → jour de l'export ; scellée → `min(echeance, date_prevue)` ; levée → jour de la levée ; révoquée → date réelle de sortie.
- Création : `échéance = export + embargo_initial_mois`. `date_prevue` ≥ aujourd'hui, motif obligatoire (≤ 200 caractères), conditions cochées, sinon 422. Compte suspendu : 422. Premier export seulement (comme aujourd'hui).
- Fenêtre : renouveler et déclarer ne sont possibles que dans les `fenetre_action_jours` (60) **avant** l'échéance, tant que l'entrée est encore scellée.
- Renouveler : `echeance += embargo_renouvellement_mois`, plafonnée à `plafond_le`. Impossible une fois le plafond atteint.
- Déclarer (seulement quand `echeance >= plafond_le`) : `echeance += declaration_periode_mois`, `derniere_declaration_le = aujourd'hui`.
- Renouveler et déclarer peuvent poser une nouvelle `date_prevue` (≥ aujourd'hui) ; `POST …/date-prevue` la repousse aussi à tout moment, sans dépasser `echeance`.
- Lever : `publie_le = aujourd'hui`, à tout moment.
- Ré-export d'une entrée scellée : l'embargo ne change pas ; l'empreinte et l'engagement se mettent à jour, et chaque empreinte est ajoutée au journal (affichées : courante + précédentes) pour qu'aucune réécriture ne soit silencieuse.
- Réglages (`registre:`) : `embargo_initial_mois: 12`, `embargo_renouvellement_mois: 6`, `embargo_plafond_mois: 24`, `declaration_periode_mois: 12`, `fenetre_action_jours: 60`. Remplacent `embargo_max_annees`.
- Contributions IA (scellée) : calculées à l'export depuis les lignes `ia: true` de « qui a fait quoi » (Sous-titres, Note culturelle, Son).

### 7.3 Routes

- Public : `GET /api/registre` (cartes scellées ou révélées, plus récentes d'abord ; la recherche ne trouve que l'identité des entrées révélées/révoquées) ; `GET /api/registre/{id}` ; `POST /api/registre/signalements`. Modèles `extra="forbid"` distincts pour scellée / révélée, discriminés par `etat` (`scellee | revelee | revoquee`). La révélée porte `engagement` + `sel`.
- Propriétaire (`/api/compte/registre`) : liste de ses entrées (état, échéance, action possible, jours restants) ; `POST …/{public_id}/lever | renouveler | declarer | date-prevue`. Par `public_id` et `owner_id`, donc valable même si le projet est supprimé ; autre compte = 404.
- Admin (`is_admin`, sinon 403) : `GET /api/admin/signalements` (avec les entrées scellées qui ont une licence sur le son signalé) ; `POST …/{id}/confirmer {public_id, public_depuis}` (révèle, révoque, suspend le compte, journalise, dans une transaction) ; `POST …/{id}/classer`. Script `scripts/make_admin.py <e-mail>`.
- Export : `ExportIn.embargo: {motif, date_prevue, conditions_acceptees} | None` remplace `publication_differee`. Le devis expose `embargo_possible` (premier export et compte non suspendu), `embargo_initial_mois`, `conditions`.
- Clause (texte dans le code, version 1) : la déclaration est sincère ; une fausse déclaration entraîne la révélation forcée ; l'utilisateur consent d'avance à la publication de son identité dans ce cas.

### 7.4 Passeport du kit

`public` gagne `scelle`. Le HTML dit : « Identité scellée jusqu'au … au plus tard. Statut à jour : voir le registre. » (le fichier remis ne peut plus changer ; le registre fait foi). Ligne sur les limites honnêtes.

### 7.5 Web

- Boîte d'export : « Révéler dès l'export » par défaut ; option « Sceller l'identité » → motif, date prévue, durée initiale et plafond affichés, avertissement « le silence révèle l'identité à l'échéance, aucun e-mail n'est envoyé », case des conditions.
- Page kit : panneau d'entrée (échéance, lever / renouveler / déclarer / repousser la date selon l'état). Bandeau sur `/projets` pour les entrées dont une action est possible.
- `/registre` : cartes scellées (id, mois, contributions IA, échéance) et révélées ; `/registre/[id]` : scellée, révélée (avec bloc « vérifier l'engagement »), révoquée (bandeau + motif + date de sortie). Bouton « Signaler » (formulaire modal) sur la liste et les fiches.
- `/admin/signalements` (lien dans la barre latérale seulement si `est_admin` de `MeOut`).
- `lib/api.ts`, `lib/queries.ts`, `lib/labels.ts` à jour ensemble.

## 8. Tests (API, hors ligne)

Machine d'état avec `today_utc` injecté : création, révélation à `date_prevue` / à l'échéance / par levée ; fenêtre ; renouvellement plafonné ; déclaration refusée avant le plafond ; silence révèle ; suspension. Fuites : aucune clé identifiante dans la réponse scellée (liste, détail, recherche). Engagement : recalculable depuis la réponse révélée avec le sel, faux avec un champ changé, sel absent tant que scellée. Propriétaire par `public_id` après suppression du projet ; autre compte 404. Signalement → confirmation → révoquée + révélée + compte suspendu + licences intactes, en une transaction. Export sans embargo inchangé ; 422 sans conditions ; MD5 vidéo. Web : `pnpm typecheck`, `pnpm lint`, `pnpm test`.

## 9. Docs

`.claude/Asaru_reference_doc.md` (§ 12, § 19, § 20, § 21, § 22 v1.6, lignes « immédiate ou différée »), `.claude/CLAUDE.md` (section Public registry, Gotchas), `docs/ethique.md`, `docs/architecture.md`. Modifications ciblées, pas de réécriture.

## 10. Ce que je tranche (à relire)

1. `publie_le` reste la colonne de visibilité (un seul prédicat à la lecture).
2. Fenêtre de 60 jours avant l'échéance pour renouveler/déclarer (sinon on pourrait empiler des déclarations d'avance).
3. `date_prevue` repoussable jusqu'à l'échéance : sans cela, un renouvellement serait sans effet quand elle tombe avant l'échéance.
4. Motif privé, visible de l'admin seulement ; ≤ 200 caractères.
5. Engagement salé, sel publié à la révélation seulement.
6. Historique d'empreintes publié (ré-export d'une entrée scellée).
7. La suspension ne touche que les futurs exports du compte, pas ses autres entrées déjà scellées.
8. Pas de limitation de débit sur le signalement (hackathon) ; le signalement ne produit aucun effet sans décision admin.
9. La clause juridique reste dans la liste « décisions ouvertes » du document de référence, pas dans l'interface.
