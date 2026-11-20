# Page d'accueil et refonte de l'interface : design

> Écrit sans revue intermédiaire, à la demande de l'auteur (« je relirai tout à la fin »). Chaque décision prise
> à sa place est marquée **(mon choix)**.

## Intention
Asaru n'a pas de vitrine : `/` redirige vers `/projets`, et un visiteur sans compte tombe sur la connexion. Il faut
une page d'accueil publique qui dise en une phrase ce que fait Asaru et donne envie d'essayer. En même temps,
l'application doit gagner en finition : typographie, composants animés repris de React Bits, sélecteur de date,
navigation entre l'espace public et l'application, et surtout des textes qui parlent **d'Asaru à ses
utilisateur·rices**, pas d'un développeur à un autre.

## Buts / non-buts / anti-buts
- **Buts**
  - Page d'accueil publique sur `/`, avec Sliced Waves dans le premier écran.
  - Composants inspirés de React Bits : Call Chip (barres de traitement), Thought Line (analyse), Elastic Slider
    (lecteurs de sons et volumes), Pixel Card (packs de crédits, seulement comme inspiration).
  - Essayer la police Saans ; servir une alternative libre tant que la licence n'est pas achetée.
  - Remplacer les quatre `<input type="date">` natifs par un vrai sélecteur de date en français.
  - Navigation : le registre public ramène à l'application quand on est connecté·e ; le registre sort de la
    navigation principale de la barre latérale ; logo et pages d'authentification ramènent à l'accueil.
  - Réécrire les textes de toute l'interface (et les messages d'erreur de l'API visiblement techniques).
- **Non-buts** : changer le comportement de l'éditeur (timeline, glisser, raccourcis) ; changer un contrat d'API, la
  facturation ou le registre ; ajouter des pages de tarifs ou un vrai paiement ; traduire l'interface.
- **Anti-buts** : une page d'accueil qui promet plus que ce qui existe (faux témoignages, faux partenaires, chiffres
  inventés, paiement réel) ; un effet visuel qui gêne la lecture ou ignore `prefers-reduced-motion` ; un `401` sur la
  page d'accueil qui renvoie le visiteur vers la connexion ; une police sans licence servie sur le web.

## Contraintes
- Next.js 16 (lire `node_modules/next/dist/docs/` en cas de doute), shadcn/ui (radix, style nova), Tailwind v4.
- Textes en français. Monnaie : « crédits ». Le badge « Mode simulé » reste. Pas de « prototype », « simulé »,
  « provisoire » ailleurs dans l'interface (choix déjà fait par l'auteur), mais rien qui promette de l'argent réel.
