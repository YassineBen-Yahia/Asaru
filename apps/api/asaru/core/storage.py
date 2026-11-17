"""Project folders and JSON persistence. Thin repository layer: swap for SQLite later."""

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

from asaru.core.schemas import Decision, Point, Project


@dataclass(frozen=True)
class ProjectPaths:
    root: Path

    @property
    def project_json(self) -> Path: return self.root / "project.json"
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
    def points(self) -> Path: return self.root / "points.json"
    @property
    def decisions(self) -> Path: return self.root / "decisions.json"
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
    # (the API's progress stream reads project.json continuously): retry briefly.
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
    def __init__(self, root: Path):
        self.root = Path(root)

    def paths(self, project_id: str) -> ProjectPaths:
        return ProjectPaths(self.root / project_id)

    def new_id(self, video: Path) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", video.stem.lower()).strip("-") or "projet"
        base = f"{slug}-{datetime.now():%Y%m%d-%H%M%S}"
        pid, i = base, 1
        while (self.root / pid).exists():
            i += 1
            pid = f"{base}-{i}"
        return pid

    def exists(self, project_id: str) -> bool:
        return self.paths(project_id).project_json.exists()

    def list_ids(self) -> list[str]:
        if not self.root.exists():
            return []
        return sorted(d.name for d in self.root.iterdir() if (d / "project.json").exists())

    def delete(self, project_id: str) -> None:
        """Remove the project folder (video, artifacts, export). Irreversible."""
        root = self.paths(project_id).root
        # Guard: only ever delete a direct child of the storage root.
        if root.resolve().parent != self.root.resolve():
            raise ValueError(f"Identifiant de projet invalide : {project_id}")
        if root.exists():
            shutil.rmtree(root)

    def create(self, project: Project) -> ProjectPaths:
        p = self.paths(project.id)
        for d in (p.root, p.keyframes, p.cache, p.export, p.work):
            d.mkdir(parents=True, exist_ok=True)
        self.save_project(project)
        if not p.points.exists():
            self.save_points(project.id, [])
        return p

    def save_project(self, project: Project) -> None:
        write_json(self.paths(project.id).project_json, project.model_dump(mode="json"))

    def load_project(self, project_id: str) -> Project:
        p = self.paths(project_id).project_json
        if not p.exists():
            raise FileNotFoundError(f"Projet introuvable : {project_id} (cherché dans {self.root})")
        return Project.model_validate(read_json(p))

    def save_points(self, project_id: str, points: list[Point]) -> None:
        write_json(self.paths(project_id).points, [pt.model_dump(mode="json") for pt in points])

    def load_points(self, project_id: str) -> list[Point]:
        return [Point.model_validate(d) for d in read_json(self.paths(project_id).points, [])]

    def append_decisions(self, project_id: str, decisions: list[Decision]) -> None:
        path = self.paths(project_id).decisions
        existing = read_json(path, [])
        existing += [d.model_dump(mode="json") for d in decisions]
        write_json(path, existing)

    def load_decisions(self, project_id: str) -> list[Decision]:
        return [Decision.model_validate(d) for d in read_json(self.paths(project_id).decisions, [])]

    def save_artifact(self, project_id: str, filename: str, data: Any) -> Path:
        path = self.paths(project_id).root / filename
        write_json(path, data)
        return path

    def load_artifact(self, project_id: str, filename: str, default: Any = None) -> Any:
        return read_json(self.paths(project_id).root / filename, default)
