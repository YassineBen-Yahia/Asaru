# Asaru — Document de référence de l'équipe
 
> **Nom définitif.** « Asaru » est le nom retenu par l'équipe pour la solution. Il remplace le nom de travail « SAFAR » (« voyage » en arabe), utilisé dans la version 1.0 de ce document.
>
> **Statut :** version 1.8, idée, problème et solution **figés**. Ce document est mis à jour au fil du projet (voir le journal des versions à la fin).
>
> **À quoi sert ce document.** Il décrit le problème que nous traitons et la solution que nous construisons, de façon pratique et détaillée. Il sert à trois choses :
> 1. que les quatre membres de l'équipe aient **la même compréhension** de l'idée ;
> 2. que chacun puisse prendre sa part (code, vidéo, slides, entretiens) **sans dériver** ;
> 3. donner à Claude et aux autres outils d'IA **le contexte complet** de la solution.
>
> Il ne décrit pas l'implémentation technique (formats de fichiers, choix de modèles, base de données) : ces choix figurent dans un document technique séparé. Quand une question relève de l'implémentation, elle est listée dans la section « Décisions ouvertes ».
 
---
 
## Sommaire
 
1. Contexte et critères
2. Le problème
3. La solution en bref
4. Le parcours de bout en bout
5. Les points de passage (Son et Sens)
6. Les sous-titres
7. L'accessibilité (SME)
8. La bibliothèque sonore et les créateurs de sons
9. La protection des sons avant l'achat
10. Le lecteur
11. Le kit de voyage et le passeport
12. Le registre public
13. Le modèle économique
14. Les données des films
15. Le fonctionnement de l'IA (vue d'ensemble)
16. L'éthique à 360°
17. Le périmètre
18. Les principes à ne pas trahir
19. Les limites connues
20. Les décisions ouvertes
21. Le glossaire
22. Le journal des versions
---
 
## 1. Contexte et critères
 
**Le hackathon.** IA Éthique 360 (5e édition), initiative de la Représentation de l'OIF pour l'Afrique du Nord, organisée avec la Junior Entreprise INSAT. Sous-thématique : **l'intégration de l'intelligence artificielle dans l'industrie audiovisuelle à vocation culturelle**. Tout se fait **en français**. Un **prototype fonctionnel est obligatoire**.
 
**Ce que la solution doit satisfaire :**
 
- **Un problème réel**, vécu par des professionnels de l'audiovisuel ou des publics, prouvé par des témoignages, des observations ou des sources vérifiables.
- **Une IA au cœur de la solution**, avec un rôle justifié, qui sert la création sans remplacer la créativité humaine.
- **Une éthique examinée sous six angles** (le « 360 ») :
  - les créateurs : qui garde la main ;
  - les droits : consentement, droits d'auteur, rémunération ;
  - les données : d'où elles viennent, si leur usage est légal ;
  - les cultures et les langues : ce que le modèle met en avant ou efface ;
  - la transparence : le public sait-il ce que l'IA a produit ;
  - la planète : le coût énergétique au regard du bénéfice.
- **La diversité culturelle et linguistique** : le français, mais aussi l'arabe, le tunisien, l'amazigh. **L'inclusion** : personnes sourdes ou malvoyantes, jeunes créateurs, petites structures.
- **Un modèle économique viable**, qui fait vivre ses créateurs.
**Critères de notation, en bref :**
 
| Étape | Critères |
|---|---|
| Première soumission | pertinence du problème (30 %), innovation et place de l'IA (25 %), éthique à 360° (25 %), faisabilité (20 %) |
| Demi-finale | avancement du prototype (35 %), solidité éthique (20 %), clarté du pitch (20 %), impact culturel et francophone (15 %), viabilité (10 %) |
| Finale | maturité et démonstration du prototype (30 %), éthique à 360° (20 %), pitch et storytelling (20 %), impact culturel et francophone (15 %), modèle économique (15 %) |
 
À la finale, le jury compte pour 80 % de la note et le vote du public pour 20 %.
 
---
 
## 2. Le problème
 
### 2.1 La situation
 
Une réalisatrice tourne un court métrage dans la médina de Tunis. Elle l'envoie à un festival francophone, à Montréal ou à Dakar. Les sous-titres traduisent les mots, **mais tout ce qui entoure les mots se perd en route**.
 
### 2.2 Les quatre pertes
 
| Perte | Ce qui se passe | Exemple |
|---|---|---|
| **Le son** : il manque | Il n'existe pas de sons tunisiens authentiques et sous licence pour compléter une bande-son. La version internationale reste trouée. | L'image montre un souk animé, mais le son direct est presque vide. |
| **La langue** : elle est déformée | Les outils automatiques transforment la darija en arabe standard ou la comprennent mal. | « Ya3tik essaha, el khobz hedha bnin » est mal transcrit. |
| **Le sens** : il disparaît | La traduction est juste, mais la référence culturelle est perdue. | « Ya3tik essaha » devient « merci ». On perd le geste : saluer l'effort de quelqu'un. |
| **L'accès** : il est refusé | Un spectateur sourd lit les dialogues, mais il ne sait pas qu'une porte grince ou qu'un appel à la prière retentit. | Le brouhaha du marché n'existe pas pour lui. |
 
Ces quatre pertes ont **une seule cause** : les sous-titres ne transportent que les mots, et les outils existants ignorent la darija et le contexte tunisien.
 
Un élément déjà documenté : la reconnaissance vocale généraliste échoue sur le tunisien. Whisper, utilisé tel quel, affiche des taux d'erreur de 50 % à plus de 100 % sur la darija ([LinTO, arXiv 2504.02604](https://arxiv.org/pdf/2504.02604)). Les autres preuves (témoignages, observations) sont rassemblées et étiquetées par la personne chargée des entretiens.
 
### 2.3 Le problème en une phrase
 
> « Les réalisateurs tunisiens indépendants voient leurs films perdre une partie de leur son, de leur langue, de leur sens et de leur accessibilité quand ils les présentent à des publics étrangers, car les sous-titres ne transportent que les mots et les outils existants ignorent la darija et le contexte tunisien ; ce qui freine la compréhension et la circulation de leurs œuvres dans l'espace francophone. »
 
### 2.4 Pour qui
 
Asaru n'a **qu'un seul type de compte**. Une même personne connectée peut préparer un film **et** publier des sons. Les profils ci-dessous décrivent des usages, pas des rôles dans l'application.
 
| Profil | Ce qu'il fait avec Asaru |
|---|---|
| **Cinéaste** (réalisateur·rice, producteur·rice, studio) | Prépare son film pour un festival, un distributeur ou une plateforme. Décide de tout. |
| **Créateur·rice de sons** (ingénieur du son, bruiteur, preneur de son, amateur) | Publie des sons tunisiens dans la bibliothèque, fixe leur prix et touche une rémunération à chaque licence. |
| **Spectateur**, festival, école | Regarde le film en choisissant ses couches (sous-titres, SME, notes). |
| **Tout le monde** | Consulte le registre public des passeports. |
 
