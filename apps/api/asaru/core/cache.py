"""On-disk JSON cache keyed by a hash of the inputs: a rerun never re-calls an API."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def hash_inputs(*parts: Any) -> str:
    h = hashlib.sha256()
    for part in parts:
        if isinstance(part, Path):
            h.update(file_sha256(part).encode())
        else:
            h.update(json.dumps(part, sort_keys=True, ensure_ascii=False, default=str).encode())
        h.update(b"\x00")
    return h.hexdigest()


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class DiskCache:
    def __init__(self, directory: Path | None):
        self.directory = directory
        self.hits = 0
        self.misses = 0

    def _path(self, key: str, namespace: str) -> Path | None:
        if self.directory is None:
            return None
        return self.directory / namespace / f"{key}.json"

    def get(self, key: str, namespace: str) -> Any | None:
        p = self._path(key, namespace)
        if p is not None and p.exists():
            self.hits += 1
            return json.loads(p.read_text(encoding="utf-8"))
        self.misses += 1
        return None

    def set(self, key: str, namespace: str, value: Any) -> None:
        p = self._path(key, namespace)
        if p is None:
            return
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
