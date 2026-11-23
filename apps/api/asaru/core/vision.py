"""Vision adapters used to describe prepared video keyframes."""

from __future__ import annotations

import base64
import logging
import re
import threading
from pathlib import Path

from asaru.core import fallback, workers
from asaru.core.cache import DiskCache, hash_inputs
from asaru.core.config import Settings
from asaru.core.llm import groq_key, require_cloud
from asaru.core.parallel import run_parallel

log = logging.getLogger("asaru.vision")

GROQ_MAX_IMAGES = 3  # images per request Groq accepts
# Part of the cache key: changing the prompt (or how answers are split) must not reuse old descriptions.
PROMPT_VERSION = "v2-numerotee"


def describe_prompt(count: int) -> str:
    if count == 1:
        return ("Décris factuellement cette image clé, en français, en une phrase courte, pour repérer des sons "
                "d'ambiance qui pourraient manquer. Réponds par la phrase seule, sans titre ni liste.")
    return (f"Décris factuellement chacune des {count} images clés, en français, pour repérer des sons d'ambiance "
            f"qui pourraient manquer. Réponds par exactement {count} lignes numérotées « 1. », « 2. »…, "
            "une phrase courte par image, dans l'ordre des images, sans titre, sans liste à puces, sans autre texte.")


def image_batches(images: list[Path], size: int) -> list[list[Path]]:
    """Split long-video keyframes into provider-safe requests without reordering them."""
    return [images[index:index + size] for index in range(0, len(images), size)]


# A line that starts the description of image N: « 1. », « 2) », « Image 3 : », « **Image 1** », « ### Image 2 ».
# « Image N » counts only when followed by a separator or alone on its line, so « image1 vue … » stays text.
_MARKER = re.compile(r"^\s*(?:#{1,6}\s*)?(?:image\s*(?:cl[ée]\s*)?(\d+)\s*(?:[:.\-–—)]|$)|(\d+)\s*[.)])\s*(.*)$",
                     re.IGNORECASE)


def _clean(line: str) -> str:
    line = re.sub(r"\*\*|__|`", "", line)
    return line.strip().lstrip("-*•·").strip()


def split_descriptions(raw: str, count: int) -> list[str] | None:
    """One description per image from a model's answer, or None when it cannot be split reliably.

    Reads numbered lines, « Image N » headings (bold, Markdown title) with their bullets joined into one
    description, or exactly `count` plain lines (a preamble ending with « : » is ignored)."""
    text = re.sub(r"```\w*", "", raw or "")
    lines = [_clean(line) for line in text.splitlines()]
    lines = [line for line in lines if line]
    if not lines:
        return None
    if count == 1:
        markers = [_MARKER.match(line) for line in lines]
        body = [m.group(3) if m else line for m, line in zip(markers, lines)]
        body = [part for part in body if part and not part.endswith(":")] or body
        return [" ".join(part for part in body if part).strip()] or None

    groups: dict[int, list[str]] = {}
    current = None
    for line in lines:
        match = _MARKER.match(line)
        number = int(match.group(1) or match.group(2)) if match else None
        if match and number is not None and 1 <= number <= count and number not in groups:
            current = number
            groups[current] = [match.group(3)] if match.group(3) else []
        elif current is not None:
            groups[current].append(line)
    if sorted(groups) == list(range(1, count + 1)) and all(" ".join(groups[n]).strip() for n in groups):
        return [" ".join(part for part in groups[n] if part).strip() for n in range(1, count + 1)]

    plain = [line for line in lines if not line.endswith(":")]
    if len(plain) != count:
        return None
    return [(match.group(3) if (match := _MARKER.match(line)) and match.group(3) else line) for line in plain]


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
        key = hash_inputs(self.provider, self.model, PROMPT_VERSION, *images)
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
            assert self.fallback is not None  # only called when there is one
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
        """One request to this provider for one batch of images: one description per image, in order.

        If the answer cannot be split into one description per image, each image is asked on its own:
        never the whole answer copied onto every image."""
        raw = self._request(images, wait_on_rate_limit)
        descriptions = split_descriptions(raw, len(images))
        if descriptions is not None:
            return descriptions
        if len(images) == 1:  # nothing to split: the answer, cleaned, is the description
            return [" ".join(_clean(line) for line in raw.splitlines() if _clean(line)) or raw.strip()]
        log.warning("Réponse de vision non découpable en %d descriptions : une image par requête.", len(images))
        return [self._ask([image], wait_on_rate_limit)[0] for image in images]

    def _request(self, images: list[Path], wait_on_rate_limit: bool) -> str:
        content: list[dict] = [{"type": "text", "text": describe_prompt(len(images))}]
        for image in images:
            encoded = base64.b64encode(Path(image).read_bytes()).decode("ascii")
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}})
        body = {"model": self.model, "messages": [{"role": "user", "content": content}], "temperature": 0.1}
        response = workers.post(self.settings, self.provider, "vision", "/chat/completions", body, self._headers(),
                                wait_on_rate_limit=wait_on_rate_limit)
        return response.json()["choices"][0]["message"]["content"]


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