Les professionnels qu'on trouve dans la chaîne (sous-titreur·rice, ingénieur du son, relecteur·rice sourd·e) **peuvent** être la personne qui utilise Asaru. Asaru ne leur attribue cependant **aucun rôle formel**.
 
---
 
## 3. La solution en bref
 
### 3.1 La phrase pour le jury
 
> **Asaru repère tout ce qu'un film tunisien risque de perdre à l'étranger, son, langue, sens et accès, propose une solution que la bonne personne valide, et livre le film avec son kit de voyage, sans jamais modifier l'œuvre.**
 
### 3.2 Comment Asaru répond à chaque perte
 
Les quatre pertes sont toutes traitées, **mais pas toutes de la même manière**. Seules deux d'entre elles prennent la forme de « points de passage » détectés.
 
| Perte | Réponse d'Asaru | Forme | Qui décide |
|---|---|---|---|
| **Son** | L'IA repère les moments où le son manque. Elle propose des sons tunisiens réels et sous licence, tirés de la bibliothèque. | **Point de passage détecté** | L'utilisateur choisit, ou refuse. |
| **Langue** | L'IA génère les sous-titres français de **tout** le clip, à partir de la darija et de ses alternances avec le français. Elle s'aide du script s'il est fourni et du dictionnaire culturel. | **Traitement global** (pas de point) | L'utilisateur relit et corrige librement. |
| **Sens** | L'IA repère les références culturelles qui ne passeront pas. Elle rédige un brouillon de note à partir du dictionnaire culturel. | **Point de passage détecté** | L'utilisateur réécrit, approuve ou rejette. |
| **Accès** | Chaque son de la bibliothèque porte **obligatoirement** son sous-titre SME. Tout son ajouté par Asaru est donc accessible dès sa conception. | **Règle de la bibliothèque** (pas de point) | Le créateur du son écrit le SME. L'utilisateur peut le décocher. |
 
### 3.3 Les quatre temps
 
1. **Détecter.** L'IA lit le film une fois et place les points Son et Sens sur la ligne de temps. En parallèle, elle génère les sous-titres.
2. **Proposer.** Pour chaque point, elle fait une proposition : des sons de la bibliothèque, ou un brouillon de note.
3. **Décider.** L'utilisateur approuve, réécrit ou rejette. **Rien ne sort sans lui.**
4. **Livrer.** Tout est assemblé dans le **kit de voyage** du film, accompagné de son **passeport**, qui est publié dans le **registre public**.
### 3.4 Ce qu'Asaru ne fait jamais
 
- Asaru **ne modifie jamais l'œuvre**. Il n'y a ni mixage automatique, ni montage, ni doublage. Tout ce qu'Asaru ajoute reste **séparé** du film.
- Asaru **ne publie rien** (note, son, sous-titre) **sans décision humaine**.
- Asaru **n'entraîne aucun modèle sur les films** de ses utilisateurs.
---
 
## 4. Le parcours de bout en bout
 
```
Import du clip (+ script optionnel, + déclaration de droits)
        ↓
Choix des analyses : [Sous-titres] [Son] [Sens]   → coût en crédits affiché
        ↓
Analyse par l'IA (le film est lu une seule fois)
        ↓
Écran de travail
   ├── Liste des points de passage (Son, Sens)
   └── Éditeur de sous-titres (tout le clip)
        ↓
Résolution des points : écouter et placer un son / rédiger une note
        ↓
Lecteur : on rejoue le film avec ses couches
        ↓
Export : kit de voyage + passeport   → crédits débités (export + sons)
        ↓
Registre public : le passeport devient consultable
```
 
### 4.1 Import
 
- L'utilisateur importe un **clip vidéo**. Asaru ne limite ni le genre (fiction, documentaire), ni la durée : le type de film ne change rien au fonctionnement.
- Il peut joindre le **script** du film. C'est **optionnel**. Le script améliore la transcription de la darija.
- Il **déclare ses droits** sur le clip : il confirme qu'il est autorisé à le traiter.
- Il **ne peut pas** importer de fichier de sous-titres existant. Ce cas est hors périmètre.
### 4.2 Choix des analyses
 
L'utilisateur active une ou plusieurs analyses :
 
| Analyse | Ce qu'elle produit | Dépendance |
|---|---|---|
| **Sous-titres** | La transcription darija et les sous-titres français de tout le clip | aucune |
| **Son** | Les points Son | aucune |
| **Sens** | Les points Sens | **exige** les sous-titres, car elle lit la transcription |
 
Le coût en crédits est affiché **avant** de lancer l'analyse. Il dépend de la durée du clip, de sa qualité et des analyses activées (voir section 13). Importer et analyser ne déclenche pas l'export : l'utilisateur peut donc expérimenter à moindre coût.
 
### 4.3 Écran de travail
 
L'écran de travail a deux zones :
 
- la **liste des points de passage**. Chaque point affiche son type, son minutage, ce qui se perdrait et la proposition de l'IA. On peut la filtrer par type (Son, Sens) et par statut (à traiter, traité, rejeté) ;
- l'**éditeur de sous-titres**, qui couvre tout le clip.
À côté se trouvent l'extrait vidéo, une barre de progression qui compte les points traités et la **frise** : une ligne de temps comme dans un logiciel de montage, avec une ligne pour les sous-titres, une pour les sons, une pour les notes culturelles et la piste audio du film. On peut **zoomer** et **faire défiler** la frise (un film de plusieurs heures reste fluide), **déplacer** chaque élément en le faisant glisser, **allonger ou raccourcir** un son, une note ou un sous-titre en tirant sur son bord, **ajouter** un sous-titre ou un son, **supprimer**, et **annuler ou rétablir** ses gestes. Les sons placés sont **entendus avec le film** dans l'éditeur.
 
### 4.4 Résolution d'un point
 
- **Point Son.** L'utilisateur écoute les propositions **mixées avec la scène** (aperçu avec marque sonore audible). Il place le son retenu, ou il refuse. Placer le son ajoute automatiquement son sous-titre SME à la couche accessibilité.
- **Point Sens.** L'utilisateur lit le brouillon de note. Il le réécrit, l'approuve ou le rejette.
- L'utilisateur peut aussi **ajouter un point** que l'IA a manqué, ou **supprimer** un faux point. Asaru ne prétend jamais que sa liste est exhaustive.
### 4.5 Lecteur, export, registre
 
Ces trois étapes sont décrites aux sections 10, 11 et 12.
 
---
 
## 5. Les points de passage (Son et Sens)
 
### 5.1 Définition
 
Un **point de passage** est un moment précis du film qui risque de se perdre à l'étranger et qu'Asaru propose de traiter. Tous les points suivent le même chemin : **détecté → proposé → décidé → livré**.
 
Ce que contient un point, conceptuellement :
 
