"""Vision adapters used to describe prepared video keyframes."""

from __future__ import annotations

import base64
from pathlib import Path

import httpx

from asaru.core.cache import DiskCache, hash_inputs
from asaru.core.config import Settings
from asaru.core.http import request_with_retry
from asaru.core.llm import groq_key, require_cloud


def image_batches(images: list[Path], size: int) -> list[list[Path]]:
    """Split long-video keyframes into provider-safe requests without reordering them."""
    return [images[index:index + size] for index in range(0, len(images), size)]


class VisionClient:
    provider = "base"
    cloud = False

    def __init__(self, settings: Settings, cache: DiskCache | None = None):
        self.settings = settings
        self.cache = cache or DiskCache(None)
        self.model = settings.model_name(self.provider, "vision")
        self.used = False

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
        if self.provider == "groq" and len(images) > 3:
            descriptions = [description for batch in image_batches(images, 3) for description in self.describe(batch)]
            self.cache.set(key, "vision", descriptions)
            return descriptions
        content: list[dict] = [{"type": "text", "text": (
            "Décris factuellement chaque image clé, en français, pour repérer des sons d'ambiance "
            "qui pourraient manquer. Une phrase courte par image, dans le même ordre."
        )}]
        for image in images:
            encoded = base64.b64encode(Path(image).read_bytes()).decode("ascii")
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}})
        url = self.settings.endpoints[self.provider].rstrip("/") + "/chat/completions"
        body = {"model": self.model, "messages": [{"role": "user", "content": content}], "temperature": 0.1}
        http = self.settings.http
        with httpx.Client(timeout=http.timeout_s) as client:
            response = request_with_retry(lambda: client.post(url, json=body, headers=self._headers()),
                                          max_retries=http.max_retries, backoff_base_s=http.backoff_base_s)
        raw = response.json()["choices"][0]["message"]["content"]
        descriptions = [line.strip(" -•\t") for line in raw.splitlines() if line.strip()]
        if len(descriptions) != len(images):
            descriptions = [raw.strip()] * len(images)
        self.cache.set(key, "vision", descriptions)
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
        return GroqVision(settings, cache)
    if settings.providers.vision == "ollama":
        return OllamaVision(settings, cache)
    raise ValueError(f"Fournisseur vision inconnu : {settings.providers.vision}")
