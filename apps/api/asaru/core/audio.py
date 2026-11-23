"""Local audio-event recognition used to verify visual foley hypotheses."""

from __future__ import annotations

import csv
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
        results: list[list[dict]] = []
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


class YAMNetRecognizer(AudioRecognizer):
    """Lightweight local AudioSet classifier using a local YAMNet ONNX export."""

    provider = "yamnet"
    sample_rate = 16_000

    def __init__(self, settings: Settings):
        super().__init__(settings)
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise RuntimeError(
                "Installez YAMNet avec `uv sync --extra yamnet` dans apps/api."
            ) from exc
        self._model_path = settings.resolve(Path(self.model))
        if not self._model_path.is_file():
            raise RuntimeError(
                f"Poids YAMNet introuvables : {self._model_path}. Téléchargez-les avec "
                "les instructions « Reconnaissance audio » du README."
            )
        self._labels = self._read_labels(self._model_path.with_name("yamnet_class_map.csv"))
        self._session = ort.InferenceSession(str(self._model_path), providers=["CPUExecutionProvider"])

    @staticmethod
    def _read_labels(path: Path) -> list[str]:
        with path.open(encoding="utf-8", newline="") as source:
            return [row["display_name"] for row in csv.DictReader(source)]

    def _resample(self, samples, rate: int):
        import numpy as np

        if rate == self.sample_rate:
            return np.asarray(samples, dtype=np.float32)
        count = max(1, round(len(samples) * self.sample_rate / rate))
        source_x = np.arange(len(samples), dtype=np.float32)
        target_x = np.linspace(0, max(0, len(samples) - 1), count, dtype=np.float32)
        return np.interp(target_x, source_x, samples).astype(np.float32)

    def analyze(self, wav: Path, windows: list[dict]) -> list[list[dict]]:
        try:
            import numpy as np
            import soundfile as sf
        except ImportError as exc:
            raise RuntimeError("Installez YAMNet avec `uv sync --extra yamnet` dans apps/api.") from exc
        self.used = True
        samples, rate = sf.read(str(wav), dtype="float32")
        if getattr(samples, "ndim", 1) > 1:
            samples = samples.mean(axis=1)
        results: list[list[dict]] = []
        for window in windows:
            start = max(0, int(float(window["start"]) * rate))
            end = min(len(samples), int(float(window["end"]) * rate))
            if end <= start:
                results.append([])
                continue
            waveform = self._resample(samples[start:end], rate)
            scores = self._session.run(None, {"waveform": waveform})[0]
            averages = scores.mean(axis=0)
            ranked = np.argsort(averages)[::-1][:self.settings.audio.top_k]
            results.append([
                {"label": self._labels[index], "score": round(float(averages[index]), 4)}
                for index in ranked
            ])
        return results


def make_audio(settings: Settings) -> AudioRecognizer:
    if settings.fake_mode:
        from asaru.modules.fakes import FakeAudio
        return FakeAudio(settings)
    if settings.providers.audio == "ast":
        return AudioSetRecognizer(settings)
    if settings.providers.audio == "yamnet":
        return YAMNetRecognizer(settings)
    raise ValueError(f"Fournisseur audio inconnu : {settings.providers.audio}")