| Champ | Contenu |
|---|---|
| Identifiant | unique |
| Type | `son` ou `sens` |
| Intervalle | début et fin dans le film |
| Risque | ce qui se perdrait, en une phrase |
| Proposition(s) | les sons proposés, ou le brouillon de note |
| Origine du point | détecté par l'IA, ou ajouté par l'utilisateur |
| Statut | à traiter / accepté / réécrit / rejeté |
| Effets liés | par exemple, le sous-titre SME ajouté par un son placé |
| Trace | ce que l'IA a fait, ce que l'humain a fait (alimente le passeport) |
 
Un point a **un seul type** et **un seul intervalle**. Ajouter un nouveau type plus tard (un geste, une musique) ne change pas ce principe.
 
### 5.2 Point Son
 
**Il est déclenché quand** l'image laisse attendre un son porteur de sens (un souk, une rue, un appel à la prière, un atelier) alors que la bande-son est vide ou trop faible à cet endroit. L'IA compare ce qu'on voit à ce qu'on entend.
 
**Ce qu'Asaru propose :**
 
- une liste de sons de la bibliothèque, classés **d'abord par pertinence, avec les enregistrements réels avant les sons générés par IA** ;
- pour chaque son : sa description, son origine (lieu, moment), sa nature (réel ou généré par IA), son créateur, son prix en crédits et son sous-titre SME.
**Ce que fait l'utilisateur :**
 
- il **écoute** gratuitement, autant de fois qu'il le veut, un aperçu mixé avec la scène et marqué d'une marque sonore audible (section 9) ;
- il **place** un son. Le placement lui ajoute le sous-titre SME de ce son, qu'il peut décocher ;
- ou il **rejette** toutes les propositions ;
- il peut **chercher dans toute la bibliothèque** (pas seulement les sons proposés par l'IA) : les sons suggérés par l'IA sont signalés, ainsi que les sons gratuits, payants, déjà sous licence ou à lui ;
- il peut **ajouter un son sans point détecté** : il trace un intervalle sur la ligne Son de la ligne de temps (ou part de la position de lecture), puis choisit un son dans la bibliothèque. Ce son est placé par lui, sans IA, et le passeport l'indique.
- il peut **déplacer, allonger ou raccourcir** n'importe quel son, celui de l'IA comme le sien : le passeport indique alors « moment ajusté par l'auteur·rice ». Dans l'éditeur, les sons placés sont joués avec le film ; un son payant sans licence est joué avec sa marque sonore.
Le son placé **n'est pas mixé dans le film**. Il reste une piste séparée, positionnée sur la ligne de temps.
 
### 5.3 Point Sens
 
**Il est déclenché quand** une expression ou une référence perd son sens si on la traduit littéralement : formules de politesse (« Ya3tik essaha »), proverbes, plats, lieux, fêtes, coutumes, figures connues localement.
 
**Ce qu'Asaru propose :** un **brouillon de note culturelle**, rédigé par un LLM **à partir du dictionnaire culturel** d'Asaru.
 
- Si la référence figure dans le dictionnaire, le brouillon s'appuie sur l'entrée correspondante.
- Sinon, le brouillon est marqué **« non vérifié »**, pour que l'utilisateur sache qu'il doit le contrôler lui-même.
**Ce que fait l'utilisateur :** il **réécrit**, **approuve** ou **rejette** la note. Il peut aussi **ajouter une note de sa main** (une expression du dialogue, la note que le spectateur lira, le moment où elle s'affiche) : elle est placée par lui, sans IA, et le passeport l'indique (« ajoutée par l'auteur·rice »). Pour ajouter un sous-titre, un son ou une note, il trace son intervalle sur la ligne correspondante de la frise ; tant qu'il n'a pas confirmé, il peut le déplacer ou régler sa durée sur la frise, ou l'abandonner (Échap, ou un clic dans un espace vide). Une note n'atteint jamais un spectateur sans sa décision. Côté spectateur, elle s'affiche comme une **note de l'auteur·rice**, signée.
 
**Exemple :**
 
| Minutage | Ce qui se perdrait | Proposition d'Asaru |
|---|---|---|
| 00:32 | « Ya3tik essaha » réduit à « merci » | Note : « Expression tunisienne qui salue l'effort de quelqu'un, plus qu'un simple merci. » |
 
### 5.4 Le dictionnaire culturel
 
Le dictionnaire culturel est une base d'expressions et de références tunisiennes. Pour chaque entrée, il donne le sens, l'usage et des équivalents possibles en français.
 
- Il est **écrit et vérifié par des locuteurs tunisiens**.
- Il sert à deux choses : rédiger les **brouillons de notes Sens**, et guider la **traduction des sous-titres**, par exemple pour ne pas réduire une formule à un mot neutre.
- Il ne se substitue jamais à la décision de l'utilisateur.
---
 
## 6. Les sous-titres
 
- Asaru **génère les sous-titres français de tout le clip**, à partir de la parole en darija, y compris les passages où l'on mélange darija et français.
- La chaîne de traitement est la suivante : transcription de la darija, puis traduction en français. Le **script**, s'il est fourni, aide la transcription. Le **dictionnaire culturel** guide la traduction.
- Les sous-titres sont créés **en français uniquement**. Il n'y a ni sortie en anglais, ni sortie en arabe standard.
- L'utilisateur **relit et corrige librement** chaque ligne dans l'éditeur, et peut **ajuster ses horaires** sur la frise (déplacer ou raccourcir une ligne, sans chevauchement). Le passeport compte les lignes dont les horaires ont été ajustés.
- Asaru **ne signale pas** les lignes de traduction douteuses : il n'y a pas de point « Langue ». La relecture est la responsabilité de l'utilisateur, et le passeport le dit honnêtement (section 11).
- L'utilisateur peut cliquer sur **« marquer comme relus »**. Le passeport affiche alors « relus par l'utilisateur » et le nombre de lignes modifiées.
- L'**import d'un fichier de sous-titres** existant est **hors périmètre**.
---
 
## 7. L'accessibilité (SME)
 
Les **SME** sont les sous-titres pour sourds et malentendants. Ils décrivent les sons porteurs de sens, par exemple « [Brouhaha du marché] ».
 
**Le principe :** **tout son qu'Asaru ajoute est accessible dès sa conception.**
 
- Chaque son de la bibliothèque porte un **sous-titre SME**, écrit par son créateur. **Un son ne peut pas être publié sans son SME.**
- Quand l'utilisateur place un son, le SME correspondant est ajouté à la **couche accessibilité**, au bon minutage. L'utilisateur peut le décocher.
- Le spectateur active ou désactive les SME dans le lecteur.
**Les limites, assumées :**
 
- Asaru **ne sous-titre pas en SME les sons déjà présents dans le film**, comme la porte qui grince d'origine. Ce n'est pas un point détecté. C'est une extension possible pour plus tard.
- L'**audiodescription** pour les spectateurs aveugles ou malvoyants est **hors périmètre**.
- La qualité des SME dépend des créateurs de sons. Elle est encadrée par des consignes de rédaction à l'import.
---
 
