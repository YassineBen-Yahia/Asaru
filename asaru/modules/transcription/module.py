"""transcription: ASR adapter on the prepared WAV; low-confidence segments -> `langue` points."""

from __future__ import annotations

import math

from asaru.core import media
from asaru.core.schemas import Point, PointType, TranscriptSegment
from asaru.modules.base import Context

RISK = ("Transcription incertaine : la réplique en darija risque d'être mal transcrite, "
        "donc mal traduite pour le public étranger.")


def confidence(seg: TranscriptSegment) -> float:
    if seg.avg_logprob is None:
        return 1.0
    return round(min(1.0, math.exp(seg.avg_logprob)), 3)


class TranscriptionModule:
    name = "transcription"
    requires = ["prepare"]

    def run(self, ctx: Context) -> list[Point]:
        cfg = ctx.settings.asr
        max_bytes = int(cfg.chunk_max_mb * 1024 * 1024)
        chunks = media.split_audio(ctx.paths.audio, ctx.paths.work / "chunks", max_bytes)
        if len(chunks) > 1:
            ctx.logger.info("Audio découpé en %d morceaux (> %s Mo).", len(chunks), cfg.chunk_max_mb)

        segments: list[TranscriptSegment] = []
        for chunk, offset in chunks:
            for raw in ctx.asr.transcribe(chunk, cfg.language):
                text = raw["text"].strip()
                if not text:
                    continue
                seg = TranscriptSegment(
                    id=len(segments) + 1,
                    start=round(raw["start"] + offset, 3),
                    end=round(min(raw["end"] + offset, ctx.duration or 1e9), 3),
                    text=text,
                    avg_logprob=raw.get("avg_logprob"),
                    no_speech_prob=raw.get("no_speech_prob"),
                )
                seg.low_confidence = (
                    (seg.avg_logprob is not None and seg.avg_logprob < cfg.low_confidence_avg_logprob)
                    or (seg.no_speech_prob is not None
                        and seg.no_speech_prob > cfg.low_confidence_no_speech_prob)
                )
                segments.append(seg)

        ctx.publish(self.name, {
            "provider": ctx.asr.provider,
            "model": ctx.asr.model,
            "language": cfg.language,
            "segments": [s.model_dump() for s in segments],
        }, filename="transcript.json")

        return [
            ctx.make_point(
                PointType.langue, s.start, s.end, RISK,
                {"darija": s.text, "fr": "", "confidence": confidence(s)},
                source_module=self.name,
            )
            for s in segments if s.low_confidence
        ]
