"""Waveform of the film's audio for the editor: peaks per fraction of second, cached, behind the session."""

import math
import os
import struct
import wave

import pytest
from fastapi.testclient import TestClient

from asaru.api.app import create_app
from asaru.core.waveform import CACHE_NAME, PEAKS_PER_SECOND, compute_peaks, film_peaks

from .conftest import needs_ffmpeg, register
from .test_api import InlineExecutor, upload


def write_wav(path, seconds: float, amplitude, rate: int = 16000, channels: int = 1):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        frames = bytearray()
        for i in range(int(seconds * rate)):
            v = int(amplitude(i / rate) * 32767)
            frames += struct.pack("<h", v) * channels
        w.writeframes(bytes(frames))


def test_one_byte_per_fraction_of_second_with_the_loudest_part_at_the_top(tmp_path):
    wav = tmp_path / "a.wav"
    # 1 s of silence, then 1 s of a full-scale tone
    write_wav(wav, 2, lambda t: 0 if t < 1 else math.sin(2 * math.pi * 440 * t))
    peaks = compute_peaks(wav)
    assert len(peaks) == 2 * PEAKS_PER_SECOND
    assert max(peaks[:PEAKS_PER_SECOND]) == 0
    assert min(peaks[PEAKS_PER_SECOND:]) >= 250  # a full-scale sine peaks inside every 50 ms window


def test_a_quiet_sound_stays_low_and_stereo_is_read_across_channels(tmp_path):
    wav = tmp_path / "a.wav"
    write_wav(wav, 1, lambda t: 0.25 * math.sin(2 * math.pi * 440 * t), channels=2)
    peaks = compute_peaks(wav)
    assert len(peaks) == PEAKS_PER_SECOND
    assert all(55 <= p <= 70 for p in peaks)  # 0.25 of full scale is about 64


def test_a_partial_last_window_still_counts(tmp_path):
    wav = tmp_path / "a.wav"
    write_wav(wav, 1.03, lambda t: 0.5)
    assert len(compute_peaks(wav)) == PEAKS_PER_SECOND + 1


def test_the_cache_is_used_until_the_audio_changes(tmp_path):
    wav, cache = tmp_path / "audio.wav", tmp_path / CACHE_NAME
    write_wav(wav, 1, lambda t: 0.5)
    first = film_peaks(wav, cache)
    assert cache.read_bytes() == first
    cache.write_bytes(b"cached")
    assert film_peaks(wav, cache) == b"cached"
    stat = cache.stat()
    os.utime(wav, (stat.st_atime + 10, stat.st_mtime + 10))  # the audio is newer than the cache
    assert film_peaks(wav, cache) == first


def test_no_audio_file_is_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        film_peaks(tmp_path / "missing.wav", tmp_path / CACHE_NAME)


@pytest.fixture
def app(settings):
    return create_app(settings, executor=InlineExecutor())


@needs_ffmpeg
def test_waveform_route(app, test_video):
    with TestClient(app) as client:
        register(client)
        pid = upload(client, test_video).json()["project"]["id"]
        r = client.get(f"/api/projects/{pid}/waveform")
        assert r.status_code == 200 and r.headers["content-type"] == "application/octet-stream"
        duration = client.get(f"/api/projects/{pid}").json()["project"]["duration_s"]
        assert abs(len(r.content) - duration * PEAKS_PER_SECOND) <= PEAKS_PER_SECOND  # within a second
        assert client.get(f"/api/projects/{pid}/waveform").content == r.content  # served from the cache

        other = TestClient(app)
        register(other, email="bilel@test.tn", pseudonyme="Bilel")
        assert other.get(f"/api/projects/{pid}/waveform").status_code == 404
        assert TestClient(app).get(f"/api/projects/{pid}/waveform").status_code == 401