- Les packs et les retraits restent simulés ; les montants restent provisoires (ne pas les mettre sur l'accueil).
- `QueryCache.onError` redirige tout `401` vers `/connexion` : l'accueil et l'en-tête public ne doivent jamais
  appeler `useMe`.
- Aucun commit (l'auteur commite) ; pas de sous-agent.

## Approches
- **Page d'accueil**
  - **A. « Programme de séance » (choisie, tirée au sort par le concept-seed d'impeccable, clé `8d6ffebd`).** La page
    se lit comme le programme d'une séance de festival pour un seul film : un écran (Sliced Waves sur fond d'encre,
    le titre posé dessus), puis un programme minuté où chaque « séance » est une étape réelle d'Asaru, chacune montrée
    par un fragment d'interface fidèle (ligne de darija et sa traduction, note culturelle, son placé sur sa piste,
    empreinte du passeport). Le public visé (cinéastes qui préparent des festivals) reconnaît la forme ; l'ordre minuté
    porte une information vraie (le film va de l'import au registre).
  - B. « La timeline comme page » : la page défile comme l'éditeur, une tête de lecture avance et chaque piste se
    remplit. Gardée comme **interaction signature à l'intérieur de A** (la séance « Décider » montre trois pistes
    et une tête de lecture qui avance au défilement), pas comme structure.
  - C. « Le passeport comme page » : la page est le document passeport. Écartée comme structure (trop austère pour un
    premier contact), gardée pour la dernière séance (le passeport et son empreinte).
- **Police** : A. Saans servie seulement via `local()` + alternative libre (choisie) ; B. télécharger l'essai de
  Saans (interdit : l'essai est réservé aux maquettes internes) ; C. garder Manrope (ne répond pas à la demande).
- **Sélecteur de date** : A. shadcn `Calendar` (react-day-picker) dans un `Popover`, locale `fr` (choisi) ;
  B. garder le natif avec un meilleur style (le natif n'est ni localisé ni cohérent entre navigateurs).
- **Composants React Bits** : A. réécrire chaque composant dans le dépôt, icônes lucide, jetons Asaru, textes
  français (choisi) ; B. installer depuis le registre React Bits (ajoute `@hugeicons/*` et `motion`, couleurs et
  textes anglais codés en dur).

## Design

### 1. Typographie (mon choix)
- Pile d'interface : `"Saans"`, puis **Onest** (Google Fonts via `next/font`, variable 100–900 : grotesque aux formes
  rondes, la plus proche de Saans parmi les polices libres), puis `ui-sans-serif`. Saans est déclarée par un
  `@font-face` en `local("Saans Variable"), local("Saans")` seulement : elle s'affiche sur une machine où elle est
  installée, et aucun fichier n'est servi. Un commentaire dans `globals.css` dit où ajouter `url(...)` une fois la
  licence web achetée.
- **Geist Mono** pour les données seulement (timecodes, empreintes, identifiants), via `font-mono`.
- IBM Plex Sans Arabic reste pour la darija. Le logo est en tracés : il ne change pas.
- Échelle : titres de page plus affirmés (`text-2xl`/`text-3xl`, `tracking-tight`, `text-balance`), corps 14 px
  dans l'application, 16–18 px sur l'accueil.

### 2. Page d'accueil `/` (groupe `(public)`, sans `AccountGuard`)
- **En-tête public partagé** (`components/app-shell/public-header.tsx`, mon choix) : logo → `/` ; liens « Registre
  public », « Comment ça marche » (ancre) ; à droite, selon la session : « Mes projets » (connecté·e) ou
  « Se connecter » + « Créer un compte ». La session vient d'un nouveau `useOptionalMe()` : clé `["me","optional"]`,
  un `401` donne `null` au lieu d'une erreur (donc pas de redirection).
- **Premier écran** : fond `--stage` (encre), Sliced Waves en plein cadre (couleurs : teal clair, bleu `son`, ocre
  `sens` ; `lightMode` en thème clair n'est pas utilisé : l'écran reste une salle de projection, sombre dans les deux
  thèmes). Titre : « Votre film, compris ailleurs. Sans y toucher. » ; sous-titre d'une phrase ; deux actions :
  « Préparer un film » (→ `/inscription`, ou `/projets/nouveau` si connecté·e) et « Voir le registre public ».
  Sous le titre, une ligne de darija en écriture arabe et sa traduction, comme un sous-titre posé sur l'écran.
- **Programme** (`#programme`) : 4 séances minutées (colonne de timecodes en `font-mono`) :
  1. *Sous-titres* — la darija transcrite et traduite ; fragment : deux lignes de sous-titres (arabe → français).
  2. *Sens* — une référence qui ne passe pas ; fragment : une note culturelle courte et longue (exemple du glossaire,
     marqué « exemple »).
  3. *Son* — un son tunisien réel placé là où il manque, avec son SME ; fragment : trois pistes (Sous-titres, Son,
     Sens) avec une tête de lecture qui avance au défilement (interaction signature, figée si mouvement réduit).
  4. *Passeport* — ce que l'IA a fait, ce que l'auteur·rice a décidé, une empreinte vérifiable ; fragment : extrait
     de passeport avec empreinte en mono.
  Chaque séance dit « L'IA propose / Vous décidez » de façon concrète.
- **Engagements** : trois phrases vraies (l'œuvre n'est jamais modifiée — flux vidéo copié, vérifié par empreinte ;
  chaque proposition attend votre décision ; le registre est public), sans icônes en tuiles.
- **Créateur·rices de sons** : publier un enregistrement, fixer son prix, garder la main sur son consentement.
- **Fin de page** : rappel d'action + pied de page (OIF / INSAT, IA Éthique 360, lien registre).
- Aucun témoignage, partenaire, chiffre d'usage ou prix sur l'accueil.

### 3. Navigation
- Barre latérale (mon choix) : bouton « Nouveau projet » en tête ; groupe **Films** (Projets) ; groupe **Sons**
  (Bibliothèque, Publier un son) ; groupe **Compte** (Crédits, Gains) ; « Profil » reste dans le menu du compte ;
  « Signalements » dans un groupe **Administration** (admins seulement) ; récents inchangés. Le registre public
  quitte la navigation principale : il passe dans le pied de la barre, en lien discret avec une flèche
  « sortie » (`ArrowUpRightIcon`), à côté du thème.
- Logo de la barre → `/projets` (inchangé) ; logo de l'en-tête public → `/`.
- Pages d'authentification : logo → `/`, lien « Retour à l'accueil ».
- Registre public : l'en-tête public montre « Mes projets » quand une session existe.

### 4. Composants animés (dossier `components/motion/`, mon choix)
Tous respectent `prefers-reduced-motion`, sans dépendance nouvelle (ni `motion`, ni `@hugeicons`).
- **`SlicedWaves`** : repris presque tel quel (WebGL2) ; si WebGL2 manque, rien n'est dessiné et le fond d'encre
  reste. `aria-hidden`.
- **`CallChip`** : puce de traitement (icône, nom, argument, minuteur, remplissage). Ajout d'une prop `progress`
  (0–1) pour un remplissage réel (envoi d'un fichier) en plus du remplissage estimé (`expectedMs`). Statuts
  `idle | running | done | error`, mots français (« en attente », « en cours », « terminé », « échec »). Utilisée
  pour : les étapes de l'analyse, l'envoi d'un clip, l'envoi d'un son, l'export du kit en cours.
- **`ThoughtLine`** : ligne « Asaru analyse votre clip… » qui respire, minuteur, liste des étapes dépliable ;
  passe à « Analyse terminée en … » à la fin. Animée en CSS (pas de `motion`). Utilisée en tête de l'écran
  d'analyse.
- **`ElasticSlider`** : réglette élastique (clavier, molette optionnelle). Utilisée pour les volumes « Film » et
  « Sons placés » de l'éditeur et dans un nouveau **`AudioPlayer`** (lecture/pause, position, durée) qui remplace
  les `<audio controls>` natifs (bibliothèque, fiche d'un son, éditeur, aperçu avant publication).
- **`PixelCard`** (inspiration seulement) : carte de pack aux couleurs d'Asaru ; au survol ou au focus, une grille
  de pixels monte du bas comme un vumètre (teal, bleu, ocre), plus haut pour un pack plus grand. Canvas 2D, pas
  d'animation hors survol.

### 5. Sélecteur de date
- `components/ui/calendar.tsx` + `popover.tsx` (shadcn), locale `fr`, semaine commençant lundi.
- `components/ui/date-picker.tsx` : bouton « 18 novembre 2026 » + calendrier ; valeur `"AAAA-MM-JJ"` (UTC, comme
  l'API) ; `min`/`max` désactivent les jours hors limites ; menus mois/année pour aller loin ; raccourcis
  facultatifs (`presets`, ex. « Dans 3 mois », « Dans 6 mois », « Dans 1 an » pour la date de sortie prévue).
- Remplace les quatre champs : scellement à l'export, nouvelle date de sortie (mes entrées), date de sortie publique
  (signalement), date de sortie réelle (admin).

### 6. Textes
Règles : vouvoiement ; une idée par phrase ; dire ce que l'utilisateur·rice peut faire, pas comment le système est
construit ; aucun nom de fichier, de dossier, de module, de route ou de champ ; les termes du métier restent (SME,
sous-titres, note culturelle, kit, passeport, registre, crédits) mais sont expliqués une fois là où ils apparaissent ;
les garanties légales et éthiques restent, raccourcies ; pas de « point » dans l'interface (on dit « proposition »,
« moment », ou on nomme l'objet : son, note). Toutes les pages et dialogues sont relus. Côté API, seuls les messages
`detail` qui exposent un détail interne sont réécrits (tests mis à jour).

### 7. Finition visuelle de l'application (mon choix, bornée)
Jetons : polices, sélection de texte, barres de défilement, `::selection` et caret aux couleurs d'Asaru. En-têtes de
page avec un vrai titre de page sous la barre de navigation quand la page n'est pas l'éditeur. Pages
d'authentification en deux colonnes (formulaire + panneau d'encre avec la promesse d'Asaru). Liste des projets,
crédits, gains, bibliothèque, kit, profil, registre : hiérarchie, espacements, états vides. L'éditeur ne reçoit que
les réglettes, le lecteur audio et les textes.

## Laissé au constructeur
Libellés exacts, ordre des sections secondaires de l'accueil, découpage des fichiers, paramètres des effets.
