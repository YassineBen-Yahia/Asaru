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
    vtt_settings: str = ""  # WebVTT cue settings (position); SRT ignores them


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
    blocks = [f"{fmt_ts(c.start_ms, '.')} --> {fmt_ts(c.end_ms, '.')}"
              f"{' ' + c.vtt_settings if c.vtt_settings else ''}\n{c.text}\n" for c in cues]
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


# Where a cultural note sits in WebVTT: small, top left, like in the editor. SRT has no portable way to place a cue.
NOTE_VTT_SETTINGS = "line:0 position:2% align:start size:60%"


def note_cues(lines: list[SubtitleLine], sens: list[Point]) -> tuple[list[Cue], list[dict]]:
    """One cue per spoken line that has accepted `sens` points: « ℹ note », **at the same time as the line** (its
    start and end), as in the editor. A point outside any line (e.g. linked to a sound) keeps its own interval.
    At most two notes on a line: the others are reported, not shown."""
    lines = sorted(lines, key=lambda x: x.start)
    anchors: dict[tuple[int, int], list[Point]] = {}
    for p in sorted(sens, key=lambda x: x.start):
        ln = _anchor_line(p, lines)
        span = (to_ms(ln.start), to_ms(ln.end)) if ln else (to_ms(p.start), to_ms(p.end))
        anchors.setdefault(span, []).append(p)
    cues: list[Cue] = []
    skipped: list[dict] = []
    for (start, end), pts in sorted(anchors.items()):
        for p in pts[2:]:
            skipped.append({"point_id": p.id, "raison": "plus de deux notes sur la même réplique"})
        text = "\n".join(f"<i>ℹ {p.proposal['note_short']}</i>" for p in pts[:2])
        cues.append(Cue(start, end, text, NOTE_VTT_SETTINGS))
    return cues, skipped


def context_cues(lines: list[SubtitleLine], sens: list[Point]) -> tuple[list[Cue], list[dict]]:
    """The « Français + contexte » track for SRT and the MP4: each line followed, **in the same cue**, by its note(s)
    in italics. Overlapping cues are not portable in SRT / mov_text (several players show them one after the other),
    so the note shares the cue of its line instead; the WebVTT file places it top left (see `note_cues`)."""
    notes, skipped = note_cues(lines, sens)
    dialogue = line_cues(lines)
    by_span = {(c.start_ms, c.end_ms): c for c in dialogue}
    merged = list(dialogue)
    for n in notes:
        line_cue = by_span.get((n.start_ms, n.end_ms))
        if line_cue is not None:
            line_cue.text += "\n" + n.text
        else:
            merged.append(Cue(n.start_ms, n.end_ms, n.text))
    return sorted(merged, key=lambda c: (c.start_ms, c.end_ms)), skipped
