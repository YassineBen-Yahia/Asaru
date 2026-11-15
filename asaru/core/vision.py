"""Vision adapter: STUB for this deliverable (keyframe description will feed sound analysis)."""

from __future__ import annotations

from pathlib import Path

from asaru.core.config import Settings


class VisionClient:
    def __init__(self, settings: Settings):
        self.provider = settings.providers.vision
        self.model = settings.model_name(self.provider, "vision")

    def info(self) -> dict:
        return {"role": "vision", "provider": self.provider, "model": self.model,
                "cloud": self.provider == "groq"}

    def describe(self, image: Path) -> str:
        raise NotImplementedError(
            "Adaptateur vision non implémenté dans ce livrable (prévu : description des images clés "
            "pour l'analyse sonore, notebook 03_vision_sons)."
        )
