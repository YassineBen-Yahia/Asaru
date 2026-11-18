"""Forme d'onde de la piste audio du film, pour la frise de l'éditeur.

On lit `audio.wav` (16 kHz mono, produit par `prepare`) par morceaux et on garde, pour chaque fraction de seconde,
le pic d'amplitude sur un octet (0 = silence, 255 = pleine échelle). Le résultat est mis en cache à côté du son :
on ne le calcule qu'à la première demande, jamais pendant l'analyse. Aucune dépendance en plus (module `wave`).
"""

from __future__ import annotations

import os
import sys
import wave
from array import array
from pathlib import Path

PEAKS_PER_SECOND = 20
CACHE_NAME = "waveform.bin"
# Pleine échelle d'un échantillon 16 bits signé.
_FULL_SCALE = 32768
# On lit environ dix secondes à la fois : la mémoire reste petite même pour un film de plusieurs heures.
_BUCKETS_PER_READ = 200


def compute_peaks(wav: Path, per_second: int = PEAKS_PER_SECOND) -> bytes:
    """Un octet par 1/`per_second` de seconde : le plus grand écart à zéro, de 0 à 255."""
    out = bytearray()
    with wave.open(str(wav), "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("Seul le PCM 16 bits est géré.")
        channels = w.getnchannels()
        bucket = max(1, w.getframerate() // per_second)  # images par pic
        while True:
            frames = w.readframes(bucket * _BUCKETS_PER_READ)
            if not frames:
                break
            samples = array("h")
            samples.frombytes(frames)
            if sys.byteorder == "big":
                samples.byteswap()
            step = bucket * channels
            for i in range(0, len(samples), step):
                chunk = samples[i:i + step]
                peak = max(max(chunk), -min(chunk))
                out.append(min(255, peak * 255 // _FULL_SCALE))
    return bytes(out)


def film_peaks(wav: Path, cache: Path) -> bytes:
    """Les pics du film, depuis le cache s'il est à jour. `FileNotFoundError` s'il n'y a pas de piste audio."""
    if cache.is_file() and cache.stat().st_mtime >= wav.stat().st_mtime:
        return cache.read_bytes()
    peaks = compute_peaks(wav)
    tmp = cache.with_name(f"{cache.name}.{os.getpid()}.tmp")
    tmp.write_bytes(peaks)
    tmp.replace(cache)
    return peaks
