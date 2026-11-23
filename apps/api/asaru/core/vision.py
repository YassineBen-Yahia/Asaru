"""Vision adapters used to describe prepared video keyframes."""

from __future__ import annotations

import base64
import threading
from pathlib import Path

from asaru.core import fallback, workers
from asaru.core.cache import DiskCache, hash_inputs
from asaru.core.config import Settings
from asaru.core.llm import groq_key, require_cloud
from asaru.core.parallel import run_parallel

GROQ_MAX_IMAGES = 3  # images per request Groq accepts


def image_batches(images: list[Path], size: int) -> list[list[Path]]:
    """Split long-video keyframes into provider-safe requests without reordering them."""
    return [images[index:index + size] for index in range(0, len(images), size)]


class VisionClient:
    provider = "base"
    cloud = False
    parallelism = 1

    def __init__(self, settings: Settings, cache: DiskCache | None = None):
        self.settings = settings
        self.cache = cache or DiskCache(None)
        self.model = settings.model_name(self.provider, "vision")
        self.used = False
        # Batches sent at once: the machines' slots (`distributed.workers`), 1 for one endpoint.
        self.parallelism = settings.parallelism(self.provider, "vision")
        # The local model that answers when this provider says « wait » (core/fallback.py), set by make_vision.
        self.fallback: VisionClient | None = None
        self._local_batches = 0  # batches the fallback answered: not cached as this provider's answers
        self._count_lock = threading.Lock()

    def batch_size(self) -> int:
        """Images per request: `distributed.vision_batch_size` (0 = all at once), never more than Groq takes."""
        size = self.settings.distributed.vision_batch_size
        if self.provider == "groq":
            return min(size, GROQ_MAX_IMAGES) if size else GROQ_MAX_IMAGES
        return size

    def info(self) -> dict:
        return {"role": "vision", "provider": self.provider, "model": self.model, "cloud": self.cloud}

    def _headers(self) -> dict:
        return {}

    def describe(self, images: list[Path]) -> list[str]:
        self.used = True
        key = hash_inputs(self.provider, self.model, *images)
        cached = self.cache.get(key, "vision")
        if cached is not None:
            return cached
        size = self.batch_size()
        if size and len(images) > size:
            # Batches are independent: with several machines they are described at the same time.
            local_before = self._local_batches
            described = run_parallel(self.describe, image_batches(images, size), self.parallelism)
            descriptions = [description for batch in described for description in batch]
            if self._local_batches == local_before:
                self.cache.set(key, "vision", descriptions)
            return descriptions

        def ask_fallback() -> list[str]:
            answer = self.fallback.describe(images)
            with self._count_lock:
                self._local_batches += 1
            return answer

        local_before = self._local_batches
        descriptions = fallback.call(self, self.fallback, lambda wait: self._ask(images, wait), ask_fallback)
        if self._local_batches == local_before:
            self.cache.set(key, "vision", descriptions)
        return descriptions

    def _ask(self, images: list[Path], wait_on_rate_limit: bool = True) -> list[str]:
        """One request to this provider for one batch of images."""
        content: list[dict] = [{"type": "text", "text": (
            "Décris factuellement chaque image clé, en français, pour repérer des sons d'ambiance "
            "qui pourraient manquer. Une phrase courte par image, dans le même ordre."
        )}]
        for image in images:
            encoded = base64.b64encode(Path(image).read_bytes()).decode("ascii")
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}})
        body = {"model": self.model, "messages": [{"role": "user", "content": content}], "temperature": 0.1}
        response = workers.post(self.settings, self.provider, "vision", "/chat/completions", body, self._headers(),
                                wait_on_rate_limit=wait_on_rate_limit)
        raw = response.json()["choices"][0]["message"]["content"]
        descriptions = [line.strip(" -•\t") for line in raw.splitlines() if line.strip()]
        if len(descriptions) != len(images):
            descriptions = [raw.strip()] * len(images)
        return descriptions


class GroqVision(VisionClient):
    provider = "groq"
    cloud = True

    def __init__(self, settings: Settings, cache: DiskCache | None = None):
        require_cloud(settings, self.provider)
        super().__init__(settings, cache)
        self._key = groq_key()

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._key}"}


class OllamaVision(VisionClient):
    provider = "ollama"


def make_vision(settings: Settings, cache: DiskCache | None = None) -> VisionClient:
    if settings.fake_mode:
        from asaru.modules.fakes import FakeVision
        return FakeVision(settings, cache)
    if settings.providers.vision == "groq":
        client = GroqVision(settings, cache)
        if settings.fallback.provider == "ollama":
            client.fallback = OllamaVision(settings, cache)
        return client
    if settings.providers.vision == "ollama":
        return OllamaVision(settings, cache)
    raise ValueError(f"Fournisseur vision inconnu : {settings.providers.vision}")
