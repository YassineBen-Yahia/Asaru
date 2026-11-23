"""SigLIP2 image/text embeddings, run locally (vision-local extra). Evaluation only: no pipeline module uses it yet.

torch and transformers are imported when an embedder is created, so importing this module costs nothing.
Embeddings are cached in a JSON file (git-ignored `.cache/`), keyed by model and file content hash, so re-running the
benchmark (other thresholds, other prompts) only re-embeds what changed.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence
from pathlib import Path

DEFAULT_MODEL = "google/siglip2-base-patch16-224"


def file_hash(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class SiglipEmbedder:
    def __init__(self, model_id: str = DEFAULT_MODEL, device: str = "auto", batch_size: int = 8):
        import torch
        from transformers import AutoModel, AutoProcessor

        self.torch = torch
        self.model_id = model_id
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device
        dtype = torch.float16 if device == "cuda" else torch.float32
        self.model = AutoModel.from_pretrained(model_id, dtype=dtype).to(device).eval()
        self.processor = AutoProcessor.from_pretrained(model_id)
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
