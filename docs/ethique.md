# Démarche éthique d'ASARU

ASARU prépare une œuvre pour des publics étrangers **sans la modifier**. L'IA propose, les humains décident, et le passeport trace tout. Cette démarche se décline selon six angles.

## 1. Créateurs

- **L'œuvre est intouchable.** Le flux vidéo est copié tel quel (`-c:v copy`), ce que les tests vérifient par empreinte MD5. Les sous-titres sont des pistes activables, jamais incrustées.
- **La réalisatrice choisit.** Elle sélectionne les modules et rien n'est imposé. Avec `--modules subtitles,culture`, aucun traitement sonore n'a lieu et la bande sonore d'origine est conservée.
- **Chaque point est tranché par l'utilisateur.** Il n'y a pas de rôles : la personne qui prépare le film décide de chaque son et de chaque note. Une réécriture humaine remplace la proposition de l'IA mais la conserve dans `proposition_ia`, pour la traçabilité.
- **`--approve-all` n'est pas une validation.** Cette option sert la preuve technique. Le passeport l'affiche en avertissement.

## 2. Droits

- Les sons ajoutés sont des **enregistrements réels** : CC0 depuis Freesound, enregistrements de l'équipe avec accord écrit, ou sons publiés dans Asaru par leur créateur.
- Pour publier, le créateur **garantit** que l'enregistrement lui appartient, que les voix reconnaissables ont donné leur consentement et qu'aucune musique d'un tiers n'y figure. Il n'y a pas de modération : ces garanties sont la seule barrière, et elles sont horodatées sur la fiche.
- Le **consentement à l'entraînement** est demandé pour chaque son, sans réponse par défaut. Il peut être retiré à tout moment ; le formulaire dit qu'un entraînement déjà fait ne peut pas être défait, et qu'Asaru n'entraîne aucun modèle aujourd'hui. Ce statut est visible sur la fiche du son : il ne figure ni dans le passeport du film ni dans le registre public, puisqu'il concerne la relation entre le créateur et Asaru, pas l'usage de l'IA dans le film.
- Un créateur peut retirer son son : il n'est plus proposé, mais les projets qui l'ont déjà placé le gardent et peuvent encore acheter sa licence à l'export, et les licences déjà vendues restent valables.
- **Chaque son placé dans un film reçoit une licence** par projet, perpétuelle et non exclusive, dont l'identifiant figure dans le passeport. Le créateur est rémunéré en gains à chaque licence vendue ; la commission d'Asaru est comprise dans le prix affiché au cinéaste et réduite si le créateur consent à l'entraînement (le classement des sons proposés n'en dépend jamais). Aucun prix n'apparaît dans le passeport.
- Ce qui est simulé est dit comme tel : l'achat de crédits et le retrait des gains ne font circuler aucun argent réel dans ce prototype, et les montants sont provisoires.
- Les aperçus des sons portent une marque sonore audible et ne sont pas téléchargeables propres ; le fichier propre n'est livré qu'au créateur et au projet dont la licence est payée (achetée depuis l'éditeur ou à l'export).
- **Aucun son synthétique n'est présenté comme réel.** Le champ `nature` vaut `reel`. Les sinusoïdes des tests sont marquées `synthetique_test`, vivent dans un dossier temporaire et déclenchent un avertissement si elles arrivent à l'export.
- Le passeport indique, pour chaque son, l'auteur, la licence et l'URL source. `fetch_freesound.py` refuse toute licence autre que CC0.
- Le champ `voix_identifiables` doit être vérifié à l'écoute avant usage, car une voix reconnaissable relève du droit à l'image et à la voix.

## 3. Données

- Tout est stocké en local (`storage/`) : une base SQLite pour les comptes, les projets, les points, les décisions, les sons et le grand livre des crédits, et des fichiers pour les médias. Rien n'est envoyé ailleurs que vers les fournisseurs configurés.
- Un compte, c'est une adresse e-mail, un pseudonyme public et une empreinte du mot de passe (scrypt) ; la session est un cookie `HttpOnly` dont seule l'empreinte est stockée. Chaque projet n'est visible que de son propriétaire, et l'identifiant interne d'un créateur n'est jamais envoyé : seul son pseudonyme est public.
- Avec `privacy.cloud_allowed: false`, les fournisseurs cloud refusent de s'exécuter et l'expliquent. Le passeport inscrit le mode réellement utilisé : cloud, local ou simulé.
- Chaque réponse d'API est mise en cache par hash de l'entrée : une relance n'envoie pas une seconde fois l'audio ou le texte.
- Les clés restent dans `.env`, jamais versionné.

## 4. Cultures et langues

