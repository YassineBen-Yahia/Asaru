# Vision, reconnaissance audio et Foley

## En mots simples

Pour proposer un son manquant, ASARU combine ce que la caméra montre et ce qui est déjà audible. Une rue avec voitures sans bruit de circulation peut recevoir une proposition de circulation ; un souk avec des passants sans ambiance de foule peut recevoir une proposition de brouhaha. Ce sont des suggestions, jamais des ajouts automatiques au film.

Chaque image clé est regardée deux fois : le modèle de vision la décrit librement, et SigLIP2, sur le PC principal, y repère des concepts connus (mosquée, souk, porte traditionnelle…). Les deux vont ensemble au LLM : la description couvre tout ce qui n'est pas dans la liste, les concepts rattrapent ce que la description oublie. Sur les 26 photos de validation, les deux réunis trouvent 77 % des concepts présents, avec une précision de 0,97.

La suggestion est ensuite cherchée dans la bibliothèque **par le sens**. L'IA produit par exemple `marché animé` ; un modèle de texte multilingue compare ce sens à celui de chaque son (titre, tags, description, contexte, SME). « marché animé » trouve ainsi un son étiqueté « souk », « appel à la prière » trouve l'adhan, en français, en anglais ou en arabe. Un son trop éloigné n'est pas proposé. Le premier résultat est présélectionné dans l'éditeur, où le créateur peut l'écouter, le changer ou le rejeter.

## Dans le code

- `asaru/core/vision.py` décrit les images clés. Les appels Groq sont envoyés par groupes de trois images pour rester dans les limites du fournisseur ; les résultats sont mis en cache.
- `asaru/core/concepts.py` (avec `core/siglip.py`) repère les concepts de `data/vision/concepts.json` sur les images clés : SigLIP2 compare chaque image à trois descriptions par concept, et un concept est retenu si son meilleur score atteint son seuil. Il tourne sur le processeur, en même temps que l'appel au modèle de vision. Sans l'extra `vision-local`, ou avec `providers.concepts: off`, il est absent et l'analyse continue sans concepts.
- `asaru/core/audio.py` charge localement YAMNet ONNX et classe seulement de petites fenêtres autour des images clés. Il est le réglage par défaut (`providers.audio: yamnet`) ; `ast` reste disponible comme candidat de comparaison. YAMNet reçoit une onde mono 16 kHz et renvoie les classes AudioSet les mieux classées pour chaque fenêtre. Les poids locaux viennent d'une conversion ONNX de YAMNet, dont le SHA-256 attendu est documenté dans le README ; le fichier n'est jamais versionné.
- `asaru/modules/sound/module.py` fusionne descriptions visuelles, concepts SigLIP2 (`visual_concepts`) et labels audio, demande au LLM des événements structurés (`label`, `query`, intervalle, SME), puis applique un repli prudent pour rue, circulation et marché seulement quand aucun événement n'a été trouvé.
- `asaru/modules/foley/module.py` transforme un événement absent en point `son`. Sa requête (`query`) est comparée aux sons publiés et le meilleur candidat devient `chosen`.
- `asaru/modules/foley/search.py` fait cette comparaison. `providers.sound_search: semantic` (réglage actuel) : `core/text_embed.py` (modèle `models.text_embedding.search`) transforme la requête et chaque son en vecteurs ; un son est proposé si sa proximité atteint `sound_search.min_score` (0,835 : sur 12 requêtes et les 57 sons de la bibliothèque, les bons sons ont obtenu 0,843 ou plus, les requêtes sans son correspondant au plus 0,828). Chaque son n'est encodé qu'une fois par processus. Sans l'extra `vision-local` ou en mode simulé, la recherche par mots communs (`keyword_search`) reprend.
- `asaru/modules/foley/library.py` limite la recherche aux sons publiés. Les sons retirés ne sont plus proposés.
- `asaru/library/suggest.py` concerne la recherche manuelle dans l'éditeur : le LLM ne peut classer que des identifiants de sons réellement présents dans la bibliothèque.

## Décision et export

Un point Foley démarre à l'état `a_valider`. Dans l'interface, la frise (`components/workspace/timeline/timeline.tsx`, clips dans `clips.tsx`) le montre sur la ligne Son et `sound-picker.tsx` permet l'écoute. `point-inspector.tsx` permet de placer le premier choix, choisir un autre son, modifier le SME, ou rejeter la proposition.

`asaru/export/kit.py` ne mixe que les sons dont le point est `approuve` ou `reecrit`. `asaru/export/mixdown.py` effectue le mixage FFmpeg ; une suggestion non validée ne change donc jamais la vidéo exportée.

Quand aucune preuve ne justifie un son ou une note culturelle, l'éditeur affiche explicitement ce résultat. Il ne remplace pas l'absence de preuve par une suggestion générique.
