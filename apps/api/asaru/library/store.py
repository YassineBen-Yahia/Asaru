"""Library sounds in the database, and the import of the team's YAML (data/library/records.yaml).

The YAML stays the versioned source of the team's sounds: it is imported into the database once per
process. Sounds published in the application (`origine: createur`) are never touched by the import.
"""

from __future__ import annotations

import threading
from pathlib import Path

import yaml

from asaru.core.config import Settings
from asaru.core.db import Database, database_for
from asaru.core.schemas import LibrarySound, utcnow


def consent_label(rec: LibrarySound) -> str:
    if rec.consentement_retire_le:
        return f"retiré le {rec.consentement_retire_le[:10]}"
    if rec.consentement_entrainement is None:
        return "non renseigné"
    return "oui" if rec.consentement_entrainement else "non"


class SoundStore:
    def __init__(self, db: Database):
        self.db = db

    def all(self) -> dict[str, LibrarySound]:
        with self.db.connect() as con:
            rows = con.execute("SELECT data FROM sounds ORDER BY id").fetchall()
        return {s.id: s for s in (LibrarySound.model_validate_json(r[0]) for r in rows)}

    def get(self, sound_id: str) -> LibrarySound | None:
        with self.db.connect() as con:
            row = con.execute("SELECT data FROM sounds WHERE id = ?", (sound_id,)).fetchone()
        return LibrarySound.model_validate_json(row[0]) if row else None

    def exists(self, sound_id: str) -> bool:
        with self.db.connect() as con:
            return con.execute("SELECT 1 FROM sounds WHERE id = ?", (sound_id,)).fetchone() is not None

    def save(self, rec: LibrarySound) -> None:
        with self.db.connect() as con:
            con.execute(
                "INSERT INTO sounds (id, origine, statut, data, owner_id) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET origine = excluded.origine, statut = excluded.statut, "
                "data = excluded.data, owner_id = excluded.owner_id",
                (rec.id, rec.origine, rec.statut, rec.model_dump_json(), rec.owner_id),
            )

    def rename_author(self, owner_id: str, auteur: str) -> None:
        """A creator changed their pseudonym: their published sounds carry the new one."""
        for rec in self.all().values():
            if rec.owner_id == owner_id and rec.auteur != auteur:
                self.save(rec.model_copy(update={"auteur": auteur}))

    def seed_from_yaml(self, path: Path) -> None:
        """Upsert the team's sounds. A team sound gone from the YAML is withdrawn, never deleted, so the
        projects that placed it still export."""
        if not Path(path).exists():
            return
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
        records = [LibrarySound.model_validate({**d, "origine": "equipe"}) for d in data]
        current = self.all()
        now = utcnow()
        for rec in records:
            old = current.get(rec.id)
            if old is not None and old.origine == "createur":
                continue  # an ID already taken by a creator: theirs wins
            rec.statut, rec.retire_le = "publie", None
            rec.publie_le = old.publie_le if old and old.publie_le else now
            self.save(rec)
        listed = {r.id for r in records}
        for old in current.values():
            if old.origine == "equipe" and old.id not in listed and old.statut == "publie":
                self.save(old.model_copy(update={"statut": "retire", "retire_le": now}))


_stores: dict[Path, SoundStore] = {}
_stores_guard = threading.Lock()


def sound_store(settings: Settings) -> SoundStore:
    """The library of the configured database; the team's YAML is imported on first use."""
    db = database_for(settings)
    with _stores_guard:
        if db.path not in _stores:
            store = SoundStore(db)
            store.seed_from_yaml(settings.resolve(settings.paths.library))
            _stores[db.path] = store
        return _stores[db.path]
