"""Local audio-event recognition used to verify visual foley hypotheses."""

from __future__ import annotations

from pathlib import Path

from asaru.core.config import Settings


class AudioRecognizer:
    provider = "base"
    cloud = False

    def __init__(self, settings: Settings):
        self.settings = settings
        self.model = settings.model_name(self.provider, "audio")
        self.used = False

    def info(self) -> dict:
        return {"role": "audio", "provider": self.provider, "model": self.model, "cloud": self.cloud}

    def analyze(self, wav: Path, windows: list[dict]) -> list[list[dict]]:
        raise NotImplementedError


class AudioSetRecognizer(AudioRecognizer):
    """AudioSet classifier over bounded WAV windows; model weights stay local."""

    provider = "ast"

    def __init__(self, settings: Settings):
        super().__init__(settings)
        options = settings.models[self.provider]
        try:
            from transformers import pipeline
        except ImportError as exc:
            raise RuntimeError(
                "Installez l'audio local avec `pip install -e '.[audio-recognition]'` dans apps/api."
            ) from exc
        device = 0 if options.get("device", "cpu") == "cuda" else -1
        self._classify = pipeline("audio-classification", model=self.model, device=device)

    def analyze(self, wav: Path, windows: list[dict]) -> list[list[dict]]:
        try:
            import soundfile as sf
        except ImportError as exc:
            raise RuntimeError(
                "Installez l'audio local avec `pip install -e '.[audio-recognition]'` dans apps/api."
            ) from exc
        self.used = True
        samples, rate = sf.read(str(wav), dtype="float32")
        if getattr(samples, "ndim", 1) > 1:
            samples = samples.mean(axis=1)
        results = []
        for window in windows:
            start = max(0, int(float(window["start"]) * rate))
            end = min(len(samples), int(float(window["end"]) * rate))
            if end <= start:
                results.append([])
                continue
            labels = self._classify(
                {"array": samples[start:end], "sampling_rate": rate}, top_k=self.settings.audio.top_k
            )
            results.append([{"label": item["label"], "score": round(float(item["score"]), 4)} for item in labels])
        return results


def make_audio(settings: Settings) -> AudioRecognizer:
    if settings.fake_mode:
        from asaru.modules.fakes import FakeAudio
        return FakeAudio(settings)
    if settings.providers.audio == "ast":
        return AudioSetRecognizer(settings)
    raise ValueError(f"Fournisseur audio inconnu : {settings.providers.audio}")
