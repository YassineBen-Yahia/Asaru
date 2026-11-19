"""Deterministic keyword search used to ground Foley proposals in real library sounds."""

from __future__ import annotations

from asaru.core.schemas import LibrarySound


def keyword_search(query: str, library: dict[str, LibrarySound], k: int = 3) -> list[dict]:
    """Return published-library candidates ordered by overlap with the Foley query."""
    words = set(query.lower().split())
    if not words:
        return []
    scored = []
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
