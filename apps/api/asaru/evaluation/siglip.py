"""Embedding cache of the SigLIP2 benchmark scripts (the embedder itself is asaru.core.siglip).

Embeddings are cached in a JSON file (git-ignored `.cache/`), keyed by model and file content hash, so re-running the
benchmark (other thresholds, other prompts) only re-embeds what changed.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

from asaru.core.siglip import DEFAULT_MODEL, SiglipEmbedder  # noqa: F401  (re-exported for the scripts)


def file_hash(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class EmbeddingCache:
    """{(model, sha256) -> vector} in one JSON file (a few hundred 768-d vectors: a few MB)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.data: dict[str, list[float]] = (
            json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        )

    def images(self, embedder: SiglipEmbedder, paths: Sequence[Path]) -> list[list[float]]:
        keys = [f"{embedder.model_id}:{file_hash(path)}" for path in paths]
        missing = [(key, path) for key, path in zip(keys, paths) if key not in self.data]
        if missing:
            print(f"Encodage de {len(missing)} image(s) avec {embedder.model_id} ({embedder.device})…", flush=True)
            for (key, _), vector in zip(missing, embedder.embed_images([path for _, path in missing])):
                self.data[key] = [round(value, 6) for value in vector]
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data), encoding="utf-8")
        return [self.data[key] for key in keys]
