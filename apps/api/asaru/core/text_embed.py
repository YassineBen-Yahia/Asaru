"""Multilingual text embeddings for the semantic search of library sounds (optional `vision-local` extra).

The model (`models.text_embedding.search` in settings.yaml, a multilingual E5) turns a Foley query and each sound's
text (title, tags, description, context, SME) into vectors; closeness of meaning replaces the exact-word overlap of
`keyword_search`, so « marché animé » finds a sound tagged « souk », in French, English or Arabic. Runs on the
processor; the loaded model is kept for the life of the process.
"""

from __future__ import annotations

import threading
from collections.abc import Sequence

_MODELS: dict[tuple[str, str], tuple] = {}
_LOCK = threading.Lock()


class TextEmbedder:
    """E5 convention: a search text is prefixed « query: », an indexed text « passage: »."""

    def __init__(self, model_id: str, device: str = "cpu", batch_size: int = 32):
        import torch

        self.torch = torch
        self.model_id = model_id
        self.device = device
        self.batch_size = batch_size
        with _LOCK:
            if (model_id, device) not in _MODELS:
                from transformers import AutoModel, AutoTokenizer

                _MODELS[(model_id, device)] = (AutoTokenizer.from_pretrained(model_id),
                                               AutoModel.from_pretrained(model_id).to(device).eval())
            self.tokenizer, self.model = _MODELS[(model_id, device)]

    def _embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = self.tokenizer(list(texts[start:start + self.batch_size]), padding=True, truncation=True,
                                   max_length=256, return_tensors="pt").to(self.device)
            with self.torch.no_grad():
                hidden = self.model(**batch).last_hidden_state
            mask = batch["attention_mask"].unsqueeze(-1).float()
            pooled = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1e-9)
            vectors += self.torch.nn.functional.normalize(pooled, dim=-1).cpu().tolist()
        return vectors

    def queries(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed([f"query: {text}" for text in texts])

    def passages(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed([f"passage: {text}" for text in texts])