- Le darija est traité comme une langue à part entière. La transcription est affichée en écriture arabe et les sous-titres et notes sont en français.
- Le **glossaire tunisien** est rédigé par l'équipe. Chaque entrée reste `brouillon` tant qu'un membre tunisien ne l'a pas validée (`valide_par`), et le passeport affiche ce statut.
- Les notes du LLM sont **ancrées dans le glossaire** quand une entrée existe. Les autres références qu'il repère sont marquées « hors glossaire, à vérifier ». Aucune note n'est présentée comme validée.
- Les notes doivent rester sobres : ton neutre, sans exotisme ni jugement. Le prompt l'exige et la relecture humaine le vérifie.
- Le public sourd ou malentendant fait partie des publics étrangers : **tout son ajouté est accessible dès sa conception**. Un son ne peut pas entrer dans la bibliothèque sans son SME (`sme_fr`), qui rejoint la couche accessibilité dès que le son est placé ; l'utilisateur peut le décocher. Les sons déjà présents dans le film ne reçoivent pas de SME (hors périmètre pour l'instant).

## 5. Transparence

- Chaque point porte `nature` (`ia` ou `humain`), `source_module` et `status`. Les notes culturelles jointes à un son placé portent `source_module: regle_de_lien` et `linked_to`.
- Le journal des décisions (table `decisions`) garde chaque décision : horodatage, mode manuel ou en bloc.
- Le passeport liste :
  - les modules choisis et ceux ajoutés, avec la raison ;
  - les modèles et fournisseurs utilisés ;
  - les temps **mesurés** ;
  - les sons et leurs licences (jamais leur prix) ;
  - le statut du glossaire ;
  - les notes non affichées ;
  - le « qui a fait quoi » par élément (sous-titres « générés par IA, aucune relecture enregistrée », notes, sons, SME), le statut `valide`, l'énergie (« non mesurée »), et l'**empreinte SHA-256** des fichiers du kit, hors passeport, qui permet de vérifier qu'un kit correspond à son passeport.
- Le **registre public** (`/registre`) réunit une entrée par projet exporté, **créée dès l'export, sans exception** : il n'existe pas d'option « ne jamais publier », et l'entrée reste si le projet est supprimé. Identité révélée, elle montre le titre, le pseudonyme du cinéaste, les sons avec leurs créateurs et identifiants de licence, « qui a fait quoi », l'empreinte et le statut ; le film, les sous-titres, les notes et les prix n'y sont jamais. L'utilisateur peut **sceller l'identité** au premier export (motif, date de sortie prévue, clause acceptée) : l'entrée ne montre alors que l'usage de l'IA (sous-titres, notes, sons : oui ou non), l'énergie, les empreintes et l'échéance. L'embargo est **borné** (12 mois, renouvelable par pas de 6 mois, 24 mois au plus ; valeurs provisoires) et le silence révèle l'identité. Au plafond, l'auteur·rice révèle ou déclare, de façon datée et publique, que le film n'a pas été rendu public ; la déclaration se répète. Un signalement public (lien et date) est vérifié par un·e administrateur·rice ; une fausse déclaration confirmée révèle l'entrée à la date réelle de sortie, révoque le passeport (« fausse déclaration de non-sortie ») et suspend l'option d'embargo du compte, **sans toucher aux licences des sons**. Une empreinte d'engagement salée, publiée à l'export, permet de vérifier à la révélation que le passeport n'a pas changé. Le registre atteste uniquement de ce qu'Asaru a fait : il ne peut pas prouver qu'un film n'utilise pas d'IA ailleurs, et Asaru ne peut pas détecter à lui seul une sortie en dehors de la plateforme. Le délai de réponse laissé à l'auteur·rice (14 jours), la clause juridique et l'exigence d'un passeport valide par les festivals sont de la politique, pas du code.
- **Aucun résultat n'est inventé.** Ce qui n'est pas mesuré est noté **[à mesurer]**.

## 6. Planète

- **Sobriété par conception :** seuls les modules demandés tournent, et les clients de modèles ne sont créés que s'ils servent.
- Le cache disque évite les appels répétés.
- Il n'y a ni GPU obligatoire, ni conteneurs, ni services permanents, ni base vectorielle.
- L'audio est réduit à du mono 16 kHz avant transcription, ce qui allège les envois.
- La politique complète d'énergie et de crédits par vidéo est documentée dans [`energy-and-credit-accounting.md`](energy-and-credit-accounting.md) : chaque module conserve désormais sa durée et, si `nvidia-smi` est disponible, ses Wh GPU locaux au-dessus du repos. CPU, RAM et cloud restent explicitement partiels ou non mesurés ; le devis est accepté avant analyse et la calibration reste obligatoire avant toute tarification énergétique.
