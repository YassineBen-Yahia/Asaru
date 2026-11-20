"""Projects: import, analysis (and its live progress), video, waveform and transcript."""

from __future__ import annotations

import asyncio
import shutil
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent

from asaru.accounts.store import Account
from asaru.api.account_routes import accept_analysis_cost
from asaru.api.deps import AccountDep, RepoDep, RunnerDep, SettingsDep, current_account
from asaru.api.models import (
    TERMINAL_STATUSES,
    ProjectOut,
    RelaunchIn,
    project_out,
)
from asaru.api.project_access import (
    load_project,
    owned_project,
)
from asaru.billing.ledger import debit_analysis
from asaru.core import media
from asaru.core.config import Settings
from asaru.core.db import database_for
from asaru.core.pipeline import SELECTABLE, build_registry, create_project, resolve
from asaru.core.schemas import Job, Project
from asaru.core.storage import ProjectRepository
from asaru.core.waveform import CACHE_NAME, film_peaks

# Every route here needs a session (401 otherwise); the public ones live in public_routes.py.
router = APIRouter(prefix="/api", dependencies=[Depends(current_account)])

SSE_POLL_S = 0.4


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(repo: RepoDep, account: AccountDep) -> list[ProjectOut]:
    out = [project_out(repo.load_project(pid), repo.load_points(pid)) for pid in repo.list_ids(owner_id=account.id)]
    return sorted(out, key=lambda p: p.project.created_at, reverse=True)


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create(
    settings: SettingsDep,
    repo: RepoDep,
    runner: RunnerDep,
    account: AccountDep,
    video: Annotated[UploadFile, File(description="Clip vidéo à importer")],
    rights_declared: Annotated[bool, Form(description="L'utilisateur déclare avoir les droits sur le clip")],
    cout_accepte: Annotated[int, Form(description="Coût de l'analyse affiché, en crédits (0 sans analyse)")],
    modules: Annotated[list[str] | None, Form(description="subtitles, culture, foley (aucune : import seul)")] = None,
    title: Annotated[str | None, Form(max_length=200)] = None,
) -> ProjectOut:
    """Spec 7.5: probe, check the accepted cost (409) and the balance (402), import, then debit. A refused
    debit leaves nothing behind; a file that is not a video fails at the probe, before any debit.

    No module chosen: the clip is only imported (status `importe`), nothing runs and nothing is billed."""
    if not rights_declared:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Déclarez vos droits sur le clip avant de l'importer.")
    selected = [m.strip() for item in modules or [] for m in item.split(",") if m.strip()]
    order, _ = resolve(selected, build_registry())  # fail fast on an invalid choice, before saving the upload

    name = Path(video.filename or "clip.mp4").name
    upload_dir = repo.root / ".uploads" / uuid.uuid4().hex
    upload_dir.mkdir(parents=True, exist_ok=True)
    tmp = upload_dir / name
    try:
        with tmp.open("wb") as fh:
            shutil.copyfileobj(video.file, fh, length=1024 * 1024)
        try:
            info = media.probe(tmp)
        except media.MediaError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Ce fichier n'est pas une vidéo lisible.") from exc
        if not any(s.get("codec_type") == "video" for s in info.get("streams", [])):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Ce fichier ne contient pas de piste vidéo.")
        try:
            duration_s = float(info["format"]["duration"])
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "La durée de ce clip est illisible.") from exc
        cost = accept_analysis_cost(cout_accepte, account, duration_s, order, settings)
        project = create_project(tmp, selected, settings, repo,
                                 title=(title or "").strip() or None, rights_declared=True, owner_id=account.id)
    finally:
        shutil.rmtree(upload_dir, ignore_errors=True)

    try:
        _debit_analysis(project, account, cost, settings)
    except Exception:
        # Balance spent meanwhile (InsufficientCredits) or any other failure: no debit happened, so nothing is kept.
        repo.delete(project.id)
        raise
    if order:
        runner.start(project.id)
    return project_out(repo.load_project(project.id), repo.load_points(project.id))


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, repo: RepoDep, account: AccountDep) -> ProjectOut:
    project = load_project(project_id, repo, account)
    return project_out(project, repo.load_points(project_id))


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: str, repo: RepoDep, runner: RunnerDep, account: AccountDep) -> None:
    load_project(project_id, repo, account)
    if runner.is_running(project_id):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "L'analyse est en cours : attendez la fin avant de supprimer le projet.")
    with runner.lock(project_id):
        repo.delete(project_id)


def _debit_analysis(project: Project, account: Account, cost: int, settings: Settings) -> int | None:
    """Debits the analysis in one BEGIN IMMEDIATE transaction; raises InsufficientCredits (402).
    Returns the ledger entry, or None when it costs nothing."""
    if cost <= 0:
        return None
    with database_for(settings).connect(immediate=True) as con:
        return debit_analysis(con, account.id, project.id, cost, project.title)


