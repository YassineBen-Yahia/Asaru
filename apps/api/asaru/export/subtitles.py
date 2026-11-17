"""SRT / WebVTT writers and cue builders (French, SME, French + context)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from asaru.core.schemas import Point, SubtitleLine


@dataclass
class Cue:
    start_ms: int
    end_ms: int
    text: str


def to_ms(t: float) -> int:
    return int(math.floor(t * 1000 + 0.5))  # half-up, not banker's rounding


def fmt_ts(ms: int, sep: str) -> str:
    h, rem = divmod(max(0, ms), 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def render_srt(cues: list[Cue]) -> str:
    blocks = [f"{i}\n{fmt_ts(c.start_ms, ',')} --> {fmt_ts(c.end_ms, ',')}\n{c.text}\n"
              for i, c in enumerate(cues, 1)]
    return "\n".join(blocks)


def render_vtt(cues: list[Cue]) -> str:
    blocks = [f"{fmt_ts(c.start_ms, '.')} --> {fmt_ts(c.end_ms, '.')}\n{c.text}\n" for c in cues]
    return "WEBVTT\n\n" + "\n".join(blocks)


def write_srt(cues: list[Cue], path: Path) -> Path:
    path.write_text(render_srt(cues), encoding="utf-8")
    return path


def write_vtt(cues: list[Cue], path: Path) -> Path:
    path.write_text(render_vtt(cues), encoding="utf-8")
    return path


def line_cues(lines: list[SubtitleLine]) -> list[Cue]:
    return [Cue(to_ms(ln.start), to_ms(ln.end), ln.fr) for ln in sorted(lines, key=lambda x: x.start)]


def sme_cues(lines: list[SubtitleLine], sounds: list[tuple[float, float, str]]) -> list[Cue]:
    """SME track = dialogue (if any) + the SME text of each placed sound, sorted by time.
    `sounds` is [(start_s, end_s, sme_text)]."""
    cues = line_cues(lines) + [Cue(to_ms(s), to_ms(e), text) for s, e, text in sounds]
    return sorted(cues, key=lambda c: (c.start_ms, c.end_ms))


def _anchor_line(p: Point, lines: list[SubtitleLine]) -> SubtitleLine | None:
    best, best_overlap = None, 0.0
    for ln in lines:
        overlap = min(ln.end, p.end) - max(ln.start, p.start)
        if overlap > best_overlap:
            best, best_overlap = ln, overlap
    return best


def context_cues(
    lines: list[SubtitleLine],
    sens: list[Point],
    video_duration: float,
    cue_duration_s: float = 3.5,
    min_gap_s: float = 1.0,
) -> tuple[list[Cue], list[dict]]:
    """French lines + after each line with an approved `sens` point an italic « ℹ note » cue.

    The cue starts when the line ends, lasts `cue_duration_s`, and is cut at the next line's
    start (never overlaps). If less than `min_gap_s` is available, it is skipped and reported.
    A `sens` point outside any line (e.g. linked to a sound) gets a cue at its own start.
    """
    lines = sorted(lines, key=lambda x: x.start)
    starts = [to_ms(ln.start) for ln in lines]
    video_ms = to_ms(video_duration) if video_duration else None
    anchors: dict[int, list[Point]] = {}
    for p in sorted(sens, key=lambda x: x.start):
        ln = _anchor_line(p, lines)
        anchor_ms = to_ms(ln.end) if ln else to_ms(p.start)
        anchors.setdefault(anchor_ms, []).append(p)

    cues = line_cues(lines)
    skipped: list[dict] = []
    last_note_end = 0
    for anchor_ms, pts in sorted(anchors.items()):
        # a free-standing anchor may fall inside a line: then it waits for that line's end
        inside = [c for c in cues if c.start_ms < anchor_ms < c.end_ms and "ℹ" not in c.text]
        start = max([anchor_ms, last_note_end] + [c.end_ms for c in inside])
        later = [s for s in starts if s >= start]
        limits = [start + to_ms(cue_duration_s)] + later[:1] + ([video_ms] if video_ms else [])
        end = min(limits)
        notes = pts[:2]
        for p in pts[2:]:
            skipped.append({"point_id": p.id, "raison": "plus de deux notes sur la même réplique"})
        if end - start < to_ms(min_gap_s):
            for p in notes:
                skipped.append({"point_id": p.id, "raison": "note non affichée, espace insuffisant",
                                "espace_s": round((end - start) / 1000, 3)})
            continue
        text = "\n".join(f"<i>ℹ {p.proposal['note_short']}</i>" for p in notes)
        cues.append(Cue(start, end, text))
        last_note_end = end
    return sorted(cues, key=lambda c: (c.start_ms, c.end_ms)), skipped
