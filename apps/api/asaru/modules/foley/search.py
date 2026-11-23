"""Search of the published library for a Foley query: by meaning (semantic) or, as a fallback, by shared words.

Both return the same candidates, `{"library_id", "score"}` best first, so the Foley proposal and the editor do not
change. The semantic search needs the `vision-local` extra; without it (or with `providers.sound_search: keyword`,
or in mode simulé) the keyword search is used, as before.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from typing import Any

from asaru.core.config import Settings
from asaru.core.schemas import LibrarySound

log = logging.getLogger(__name__)


def keyword_search(query: str, library: dict[str, LibrarySound], k: int = 3) -> list[dict]:
    """Return published-library candidates ordered by overlap with the Foley query."""
    words = set(query.lower().split())
    if not words:
        return []
    scored: list[dict[str, Any]] = []
    for rec in library.values():
        vocab = (
            {tag.lower() for tag in rec.tags}
            | set(rec.titre.lower().split())
            | set((rec.description or "").lower().split())
        )
        overlap = len(words & vocab)
        if overlap:
            scored.append({"library_id": rec.id, "score": round(overlap / len(words), 3)})
    return sorted(scored, key=lambda candidate: (-candidate["score"], candidate["library_id"]))[:k]


def sound_text(rec: LibrarySound) -> str:
    """What the semantic search reads of a sound: everything a person would read to judge it."""
    parts = [rec.titre, ", ".join(rec.tags), rec.description, rec.contexte, rec.lieu, rec.sme_fr]
    return ". ".join(part.strip() for part in parts if part and part.strip())


# Sound vectors by (model, text hash), for the life of the process: a sound is encoded once, not per analysis.
_SOUND_VECTORS: dict[tuple[str, str], list[float]] = {}
_LOCK = threading.Lock()


class SemanticSoundSearch:
    used = False

    def __init__(self, embedder, k: int = 3, min_score: float = 0.835):
        self.embedder = embedder
        self.k = k
        self.min_score = min_score

    def info(self) -> dict:
        return {"role": "recherche_sons", "provider": "local",
                "model": getattr(self.embedder, "model_id", "test"), "cloud": False}

    def _vectors(self, library: dict[str, LibrarySound]) -> dict[str, list[float]]:
        model = getattr(self.embedder, "model_id", "test")
        keys = {sid: (model, hashlib.sha256(sound_text(rec).encode("utf-8")).hexdigest())
                for sid, rec in library.items()}
        with _LOCK:
            missing = [sid for sid, key in keys.items() if key not in _SOUND_VECTORS]
            if missing:
                for sid, vector in zip(missing, self.embedder.passages([sound_text(library[s]) for s in missing])):
                    _SOUND_VECTORS[keys[sid]] = vector
            return {sid: _SOUND_VECTORS[key] for sid, key in keys.items()}

    def search(self, query: str, library: dict[str, LibrarySound]) -> list[dict]:
        if not query.strip() or not library:
            return []
        self.used = True
        vectors = self._vectors(library)
        (q,) = self.embedder.queries([query])
        scored = [{"library_id": sid, "score": round(sum(a * b for a, b in zip(q, vec)), 3)}
                  for sid, vec in vectors.items()]
        kept = [c for c in scored if c["score"] >= self.min_score]
        return sorted(kept, key=lambda candidate: (-candidate["score"], candidate["library_id"]))[: self.k]


def make_sound_search(settings: Settings) -> SemanticSoundSearch | None:
    """The semantic search, or None (then Foley uses `keyword_search`): off, mode simulé, or extra missing."""
    if settings.providers.sound_search != "semantic" or settings.fake_mode:
        return None
    from asaru.core.siglip import vision_local_available

    if not vision_local_available():
        log.warning("Recherche sémantique des sons désactivée : l'extra « vision-local » n'est pas installé. "
                    "Les sons sont cherchés par mots communs.")
        return None
    from asaru.core.text_embed import TextEmbedder

    cfg = settings.sound_search
    embedder = TextEmbedder(settings.model_name("text_embedding", "search"), device=cfg.device)
    return SemanticSoundSearch(embedder, k=cfg.k, min_score=cfg.min_score)
