"""transcription: ASR adapter on the prepared WAV. Produces the transcript, never points:
the language is handled globally by the subtitles, which the user reviews line by line."""

from __future__ import annotations

from asaru.core import media
from asaru.core.schemas import Point, TranscriptSegment
from asaru.modules.base import Context


def segment_confidence(raw: dict, cfg) -> str:
    """Classify a Whisper segment from its native scores without fabricating a probability."""
    logprob = raw.get("avg_logprob")
    no_speech = raw.get("no_speech_prob")
    if ((logprob is not None and logprob < cfg.discard_avg_logprob)
            or (no_speech is not None and no_speech > cfg.discard_no_speech_prob)):
        return "low"
    # A provider without native segment scores cannot substantiate a high-confidence claim.
    if (logprob is None or no_speech is None
            or logprob < cfg.review_avg_logprob
            or no_speech > cfg.review_no_speech_prob):
        return "medium"
    return "high"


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
        omitted_low_confidence: list[dict[str, float]] = []
        for chunk, offset in chunks:
            for raw in ctx.asr.transcribe(chunk, cfg.language):
                text = raw["text"].strip()
                if not text:
                    continue
                confidence = segment_confidence(raw, cfg)
                start = round(raw["start"] + offset, 3)
                end = round(min(raw["end"] + offset, ctx.duration or 1e9), 3)
                if confidence == "low":
                    # Keep only the gap timing for diagnostics: uncertain text must never feed other modules.
                    omitted_low_confidence.append({"start": start, "end": end})
                    continue
                seg = TranscriptSegment(
                    id=len(segments) + 1,
                    start=start,
                    end=end,
                    text=text,
                    avg_logprob=raw.get("avg_logprob"),
                    no_speech_prob=raw.get("no_speech_prob"),
                    confidence=confidence,
                )
                seg.low_confidence = confidence == "medium"  # Legacy field retained in the transcript API.
                segments.append(seg)

        ctx.publish(self.name, {
            "provider": ctx.asr.provider,
            "model": ctx.asr.model,
            "language": cfg.language,
            "segments": [s.model_dump() for s in segments],
            "omitted_low_confidence": omitted_low_confidence,
        }, filename="transcript.json")
        return []
