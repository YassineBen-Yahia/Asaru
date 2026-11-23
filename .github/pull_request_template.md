## Ce que change cette pull request

<!-- En deux ou trois phrases : le problème, puis ce qui change pour l'utilisateur ou pour l'équipe. -->

## Comment c'est vérifié

<!-- Tests ajoutés ou modifiés, essai réel (lequel, avec quels modèles), captures si l'interface change. -->

## Avant de demander une relecture

- [ ] La CI est verte (ruff, mypy, tests de l'API ; types, lint, tests et build de l'interface).
- [ ] Les textes lus par l'utilisateur sont en français, et n'annoncent pas plus que ce que fait le code.
- [ ] Route ou modèle d'API changé : `export_openapi.py`, `pnpm gen:api` et le tableau du README sont à jour.
- [ ] La documentation suit le code (README, `docs/`, `.claude/CLAUDE.md`).
- [ ] Aucune clé, aucun fichier lourd (modèle, vidéo, jeu d'images) dans le commit.
