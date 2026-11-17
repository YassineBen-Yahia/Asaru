"""Sound library records (data/library/records.yaml)."""

from __future__ import annotations

from pathlib import Path

import yaml

from asaru.core.config import Settings
from asaru.core.schemas import LibrarySound


def load_library(settings: Settings) -> dict[str, LibrarySound]:
    path = settings.resolve(settings.paths.library)
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return {d["id"]: LibrarySound.model_validate(d) for d in data}


def sound_path(record: LibrarySound, settings: Settings) -> Path:
    p = Path(record.fichier)
    return p if p.is_absolute() else settings.resolve(settings.paths.library_sounds) / p