## 8. La bibliothèque sonore et les créateurs de sons
 
### 8.1 Contenu d'une fiche son
 
| Champ | Contenu |
|---|---|
| Fichier audio | l'enregistrement |
| Description et mots-clés | ils servent à la recherche et aux propositions |
| Origine | le lieu et le contexte (ex. : souk El Attarine, matinée, jour de marché) |
| Nature | **enregistrement réel** ou **généré par IA** |
| Créateur | son pseudonyme public |
| Licence | la licence Asaru, par projet et perpétuelle (section 8.4) |
| Prix | gratuit, ou un nombre de crédits fixé par le créateur |
| **Sous-titre SME** | **obligatoire pour publier** |
| Consentement à l'entraînement | oui / non (section 8.5) |
| Statut | publié / retiré |
 
### 8.2 Publier un son
 
Tout utilisateur connecté peut publier un son. Il n'existe pas de compte « créateur » séparé. Pour publier, il :
 
1. importe le fichier ;
2. remplit la fiche, **SME compris** ;
3. fixe le prix : gratuit, ou **N crédits** ;
4. indique s'il consent à l'entraînement ;
5. **garantit** que :
   - l'enregistrement lui appartient ;
   - les voix identifiables présentes ont donné leur consentement ;
   - aucune musique appartenant à un tiers n'y figure (la radio du souk, par exemple) ;
6. le son est **publié** aussitôt.
### 8.3 Prix et commission
 
- Le créateur fixe son prix. Asaru ajoute sa commission, et **le prix affiché au cinéaste inclut cette commission**, arrondi au crédit supérieur. L'application est transparente sur ce point. *Exemple :* le créateur fixe 20 crédits, et le cinéaste voit 22 crédits. Le taux réel est à définir.
- Le créateur **peut modifier son prix à tout moment**. Le prix qui s'applique est celui **au moment de l'export** : l'export affiche d'abord un récapitulatif (frais, chaque son avec son prix, total, solde) que l'utilisateur confirme avant tout débit. Une licence déjà achetée n'est jamais touchée par un changement de prix.
- Si le créateur **consent à l'entraînement**, Asaru applique une **réduction sur sa commission** pour ce son. Le pourcentage est à définir.
- Le classement des sons proposés **ne dépend ni du prix, ni de la commission, ni du consentement à l'entraînement**. Il dépend seulement de la pertinence, avec la règle « le réel avant le généré ».
### 8.4 La licence
 
Acheter un son donne une licence :
 
- **par projet** : elle couvre un film ;
- **perpétuelle** : elle reste valable pour toujours dans ce projet, y compris pour les ré-exports ;
- **non exclusive** : le même son peut servir à d'autres films.
Une licence est **attestée** par un identifiant, qui figure dans le passeport du film et dans le registre public. Si un créateur retire son son de la bibliothèque, **les licences déjà vendues restent valables**. Seules les nouvelles ventes s'arrêtent, avec une exception : un son déjà **placé** dans un projet reste vendu à l'export de ce projet, car un retrait arrête les propositions, pas l'export d'un film qui l'avait déjà placé. Un créateur qui utilise **son propre son** obtient la licence pour **0 crédit**, sans commission.
 
### 8.5 Le consentement à l'entraînement
 
Le consentement s'applique à **tous les sons**, avec ou sans voix. Ses conditions sont les suivantes.
 
| Règle | Contenu |
|---|---|
| Usage autorisé | seulement les modèles **propres à Asaru**, pour la reconnaissance de la darija et la recherche de sons |
| Usage interdit | le **clonage** ou la synthèse de voix, la vente ou le partage des données à des tiers |
| Voix de tiers | le créateur doit avoir le consentement **à l'entraînement** des personnes enregistrées |
| Retrait | le créateur peut retirer son consentement à tout moment. Le retrait arrête **les entraînements futurs**. Un entraînement déjà fait ne peut pas être défait, et Asaru le dit clairement. |
| Transparence | le statut de consentement de chaque son est visible sur sa fiche dans la bibliothèque (il ne figure ni dans le passeport ni dans le registre public) |
| Contrepartie | une réduction de la commission Asaru (taux à définir). Aucun avantage de classement. |
 
### 8.6 La rémunération des créateurs
 
- Ce que gagnent les créateurs arrive dans un solde à part, les **gains**, qui ne se dépensent pas dans Asaru : les crédits d'un compte (offerts ou achetés, dépensés) et ses gains (reçus des ventes, retirables) ne se mélangent pas. Les gains sont convertis en **argent réel**, à **un taux unique et fixe**, **inférieur ou égal au prix du crédit le moins cher**. Cela évite qu'on achète des crédits bon marché pour les revendre plus cher : à prix égal, l'opération ne rapporte rien, et la commission en fait une perte.
- Les crédits ne circulent entre utilisateurs **que par la vente de sons**. Il n'y a pas de transfert direct.
- Un **seuil minimum** de retrait et une **période de rétention** s'appliquent. La rétention protège contre les litiges et les retraits de sons contrefaisants.
- La politique de conversion est **affichée clairement** dans l'application. Les montants sont à définir.
### 8.7 La confiance
 
- **Procédure de retrait** en cas de son contrefaisant ou de consentement absent.
- Les sons **générés par IA** sont autorisés, mais **toujours étiquetés** et classés après les enregistrements réels.
---
 
## 9. La protection des sons avant l'achat
 
**Le besoin :** l'utilisateur doit pouvoir essayer un son dans sa scène sans pouvoir le récupérer gratuitement.
 
**La solution retenue :**
 
1. Les **aperçus sont gratuits et illimités**, pour qu'on puisse expérimenter librement.
2. Les aperçus portent une **marque sonore audible** (« tag »), qui les rend inutilisables dans un film final.
3. **La porte d'export** : un projet ne peut pas être exporté avec un son non licencié. L'export débite les crédits des sons, puis remplace les aperçus par les fichiers propres.
Le **tatouage numérique inaudible** (« watermark ») **n'est pas retenu**. Il ne bloque pas l'usage : il sert seulement à tracer une fuite après coup, et il peut souvent être retiré.
 
---
 
## 10. Le lecteur
 
- Le film reste **intact**. Le spectateur **active ou désactive** chaque couche :
  - **sous-titres** français : oui / non ;
  - **SME** : oui / non ;
  - **notes culturelles** : oui / non.
- Il n'y a **pas de niveaux de contexte**. Chaque point Sens a une seule note, écrite une fois.
- Les couches affichées sont **toujours un choix du spectateur**. Elles ne sont **jamais déduites** de sa nationalité ni de son origine.
- Les sons ajoutés sont joués en même temps que le film, comme des pistes séparées.
---
 
## 11. Le kit de voyage et le passeport
 
