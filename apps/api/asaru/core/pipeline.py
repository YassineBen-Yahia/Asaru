"""Module registry, dependency resolution and ordered run."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from asaru.core import media
from asaru.core.asr import make_asr
from asaru.core.audio import make_audio
from asaru.core.cache import DiskCache
from asaru.core.config import Settings
from asaru.core.llm import make_llm
from asaru.core.schemas import Job, ModuleAddition, Point, Project, utcnow
from asaru.core.storage import ProjectRepository
from asaru.core.vision import make_vision
from asaru.modules.base import Context, Module

log = logging.getLogger("asaru.pipeline")

SELECTABLE = ["subtitles", "culture", "foley"]


def build_registry() -> dict[str, Module]:
    from asaru.modules.culture.module import CultureModule
    from asaru.modules.foley.module import FoleyModule
    from asaru.modules.prepare.module import PrepareModule
    from asaru.modules.sound.module import SoundAnalysisModule
    from asaru.modules.transcription.module import TranscriptionModule
    from asaru.modules.translation.module import SubtitlesModule

    modules: list[Module] = [
        PrepareModule(), TranscriptionModule(), SubtitlesModule(), CultureModule(),
        SoundAnalysisModule(), FoleyModule(),
    ]
    return {m.name: m for m in modules}


class DependencyError(ValueError):
    pass


def resolve(selected: list[str], registry: dict[str, Module]) -> tuple[list[str], list[ModuleAddition]]:
    """Return (run order, modules added automatically with the reason)."""
    unknown = [s for s in selected if s not in SELECTABLE]
    if unknown:
        raise DependencyError(
            f"Module(s) inconnu(s) : {', '.join(unknown)}. Choix possibles : {', '.join(SELECTABLE)}."
        )
    if not selected:
        raise DependencyError("Aucun module sélectionné.")

    order: list[str] = []
    added: list[ModuleAddition] = []
    visiting: set[str] = set()

    def visit(name: str, required_by: str | None) -> None:
        if name in order:
            return
        if name in visiting:
            raise DependencyError(f"Dépendance circulaire autour de « {name} ».")
        if name not in registry:
            raise DependencyError(f"Module requis introuvable : {name}")
        visiting.add(name)
        if required_by is not None and name not in selected:
            added.append(ModuleAddition(module=name, required_by=required_by))
        for dep in registry[name].requires:
            visit(dep, name)
        visiting.discard(name)
        order.append(name)

    for name in SELECTABLE:  # canonical order, independent of how the user typed it
        if name in selected:
            visit(name, None)
    return order, added


def describe_additions(added: list[ModuleAddition]) -> list[str]:
    return [f"Module « {a.module} » ajouté automatiquement : requis par « {a.required_by} »."
            for a in added]


def _upsert(points: list[Point], new: list[Point]) -> list[Point]:
    by_id = {p.id: p for p in points}
    for p in new:
        by_id[p.id] = p
    return sorted(by_id.values(), key=lambda p: p.id)


def create_project(
    video: Path,
    selected: list[str],
    settings: Settings,
    repo: ProjectRepository,
    project_id: str | None = None,
    title: str | None = None,
    rights_declared: bool = False,
    owner_id: str | None = None,
) -> Project:
    """Validate the module choice, create the project folder and import the video. No analysis."""
    media.check_ffmpeg()
    video = Path(video)
    if not video.exists():
        raise FileNotFoundError(f"Vidéo introuvable : {video}")

    registry = build_registry()
    order, added = resolve(selected, registry)

    pid = project_id or repo.new_id(video)
    if repo.exists(pid):
        raise FileExistsError(f"Le projet {pid} existe déjà.")
    project = Project(
        id=pid,
        title=title or video.stem,
        source_video=video.name,
        modules_selected=[s for s in SELECTABLE if s in selected],
        modules_resolved=order,
        modules_added=added,
        jobs=[Job(module=m) for m in order],
        cloud_allowed=settings.privacy.cloud_allowed,
        rights_declared_at=utcnow() if rights_declared else None,
        owner_id=owner_id,
    )
    paths = repo.create(project)
    try:
        media.import_video(video, paths.video)
        project.duration_s = media.duration(paths.video)
    except Exception:
        repo.delete(pid)  # never leave a half-imported project behind
        raise
    repo.save_project(project)
    return project


def run_pipeline(
    video: Path,
    selected: list[str],
    settings: Settings,
    repo: ProjectRepository,
    project_id: str | None = None,
    echo=print,
) -> Project:
    """Create the project and analyse it in one call (tests, scripts)."""
    project = create_project(video, selected, settings, repo, project_id=project_id)
    for line in describe_additions(project.modules_added):
        echo(line)
    echo("Ordre d'exécution : " + " → ".join(project.modules_resolved))
    return analyse_project(project.id, settings, repo, echo=echo)


def analyse_project(project_id: str, settings: Settings, repo: ProjectRepository, echo=print) -> Project:
    """Run every module of an existing project in order, persisting progress after each step."""
    registry = build_registry()
    project = repo.load_project(project_id)
    pid, paths = project.id, repo.paths(project_id)
    project.status = "en_analyse"
    repo.save_project(project)

    cache = DiskCache(paths.cache)
    ctx = Context(
        project=project,
        paths=paths,
        settings=settings,
        logger=logging.getLogger(f"asaru.{pid}"),
        llm_factory=lambda: make_llm(settings, cache),
        asr_factory=lambda: make_asr(settings, cache),
        vision_factory=lambda: make_vision(settings, cache),
        audio_factory=lambda: make_audio(settings),
    )

    for job in project.jobs:
        module = registry[job.module]
        job.status, job.started_at = "en_cours", utcnow()
        repo.save_project(project)
        t0 = time.perf_counter()
        try:
            new_points = module.run(ctx)
        except Exception as exc:
            job.status, job.error = "echec", f"{type(exc).__name__}: {exc}"
            job.finished_at = utcnow()
            job.duration_s = round(time.perf_counter() - t0, 3)
            project.status = "echec"
            _record_providers(project, ctx)
            repo.save_project(project)
            raise
        job.duration_s = round(time.perf_counter() - t0, 3)
        job.status, job.finished_at, job.n_points = "termine", utcnow(), len(new_points)
        ctx.points = _upsert(ctx.points, new_points)
        for filename, data in ctx.artifacts.items():
            repo.save_artifact(pid, filename, data)
        ctx.artifacts.clear()
        repo.save_points(pid, ctx.points)
        _record_providers(project, ctx)
        repo.save_project(project)
        echo(f"  ✓ {job.module:<15} {len(new_points):>3} point(s)  [{job.duration_s:.2f} s]")

    project.status = "analyse"
    repo.save_project(project)
    return project


def recover_interrupted(repo: ProjectRepository) -> list[str]:
    """Mark analyses cut short (or never started) by a server stop as failed (called at API start-up)."""
    recovered = []
    for pid in repo.list_ids():
        project = repo.load_project(pid)
        if project.status not in ("cree", "en_analyse"):
            continue
        # The first unfinished job carries the error; later ones stay "en_attente" (never started).
        job = next((j for j in project.jobs if j.status in ("en_cours", "en_attente")), None)
        if job is not None:
            job.status, job.finished_at = "echec", utcnow()
            job.error = "Analyse interrompue : le serveur s'est arrêté pendant le traitement."
        project.status = "echec"
        repo.save_project(project)
        recovered.append(pid)
    return recovered


def _record_providers(project: Project, ctx: Context) -> None:
    used = []
    for client in (ctx._asr, ctx._llm, ctx._vision, ctx._audio):
        if client is not None and client.used:
            used.append(client.info())
    known = {(u["role"], u["provider"], u["model"]) for u in project.providers_used}
    for u in used:
        if (u["role"], u["provider"], u["model"]) not in known:
            project.providers_used.append(u)
