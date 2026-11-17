"""Project storage: rows in SQLite (project, points, decisions), media and artifacts on disk."""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from asaru.core.config import Settings
from asaru.core.db import Database, database_for
from asaru.core.schemas import Decision, Point, Project


@dataclass(frozen=True)
class ProjectPaths:
    """Files of a project. Project, points and decisions live in the database, not here."""

    root: Path

    @property
    def video(self) -> Path: return self.root / "video.mp4"
    @property
    def audio(self) -> Path: return self.root / "audio.wav"
    @property
    def keyframes(self) -> Path: return self.root / "keyframes"
    @property
    def transcript(self) -> Path: return self.root / "transcript.json"
    @property
    def subtitles(self) -> Path: return self.root / "subtitles_fr.json"
    @property
    def cache(self) -> Path: return self.root / "cache"
    @property
    def export(self) -> Path: return self.root / "export"
    @property
    def work(self) -> Path: return self.root / "work"


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    # On Windows the atomic replace fails while another thread is reading the target
    # (e.g. a JSON artifact being read while it is rewritten): retry briefly.
    for attempt in range(20):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.025)


def read_json(path: Path, default: Any = None) -> Any:
    for attempt in range(20):
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except PermissionError:  # Windows: file being replaced by a writer at this instant
            if attempt == 19:
                raise
            time.sleep(0.025)


class ProjectRepository:
    def __init__(self, root: Path, db: Database):
        self.root = Path(root)
        self.db = db

    def paths(self, project_id: str) -> ProjectPaths:
        return ProjectPaths(self.root / project_id)

    def new_id(self, video: Path) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", video.stem.lower()).strip("-") or "projet"
        base = f"{slug}-{datetime.now():%Y%m%d-%H%M%S}"
        pid, i = base, 1
        while self.exists(pid) or (self.root / pid).exists():
            i += 1
            pid = f"{base}-{i}"
        return pid

    def exists(self, project_id: str) -> bool:
        with self.db.connect() as con:
            return con.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is not None

    def list_ids(self, owner_id: str | None = None) -> list[str]:
        """All project IDs, or only those of the given owner."""
        with self.db.connect() as con:
            if owner_id is None:
                rows = con.execute("SELECT id FROM projects ORDER BY id")
            else:
                rows = con.execute("SELECT id FROM projects WHERE owner_id = ? ORDER BY id", (owner_id,))
            return [r[0] for r in rows]

    def delete(self, project_id: str) -> None:
        """Remove the project rows and folder (video, artifacts, export). Irreversible."""
        root = self.paths(project_id).root
        # Guard: only ever delete a direct child of the storage root.
        if root.resolve().parent != self.root.resolve():
            raise ValueError(f"Identifiant de projet invalide : {project_id}")
        with self.db.connect() as con:  # points and decisions follow (ON DELETE CASCADE)
            con.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        if root.exists():
            shutil.rmtree(root)

    def create(self, project: Project) -> ProjectPaths:
        p = self.paths(project.id)
        for d in (p.root, p.keyframes, p.cache, p.export, p.work):
            d.mkdir(parents=True, exist_ok=True)
        self.save_project(project)
        return p

    def save_project(self, project: Project) -> None:
        with self.db.connect() as con:
            con.execute(
                "INSERT INTO projects (id, created_at, data, owner_id) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET data = excluded.data, owner_id = excluded.owner_id",
                (project.id, project.created_at, project.model_dump_json(), project.owner_id),
            )

    def load_project(self, project_id: str) -> Project:
        with self.db.connect() as con:
            row = con.execute("SELECT data FROM projects WHERE id = ?", (project_id,)).fetchone()
        if row is None:
            raise FileNotFoundError(f"Projet introuvable : {project_id}")
        return Project.model_validate_json(row[0])

    def save_points(self, project_id: str, points: list[Point]) -> None:
        """Replace the project's points in one transaction (readers never see a half-written list)."""
        with self.db.connect() as con:
            con.execute("DELETE FROM points WHERE project_id = ?", (project_id,))
            con.executemany(
                "INSERT INTO points (project_id, id, ordre, type, status, data) VALUES (?, ?, ?, ?, ?, ?)",
                [(project_id, p.id, i, p.type.value, p.status.value, p.model_dump_json())
                 for i, p in enumerate(points)],
            )

    def load_points(self, project_id: str) -> list[Point]:
        with self.db.connect() as con:
            rows = con.execute("SELECT data FROM points WHERE project_id = ? ORDER BY ordre",
                               (project_id,)).fetchall()
        return [Point.model_validate_json(r[0]) for r in rows]

    def append_decisions(self, project_id: str, decisions: list[Decision]) -> None:
        with self.db.connect() as con:
            con.executemany("INSERT INTO decisions (project_id, point_id, data) VALUES (?, ?, ?)",
                            [(project_id, d.point_id, d.model_dump_json()) for d in decisions])

    def load_decisions(self, project_id: str) -> list[Decision]:
        with self.db.connect() as con:
            rows = con.execute("SELECT data FROM decisions WHERE project_id = ? ORDER BY seq",
                               (project_id,)).fetchall()
        return [Decision.model_validate_json(r[0]) for r in rows]

    def save_artifact(self, project_id: str, filename: str, data: Any) -> Path:
        path = self.paths(project_id).root / filename
        write_json(path, data)
        return path

    def load_artifact(self, project_id: str, filename: str, default: Any = None) -> Any:
        return read_json(self.paths(project_id).root / filename, default)


def open_repository(settings: Settings) -> ProjectRepository:
    return ProjectRepository(settings.resolve(settings.paths.storage), database_for(settings))
