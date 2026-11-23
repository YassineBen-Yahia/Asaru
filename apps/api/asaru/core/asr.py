"""ASR adapters. Groq Whisper is the real one; faster_whisper / vosk_linto are stubs."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any

import httpx

from asaru.core.cache import DiskCache, hash_inputs
from asaru.core.config import Settings
from asaru.core.gpu import requested_device, resolve_asr_runtime
from asaru.core.http import request_with_retry
from asaru.core.llm import groq_key, require_cloud

log = logging.getLogger("asaru.asr")

# Modèles faster-whisper déjà chargés, par (classe, modèle, appareil, type de calcul).
_WHISPER_MODELS: dict[tuple, Any] = {}
_WHISPER_LOCK = threading.Lock()


class ASRClient:
    provider = "base"
    cloud = False

    def __init__(self, settings: Settings, cache: DiskCache | None = None):
        self.settings = settings
        self.cache = cache or DiskCache(None)
        self.model = settings.model_name(self.provider, "asr")
        self.used = False

    def info(self) -> dict:
        return {"role": "asr", "provider": self.provider, "model": self.model, "cloud": self.cloud}

    def transcribe(self, wav: Path, language: str) -> list[dict]:
        """Return segments: [{start, end, text, avg_logprob?, no_speech_prob?}] (seconds)."""
        raise NotImplementedError


class GroqWhisper(ASRClient):
    provider = "groq"
    cloud = True

    def __init__(self, settings: Settings, cache: DiskCache | None = None):
        require_cloud(settings, self.provider)
        super().__init__(settings, cache)
        self._key = groq_key()

    def transcribe(self, wav: Path, language: str) -> list[dict]:
        self.used = True
        key = hash_inputs(self.provider, self.model, language, Path(wav))
        cached = self.cache.get(key, "asr")
        if cached is not None:
            return cached
        url = self.settings.endpoints["groq"].rstrip("/") + "/audio/transcriptions"
        data = {
            "model": self.model,
            "response_format": "verbose_json",
            "language": language,
            "temperature": "0",
            "timestamp_granularities[]": "segment",
        }
        audio = Path(wav).read_bytes()
        http = self.settings.http
        with httpx.Client(timeout=http.timeout_s) as client:
            resp = request_with_retry(
                lambda: client.post(
                    url,
                    headers={"Authorization": f"Bearer {self._key}"},
                    data=data,
                    files={"file": (Path(wav).name, audio, "audio/wav")},
                ),
                max_retries=http.max_retries,
                backoff_base_s=http.backoff_base_s,
            )
        payload = resp.json()
        segments = [
            {
                "start": float(s["start"]),
                "end": float(s["end"]),
                "text": s.get("text", "").strip(),
                "avg_logprob": s.get("avg_logprob"),
                "no_speech_prob": s.get("no_speech_prob"),
            }
            for s in payload.get("segments", [])
        ]
        if not segments and payload.get("text"):
            log.warning("Pas de segments horodatés dans la réponse ; texte brut ignoré.")
        self.cache.set(key, "asr", segments)
        return segments


class FasterWhisperASR(ASRClient):
    provider = "faster_whisper"

    def transcribe(self, wav: Path, language: str) -> list[dict]:
        self.used = True
        key = hash_inputs(self.provider, self.model, language, Path(wav))
        cached = self.cache.get(key, "asr")
        if cached is not None:
            return cached
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                "faster-whisper n'est pas installé. Exécutez `pip install -e '.[local-asr]'` dans apps/api."
            ) from exc
        options = self.settings.models[self.provider]
        device, compute_type = resolve_asr_runtime(options)
        log.info("Transcription locale sur %s (%s).", "la carte NVIDIA" if device == "cuda" else "le processeur",
                 compute_type)
        try:
            result = self._run(WhisperModel, wav, language, device, compute_type)
        except RuntimeError as exc:
            # En « auto », une carte qui échoue (mémoire insuffisante, bibliothèque cassée) ne bloque pas l'analyse.
            if device != "cuda" or requested_device(options) != "auto":
                raise
            log.warning("La carte NVIDIA n'a pas pu servir (%s) : reprise sur le processeur (int8).", exc)
            result = self._run(WhisperModel, wav, language, "cpu", "int8")
        self.cache.set(key, "asr", result)
        return result

    def _run(self, whisper_model, wav: Path, language: str, device: str, compute_type: str) -> list[dict]:
        key = (whisper_model, self.model, device, compute_type)
        with _WHISPER_LOCK:
            # Charger le modèle prend ~20 s : il est gardé pour les appels suivants du même processus.
            model = _WHISPER_MODELS.get(key)
            if model is None:
                model = _WHISPER_MODELS[key] = whisper_model(self.model, device=device, compute_type=compute_type)
        try:
            segments, _ = model.transcribe(str(wav), language=language, task="transcribe", beam_size=5)
            # `segments` est paresseux : c'est ici, pas dans `transcribe`, que les erreurs CUDA remontent.
            return self._segments(segments)
        except RuntimeError:
            with _WHISPER_LOCK:  # un modèle qui vient d'échouer n'est pas réutilisé
                _WHISPER_MODELS.pop(key, None)
            raise

    @staticmethod
    def _segments(segments) -> list[dict]:
        return [
            {
                "start": float(segment.start),
                "end": float(segment.end),
                "text": segment.text.strip(),
                "avg_logprob": getattr(segment, "avg_logprob", None),
                "no_speech_prob": getattr(segment, "no_speech_prob", None),
            }
            for segment in segments
        ]


class VoskLintoASR(ASRClient):
    provider = "vosk_linto"

    def transcribe(self, wav: Path, language: str) -> list[dict]:
        raise NotImplementedError(
            "vosk_linto (modèle darija LINTO) non installé dans ce livrable. "
            "Utilisez providers.asr: groq."
        )


def make_asr(settings: Settings, cache: DiskCache | None = None) -> ASRClient:
    name = settings.providers.asr
    if name == "groq":
        return GroqWhisper(settings, cache)
    if name == "faster_whisper":
        return FasterWhisperASR(settings, cache)
    if name == "vosk_linto":
        return VoskLintoASR(settings, cache)
    if name == "fake":
        from asaru.modules.fakes import FakeASR

        return FakeASR(settings, cache)
    raise ValueError(f"Fournisseur ASR inconnu : {name}")
