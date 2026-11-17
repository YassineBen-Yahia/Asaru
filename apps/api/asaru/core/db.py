"""SQLite database (standard library): projects, points, decisions and library sounds.

Media and large artifacts (video, audio, keyframes, transcript, subtitles, export kit, cache) stay
on disk. One connection per operation; WAL lets the progress stream read while an analysis writes.
The schema is versioned with `PRAGMA user_version`: append to MIGRATIONS, never edit a past entry.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from asaru.core.config import Settings

MIGRATIONS: list[str] = [
    # 1. Projects, points, decisions, sounds. Rows keep the full Pydantic model as JSON (`data`);
    #    the other columns are there to filter, order and cascade.
    """
    CREATE TABLE projects (
        id TEXT PRIMARY KEY,
        created_at TEXT NOT NULL,
        data TEXT NOT NULL
    );
    CREATE TABLE points (
        project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        id TEXT NOT NULL,
        ordre INTEGER NOT NULL,
        type TEXT NOT NULL,
        status TEXT NOT NULL,
        data TEXT NOT NULL,
        PRIMARY KEY (project_id, id)
    );
    CREATE TABLE decisions (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        point_id TEXT NOT NULL,
        data TEXT NOT NULL
    );
    CREATE INDEX decisions_project ON decisions(project_id);
    CREATE TABLE sounds (
        id TEXT PRIMARY KEY,
        origine TEXT NOT NULL,
        statut TEXT NOT NULL,
        data TEXT NOT NULL
    );
    """,
]


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._migrate()

    def _open(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=10)
        con.execute("PRAGMA foreign_keys = ON")
        return con

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """A connection for one operation: committed on success, rolled back on error, then closed."""
        con = self._open()
        try:
            yield con
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()

    def _migrate(self) -> None:
        con = self._open()
        try:
            con.execute("PRAGMA journal_mode = WAL")
            version = con.execute("PRAGMA user_version").fetchone()[0]
            for i, script in enumerate(MIGRATIONS[version:], start=version + 1):
                con.executescript(f"BEGIN; {script} PRAGMA user_version = {i}; COMMIT;")
        finally:
            con.close()


_databases: dict[Path, Database] = {}
_databases_guard = threading.Lock()


def database_for(settings: Settings) -> Database:
    """The database named in the settings, opened (and migrated) once per process."""
    path = settings.resolve(settings.paths.database).resolve()
    with _databases_guard:
        if path not in _databases:
            _databases[path] = Database(path)
        return _databases[path]
