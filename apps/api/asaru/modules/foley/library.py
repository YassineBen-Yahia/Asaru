"""Sound library as seen by the pipeline and the export: records come from the database."""

from __future__ import annotations

from pathlib import Path

from asaru.core.config import Settings
from asaru.core.schemas import LibrarySound
from asaru.library.store import sound_store


def load_library(settings: Settings) -> dict[str, LibrarySound]:
    """Every sound, withdrawn ones included (a project that placed one still exports it)."""
    return sound_store(settings).all()


def searchable(library: dict[str, LibrarySound]) -> dict[str, LibrarySound]:
    """The sounds that may be proposed: published ones only."""
    return {k: v for k, v in library.items() if v.statut == "publie"}


def sound_path(record: LibrarySound, settings: Settings) -> Path:
    p = Path(record.fichier)
    if p.is_absolute():
        return p
    base = settings.paths.library_uploads if record.origine == "createur" else settings.paths.library_sounds
    return settings.resolve(base) / p
