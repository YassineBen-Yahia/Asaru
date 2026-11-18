"""Save a small official LinTO transcript manifest without downloading audio."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.request import urlopen

URL = "https://datasets-server.huggingface.co/rows?dataset=linagora%2Flinto-dataset-audio-ar-tn&config=default&split=train&offset=0&length=100"


def main() -> None:
    destination = Path(sys.argv[1] if len(sys.argv) > 1 else "validation/linto_eval/transcripts.json")
    with urlopen(URL, timeout=60) as response:  # nosec B310: fixed, public dataset URL
        data = json.loads(response.read())
    items = []
    for index, item in enumerate(data["rows"][::5][:20], start=1):
        row = item["row"]
        items.append({"benchmark_id": f"linto_{index:03d}", "source_id": row["audio_id"],
                      "audio_url": row["audio"][0]["src"],
                      "transcript_source": row["transcript"], "review_status": "pending_tunisian_human_review",
                      "dataset": "linagora/linto-dataset-audio-ar-tn", "license": "CC-BY-4.0"})
    destination.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source": "https://huggingface.co/datasets/linagora/linto-dataset-audio-ar-tn",
        "license": "CC-BY-4.0",
        "items": items,
    }
    destination.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {len(items)} transcript records to {destination}")


if __name__ == "__main__":
    main()
