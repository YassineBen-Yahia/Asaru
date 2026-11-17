"""Request and response models of the HTTP API (the pipeline contract lives in core/schemas.py)."""

from __future__ import annotations

from collections import Counter
from typing import Literal

from pydantic import BaseModel

from asaru.core.schemas import LibrarySound, Point, Project, Status, SubtitleLine
from asaru.export.passport import processing_mode

TERMINAL_STATUSES = {"analyse", "valide", "exporte", "echec"}


class ModuleInfo(BaseModel):
    id: str
    requires: list[str]  # other selectable modules that get enabled with this one


class SystemInfo(BaseModel):
    version: str
    fake_mode: bool
    cloud_allowed: bool
    providers: dict[str, str]
    modules: list[ModuleInfo]


class ProjectStats(BaseModel):
    jobs_total: int
    jobs_done: int
    current_job: str | None
    points_total: int
    by_type: dict[str, int]
    by_status: dict[str, int]
    processing_mode: str | None  # "cloud" / "local" / "simulé …" once a model was called
    exported: bool


class ProjectOut(BaseModel):
    project: Project
    stats: ProjectStats


class DecisionIn(BaseModel):
    decision: Literal["approuve", "reecrit", "rejete"]
    proposal: dict | None = None  # required when decision == "reecrit"


class SmeIn(BaseModel):
    active: bool


class DecisionOut(BaseModel):
    point: Point
    project: ProjectOut


class CulturalNoteOut(BaseModel):
    son: Point  # the sound point, its `linked_to` updated
    note: Point  # the new (or already existing) linked `sens` point
    project: ProjectOut


class ApproveAllOut(BaseModel):
    decisions: int
    project: ProjectOut


class SubtitlesOut(BaseModel):
    lines: list[SubtitleLine]


class LibrarySoundOut(LibrarySound):
    file_available: bool


class ExportFile(BaseModel):
    name: str
    size: int


class ExportOut(BaseModel):
    info: dict  # passport["export"]: video, audio, pistes, fichiers, avertissements, duree_s
    files: list[ExportFile]
    stale: bool  # decisions changed after the last export


def project_stats(project: Project, points: list[Point]) -> ProjectStats:
    running = next((j.module for j in project.jobs if j.status == "en_cours"), None)
    return ProjectStats(
        jobs_total=len(project.jobs),
        jobs_done=sum(j.status == "termine" for j in project.jobs),
        current_job=running,
        points_total=len(points),
        by_type=dict(Counter(p.type.value for p in points)),
        by_status={s.value: sum(p.status == s for p in points) for s in Status},
        processing_mode=processing_mode(project) if project.providers_used else None,
        exported=project.export_duration_s is not None,
    )


def project_out(project: Project, points: list[Point]) -> ProjectOut:
    return ProjectOut(project=project, stats=project_stats(project, points))
