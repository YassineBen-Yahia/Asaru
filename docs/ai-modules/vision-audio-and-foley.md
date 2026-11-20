# Vision, reconnaissance audio et Foley

## En mots simples

Pour proposer un son manquant, ASARU combine ce que la caméra montre et ce qui est déjà audible. Une rue avec voitures sans bruit de circulation peut recevoir une proposition de circulation ; un souk avec des passants sans ambiance de foule peut recevoir une proposition de brouhaha. Ce sont des suggestions, jamais des ajouts automatiques au film.

La suggestion est recherchée dans la bibliothèque par mots-clés. L'IA produit par exemple `souk ambiance foule`; le système recherche ensuite ce texte dans les titres et tags des sons disponibles. Le premier résultat est présélectionné dans l'éditeur, où le créateur peut l'écouter, le changer ou le rejeter.

## Dans le code

- `asaru/core/vision.py` décrit les images clés. Les appels Groq sont envoyés par groupes de trois images pour rester dans les limites du fournisseur ; les résultats sont mis en cache.
- `asaru/core/audio.py` charge localement YAMNet ONNX et classe seulement de petites fenêtres autour des images clés. Il est le réglage par défaut (`providers.audio: yamnet`) ; `ast` reste disponible comme candidat de comparaison. YAMNet reçoit une onde mono 16 kHz et renvoie les classes AudioSet les mieux classées pour chaque fenêtre. Les poids locaux viennent d'une conversion ONNX de YAMNet, dont le SHA-256 attendu est documenté dans le README ; le fichier n'est jamais versionné.
- `asaru/modules/sound/module.py` fusionne descriptions visuelles et labels audio, demande au LLM des événements structurés (`label`, `query`, intervalle, SME), puis applique un repli prudent pour rue, circulation et marché seulement quand aucun événement n'a été trouvé.
- `asaru/modules/foley/module.py` transforme un événement absent en point `son`. Sa requête (`query`) est comparée aux sons publiés et le meilleur candidat devient `chosen`.
- `asaru/modules/foley/library.py` limite la recherche aux sons publiés. Les sons retirés ne sont plus proposés.
- `asaru/library/suggest.py` concerne la recherche manuelle dans l'éditeur : le LLM ne peut classer que des identifiants de sons réellement présents dans la bibliothèque.

## Décision et export

Un point Foley démarre à l'état `a_valider`. Dans l'interface, la frise (`components/workspace/timeline/timeline.tsx`, clips dans `clips.tsx`) le montre sur la ligne Son et `sound-picker.tsx` permet l'écoute. `point-inspector.tsx` permet de placer le premier choix, choisir un autre son, modifier le SME, ou rejeter la proposition.

`asaru/export/kit.py` ne mixe que les sons dont le point est `approuve` ou `reecrit`. `asaru/export/mixdown.py` effectue le mixage FFmpeg ; une suggestion non validée ne change donc jamais la vidéo exportée.

Quand aucune preuve ne justifie un son ou une note culturelle, l'éditeur affiche explicitement ce résultat. Il ne remplace pas l'absence de preuve par une suggestion générique.
