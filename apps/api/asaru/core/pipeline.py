"""Module registry, dependency resolution and ordered run."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from asaru.core import media
from asaru.core.asr import make_asr
from asaru.core.audio import make_audio
from asaru.core.cache import DiskCache
from asaru.core.concepts import make_concept_tagger
from asaru.core.config import Settings
from asaru.core.energy import GpuEnergyTracker
from asaru.core.llm import make_llm
from asaru.core.schemas import Job, ModuleAddition, Point, Project, utcnow
from asaru.core.storage import ProjectRepository
from asaru.core.vision import make_vision
from asaru.modules.base import Context, Module
from asaru.modules.foley.search import make_sound_search
from asaru.modules.prepare.module import prepare_audio

log = logging.getLogger("asaru.pipeline")

SELECTABLE = ["subtitles", "culture", "foley"]
# Where a module's output is kept, to hand it to a later module when it ran in an earlier analysis.
OUTPUT_ARTIFACTS = {"transcription": "transcript.json", "sound_analysis": "sound_events.json"}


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
    if not selected:  # importing without any analysis is allowed: the user may work by hand
        return [], []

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
        if not order:
            # No analysis asked: nothing runs and nothing is billed. Only the film's sound is extracted (ffmpeg, no
            # model) so the timeline can draw its waveform; a later analysis runs `prepare` in full.
            prepare_audio(paths.video, paths.audio, settings.prepare.sample_rate, project.duration_s,
                          logging.getLogger(f"asaru.{pid}"))
            project.status = "importe"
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
    """Run the pending modules of an existing project in order, persisting progress after each step.

    A project that already holds work (hand-made, or from an earlier analysis: `statut_avant_analyse`) keeps all
    of it: the points are loaded and the new ones get ids never used before, the finished jobs are not run again,
    and the status it had comes back at the end, failure included."""
    registry = build_registry()
    project = repo.load_project(project_id)
    pid, paths = project.id, repo.paths(project_id)
    before = project.statut_avant_analyse
    project.status = "en_analyse"
    repo.save_project(project)

    cache = DiskCache(paths.cache)
    existing = repo.load_points(pid)
    used = [d.point_id for d in repo.load_decisions(pid)]
    ctx = Context(
        project=project,
        paths=paths,
        settings=settings,
        logger=logging.getLogger(f"asaru.{pid}"),
        llm_factory=lambda: make_llm(settings, cache),
        asr_factory=lambda: make_asr(settings, cache),
        points=existing,
        next_id=max((int(i.split("_")[1]) for i in [*(p.id for p in existing), *used]), default=0) + 1,
        vision_factory=lambda: make_vision(settings, cache),
        audio_factory=lambda: make_audio(settings),
        concepts_factory=lambda: make_concept_tagger(settings),
        sound_search_factory=lambda: make_sound_search(settings),
    )
    # What a failed late analysis puts back (see the except branch).
    kept_points = list(existing)
    kept_subtitles = repo.load_artifact(pid, "subtitles_fr.json")
    kept_resolved = list(project.modules_resolved)
    kept_done = {j.module for j in project.jobs if j.status == "termine"}
    for job in project.jobs:  # outputs of modules that ran in an earlier analysis
        artifact = OUTPUT_ARTIFACTS.get(job.module)
        if job.status == "termine" and artifact and (data := repo.load_artifact(pid, artifact)) is not None:
            ctx.outputs[job.module] = data

    for job in project.jobs:
        if job.status == "termine":
            continue
        module = registry[job.module]
        job.status, job.started_at = "en_cours", utcnow()
        repo.save_project(project)
        t0 = time.perf_counter()
        energy = GpuEnergyTracker()
        energy.start()
        try:
            new_points = module.run(ctx)
        except Exception as exc:
            job.status, job.error = "echec", f"{type(exc).__name__}: {exc}"
            job.finished_at = utcnow()
            job.duration_s = round(time.perf_counter() - t0, 3)
            if before is not None:
                # An analysis added to a project that held work must not lock it, and since the whole analysis is
                # refunded it must leave nothing behind: points, subtitles and modules go back to what they were.
                repo.save_points(pid, kept_points)
                if kept_subtitles is None:
                    paths.subtitles.unlink(missing_ok=True)
                else:
                    repo.save_artifact(pid, "subtitles_fr.json", kept_subtitles)
                project.modules_resolved = kept_resolved
                project.jobs = [j for j in project.jobs if j is job or j.module in kept_done]
            project.status = "echec" if before is None else before
            project.statut_avant_analyse = None
            _record_providers(project, ctx)
            repo.save_project(project)
            raise
        finally:
            measurement = energy.stop()
            measurement["module"] = job.module
            measurement["duration_s"] = round(time.perf_counter() - t0, 3)
            project.energy.setdefault("modules", []).append(measurement)
            # Persist the measurement too when the module itself failed.
            repo.save_project(project)
        job.duration_s = round(time.perf_counter() - t0, 3)
        job.status, job.finished_at, job.n_points = "termine", utcnow(), len(new_points)
        if job.module not in project.modules_resolved:  # a module added after the import
            project.modules_resolved.append(job.module)
        ctx.points = _upsert(ctx.points, new_points)
        for filename, data in ctx.artifacts.items():
            repo.save_artifact(pid, filename, data)
        ctx.artifacts.clear()
        repo.save_points(pid, ctx.points)
        _record_providers(project, ctx)
        repo.save_project(project)
        echo(f"  ✓ {job.module:<15} {len(new_points):>3} point(s)  [{job.duration_s:.2f} s]")

    # Hand work or a kit already made: exported/validated becomes « valide » (the kit no longer matches the
    # project), anything else stays as it was; a project that held nothing is now « analyse ».
    project.status = "analyse" if before in (None, "importe", "analyse") else "valide"
    project.statut_avant_analyse = None
    project.debit_analyse = None  # the analysis succeeded: its debit stays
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
        # An analysis added to a project that held work gives it back its status (see `analyse_project`).
        project.status = project.statut_avant_analyse or "echec"
        project.statut_avant_analyse = None
        repo.save_project(project)
        recovered.append(pid)
    return recovered


def _record_providers(project: Project, ctx: Context) -> None:
    used = []
    optional = (getattr(ctx, "_concepts", None), getattr(ctx, "_sound_search", None))  # local vision-local models
    # A Groq client also lists its local fallback when it answered (core/fallback.py): both appear in the passport.
    fallbacks = tuple(getattr(c, "fallback", None) for c in (ctx._llm, ctx._vision))
    for client in (ctx._asr, ctx._llm, ctx._vision, ctx._audio, *optional, *fallbacks):
        if client is not None and client.used:
            used.append(client.info())
    known = {(u["role"], u["provider"], u["model"]) for u in project.providers_used}
    for u in used:
        if (u["role"], u["provider"], u["model"]) not in known:
            project.providers_used.append(u)
