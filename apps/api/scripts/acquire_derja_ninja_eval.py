"""Build an ASR evaluation set from the derja.ninja example sentences scraped by derja_ninja_scraper.

Source: https://github.com/ArmelVidali/derja_ninja_scraper (output_json/translations_results_11k.json), whose
recordings are hosted by derja.ninja. Neither states a licence: the set is for internal evaluation only, its
audio stays git-ignored, and its transcripts are the site's, not reviewed by the team (`source_unreviewed`).

Draws a seeded random sample of unique (audio, transcript) pairs, downloads each clip and converts it to
16 kHz mono WAV (ffmpeg), then writes `manifest.json` in the LinTO manifest format.
"""
from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

SOURCE_JSON = ("https://raw.githubusercontent.com/ArmelVidali/derja_ninja_scraper/main/"
               "output_json/translations_results_11k.json")
SOURCE_REPO = "https://github.com/ArmelVidali/derja_ninja_scraper"


def fetch(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "asr-eval-client"})
    for attempt in range(4):
        try:
            with urlopen(request, timeout=60) as response:  # nosec B310: fixed public source
                return response.read()
        except (HTTPError, URLError) as error:
            retriable = not isinstance(error, HTTPError) or error.code in {429, 500, 502, 503, 504}
            if not retriable or attempt == 3:
                raise
            time.sleep(3 * (attempt + 1))
    raise AssertionError("unreachable")


def pairs(data: dict) -> list[dict]:
    """Unique clips with audio; a transcript read by several recordings is kept once."""
    by_url: dict[str, dict] = {}
    for word, entry in data.items():
        for key, sample in entry.items():
            if key.startswith("sample_") and len(sample) == 3:
                english, arabic, url = sample
                by_url.setdefault(url, {"word": word, "english": english.strip(), "transcript": arabic.strip()})
    seen: set[str] = set()
    unique = []
    for url in sorted(by_url):
        item = by_url[url]
        if item["transcript"] and item["transcript"] not in seen:
            seen.add(item["transcript"])
            unique.append({"audio_url": url, **item})
    return unique


def to_wav(raw: bytes, target: Path) -> float:
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as handle:
        handle.write(raw)
        source = Path(handle.name)
    try:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(source), "-ac", "1", "-ar", "16000", str(target)],
                       check=True)
    finally:
        source.unlink(missing_ok=True)
    return to_wav_duration(target)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="validation/derja_ninja_eval_v1")
    parser.add_argument("--count", type=int, default=1300)
    parser.add_argument("--seed", type=int, default=20261122)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    out = Path(args.out)
    audio_dir = out / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    candidates = pairs(json.loads(fetch(SOURCE_JSON).decode("utf-8")))
    chosen = random.Random(args.seed).sample(candidates, min(args.count, len(candidates)))
    print(f"{len(candidates)} clips uniques, {len(chosen)} tirés (graine {args.seed})")

    def acquire(indexed: tuple[int, dict]) -> dict | None:
        index, item = indexed
        benchmark_id = f"derja_{index:04d}"
        target = audio_dir / f"{benchmark_id}.wav"
        try:
            duration = to_wav_duration(target) if target.exists() else to_wav(fetch(item["audio_url"]), target)
        except Exception as error:  # noqa: BLE001 - one failed clip must not stop the set
            print(f"échec {benchmark_id}: {error}", file=sys.stderr)
            target.unlink(missing_ok=True)
            return None
        return {"benchmark_id": benchmark_id, "source_id": item["audio_url"].rsplit("/", 1)[-1],
                "audio_url": item["audio_url"], "transcript_source": item["transcript"],
                "english": item["english"], "word": item["word"], "duration_s": duration,
                "review_status": "source_unreviewed", "dataset": "derja.ninja (via derja_ninja_scraper)",
                "license": None, "audio": str(Path("audio") / target.name)}

    with ThreadPoolExecutor(args.workers) as pool:
        items = [item for item in pool.map(acquire, enumerate(chosen, start=1)) if item]
    manifest = {"source": SOURCE_REPO, "source_json": SOURCE_JSON, "license": None,
                "usage": "évaluation interne uniquement ; droits non confirmés par derja.ninja",
                "review_status": "source_unreviewed", "seed": args.seed, "candidates": len(candidates),
                "items": items}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    hours = sum(item["duration_s"] for item in items) / 3600
    print(f"{len(items)} clips écrits ({hours:.2f} h) dans {out / 'manifest.json'}")


def to_wav_duration(target: Path) -> float:
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                            str(target)], check=True, capture_output=True, text=True)
    return round(float(probe.stdout.strip()), 3)


if __name__ == "__main__":
    main()
