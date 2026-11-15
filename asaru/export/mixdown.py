"""Mix approved foley sounds into the original audio (ffmpeg adelay + amix, original level kept)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from asaru.core import media


@dataclass
class SoundPlacement:
    path: Path
    start: float
    end: float
    gain_db: float


def mix(video: Path, placements: list[SoundPlacement], out_audio: Path, duration: float) -> Path:
    args: list[str] = []
    if media.has_audio(video):
        args += ["-i", str(video)]
        base = "[0:a]"
    else:
        args += ["-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        base = "[0:a]"
    filters, labels = [], []
    for i, s in enumerate(placements, start=1):
        args += ["-i", str(s.path)]
        length = max(0.1, s.end - s.start)
        fade = min(0.3, length / 3)
        delay = int(round(s.start * 1000))
        filters.append(
            f"[{i}:a]atrim=duration={length:.3f},afade=t=out:st={length - fade:.3f}:d={fade:.3f},"
            f"volume={s.gain_db}dB,adelay=delays={delay}:all=1[s{i}]"
        )
        labels.append(f"[s{i}]")
    # normalize=0: the original track keeps its level; duration=first: never longer than the film
    filters.append(f"{base}{''.join(labels)}amix=inputs={len(labels) + 1}:duration=first:"
                   f"dropout_transition=0:normalize=0[out]")
    media.ffmpeg(*args, "-filter_complex", ";".join(filters), "-map", "[out]",
                 "-c:a", "aac", "-b:a", "192k", str(out_audio))
    return out_audio
