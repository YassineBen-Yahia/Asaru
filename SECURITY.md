# Sécurité

## Signaler une faille

**N'ouvrez pas d'issue publique** pour une faille : elle serait lisible par tous avant d'être corrigée.

Utilisez le signalement privé de GitHub : onglet **Security** du dépôt, puis **Report a vulnerability**.
Décrivez ce que vous avez trouvé, comment le reproduire, et ce qu'un attaquant pourrait en faire.

Asaru est un projet d'équipe étudiante (hackathon IA Éthique 360) : nous répondons dès que possible, sans délai
garanti. Merci de nous laisser le temps de corriger avant toute publication.

## Ce qui compte particulièrement

- les comptes et les sessions (connexion, cookie `asaru_session`, changement de mot de passe) ;
- le registre des crédits (`ledger`), les licences des sons et les gains des créateurs ;
- l'accès aux projets, aux films et aux sons d'un autre compte ;
- le registre public : une identité scellée ne doit jamais apparaître avant sa date ;
- ce qui part vers des services en ligne (Groq) alors que le réglage l'interdit (`privacy.cloud_allowed`).

## Limites connues (déjà documentées, inutile de les signaler)

- L'achat de packs et le retrait des gains sont **simulés** : aucun argent réel ne circule.
- Pas de vérification de l'adresse e-mail ni de réinitialisation du mot de passe (pas de serveur de courrier).
- Les tentatives de connexion et d'inscription sont limitées **en mémoire** : un redémarrage de l'API remet les
  compteurs à zéro, et derrière un proxy l'API doit recevoir la vraie adresse du client (README).
- `auth.cookie_secure` vaut `false` par défaut : à passer à `true` dès que l'API est servie en HTTPS.
