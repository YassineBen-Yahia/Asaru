"""SigLIP2 image and text embeddings, run locally (optional `vision-local` extra: torch + transformers).

Used by the concept tags of `sound_analysis` (core/concepts.py) and by the benchmark scripts. torch and
transformers are imported when an embedder is created, so importing this module costs nothing. The loaded model is
kept for the life of the process (like the faster-whisper model), so a second analysis does not reload it.
"""

from __future__ import annotations

import math
import threading
from collections.abc import Sequence
from pathlib import Path

DEFAULT_MODEL = "google/siglip2-base-patch16-224"
_MODELS: dict[tuple[str, str], tuple] = {}
_LOCK = threading.Lock()


def vision_local_available() -> bool:
    """True when the optional `vision-local` extra (torch, transformers, Pillow) is installed."""
    import importlib.util

    return all(importlib.util.find_spec(name) for name in ("torch", "transformers", "PIL"))


class SiglipEmbedder:
    def __init__(self, model_id: str = DEFAULT_MODEL, device: str = "auto", batch_size: int = 8):
        import torch

        self.torch = torch
        self.model_id = model_id
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device
        self.model, self.processor = _load(model_id, device)
        self.batch_size = batch_size
        # SigLIP scores a pair as sigmoid(scale * cosine + bias): an absolute, per-pair probability-like score, which
        # is what makes one threshold per concept meaningful (CLIP's softmax would only rank concepts).
        self.logit_scale = self.model.logit_scale.detach().exp().item()
        self.logit_bias = self.model.logit_bias.detach().item()

    def _features(self, output) -> list[list[float]]:
        # transformers 5 may return a model output instead of a bare tensor.
        tensor = output if isinstance(output, self.torch.Tensor) else output.pooler_output
        tensor = self.torch.nn.functional.normalize(tensor.float(), dim=-1)
        return tensor.cpu().tolist()

    def embed_images(self, paths: Sequence[Path]) -> list[list[float]]:
        from PIL import Image

        vectors: list[list[float]] = []
        for start in range(0, len(paths), self.batch_size):
            images = [Image.open(path).convert("RGB") for path in paths[start:start + self.batch_size]]
            inputs = self.processor(images=images, return_tensors="pt").to(self.device)
            if "pixel_values" in inputs and self.device == "cuda":
                inputs["pixel_values"] = inputs["pixel_values"].half()
            with self.torch.no_grad():
                vectors += self._features(self.model.get_image_features(**inputs))
        return vectors

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        # SigLIP2 was trained with texts padded to 64 tokens: shorter padding changes the embeddings.
        inputs = self.processor(text=list(texts), padding="max_length", max_length=64, truncation=True,
                                return_tensors="pt").to(self.device)
        with self.torch.no_grad():
            return self._features(self.model.get_text_features(**inputs))

    def pair_score(self, image: Sequence[float], text: Sequence[float]) -> float:
        cosine = sum(a * b for a, b in zip(image, text))
        return 1 / (1 + math.exp(-(self.logit_scale * cosine + self.logit_bias)))


def _load(model_id: str, device: str):
    with _LOCK:
        if (model_id, device) not in _MODELS:
            import torch
            from transformers import AutoModel, AutoProcessor

            dtype = torch.float16 if device == "cuda" else torch.float32
            model = AutoModel.from_pretrained(model_id, dtype=dtype).to(device).eval()
            _MODELS[(model_id, device)] = (model, AutoProcessor.from_pretrained(model_id))
        return _MODELS[(model_id, device)]
