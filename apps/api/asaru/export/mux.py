"""The kit's MP4s: the film with its video stream copied (never re-encoded) and soft mov_text subtitle tracks,
and a viewing copy with the subtitles burned in for players that do not show soft tracks."""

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


# libass sizes against a 288-line canvas: 16 is about 5.5 % of the picture height.
_STYLE = "Fontsize=16,Outline=1.5,Shadow=0,MarginV=18"
# Cultural notes: small, top left like in the editor. ffmpeg uses the legacy SSA numbering (5 is top left, 7 top
# right); the right margin keeps long notes to about 60 % of the width.
_STYLE_NOTES = "Fontsize=11,Outline=1,Shadow=0,Alignment=5,MarginL=10,MarginR=140,MarginV=10"


def burn_in(video: Path, out: Path, bottom: Path | None, notes: Path | None = None,
            audio: Path | None = None) -> Path:
    """A viewing copy of the film with the subtitles drawn into the picture: `bottom` (dialogue, with the SME of the
    sounds placed stacked with it) at the bottom, `notes` (cultural notes) small at the top left, both at the same
    time as the line they explain. The picture is re-encoded, so this is never the file that stands for the work: the
    stream-copied MP4 is. The audio is copied (the mix when there is one).

    The subtitle files and `out` must sit in the same folder: ffmpeg runs there, because a Windows path with a drive
    colon cannot be written in a filter argument."""
    filters = []
    if bottom is not None:
        filters.append(f"subtitles={bottom.name}:force_style='{_STYLE}'")
    if notes is not None:
        filters.append(f"subtitles={notes.name}:force_style='{_STYLE_NOTES}'")
    if not filters:
        raise ValueError("burn_in sans aucun sous-titre")
    args = ["-i", str(video.resolve())]
    if audio is not None:
        args += ["-i", str(audio.resolve())]
    media.ffmpeg(*args, "-map", "0:v", "-map", "1:a" if audio is not None else "0:a?", "-vf", ",".join(filters),
                 "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "copy",
                 "-movflags", "+faststart", out.name, cwd=out.parent)
    return out
