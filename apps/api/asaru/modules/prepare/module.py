"""prepare: mono 16 kHz WAV + keyframes (real, ffmpeg)."""

from __future__ import annotations

import logging
from pathlib import Path

from asaru.core import media
from asaru.core.schemas import Point
from asaru.modules.base import Context


def prepare_audio(video: Path, audio: Path, sample_rate: int, duration: float, logger: logging.Logger) -> bool:
    """Mono WAV of the film's sound (silent when it has none): the waveform and the analyses read it.
    Returns whether the video has an audio track. Also used at import, when no analysis was asked for."""
    has_audio = media.has_audio(video)
    if has_audio:
        media.extract_audio(video, audio, sample_rate)
    else:
        logger.warning("La vidéo n'a pas de piste audio : création d'un WAV silencieux.")
        media.ffmpeg("-f", "lavfi", "-i", f"anullsrc=r={sample_rate}:cl=mono",
                     "-t", f"{duration:.3f}", "-c:a", "pcm_s16le", str(audio))
    return has_audio


class PrepareModule:
    name = "prepare"
    requires: list[str] = []

    def run(self, ctx: Context) -> list[Point]:
        p, cfg = ctx.paths, ctx.settings.prepare
        has_audio = prepare_audio(p.video, p.audio, cfg.sample_rate, ctx.duration, ctx.logger)
        selected = media.extract_analysis_keyframes(
            p.video, p.keyframes, cfg.keyframe_interval_s, cfg.scene_change_threshold, cfg.keyframe_max_px,
        )
        ctx.publish(self.name, {
            "audio": str(p.audio),
            "has_audio": has_audio,
            "keyframes": [frame.name for frame, _ in selected],
            "keyframe_times_s": [timestamp for _, timestamp in selected],
            "duration_s": ctx.duration,
        })
        return []
