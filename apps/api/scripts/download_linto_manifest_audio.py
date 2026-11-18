"""Download only the clips named by a LinTO transcript manifest, preserving linkage."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen


def fetch(url: str) -> bytes:
    for attempt in range(4):
        try:
            with urlopen(url, timeout=60) as response:  # nosec B310: manifest stores approved public URLs
                return response.read()
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504} or attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    raise AssertionError("unreachable")


def main() -> None:
    manifest_path = Path(sys.argv[1])
    directory = manifest_path.parent / "audio"
    directory.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for item in manifest["items"]:
        filename = f"{item['benchmark_id']}.wav"
        target = directory / filename
        if not target.exists():
            target.write_bytes(fetch(item["audio_url"]))
        item["audio"] = str(Path("audio") / filename)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Linked {len(manifest['items'])} clips to {manifest_path}")


if __name__ == "__main__":
    main()
