"""Visual concept tags on keyframes: SigLIP2, locally, beside the vision model (never instead of it).

The vision model (Groq or the Ollama machines) describes each keyframe in free text; this tagger adds, for the same
keyframes, the concepts of data/vision/concepts.json whose SigLIP2 score reaches their own threshold (mosque, souk,
traditional door, salt flat...). Both reach the LLM that writes the sound events, and the observations `culture`
reads. Measured on the 26 source photos of tunisia_visual_culture_v1: the vision model and these tags together
found 77 % of the concepts present with a precision of 0.97 (docs/ai-modules/model-validation.md).

It runs on the main PC's processor, like YAMNet (docs/calcul-reparti.md): the GPU stays for Whisper and Ollama.
Without the `vision-local` extra, `make_concept_tagger` returns None and the analysis runs without tags.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from functools import cached_property
from pathlib import Path

from asaru.core.config import Settings
from asaru.core.siglip import vision_local_available

log = logging.getLogger(__name__)


class ConceptTagger:
    used = False

    def __init__(self, settings: Settings, embedder=None):
        self.settings = settings
        self.model_id = settings.model_name("siglip", "concepts")
        self.device = settings.concepts.device
        data = json.loads(settings.resolve(settings.concepts.data).read_text(encoding="utf-8"))
        self.concepts: dict[str, dict] = data["concepts"]
        self._embedder = embedder

    @cached_property
    def embedder(self):
        if self._embedder is not None:
            return self._embedder
        from asaru.core.siglip import SiglipEmbedder

        return SiglipEmbedder(self.model_id, device=self.device)

    @cached_property
    def _text_vectors(self) -> dict[str, list[list[float]]]:
        names = list(self.concepts)
        texts = [text for name in names for text in self.concepts[name]["descriptions"]]
        vectors = iter(self.embedder.embed_texts(texts))
        return {name: [next(vectors) for _ in self.concepts[name]["descriptions"]] for name in names}

    def info(self) -> dict:
        return {"role": "concepts_visuels", "provider": "local", "model": self.model_id, "cloud": False}

    def scores(self, images: Sequence[Path]) -> list[dict[str, float]]:
        """Every concept's score for every image: the best of its descriptions."""
        if not images:
            return []
        self.used = True
        image_vectors = self.embedder.embed_images(list(images))
        return [{name: max(self.embedder.pair_score(image, text) for text in texts)
                 for name, texts in self._text_vectors.items()} for image in image_vectors]

    def tag(self, images: Sequence[Path]) -> list[list[dict]]:
        """Per image, the concepts at or above their threshold, best first: {concept, libelle, score}."""
        tags = []
        for scores in self.scores(images):
            kept = [{"concept": name, "libelle": self.concepts[name]["libelle_fr"], "score": round(score, 4)}
                    for name, score in scores.items() if score >= self.concepts[name]["seuil"]]
            tags.append(sorted(kept, key=lambda tag: -tag["score"]))
        return tags


def make_concept_tagger(settings: Settings) -> ConceptTagger | None:
    """The tagger, or None when it is switched off, in mode simulé, or the `vision-local` extra is missing."""
    if settings.providers.concepts != "siglip" or settings.fake_mode:
        return None
    if not vision_local_available():
        log.warning("Concepts visuels désactivés : l'extra « vision-local » (torch, transformers) n'est pas "
                    "installé. L'analyse continue avec les seules descriptions du modèle de vision.")
        return None
    return ConceptTagger(settings)