@router.post("/projects/{project_id}/analyse", response_model=ProjectOut)
def retry_analysis(project_id: str, body: RelaunchIn, settings: SettingsDep, repo: RepoDep, runner: RunnerDep,
                   account: AccountDep) -> ProjectOut:
    """Two uses, both costed and checked like an upload (409 if the price moved, 402 if the balance is short):
    - relaunch a failed analysis on the clip already imported (e.g. after fixing an API key; the failed one was
      refunded), which runs again the modules it had;
    - add analyses (`modules`) to a project that is not failing, e.g. one imported without analysis. What is
      already there (points, decisions, subtitles written by hand) is kept; the AI's points are added beside it,
      and a module already run is not run (or paid) again."""
    with runner.lock(project_id):
        project = load_project(project_id, repo, account)
        if runner.is_running(project_id) or project.status in ("cree", "en_analyse"):
            raise HTTPException(status.HTTP_409_CONFLICT, "Une analyse est déjà en cours sur ce projet.")
        if project.status == "echec":
            cost = accept_analysis_cost(body.cout_accepte, account, project.duration_s or 0,
                                        project.modules_resolved, settings)
            _debit_analysis(project, account, cost, settings)
            project.jobs = [Job(module=j.module) for j in project.jobs]
            project.status = "cree"
            repo.save_project(project)
            repo.save_points(project_id, [])  # nothing could have been decided on a failed analysis
        else:
            _add_analyses(project, body, account, settings, repo)
    runner.start(project_id)
    return project_out(repo.load_project(project_id), repo.load_points(project_id))


def _add_analyses(project: Project, body: RelaunchIn, account: Account, settings: Settings,
                  repo: ProjectRepository) -> None:
    """Prepares an analysis added to a project that holds work (see `retry_analysis`); runs under the project lock."""
    asked = [m.strip() for m in body.modules if m.strip()]
    if not asked:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Seule une analyse en échec peut être relancée : choisissez les analyses à ajouter.")
    order, added = resolve(asked, build_registry())  # 422 on an unknown module
    done = {j.module for j in project.jobs if j.status == "termine"}
    again = [m for m in asked if m in done]
    if again:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Cette analyse a déjà été faite sur ce projet : {', '.join(again)}.")
    if "subtitles" in asked and (repo.load_artifact(project.id, "subtitles_fr.json") or {}).get("lines"):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Ce projet a déjà des sous-titres : l'analyse des sous-titres les remplacerait.")
    cost = accept_analysis_cost(body.cout_accepte, account, project.duration_s or 0, order, settings)
    debit = _debit_analysis(project, account, cost, settings)

    project.jobs = [j for j in project.jobs if j.status == "termine"] + [Job(module=m) for m in order if m not in done]
    project.modules_selected = [m for m in SELECTABLE if m in {*project.modules_selected, *asked}]
    known = {a.module for a in project.modules_added}
    project.modules_added += [a for a in added if a.module not in done and a.module not in known]
    project.statut_avant_analyse, project.status = project.status, "cree"
    project.debit_analyse = debit or 0  # 0: nothing was debited, so a failure refunds nothing
    repo.save_project(project)


@router.get("/projects/{project_id}/events", response_class=EventSourceResponse)
async def project_events(project_id: str, request: Request, repo: RepoDep,
                         _: Annotated[Project, Depends(owned_project)]) -> AsyncIterator[ServerSentEvent]:
    """Streams the project (with progress stats) each time it changes; ends once analysis is over.

    The ownership check is a dependency: it answers 404 before the stream starts."""

    def read() -> ProjectOut | None:
        if not repo.exists(project_id):
            return None
        return project_out(repo.load_project(project_id), repo.load_points(project_id))

    last = None
    while not await request.is_disconnected():
        snapshot = await asyncio.to_thread(read)
        if snapshot is None:
            yield ServerSentEvent(event="deleted", data={"id": project_id})
            return
        dumped = snapshot.model_dump(mode="json")
        if dumped != last:
            last = dumped
            yield ServerSentEvent(event="project", data=dumped)
        if snapshot.project.status in TERMINAL_STATUSES:
            yield ServerSentEvent(event="done", data={"status": snapshot.project.status})
            return
        await asyncio.sleep(SSE_POLL_S)


@router.get("/projects/{project_id}/video")
def project_video(project_id: str, repo: RepoDep, account: AccountDep) -> FileResponse:
    load_project(project_id, repo, account)
    path = repo.paths(project_id).video
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vidéo introuvable.")
    return FileResponse(path, media_type="video/mp4")


@router.get("/projects/{project_id}/waveform")
def project_waveform(project_id: str, repo: RepoDep, account: AccountDep) -> Response:
    """Peaks of the film's audio for the timeline: one byte (0-255) per 1/20 second (`waveform.PEAKS_PER_SECOND`)."""
    load_project(project_id, repo, account)
    paths = repo.paths(project_id)
    try:
        peaks = film_peaks(paths.audio, paths.root / CACHE_NAME)
    except FileNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ce film n'a pas de piste audio à dessiner.") from None
    return Response(peaks, media_type="application/octet-stream")




@router.get("/projects/{project_id}/transcript")
def project_transcript(project_id: str, repo: RepoDep, account: AccountDep) -> dict:
    load_project(project_id, repo, account)
    data = repo.load_artifact(project_id, "transcript.json")
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pas de transcription pour ce projet.")
    return data


# --- points and decisions -------------------------------------------------------------------
