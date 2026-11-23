"""subtitles: LLM correction + segmentation into subtitle lines + French translation."""

from __future__ import annotations

import textwrap
from typing import Any, cast

from pydantic import BaseModel

from asaru.core.config import Settings, SubtitlesCfg
from asaru.core.parallel import run_parallel
from asaru.core.schemas import Point, SubtitleLine
from asaru.modules.base import Context
from asaru.modules.culture.glossary import find_in_text, load_glossary
from asaru.modules.translation.prompts import SYSTEM


class LLMLine(BaseModel):
    segment_id: int
    start: float
    end: float
    darija: str
    fr: str


class SubtitlesResult(BaseModel):
    lines: list[LLMLine]


def glossary_hints(segments: list[dict], ctx: Context | object) -> dict[int, list[dict]]:
    """Pass concise, matched cultural meanings to translation without exposing full editorial notes."""
    settings = cast(Settings, getattr(ctx, "settings", ctx))
    entries = load_glossary(settings.resolve(settings.paths.glossary))
    hints: dict[int, list[dict]] = {}
    for segment in segments:
        matches = find_in_text(segment["text"], entries, settings.culture.fuzzy_threshold)
        if matches:
            hints[int(segment["id"])] = [
                {"id": match.entry.id, "forme": match.form, "type": match.entry.type,
                 "sens_fr": match.entry.note_courte}
                for match in matches
            ]
    return hints


def wrap_fr(text: str, max_chars: int) -> list[str]:
    flat = " ".join(text.replace("\\n", " ").split())
    return textwrap.wrap(flat, width=max_chars, break_long_words=False) or [""]


def normalize_lines(
    raw: list[LLMLine], cfg: SubtitlesCfg, duration: float, confidence_by_segment: dict[int, str] | None = None,
) -> list[SubtitleLine]:
    """Enforce max 2×42 characters, 1–6 s on screen and no overlap (deterministic)."""
    pieces: list[dict] = []
    for line in sorted(raw, key=lambda x: x.start):
        start = max(0.0, line.start)
        end = min(line.end, duration) if duration else line.end
        if end <= start:
            continue
        wrapped = wrap_fr(line.fr, cfg.max_chars_per_line)
        groups = [wrapped[i:i + cfg.max_lines] for i in range(0, len(wrapped), cfg.max_lines)]
        total_chars = sum(len(" ".join(g)) for g in groups) or 1
        t = start
        for g in groups:  # too long for one cue: split time proportionally to text length
            share = (end - start) * len(" ".join(g)) / total_chars
            pieces.append({"start": t, "end": t + share, "darija": line.darija,
                           "fr": "\n".join(g), "segment_id": line.segment_id,
                           "verification_required": (confidence_by_segment or {}).get(line.segment_id) == "medium"})
            t += share

    out: list[SubtitleLine] = []
    for i, p in enumerate(pieces):
        next_start = pieces[i + 1]["start"] if i + 1 < len(pieces) else (duration or p["end"] + 10)
        end = min(p["end"], p["start"] + cfg.max_duration_s)
        if end - p["start"] < cfg.min_duration_s:
            end = min(p["start"] + cfg.min_duration_s, next_start)
        end = min(end, next_start)
        out.append(SubtitleLine(index=len(out) + 1, start=round(p["start"], 3), end=round(end, 3),
                                darija=p["darija"], fr=p["fr"], segment_id=p["segment_id"],
                                verification_required=p["verification_required"]))
    return out


class SubtitlesModule:
    name = "subtitles"
    requires = ["transcription"]

    def run(self, ctx: Context) -> list[Point]:
        cfg = ctx.settings.subtitles
        segments = ctx.outputs["transcription"]["segments"]
        confidence_by_segment = {int(segment["id"]): segment.get("confidence", "medium") for segment in segments}
        system = SYSTEM.format(min_d=cfg.min_duration_s, max_d=cfg.max_duration_s,
                               max_lines=cfg.max_lines, max_chars=cfg.max_chars_per_line)
        hints = glossary_hints(segments, ctx)
        llm: Any = ctx.llm if segments else None  # created once here (not by each parallel call), only if needed

        def translate(batch: list[dict]) -> list[LLMLine]:
            payload = {"segments": [
                {**{k: s[k] for k in ("id", "start", "end", "text")}, "glossaire": hints.get(s["id"], [])}
                for s in batch
            ]}
            return llm.complete_json("subtitles", system, payload, SubtitlesResult).lines

        # Batches are independent: with several machines they are translated at the same time, in order.
        batches = [segments[i:i + cfg.batch_size] for i in range(0, len(segments), cfg.batch_size)]
        parallel = getattr(llm, "parallelism", 1)  # a client without machines (or a test double): one at a time
        raw: list[LLMLine] = [line for lines in run_parallel(translate, batches, parallel) for line in lines]

        lines = normalize_lines(raw, cfg, ctx.duration, confidence_by_segment)
        ctx.publish(self.name, {"lines": [ln.model_dump() for ln in lines]},
                    filename="subtitles_fr.json")
        return []
