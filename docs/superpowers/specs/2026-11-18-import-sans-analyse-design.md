# Importer un clip sans analyse IA : design

## Intention
Importer un film ne doit pas obliger à lancer (ni payer) une analyse IA. L'utilisateur·rice importe, travaille à la
main (sons, notes, sous-titres), et peut lancer l'analyse plus tard, ou jamais.

## Buts / non-buts / anti-buts
- **Buts** : import sans module (coût 0) ; projet ouvert tout de suite dans l'espace de travail ; analyse lancée
  plus tard depuis l'espace de travail.
- **Non-buts** : relancer un module déjà exécuté ; fusionner des sous-titres écrits à la main avec ceux de l'IA ;
  changer la facturation.
- **Anti-but** : une analyse tardive qui détruit un travail fait à la main.

## Approches (choisie : A)
- **A. Garder les cases, en autoriser zéro (choisie).** Formulaire inchangé ; sans analyse cochée, le bouton dit
  « Importer » ; analyse tardive par un bouton « Analyser » de l'espace de travail.
- B. Import seul, toute analyse depuis l'espace de travail. Écartée : ajoute une étape à qui veut l'IA.
- Écartée aussi : réutiliser le statut `cree` pour un projet importé (le démarrage le marquerait en échec).

## Design
**API**
- `resolve()` accepte une sélection vide (ordre `[]`, aucun ajout). `create_project` exécute `prepare` à l'import
  quand aucun module n'est choisi (ffmpeg seul, gratuit : WAV + onde), et le projet prend le nouveau statut
  `importe` (terminal, modifiable, ajouté à `ProjectStatus` et `TERMINAL_STATUSES`).
- `POST /projects` : `modules` peut être vide ; coût 0, aucun débit, aucune analyse lancée.
- `POST /projects/{id}/analyse` accepte aussi un projet `importe` ou `analyse` (en plus de `echec`). Corps :
  `cout_accepte` + `modules` ; mêmes contrôles 409/402 qu'à l'import ; seuls les modules pas encore exécutés sont
  lancés (`jobs` ajoutés à ceux qui existent). Un échec rembourse comme aujourd'hui.
- Une analyse tardive **conserve** points, décisions et sous-titres : ses points sont ajoutés avec de nouveaux
  identifiants (jamais réutilisés), au lieu de `save_points([])`. Le module Sous-titres est refusé (409, message
  français) s'il existe déjà des lignes de sous-titres.
- `POST …/subtitles` crée `subtitles_fr.json` vide au premier ajout au lieu de répondre 409.
- Passeport : sans module `subtitles` exécuté, les lignes écrites à la main sont « écrites par l'auteur·rice »
  (`ia: false`) ; `modules.executes` reste vide, ce qui est vrai.

**Web**
- Formulaire : cases **décochées par défaut** (mon choix), erreur « au moins une analyse » supprimée, bouton
  « Importer » (sans coût) ou « Importer et analyser (N crédits) », résumé de coût masqué si rien n'est coché.
- Statut `importe` : étiquette française dans `lib/labels.ts`, ouvre l'espace de travail (pas `AnalysisView`).
- Espace de travail : bouton « Analyser » (modules non exécutés, devis, solde) qui appelle la route ci-dessus,
  puis suit l'analyse comme aujourd'hui.

## Contraintes
Texte utilisateur en français ; ne jamais dire plus que ce que fait le backend ; les types de `lib/api.ts`
reflètent les modèles Pydantic ; Next.js 16 (lire `node_modules/next/dist/docs/` avant une API incertaine).
Tests : API hors ligne (import vide, analyse tardive qui garde le travail, refus des sous-titres, passeport) et
`pnpm test` / `typecheck` pour le web. Mettre `CLAUDE.md` à jour en place.

## Laissé à l'implémenteur
Emplacement exact du bouton « Analyser » dans l'espace de travail ; libellés précis ; détail du statut quand une
analyse tardive échoue (retour à `importe` ou `analyse` selon ce qui existait).

## Écarts constatés à l'implémentation
- Une analyse tardive qui échoue **annule** ce qu'elle avait ajouté (points, sous-titres, modules) et rembourse **son seul
  débit** (`Project.debit_analyse`, `refund_analysis(entry_id=…)`), sans toucher aux analyses précédentes ; le projet
  retrouve son statut (`statut_avant_analyse`) au lieu de passer en `echec`.
- Après une analyse tardive, un projet `exporte` devient `valide` (le kit n'est plus à jour) ; `importe` devient `analyse`.
- La frise « Sous-titres » est toujours présente (comme Son et Sens), puisqu'on peut y écrire sans analyse.
- Non vérifié : le parcours dans un navigateur (tests API, typecheck et lint passent ; pas d'essai manuel de l'interface).
