"""ffmpeg / ffprobe helpers."""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from pathlib import Path


class MediaError(RuntimeError):
    pass


def check_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise MediaError(f"{tool} introuvable : installez ffmpeg (apt install ffmpeg / brew install ffmpeg).")


def run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    # ffmpeg/ffprobe print UTF-8; without an explicit encoding Windows decodes with cp1252.
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    if proc.returncode != 0:
        raise MediaError(f"Échec de la commande {' '.join(cmd[:3])}… :\n{proc.stderr[-2000:]}")
    return proc


def ffmpeg(*args: str, cwd: Path | None = None) -> None:
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], cwd=cwd)


def probe(path: Path) -> dict:
    proc = run([
        "ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path),
    ])
    return json.loads(proc.stdout)


def duration(path: Path) -> float:
    return float(probe(path)["format"]["duration"])


def has_audio(path: Path) -> bool:
    return any(s.get("codec_type") == "audio" for s in probe(path)["streams"])


def import_video(src: Path, dst: Path) -> None:
    """Copy the source into the project as video.mp4 without re-encoding."""
    if src.suffix.lower() == ".mp4":
        shutil.copyfile(src, dst)
    else:
        ffmpeg("-i", str(src), "-map", "0", "-c", "copy", str(dst))


def extract_audio(video: Path, wav: Path, sample_rate: int = 16000) -> None:
    ffmpeg("-i", str(video), "-vn", "-ac", "1", "-ar", str(sample_rate), "-c:a", "pcm_s16le", str(wav))


def extract_keyframes(video: Path, out_dir: Path, interval_s: float) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg("-i", str(video), "-vf", f"fps=1/{interval_s}", "-q:v", "3", str(out_dir / "kf_%04d.jpg"))
    return sorted(out_dir.glob("kf_*.jpg"))


def extract_analysis_keyframes(
    video: Path, out_dir: Path, interval_s: float, scene_change_threshold: float, max_px: int = 0,
) -> list[tuple[Path, float]]:
    """Keep sparse coverage plus scene cuts, without sending every video frame to an AI model.

    `max_px` > 0 caps the longest side of each keyframe (aspect kept, never enlarged): a 1080p frame is about
    2,000 tokens for a local vision model, so three of them overflow Ollama's default 4,096-token context."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("kf_*.jpg"):
        old.unlink()
    # `showinfo` emits the timestamp of every frame selected by the same filter that writes the JPEG.
    # A selected scene cut resets the sparse-coverage clock, avoiding redundant images immediately after it.
    select = (
        f"select='isnan(prev_selected_t)+gte(t-prev_selected_t\\,{interval_s})"
        f"+gt(scene\\,{scene_change_threshold})',showinfo"
    )
    if max_px > 0:
        select += f",scale=w='min({max_px},iw)':h='min({max_px},ih)':force_original_aspect_ratio=decrease"
    proc = run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "info", "-i", str(video), "-vf", select,
        "-fps_mode", "vfr", "-q:v", "3", str(out_dir / "kf_%04d.jpg"),
    ])
    frames = sorted(out_dir.glob("kf_*.jpg"))
    times = [float(value) for value in re.findall(r"pts_time:([-+]?\d+(?:\.\d+)?)", proc.stderr)]
    if len(times) != len(frames):
        # A codec can omit showinfo lines; retain useful sparse coverage with deterministic timing.
        times = [round(index * interval_s, 3) for index in range(len(frames))]
    return list(zip(frames, times, strict=True))


def split_audio(wav: Path, out_dir: Path, max_bytes: int) -> list[tuple[Path, float]]:
    """Split a WAV into chunks under max_bytes. Returns [(chunk_path, offset_s)]."""
    size = wav.stat().st_size
    if size <= max_bytes:
        return [(wav, 0.0)]
    total = duration(wav)
    n = math.ceil(size / (max_bytes * 0.95))
    chunk_s = total / n
    out_dir.mkdir(parents=True, exist_ok=True)
    chunks = []
    for i in range(n):
        offset = i * chunk_s
        out = out_dir / f"chunk_{i:03d}.wav"
        ffmpeg("-ss", f"{offset:.3f}", "-t", f"{chunk_s:.3f}", "-i", str(wav), "-c:a", "pcm_s16le", str(out))
        chunks.append((out, offset))
    return chunks