### 11.1 Le kit de voyage
 
Le kit est **le livrable unique** que le film emporte. Il contient :
 
- les **sous-titres français** ;
- la **couche SME** ;
- les **sons ajoutés**, en **pistes séparées**, avec leur position dans le temps (jamais mixés dans le film) ;
- la **couche de notes culturelles** signées ;
- un **lien de visionnage** vers le lecteur à couches ;
- le **passeport** de l'œuvre, avec les **attestations de licence** des sons.
Les formats de fichiers, et la façon dont un festival ou un distributeur les utilise concrètement, sont définis dans le document technique.
 
### 11.2 Le passeport
 
Le passeport dit **qui a fait quoi : l'IA ou l'humain**. Il ne dit que ce qui est vrai.
 
| Élément | Mention dans le passeport |
|---|---|
| Sous-titres | « générés par IA ». Si l'utilisateur les a marqués comme relus : « relus par l'utilisateur », avec le nombre de lignes modifiées. |
| Notes culturelles | « brouillon IA, rédigé ou approuvé par l'auteur·rice » |
| Sons ajoutés | « proposé par IA, choisi par l'auteur·rice », avec la nature (réel ou généré), le créateur et l'identifiant de licence |
| SME | « écrits par le créateur du son » |
| Énergie | une estimation du coût énergétique du traitement, présentée comme une estimation. Dans le prototype, seule la carte graphique locale est mesurée (par étape, export compris) ; le passeport affiche des grammes de CO₂e avec le facteur utilisé et les étapes couvertes. Le processeur, la mémoire et le cloud ne sont pas mesurés : le chiffre est un minorant, et il est dit tel quel. Les crédits n'en dépendent pas |
| Empreinte | une empreinte (hash) des fichiers du kit, pour vérifier qu'un kit correspond à son passeport |
| Statut | valide / révoqué |
 
Un code QR renvoie vers la page publique du passeport.
 
---
 
## 12. Le registre public
 
Le **registre public** est une page publique du site, où l'on peut chercher librement. Il réunit les **passeports** des projets exportés.
 
**Son rôle :** rendre visibles **l'usage de l'IA** dans les films et **le travail des créateurs de sons**.
 
**Les règles :**
 
