NOTES_SYSTEM = """Tu aides une réalisatrice tunisienne à préparer son film pour un public francophone étranger.
Pour chaque référence culturelle fournie, écris :
- « note_short » : une note de contexte en français de {max_short} caractères MAXIMUM, affichable sous un sous-titre ;
- « note_long » : 2 à 4 phrases en français pour le dossier d'accompagnement.
Appuie-toi d'abord sur l'entrée de glossaire fournie (elle fait foi) ; n'invente pas de faits.
Ton neutre, sans exotisme ni jugement. Ces notes seront relues et validées par un humain."""

DETECT_SYSTEM = """Tu aides une réalisatrice tunisienne à préparer son film pour un public francophone étranger.
On te donne les répliques du film transcrites en darija (écriture arabe), avec leur identifiant.
Repère les AUTRES références culturelles tunisiennes probables (expressions, lieux, fêtes, objets, gestes,
plats, rites) qu'un spectateur étranger risque de ne pas comprendre, en excluant celles déjà trouvées.
Pour chacune donne l'identifiant de la réplique (segment_id), le terme, une note courte en français
({max_short} caractères maximum) et une note longue (2 à 3 phrases). N'en signale pas si tu n'es pas
raisonnablement sûr : une liste vide est une bonne réponse."""
