# Contribuer à Asaru

Merci de prendre part au projet. Ce guide dit comment proposer un changement sans casser ce qui marche.
L'installation est décrite dans le [README](README.md#lancer-le-projet).

## Le cycle d'un changement

1. **Une branche par sujet**, partie de `main` à jour : `type/sujet-court` (`feat/recherche-sons`,
   `fix/decoupage-vision`, `docs/passeport`).
2. **Des commits petits et lisibles**, au format déjà utilisé dans le dépôt : `type(portée): résumé`, en
   anglais, au présent (`feat(vision): …`, `fix(billing): …`, `docs: …`). Types : `feat`, `fix`, `perf`,
   `refactor`, `test`, `docs`, `build`, `ci`, `chore`, `data`.
3. **Les vérifications passent en local** (ci-dessous), puis la branche est poussée.
4. **Une pull request vers `main`** : le modèle de description s'affiche tout seul. La CI doit être verte
   avant la fusion.

## Les vérifications (les mêmes qu'en CI)

Depuis `apps/api` :

```bash
uv sync --extra dev                         # + les autres extras que vous utilisez (uv sync retire les autres)
uv run ruff check asaru scripts tests
uv run mypy
uv run pytest -q --cov                      # hors ligne ; couverture affichée à la fin
```

Depuis `apps/web` :

```bash
pnpm install
pnpm typecheck && pnpm lint && pnpm test && pnpm build
```

**Hooks avant commit.** Une fois : `uv run --directory apps/api pre-commit install`. Ensuite, chaque commit
vérifie les fichiers modifiés : espaces en fin de ligne, YAML et TOML valides, marqueurs de conflit, gros
fichiers, clés privées, ruff, mypy, ESLint. Tout vérifier d'un coup :
`uv run --directory apps/api pre-commit run --all-files`.

## Les règles du projet

- **Tout ce que lit l'utilisateur est en français** : interface, messages d'erreur, prompts, documentation.
  Le code, ses commentaires et les messages de commit restent en anglais.
- **Ne jamais annoncer plus que ce qui est vrai** : un chiffre non mesuré s'écrit `[à mesurer]`, et ce qui est
  simulé le reste dans le texte (README, « Réel ou simulé »).
- **Les noms de modèles vivent dans `apps/api/config/settings.yaml`**, jamais dans le code.
- **Les tests sont hors ligne** : aucun appel à Groq, Ollama ou Internet ; des doublures à la place.
- **Après un changement de route ou de modèle d'API** : `python scripts/export_openapi.py` (apps/api), puis
  `pnpm gen:api` (apps/web), et le tableau des routes du README. Les tests échouent sinon.
- **Base de données** : une migration s'ajoute à la fin de `MIGRATIONS` (`asaru/core/db.py`), on n'en
  modifie jamais une existante.
- **Le contrat des points** (types `son` et `sens`, forme des propositions) se change avec l'accord de l'équipe.
- **Données** : seuls des sons réels, CC0 ou enregistrés par l'équipe, entrent dans la bibliothèque, avec
  leur licence et leur source. Les fichiers lourds (modèles, vidéos, jeux d'images) ne sont pas versionnés.
- **Secrets** : jamais de clé dans un commit ; `apps/api/.env` est ignoré par Git.
- `.claude/` est versionné (consignes partagées de l'équipe) : `CLAUDE.md` se met à jour avec le code.

## Signaler un problème

Un bug ou une idée : une *issue* GitHub (modèles « Bug » et « Proposition »). Une faille de sécurité : **pas
d'issue publique**, voir [SECURITY.md](SECURITY.md).

## Licence

En proposant un changement, vous acceptez qu'il soit publié sous la [licence MIT](LICENSE) du projet.
