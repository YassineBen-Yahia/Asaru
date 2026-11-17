"""Empreinte (hash) des fichiers du kit : sert à vérifier qu'un kit correspond à son passeport."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

PASSPORT_FILES = ("passport.json", "passport.html")
CHUNK = 1024 * 1024


def _file_hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as f:
        while block := f.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def kit_fingerprint(out_dir: Path, names: list[str]) -> dict:
    """SHA-256 of each file of `names` in `out_dir`, and of the sorted `nom:hash` list (one per line).

    The passport carries this value, so it can never be part of it."""
    if any(name in PASSPORT_FILES for name in names):
        raise ValueError("Le passeport ne peut pas se hacher lui-même.")
    files = {name: _file_hash(out_dir / name) for name in sorted(names)}
    manifest = "\n".join(f"{name}:{digest}" for name, digest in files.items())
    return {"algorithme": "sha256", "valeur": sha256(manifest.encode("utf-8")).hexdigest(), "fichiers": files}
