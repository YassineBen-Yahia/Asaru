"""Keyframes for the vision models: capped size, so a batch fits a local model's context (core/media.py)."""

import subprocess

from asaru.core import media
from asaru.core.config import load_settings

from .conftest import needs_ffmpeg


def _video(path, size="1920x1080", seconds=3):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"testsrc=duration={seconds}:size={size}:rate=25", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def _size(image):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0",
                          str(image)], capture_output=True, text=True, check=True).stdout.strip()
    width, height = out.split(",")
    return int(width), int(height)


@needs_ffmpeg
def test_keyframes_are_capped_on_their_longest_side_and_keep_their_proportions(tmp_path):
    video = _video(tmp_path / "hd.mp4")
    frames = media.extract_analysis_keyframes(video, tmp_path / "kf", 8.0, 0.3, max_px=1024)
    assert frames and _size(frames[0][0]) == (1024, 576)
    portrait = _video(tmp_path / "portrait.mp4", size="1080x1920")
    frames = media.extract_analysis_keyframes(portrait, tmp_path / "kf2", 8.0, 0.3, max_px=1024)
    assert _size(frames[0][0]) == (576, 1024)


@needs_ffmpeg
def test_small_frames_are_never_enlarged_and_zero_keeps_the_film_size(tmp_path):
    small = _video(tmp_path / "small.mp4", size="640x360")
    frames = media.extract_analysis_keyframes(small, tmp_path / "kf", 8.0, 0.3, max_px=1024)
    assert _size(frames[0][0]) == (640, 360)
    hd = _video(tmp_path / "hd.mp4")
    frames = media.extract_analysis_keyframes(hd, tmp_path / "kf2", 8.0, 0.3, max_px=0)
    assert _size(frames[0][0]) == (1920, 1080)


def test_the_default_cap_is_1024():
    assert load_settings().prepare.keyframe_max_px == 1024
