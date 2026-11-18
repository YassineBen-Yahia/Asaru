"""Download a small, provenance-preserving LinTO ASR evaluation subset.

Each source transcript is retained as a reference candidate and must be checked
by a Tunisian reviewer before it may be used for final model selection.
"""
from __future__ import annotations

import json
import sys
import time
from hashlib import sha256
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

ROWS = "https://datasets-server.huggingface.co/rows?dataset=linagora%2Flinto-dataset-audio-ar-tn&config=default&split=train"


def fetch(url: str) -> bytes:
    for attempt in range(4):
        try:
            with urlopen(url, timeout=60) as response:  # nosec B310: fixed public dataset URLs
                return response.read()
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504} or attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    raise AssertionError("unreachable")


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "validation/linto_eval")
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    # Initial benchmark slice: 20 clips distributed across the public train split.
    # Expand only after native-speaker review establishes that the sources are suitable.
    for offset in range(0, 11000, 550):
        page = json.loads(fetch(f"{ROWS}&offset={offset}&length=1"))
        row = page["rows"][0]["row"]
        audio_url = row["audio"][0]["src"]
        filename = f"{len(rows) + 1:03d}_{sha256(row['audio_id'].encode()).hexdigest()[:12]}.wav"
        (out / filename).write_bytes(fetch(audio_url))
        rows.append({"id": row["audio_id"], "audio": filename, "transcript_source": row["transcript"],
                     "review_status": "pending_tunisian_human_review", "dataset": "linagora/linto-dataset-audio-ar-tn",
                     "license": "CC-BY-4.0"})
    (out / "manifest.json").write_text(json.dumps({"source": "https://huggingface.co/datasets/linagora/linto-dataset-audio-ar-tn",
                                                     "license": "CC-BY-4.0", "items": rows}, ensure_ascii=False, indent=2),
                                        encoding="utf-8")
    print(f"Saved {len(rows)} clips in {out}")


if __name__ == "__main__":
    main()
