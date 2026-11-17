"""transcription: ASR adapter on the prepared WAV. Produces the transcript, never points:
the language is handled globally by the subtitles, which the user reviews line by line."""

from __future__ import annotations

from asaru.core import media
from asaru.core.schemas import Point, TranscriptSegment
from asaru.modules.base import Context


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
        return []
