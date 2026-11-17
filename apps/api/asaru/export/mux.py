"""One MP4 with the video stream copied (never re-encoded) and soft mov_text subtitle tracks."""

from __future__ import annotations

from pathlib import Path

from asaru.core import media


def mux(video: Path, out: Path, subtitles: list[tuple[Path, str]], audio: Path | None = None,
        language: str = "fre") -> Path:
    args = ["-i", str(video)]
    if audio is not None:
        args += ["-i", str(audio)]
    first_sub = 2 if audio is not None else 1
    for path, _ in subtitles:
        args += ["-i", str(path)]

    maps = ["-map", "0:v"]
    maps += ["-map", "1:a"] if audio is not None else ["-map", "0:a?"]
    for i in range(len(subtitles)):
        maps += ["-map", f"{first_sub + i}:0"]

    meta: list[str] = []
    for i, (_, title) in enumerate(subtitles):
        meta += [f"-metadata:s:s:{i}", f"title={title}",
                 f"-metadata:s:s:{i}", f"handler_name={title}",
                 f"-metadata:s:s:{i}", f"language={language}"]
    if subtitles:
        meta += ["-disposition:s:0", "default"]

    media.ffmpeg(*args, *maps, "-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text", *meta,
                 "-movflags", "+faststart", str(out))
    return out
