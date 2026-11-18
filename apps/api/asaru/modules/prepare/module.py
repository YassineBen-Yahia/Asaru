"""prepare: mono 16 kHz WAV + keyframes (real, ffmpeg)."""

from __future__ import annotations

from asaru.core import media
from asaru.core.schemas import Point
from asaru.modules.base import Context


class PrepareModule:
    name = "prepare"
    requires: list[str] = []

    def run(self, ctx: Context) -> list[Point]:
        p, cfg = ctx.paths, ctx.settings.prepare
        has_audio = media.has_audio(p.video)
        if has_audio:
            media.extract_audio(p.video, p.audio, cfg.sample_rate)
        else:
            ctx.logger.warning("La vidéo n'a pas de piste audio : création d'un WAV silencieux.")
            media.ffmpeg("-f", "lavfi", "-i", f"anullsrc=r={cfg.sample_rate}:cl=mono",
                         "-t", f"{ctx.duration:.3f}", "-c:a", "pcm_s16le", str(p.audio))
        selected = media.extract_analysis_keyframes(
            p.video, p.keyframes, cfg.keyframe_interval_s, cfg.scene_change_threshold,
        )
        ctx.publish(self.name, {
            "audio": str(p.audio),
            "has_audio": has_audio,
            "keyframes": [frame.name for frame, _ in selected],
            "keyframe_times_s": [timestamp for _, timestamp in selected],
            "duration_s": ctx.duration,
        })
        return []