- **Seuls les exports** créent une entrée publique. Les brouillons et les essais restent privés.
- **Chaque export crée immédiatement une entrée publique, sans exception.** Il n'existe **pas d'option « ne jamais publier »** pour l'existence de l'entrée. Un projet exporté a **une seule entrée**, mise à jour à chaque ré-export (empreinte et passeport du dernier export), et cette entrée **reste** si le projet est supprimé.
- **L'embargo ne cache que l'identité du film.** L'utilisateur peut **sceller** l'identité au premier export (choix qui ne change plus ensuite), par exemple pour respecter l'exigence de première d'un festival. Il donne un **motif** (vu seulement de l'équipe) et une **date de sortie prévue**, et accepte une clause : sa déclaration est sincère, une fausse déclaration entraîne la révélation forcée, et il consent d'avance à la publication de son identité dans ce cas.
- **Entrée scellée.** Elle montre seulement : un identifiant opaque, le mois d'export, le statut « scellée », les types de contribution de l'IA (sous-titres, notes, sons : oui ou non), l'estimation énergétique, l'empreinte du kit, une **empreinte d'engagement salée** sur le passeport, l'échéance de révélation et les dates des déclarations de non-sortie. Elle ne montre ni le titre, ni le cinéaste, ni les sons, ni leurs créateurs. Les entrées scellées se voient dans la liste mais ne se trouvent pas par la recherche.
- **L'embargo est borné** (valeurs provisoires) : 12 mois, renouvelable par pas de 6 mois jusqu'à 24 mois au total. Renouveler ou déclarer n'est possible que dans les derniers jours avant l'échéance (60 jours).
- **La révélation est automatique** à la première de ces dates : la date de sortie prévue, la levée anticipée par l'utilisateur, ou la fin de la période. **Le silence révèle.** À la révélation, l'entrée montre le passeport public complet et publie le sel : chacun peut recalculer l'engagement et vérifier que le passeport n'a pas changé.
- **Au plafond**, si le film n'est pas sorti, l'utilisateur **révèle** ou fait une **déclaration de non-sortie** (« ce film n'a pas été rendu public »). L'entrée reste scellée pour une nouvelle période (proposition : 12 mois) et la date de la déclaration est publique. La déclaration se répète à chaque période.
- **Signalement et sanctions.** Toute personne (créateur de son, festival, spectateur) peut signaler qu'un film scellé est devenu public, avec un lien et une date. Un signalement ne change rien tout seul : un·e administrateur·rice vérifie les preuves (par exemple quelles entrées scellées ont licencié le son signalé), puis confirme ou classe. Si la fausse déclaration est confirmée : l'entrée est révélée à la date réelle de sortie, le passeport passe à « révoqué » avec le motif public « fausse déclaration de non-sortie », et l'option d'embargo est suspendue pour les prochains exports de ce compte. **Les licences de sons restent valables** : un créateur n'est jamais puni pour le mensonge d'un cinéaste.
- **Ce qui est public (identité révélée) :**
  - le titre (un titre de travail est accepté) ;
  - le pseudonyme du cinéaste ;
  - les sons utilisés, avec le pseudonyme de leurs créateurs et les identifiants de licence ;
  - le « qui a fait quoi » (IA ou humain) ;
  - l'estimation énergétique ;
  - le statut du passeport.
- **Ce qui n'est jamais public :** le film, les sous-titres, les notes et les prix.
- Les pseudonymes sont autorisés.
- **Limite affichée :** le registre atteste uniquement de ce qu'Asaru a fait. Il **ne peut pas prouver** qu'un film n'utilise pas d'IA ailleurs, et Asaru **ne peut pas détecter à lui seul** une sortie en dehors de la plateforme.
---
 
## 13. Le modèle économique
 
### 13.1 Les crédits
 
Toutes les actions payantes dans Asaru se règlent en **crédits**. Les crédits s'achètent en **packs** :
 
| Pack | Prix | Crédits | Particularités |
|---|---|---|---|
| **Hobbyist** | gratuit | un nombre limité | pour découvrir et expérimenter |
| **Indie Maker** | payant | plus de crédits | prix par crédit plus bas |
| **Professional Studio** | payant | le plus de crédits | prix par crédit le plus bas, **application de bureau**, **plusieurs postes** |
 
Plus le pack est avancé, plus **le prix du crédit baisse**. Les montants sont à définir.
 
Le pack Hobbyist est offert **une seule fois, à l'inscription**. Les packs Indie Maker et Professional Studio s'achètent autant de fois qu'on le souhaite. Dans le prototype, l'achat est **simulé** (aucun paiement réel) et le pack Professional Studio donne seulement plus de crédits : l'application de bureau et les postes multiples restent à venir.
 
### 13.2 Ce qui coûte des crédits
 
| Action | Coût |
|---|---|
| **Analyse** (à l'import) | Le coût dépend de la **durée** du clip, de sa **qualité** et des **analyses activées** (sous-titres, son, sens). Il est affiché avant le lancement. |
| **Aperçu des sons** | **gratuit et illimité** |
| **Export** | des frais d'export, à part de l'analyse : on peut donc expérimenter sans exporter |
| **Sons sous licence** | le prix du son, commission comprise, **débité à l'export** |
| **Ré-export** d'un projet | **gratuit** pour les sons déjà licenciés. Seuls les sons nouveaux ou changés sont débités. Les frais d'export ne sont dus qu'au premier export. |
 
- **Solde insuffisant** à l'export : l'export est refusé, le message indique ce qui manque et **rien n'est débité** : tous les débits d'un export forment une seule opération.
- **Analyse qui échoue** : les crédits de l'analyse sont **remboursés automatiquement**. Relancer une analyse échouée coûte de nouveau son prix, affiché avant.
 
Comme le coût de l'analyse suit le calcul réellement effectué, le prix rejoint l'angle « planète » : le passeport affiche l'énergie consommée.
 
### 13.3 L'application de bureau (plan, hors prototype)
 
L'application de bureau est **réservée au pack Professional Studio**. Le prototype du hackathon est **uniquement web**.
 
- Elle fait l'**analyse en local**. Les films non sortis ne quittent pas la machine du studio.
- Elle n'a **pas de frais d'export**, car l'export ne nous coûte pas de calcul.
- Elle gère **plusieurs postes**.
### 13.4 Les sources de revenu
 
1. La **vente de packs** de crédits.
2. La **commission** sur chaque son sous licence, réduite pour les sons dont le créateur consent à l'entraînement.
### 13.5 Ce qui fait vivre les créateurs
 
Chaque licence vendue rémunère **le créateur du son**, en argent réel, selon la politique de conversion décrite à la section 8.6. La bibliothèque devient ainsi une **source de revenu pour les ingénieurs du son et les bruiteurs tunisiens**.
 
---
 
## 14. Les données des films
 
- Les films importés sont **privés par défaut**.
- Ils ne servent **jamais à entraîner** des modèles, ni ceux d'Asaru, ni ceux d'un tiers.
- Le clip source est **supprimé après l'export**, ou plus tôt si l'utilisateur le demande.
- Le passeport rappelle cette politique.
- Le script importé suit les mêmes règles.
---
 
## 15. Le fonctionnement de l'IA (vue d'ensemble)
 
Asaru **assemble des modèles existants** autour d'un objet central, le point de passage, et autour de la génération des sous-titres. Les choix de modèles, leur hébergement et l'architecture logicielle sont détaillés dans le document technique.
 
```
1. Lecture du film (une seule fois)      → audio, images clés, parole
2. Analyse
   ├── transcription de la darija (aidée par le script s'il existe)
   ├── traduction en français (guidée par le dictionnaire culturel)
   ├── détection des événements sonores dans la bande-son
   └── compréhension du contexte visuel (ce que l'image montre)
3. Détection des points
   ├── Son  : l'image appelle un son que la bande-son ne contient pas
   └── Sens : un LLM, appuyé sur le dictionnaire, repère les références culturelles
4. Propositions
   ├── Son  : recherche dans la bibliothèque (réels d'abord)
   └── Sens : brouillon de note
5. Décision humaine                        → l'utilisateur tranche chaque point et relit les sous-titres
6. Assemblage                              → kit de voyage + passeport
7. Publication                             → registre public (entrée dès l'export ; identité immédiate ou scellée)
```
 
**L'entraînement :** Asaru n'entraîne rien sur les films. À terme, Asaru pourra améliorer **ses propres modèles** (reconnaissance de la darija, recherche de sons) **uniquement** avec les sons dont les créateurs ont donné leur consentement (section 8.5).
 
---
 
## 16. L'éthique à 360°
 
| Angle | Ce que fait Asaru |
|---|---|
| **Les créateurs** | L'IA propose, l'humain décide de chaque son, de chaque note et de chaque ligne de sous-titre. Le film n'est jamais modifié. Un son humain passe avant un son généré. |
| **Les droits** | Le cinéaste déclare ses droits à l'import. Les créateurs de sons garantissent la propriété et le consentement des voix. Chaque son a une licence par projet et perpétuelle. Les créateurs sont rémunérés à chaque vente, et leurs licences survivent au retrait d'un son. Une procédure de retrait existe. |
| **Les données** | Asaru n'entraîne rien sur les films, qui sont privés puis supprimés après l'export. L'entraînement ne se fait que sur les sons consentis, pour des usages limités, sans clonage de voix ni revente. Le retrait du consentement est expliqué honnêtement. |
| **Les cultures et les langues** | La darija est respectée, y compris quand elle se mêle au français. Elle n'est pas réduite à l'arabe standard. Le dictionnaire culturel est écrit et vérifié par des Tunisiens. Les notes sont signées par l'auteur·rice. Les sons tunisiens sont documentés (lieu, contexte). Le niveau de contexte n'est jamais déduit de la nationalité du spectateur. |
| **La transparence** | Le passeport indique ce que l'IA a produit et ce que l'humain a fait. Le registre public est consultable par tous. Les sons générés par IA sont étiquetés. Les notes hors dictionnaire sont marquées « non vérifié ». Le prix affiché inclut la commission. |
| **La planète** | Le film est lu une seule fois. Asaru cherche un son existant avant d'en générer un. L'énergie est estimée et affichée. Le prix suit le calcul réellement consommé. L'application de bureau fait le calcul en local. |
| **L'inclusion** | Tout son ajouté porte son sous-titre SME. Le pack gratuit donne accès aux jeunes créateurs et aux petites structures. |
 
---
 
## 17. Le périmètre
 
### Dans l'idée (la solution présentée)
 
- Import d'un clip, avec un script optionnel et une déclaration de droits.
- Analyses à activer : sous-titres, son, sens.
- Liste des points de passage Son et Sens, avec ajout et suppression manuels.
- Génération et édition des sous-titres français de tout le clip.
- Bibliothèque sonore tunisienne, avec SME obligatoire, prix fixé par le créateur et consentement à l'entraînement.
- Aperçus des sons gratuits, avec marque sonore audible, et porte d'export.
- Notes culturelles rédigées à partir du dictionnaire culturel, décidées par l'utilisateur.
- Lecteur à couches activables (sous-titres, SME, notes).
- Kit de voyage et passeport.
- Registre public : entrée dès l'export, identité scellable pour une durée bornée.
- Modèle économique en crédits, packs, commission et rémunération des créateurs.
### Plus tard
 
- L'application de bureau (Professional Studio), avec l'analyse locale et plusieurs postes.
- Les SME des sons déjà présents dans le film.
- Le tatouage inaudible des licences, pour tracer les fuites.
- D'autres types de points (gestes, musique, éléments visuels).
- D'autres langues et d'autres pays de l'espace francophone.
### Hors périmètre
 
- Entraîner des modèles sur les films des utilisateurs.
- Le mixage audio automatique, le montage vidéo, le doublage.
- Publier des notes, des sons ou des sous-titres sans décision humaine.
- L'import de fichiers de sous-titres existants.
- Des points de passage « Langue » ou « Accès » (la langue et l'accès sont traités autrement : sections 6 et 7).
- L'audiodescription pour les personnes aveugles ou malvoyantes.
- Des sous-titres dans d'autres langues que le français.
- Devenir une plateforme de diffusion (streaming).
---
 
## 18. Les principes à ne pas trahir
 
Chaque tâche (code, vidéo, slides, pitch) doit respecter ces principes. Si une proposition en contredit un, elle doit être rediscutée en équipe avant d'être réalisée.
 
1. **L'œuvre n'est jamais modifiée.** Tout ce qu'Asaru ajoute est une couche ou une piste séparée.
2. **L'IA propose, l'humain décide.** Rien ne sort sans décision humaine.
3. **Le réel avant le généré.** Un enregistrement humain est toujours proposé avant un son généré par IA, et un son généré est toujours étiqueté.
4. **Ne jamais dire plus que ce qui est vrai.** Le passeport, le registre et le pitch ne revendiquent que ce qu'Asaru fait réellement. Exemples : pas de « sous-titres validés » sans relecture marquée, pas de « film sans IA ».
5. **Pas d'entraînement sur les films.** L'entraînement ne se fait que sur les sons consentis.
6. **La darija est respectée**, pas normalisée en arabe standard.
7. **Le spectateur choisit ses couches.** Rien n'est déduit de son origine.
8. **Tout son ajouté est accessible**, puisque le SME est obligatoire pour publier un son.
9. **Les créateurs de sons sont payés et nommés.**
10. **Deux types de points seulement : Son et Sens.** La langue et l'accès sont traités, mais pas sous forme de points.
---
 
## 19. Les limites connues
 
Ces limites sont assumées. Il faut les dire au jury si la question est posée.
 
- Les erreurs de sous-titres **ne sont pas signalées** par Asaru. Leur qualité dépend de la relecture de l'utilisateur.
- Les **sons déjà présents** dans le film ne reçoivent pas de SME.
- La qualité des **SME** dépend des créateurs de sons. Elle est encadrée par les consignes de rédaction à l'import.
- La **bibliothèque** sera petite au départ. Le démarrage est difficile : peu de sons, peu d'acheteurs, peu de revenus pour les créateurs.
- La reconnaissance de la **darija** reste imparfaite, même avec un modèle adapté. La relecture humaine est indispensable.
- La **liste des points** n'est jamais exhaustive.
- La **marque sonore** décourage l'usage gratuit des aperçus, mais elle n'empêche pas l'enregistrement de l'écran.
- Un entraînement déjà réalisé **ne peut pas être défait** si un créateur retire son consentement.
- Le registre public **ne prouve rien** sur ce qui a été fait hors d'Asaru, et Asaru **ne peut pas détecter seul** la sortie publique d'un film scellé : l'application d'une déclaration de non-sortie repose sur les signalements.
---
 
## 20. Les décisions ouvertes
 
Ces sujets ne sont pas encore tranchés. Chacun est rattaché au travail qui le tranchera.
 
**Le document technique :**
- les formats des fichiers du kit, et la façon dont un festival ou un distributeur les utilise ;
- les modèles choisis (transcription de la darija, traduction, détection sonore, vision, LLM) et leur hébergement ;
- la composition de la bibliothèque et du dictionnaire culturel pour le prototype ;
- ce qui fonctionne en direct et ce qui est préparé à l'avance pour la démonstration ;
- la méthode d'estimation de l'énergie.
**La vidéo et la démonstration :**
- la scène de démonstration et ses droits.
**Les entretiens et les témoignages :**
- les preuves du problème et leur étiquetage (constaté, documenté, hypothèse).
**Le modèle économique (les chiffres) :**
- le prix et le nombre de crédits de chaque pack, et l'allocation gratuite ;
- la formule du coût d'analyse (durée, qualité, analyses activées) ;
- les frais d'export ;
- le taux de commission, et la réduction accordée en cas de consentement à l'entraînement ;
- le taux de conversion des crédits des créateurs, le seuil de retrait et la durée de rétention ;
- l'expiration éventuelle des crédits.
**Les cas limites à trancher :**
- le changement d'analyses après l'import ;
- un rejet de paiement après que des crédits ont été dépensés ;
- un son reconnu contrefaisant **après** la sortie d'un film qui l'utilise : sort de la licence, révocation du passeport ;
- un studio qui prépare le film d'un client : qui détient la licence.
**Les vérifications juridiques :**
- la conversion des crédits en argent : réglementation, fiscalité, devises (Tunisie et étranger) ;
- la rédaction de la licence, y compris son étendue territoriale ;
- les données personnelles publiées dans le registre public ;
- la rédaction de la clause d'acceptation de l'embargo (sincérité de la déclaration, révélation forcée, consentement préalable à la publication de l'identité) : relecture par un juriste ;
- la procédure de signalement : délai de réponse laissé à l'utilisateur avant décision (proposition : 14 jours) et canal de notification (aucun e-mail aujourd'hui) ;
- les durées de l'embargo (12 mois, pas de 6 mois, plafond de 24 mois, période de déclaration de 12 mois, fenêtre de 60 jours) ;
- l'exigence future d'un passeport valide par les festivals.
---
 
## 21. Le glossaire
 
| Terme | Définition |
|---|---|
| **Point de passage** | Un moment du film qui risque de se perdre à l'étranger, détecté par l'IA ou ajouté par l'utilisateur. Il est de type Son ou Sens. |
| **Point Son** | Un moment où l'image appelle un son que la bande-son ne contient pas. Asaru propose des sons de la bibliothèque. |
| **Point Sens** | Une référence culturelle qui perdrait son sens en traduction. Asaru propose un brouillon de note. |
| **Dictionnaire culturel** | La base d'expressions et de références tunisiennes, vérifiée par des locuteurs tunisiens. Elle guide les notes et la traduction. |
| **Note culturelle** | Une courte explication affichée au spectateur, signée par l'auteur·rice du film. |
| **SME** | Les sous-titres pour sourds et malentendants : la description des sons porteurs de sens, par exemple « [Brouhaha du marché] ». |
| **Bibliothèque sonore** | La collection de sons tunisiens publiés par les utilisateurs, chacun avec sa fiche, son prix et son SME. |
| **Aperçu** | L'écoute gratuite d'un son mixé avec la scène, marquée d'une marque sonore audible. |
| **Porte d'export** | La règle qui empêche d'exporter un projet contenant un son non licencié. |
| **Licence** | Le droit d'utiliser un son dans un projet, pour toujours, de façon non exclusive. |
| **Kit de voyage** | Le livrable unique du film : sous-titres, SME, sons en pistes séparées, notes, lien de visionnage, passeport. |
| **Passeport** | Le document qui retrace qui a fait quoi (IA ou humain), les licences, l'énergie et l'empreinte du kit. |
| **Registre public** | La page publique où l'on peut chercher les passeports des projets exportés. |
| **Crédits** | La monnaie interne d'Asaru, qui sert à payer l'analyse, l'export et les sons. |
| **Pack** | Une offre de crédits : Hobbyist (gratuit), Indie Maker, Professional Studio. |
| **Commission** | La part d'Asaru sur chaque son vendu, incluse dans le prix affiché. Elle est réduite si le créateur consent à l'entraînement. |
| **Consentement à l'entraînement** | L'accord d'un créateur pour qu'Asaru utilise son son afin d'améliorer ses propres modèles, dans des limites strictes. |
| **Darija** | L'arabe tunisien parlé, souvent mêlé de français. |
| **Embargo** | Le scellement temporaire de l'identité d'un film (titre, cinéaste, sons) dans le registre public. L'entrée existe dès l'export ; seule l'identité est cachée, pour une durée bornée. |
| **Entrée scellée** | Une entrée du registre dont l'identité est cachée : elle montre seulement l'usage de l'IA, l'énergie, les empreintes et l'échéance de révélation. |
| **Déclaration de non-sortie** | La déclaration datée, faite au plafond de l'embargo, que le film n'a pas été rendu public. L'entrée reste scellée pour une période. |
| **Passeport révoqué** | Un passeport dont la fausse déclaration de non-sortie a été confirmée : identité révélée, motif public, option d'embargo suspendue. |
 
---
 
## 22. Le journal des versions
 
| Version | Date | Changements |
|---|---|---|
| 1.0 | 15/11/2026 | Première version de référence. Elle intègre les décisions suivantes : points Son et Sens uniquement ; sous-titres générés pour tout le clip avec script optionnel ; SME obligatoire sur les sons de la bibliothèque ; suppression des rôles ; pas de niveaux de contexte ; modèle en crédits et packs ; licence par projet et perpétuelle ; consentement à l'entraînement avec réduction de commission ; aperçus avec marque sonore audible ; registre public. |
| 1.1 | 15/11/2026 | Nom définitif : « Asaru » remplace le nom de travail « SAFAR » dans tout le document. Le point « Le nom définitif du projet » est retiré des décisions ouvertes. Aucun autre changement. |
| 1.2 | 17/11/2026 | Suppression de la modération : un son est publié dès que son créateur a rempli la fiche et donné ses garanties (statuts « publié » et « retiré »). La qualité des SME est encadrée par les consignes de rédaction à l'import. La procédure de retrait est conservée. |
| 1.3 | 17/11/2026 | La monnaie interne s'appelle **crédits** (et non plus « pièces ») dans tout le document. Comptes (un seul type de compte, session par cookie) ; deux soldes distincts, crédits et gains ; pack Hobbyist offert une seule fois à l'inscription ; achat de crédits et retrait des gains **simulés** dans le prototype. Cas limites tranchés et reportés dans leurs sections : solde insuffisant à l'export (refusé, rien n'est débité), analyse en échec (remboursée automatiquement), prix modifiable par le créateur (prix au moment de l'export, récapitulatif confirmé avant tout débit), créateur qui utilise son propre son (licence à 0 crédit), son retiré mais déjà placé (vendu à l'export de ce projet). Les chiffres restent à définir. |
| 1.4 | 18/11/2026 | Le **consentement à l'entraînement** sort du passeport et du registre public : il concerne la relation entre le créateur et Asaru, pas l'usage de l'IA dans le film ; il reste sur la fiche du son dans la bibliothèque. Registre public : une entrée par projet (mise à jour au ré-export, conservée si le projet est supprimé) ; embargo plafonné à 3 ans, fixé au premier export. Passeport : empreinte SHA-256 des fichiers du kit (hors passeport), statut « valide », « qui a fait quoi » par élément, lien et QR code vers la page publique ; énergie « non mesurée » tant qu'aucune mesure n'existe. |
| 1.5 | 18/11/2026 | **L'éditeur devient un vrai outil de montage.** La frise se zoome et se fait défiler (films longs inclus) ; chaque élément (sous-titre, son, note) se déplace, s'allonge ou se raccourcit en le faisant glisser, y compris les sons et les sous-titres proposés par l'IA ; ajout et suppression depuis la frise ; annuler / rétablir ; les sons placés sont joués avec le film dans l'éditeur, avec leur forme d'onde et celle de la piste du film. Le passeport indique « moment ajusté par l'auteur·rice » et « horaires ajustés par l'auteur·rice ». Les horaires d'un sous-titre deviennent modifiables (au moins 0,2 s, sans chevauchement). L'utilisateur peut aussi ajouter une note culturelle de sa main, et ajouter sous-titres, sons et notes en traçant leur intervalle sur la frise. |
| 1.6 | 18/11/2026 | **Registre : l'entrée existe toujours, seule l'identité se scelle.** Chaque export crée immédiatement une entrée publique ; l'embargo ne cache plus que le titre, le cinéaste et les sons. Entrée scellée (identifiant opaque, mois d'export, contributions de l'IA oui/non, énergie, empreintes, échéance), embargo borné (12 mois, renouvelable par pas de 6 mois, 24 mois au plus, valeurs provisoires), motif et date de sortie prévue, révélation automatique à la première échéance (le silence révèle), levée anticipée, déclaration de non-sortie au plafond (datée, publique, à répéter). Empreinte d'engagement salée sur le passeport, vérifiable à la révélation. Signalement public, vérification par un·e administrateur·rice, révocation du passeport (« fausse déclaration de non-sortie ») et suspension de l'option d'embargo ; les licences de sons restent valables. Le plafond de 3 ans et la règle « une entrée sous embargo répond 404 » disparaissent. Procédure de notification, clause juridique et exigence des festivals restent à trancher (§ 20). |
| 1.7 | 20/11/2026 | **Énergie** : le prototype mesure maintenant la carte graphique locale à chaque étape (export compris) et le passeport affiche des grammes de CO₂e, avec le facteur et les étapes couvertes ; processeur, mémoire et cloud restent non mesurés, et les crédits ne dépendent pas de cette estimation (§ 11.2). Aucun autre changement. |
| 1.8 | 20/11/2026 | **Conversion des gains** : le taux peut être **égal** au prix du crédit le moins cher (§ 8.6), plus seulement inférieur ; à prix égal, acheter pour revendre ne rapporte rien et la commission en fait une perte. Valeurs provisoires du prototype : gains convertis à 0,075 TND par crédit, pack Professional Studio à 150 TND pour 2 000 crédits (0,075 TND le crédit, comme Indie Maker). |
