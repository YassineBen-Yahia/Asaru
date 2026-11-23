"""Download the local models of the `vision-local` extra into the Hugging Face cache, before a first analysis.

Usage (from apps/api, vision-local extra installed):
    python scripts/fetch_vision_models.py            # the models named in config/settings.yaml:
                                                     #   models.siglip.concepts (SigLIP2 base, ~1.5 GB)
                                                     #   models.text_embedding.search (multilingual E5, ~0.5 GB)
    python scripts/fetch_vision_models.py --large    # + SigLIP2 so400m (~4.5 GB), only for the benchmark

Without this step the first analysis downloads them itself (and waits for it).

Prints one progress line every few seconds (bytes on disk / expected), so a log watcher can follow it.
Running it again only fetches what is missing.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

# The Xet transfer writes a file only once it is complete, so its size on disk cannot show progress: use plain HTTP,
# which fills `<blob>.incomplete` as it goes. The library's own bars are replaced by the lines printed below.
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

from huggingface_hub import HfApi, snapshot_download  # noqa: E402
from huggingface_hub.constants import HF_HUB_CACHE  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asaru.core.config import load_settings  # noqa: E402

LARGE = "google/siglip2-so400m-patch14-384"
# Weights in safetensors only (no duplicate .bin), plus configs and tokenizer files.
PATTERNS = ["*.json", "*.safetensors", "*.model", "*.txt"]


def _matches(name: str) -> bool:
    return any(Path(name).match(pattern) for pattern in PATTERNS)


def expected_bytes(repo: str) -> int:
    info = HfApi().model_info(repo, files_metadata=True)
    return sum(sibling.size or 0 for sibling in info.siblings if _matches(sibling.rfilename))


def bytes_on_disk(repo: str) -> int:
    blobs = Path(HF_HUB_CACHE) / f"models--{repo.replace('/', '--')}" / "blobs"
    return sum(path.stat().st_size for path in blobs.glob("*") if path.is_file()) if blobs.exists() else 0


def fetch(repo: str, every_s: float = 5.0, step_percent: int = 5) -> str:
    """Download `repo`, printing a line each time another `step_percent` of the expected bytes is on disk."""
    total = expected_bytes(repo)
    print(f"[{repo}] début : {total / 1e9:.2f} Go attendus", flush=True)
    last_step = -1
    result: dict = {}

    def run() -> None:
        try:
            result["path"] = snapshot_download(repo, allow_patterns=PATTERNS)
        except Exception as exc:  # reported by the main thread
            result["error"] = exc

    worker = threading.Thread(target=run, daemon=True)
    started = time.monotonic()
    worker.start()
    while worker.is_alive():
        worker.join(every_s)
        done = bytes_on_disk(repo)
        rate = done / max(time.monotonic() - started, 1e-6) / 1e6
        percent = 100 * done / total if total else 0
        step = int(percent // step_percent)
        if step > last_step and worker.is_alive():
            last_step = step
            print(f"[{repo}] {percent:5.1f} % ({done / 1e9:.2f}/{total / 1e9:.2f} Go, {rate:.1f} Mo/s)", flush=True)
    if "error" in result:
        print(f"[{repo}] ÉCHEC : {result['error']}", flush=True)
        raise SystemExit(1)
    print(f"[{repo}] TERMINÉ en {time.monotonic() - started:.0f} s -> {result['path']}", flush=True)
    return result["path"]


def main() -> None:
    settings = load_settings()
    repos = [settings.model_name("siglip", "concepts"), settings.model_name("text_embedding", "search")]
    if "--large" in sys.argv[1:]:
        repos.append(LARGE)
    for repo in repos:
        fetch(repo)
    print("TOUS LES MODÈLES SONT PRÊTS", flush=True)


if __name__ == "__main__":
    main()
