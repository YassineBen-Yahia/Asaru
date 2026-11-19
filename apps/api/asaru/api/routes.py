"""HTTP routes behind a session. Every user-facing message is in French, like the rest of Asaru."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import uuid
import zipfile
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from starlette.background import BackgroundTask

from asaru.accounts.store import Account, embargo_suspended
from asaru.api.account_routes import accept_analysis_cost
from asaru.api.deps import AccountDep, RepoDep, RunnerDep, SettingsDep, current_account
from asaru.api.models import (
    TERMINAL_STATUSES,
    ApproveAllOut,
    DecisionIn,
    DecisionOut,
    ExportFile,
    ExportIn,
    ExportOut,
    ExportQuoteOut,
    IntervalIn,
    LibrarySoundOut,
    LicenceOut,
    LicencesOut,
    ManualNoteIn,
    ManualSoundIn,
    PointsChangeOut,
    PriceIn,
    ProjectOut,
    RegistreStatut,
    RelaunchIn,
    SmeIn,
    SoundSuggestionsIn,
    SoundSuggestionsOut,
    SubtitleEditIn,
    SubtitleNewIn,
    SubtitlesOut,
    project_out,
)
from asaru.billing.errors import InsufficientCredits, PaidSoundLocked, QuoteChanged
from asaru.billing.export import (
    ExportQuote,
    buy_licence,
    charge_export,
    licences_for_project,
    placed_sounds,
    plan_licences,
    quote_export,
    sound_cost,
)
from asaru.billing.ledger import debit_analysis, free_credits_left, sound_budget
from asaru.billing.pricing import sound_price
from asaru.core import media
from asaru.core.config import Settings
from asaru.core.db import database_for
from asaru.core.pipeline import SELECTABLE, build_registry, create_project, resolve
from asaru.core.schemas import Job, LibrarySound, Point, PointType, Project, SoundNote, SubtitleLine, utcnow
from asaru.core.storage import ProjectRepository, read_json
from asaru.core.waveform import CACHE_NAME, film_peaks
from asaru.export.kit import STAGING, build_kit, publish_kit, restore_kit, set_aside_kit, staging_dir
from asaru.export.passport import PublicInfo
from asaru.library.note import NoteRequest, NoteSuggestion, suggest_note
from asaru.library.preview import tagged_preview
from asaru.library.publish import (
    NotOwner,
    PublishError,
    SoundSubmission,
    check_sme,
    publish_sound,
    set_price,
    withdraw_consent,
    withdraw_sound,
)
from asaru.library.store import sound_store
from asaru.library.suggest import suggest_sounds
from asaru.modules.culture.glossary import load_glossary
from asaru.modules.foley.library import load_library, searchable, sound_path
from asaru.registry import store as registry
from asaru.validation import subtitles as subtitle_edit
from asaru.validation.links import SoundWithdrawnError, approve_all, decide, set_sme, sync_sound_notes
from asaru.validation.manual import (
    ManualSoundError,
    add_manual_note,
    add_manual_sound,
    check_gain,
    check_interval,
    move_point,
    remove_manual_sound,
)

# Every route here needs a session (401 otherwise); the public ones live in public_routes.py.
router = APIRouter(prefix="/api", dependencies=[Depends(current_account)])
log = logging.getLogger("asaru.api")

PROJECT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
SOUND_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,80}$")
SSE_POLL_S = 0.4
# A point the user is looking at that no longer exists (deleted in another tab, undone).
MISSING_ITEM = "Élément introuvable : il a peut-être été supprimé."


def load_project(project_id: str, repo: ProjectRepository, account: Account) -> Project:
    """The project, if it belongs to the account. Someone else's (or an ownerless one) answers the same 404
    as a missing one, so its existence is not revealed."""
    not_found = HTTPException(status.HTTP_404_NOT_FOUND, "Projet introuvable : il a peut-être été supprimé.")
    if not PROJECT_ID.match(project_id) or not repo.exists(project_id):
        raise not_found
    project = repo.load_project(project_id)
    if project.owner_id != account.id:
        raise not_found
    return project


def owned_project(project_id: str, repo: RepoDep, account: AccountDep) -> Project:
    """`load_project` as a dependency, for routes whose body runs only once the response has started (SSE)."""
    return load_project(project_id, repo, account)


def ensure_editable(project: Project) -> None:
    if project.status in ("cree", "en_analyse"):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "L'analyse est en cours : attendez qu'elle se termine pour modifier le projet.")
    if project.status == "echec":
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "L'analyse a échoué : ce projet ne peut pas être modifié.")


def mark_edited(project: Project, repo: ProjectRepository) -> None:
    """Any decision after an export makes the kit stale until the next export."""
    project.status = "valide"
    repo.save_project(project)


# --- sound library ----------------------------------------------------------------------------


def sound_out(rec: LibrarySound, settings: Settings, account: Account) -> LibrarySoundOut:
    return LibrarySoundOut(
        **rec.model_dump(exclude={"owner_id"}), file_available=sound_path(rec, settings).exists(),
        prix_detail=sound_price(rec, settings.billing),
        est_a_moi=rec.owner_id is not None and rec.owner_id == account.id,
    )


def load_sound(sound_id: str, settings: Settings) -> LibrarySound:
    rec = sound_store(settings).get(sound_id) if SOUND_ID.match(sound_id) else None
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Son introuvable : il n'est plus dans la bibliothèque.")
    return rec


@router.get("/library", response_model=list[LibrarySoundOut])
def library(settings: SettingsDep, account: AccountDep) -> list[LibrarySoundOut]:
    """Every sound, withdrawn ones included (with their status)."""
    return [sound_out(rec, settings, account) for rec in load_library(settings).values()]


@router.post("/library", response_model=LibrarySoundOut, status_code=status.HTTP_201_CREATED)
def publish(
    settings: SettingsDep,
    account: AccountDep,
    audio: Annotated[UploadFile, File(description="Enregistrement (WAV, MP3, FLAC, OGG, M4A)")],
    titre: Annotated[str, Form()] = "",
    description: Annotated[str, Form()] = "",
    tags: Annotated[list[str] | None, Form(description="Mots-clés (répétés ou séparés par des virgules)")] = None,
    lieu: Annotated[str, Form()] = "",
    contexte: Annotated[str | None, Form()] = None,
    prix: Annotated[str | None, Form(description="Prix en crédits : 0 (gratuit) ou un entier")] = None,
    sme_fr: Annotated[str, Form(description="Sous-titre SME, entre crochets")] = "",
    voix_identifiables: Annotated[bool | None, Form()] = None,
    consentement_entrainement: Annotated[bool | None, Form()] = None,
    garanties: Annotated[list[str] | None, Form()] = None,
    note: Annotated[str | None, Form(description="Note culturelle décidée (JSON), facultative")] = None,
) -> LibrarySoundOut:
    """Publish a sound at once (no moderation). Every rule refused answers 422 in French."""
    try:
        decided = SoundNote.model_validate_json(note) if note else None
    except ValueError as exc:
        raise PublishError("La note culturelle est incomplète : terme et note courte sont obligatoires.") from exc
    sub = SoundSubmission(
        titre=titre, description=description, lieu=lieu, contexte=contexte, prix=prix, sme_fr=sme_fr,
        tags=[t for item in tags or [] for t in item.split(",")],
        voix_identifiables=voix_identifiables, consentement_entrainement=consentement_entrainement,
        garanties=garanties or [], note=decided,
    )
    upload_dir = settings.resolve(settings.paths.library_uploads) / ".uploads" / uuid.uuid4().hex
    upload_dir.mkdir(parents=True, exist_ok=True)
    name = Path(audio.filename or "son.wav").name
    tmp = upload_dir / "envoi"
    try:
        with tmp.open("wb") as fh:
            shutil.copyfileobj(audio.file, fh, length=1024 * 1024)
        rec = publish_sound(tmp, name, sub, settings, account)
    finally:
        shutil.rmtree(upload_dir, ignore_errors=True)
    return sound_out(rec, settings, account)


@router.post("/library/note-suggestion", response_model=NoteSuggestion)
def note_suggestion(body: NoteRequest, settings: SettingsDep) -> NoteSuggestion:
    """Proposes a cultural note for a sound being published. Nothing is saved."""
    if not body.titre.strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Donnez d'abord un titre au son.")
    return suggest_note(body, settings)


@router.get("/library/{sound_id}", response_model=LibrarySoundOut)
def get_sound(sound_id: str, settings: SettingsDep, account: AccountDep) -> LibrarySoundOut:
    return sound_out(load_sound(sound_id, settings), settings, account)


@router.get("/library/{sound_id}/audio")
def sound_audio(sound_id: str, settings: SettingsDep, repo: RepoDep, account: AccountDep,
                projet: str | None = None) -> FileResponse:
    """What anyone can listen to, served with Range. A free sound is the recording itself, nothing to protect; a
    paying one carries an audible tag (the clean file only goes to its creator and into an exported film).
    With `projet` (the editor), a sound the project holds the licence of, or the account's own, plays clean."""
    rec = load_sound(sound_id, settings)
    try:
        clean = rec.prix <= 0 or (projet is not None and _holds_licence(projet, rec, settings, repo, account))
        if clean:
            path = sound_path(rec, settings)
            if not path.is_file():
                raise FileNotFoundError(path)
        else:
            path = tagged_preview(rec, settings)
    except FileNotFoundError:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Fichier audio introuvable : l'enregistrement de ce son n'a pas encore été ajouté.",
        ) from None
    # The tagged preview is always AAC in an m4a; a clean file keeps the type of its own file.
    return FileResponse(path, media_type=None if clean else "audio/mp4")


def _holds_licence(project_id: str, rec: LibrarySound, settings: Settings, repo: ProjectRepository,
                   account: Account) -> bool:
    """Whether the account may hear `rec` clean in this project: its own sound, or the project holds the licence.
    Someone else's project answers 404, like everywhere."""
    load_project(project_id, repo, account)
    if rec.owner_id is not None and rec.owner_id == account.id:
        return True
    with database_for(settings).connect() as con:
        return rec.id in licences_for_project(con, project_id)


@router.get("/projects/{project_id}/licences", response_model=LicencesOut)
def project_licences(project_id: str, settings: SettingsDep, repo: RepoDep, account: AccountDep) -> LicencesOut:
    load_project(project_id, repo, account)
    with database_for(settings).connect() as con:
        return LicencesOut(sons=sorted(licences_for_project(con, project_id)))


@router.post("/projects/{project_id}/sons/{sound_id}/licence", response_model=LicenceOut)
def buy_sound_licence(project_id: str, sound_id: str, settings: SettingsDep, repo: RepoDep,
                      account: AccountDep) -> LicenceOut:
    """Buys a sound's licence for this project from the editor, so it can be heard without the tag. The export
    then finds it licensed and never charges it twice. 402 if the credits cannot pay it (the free sign-up
    credits never buy a paying sound), 409 for a sound withdrawn since."""
    project = load_project(project_id, repo, account)
    rec = load_sound(sound_id, settings)
    with database_for(settings).connect(immediate=True) as con:
        held = licences_for_project(con, project_id).get(rec.id)
        if held is None:
            if rec.statut == "retire":
                raise HTTPException(status.HTTP_409_CONFLICT,
                                    "Ce son a été retiré de la bibliothèque : sa licence ne peut plus être achetée.")
            if not sound_path(rec, settings).exists():
                raise HTTPException(status.HTTP_404_NOT_FOUND,
                                    "Fichier audio introuvable : l'enregistrement de ce son n'a pas encore été ajouté.")
            before = sound_cost(con, project_id, account.id, rec, settings.billing).total
            licence = buy_licence(con, project, account.id, rec, settings.billing, utcnow())
            return LicenceOut(sound_id=rec.id, licence_id=licence.id, gratuite=licence.gratuite,
                              deja_licencie=False, total=before)
    return LicenceOut(sound_id=rec.id, licence_id=held.id, gratuite=held.gratuite, deja_licencie=True, total=0)


@router.get("/library/{sound_id}/fichier")
def sound_file(sound_id: str, settings: SettingsDep, account: AccountDep) -> FileResponse:
    """The clean recording, for its creator only. Team sounds have no owner, so nobody comes through here."""
    rec = load_sound(sound_id, settings)
    if rec.owner_id is None or rec.owner_id != account.id:
        raise NotOwner
    path = sound_path(rec, settings)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier audio introuvable.")
    return FileResponse(path, filename=path.name)


@router.post("/library/{sound_id}/retirer", response_model=LibrarySoundOut)
def withdraw(sound_id: str, settings: SettingsDep, account: AccountDep) -> LibrarySoundOut:
    load_sound(sound_id, settings)
    return sound_out(withdraw_sound(sound_id, settings, account.id), settings, account)


@router.post("/library/{sound_id}/retirer-consentement", response_model=LibrarySoundOut)
def withdraw_training_consent(sound_id: str, settings: SettingsDep, account: AccountDep) -> LibrarySoundOut:
    load_sound(sound_id, settings)
    return sound_out(withdraw_consent(sound_id, settings, account.id), settings, account)


@router.put("/library/{sound_id}/prix", response_model=LibrarySoundOut)
def change_price(sound_id: str, body: PriceIn, settings: SettingsDep, account: AccountDep) -> LibrarySoundOut:
    """The creator's price in credits. Licences already sold keep theirs."""
    load_sound(sound_id, settings)
    return sound_out(set_price(sound_id, body.prix, settings, account.id), settings, account)


# --- projects -------------------------------------------------------------------------------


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


@router.get("/projects/{project_id}/subtitles", response_model=SubtitlesOut)
def project_subtitles(project_id: str, repo: RepoDep, account: AccountDep) -> SubtitlesOut:
    load_project(project_id, repo, account)
    data = repo.load_artifact(project_id, "subtitles_fr.json") or {"lines": []}
    return SubtitlesOut.model_validate(data)


def _edit_subtitles(project_id: str, repo: ProjectRepository, runner, account: Account,
                    change: Callable[[list[SubtitleLine], Project], None], creating: bool = False) -> SubtitlesOut:
    """Applies one edit to the subtitle lines under the project lock: 404 unknown line, 422 broken rule.
    `creating`: adding a line to a project with no subtitles yet (imported without analysis) starts the file."""
    with runner.lock(project_id):
        project = load_project(project_id, repo, account)
        ensure_editable(project)
        data = repo.load_artifact(project_id, "subtitles_fr.json")
        if data is None and creating:
            data = {"lines": []}
        if data is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Ce projet n'a pas de sous-titres à modifier.")
        lines = [SubtitleLine.model_validate(d) for d in data["lines"]]
        try:
            change(lines, project)
        except KeyError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, exc.args[0]) from exc
        except subtitle_edit.SubtitleError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        repo.save_artifact(project_id, "subtitles_fr.json", {**data, "lines": [ln.model_dump() for ln in lines]})
        mark_edited(project, repo)
        return SubtitlesOut(lines=lines)


@router.put("/projects/{project_id}/subtitles/{index}", response_model=SubtitlesOut)
def edit_subtitle(project_id: str, index: int, body: SubtitleEditIn, settings: SettingsDep, repo: RepoDep,
                  runner: RunnerDep, account: AccountDep) -> SubtitlesOut:
    """Rewrites the text of a line, moves or trims it, or both (times: not over a neighbour, 0.2 s at least)."""
    cfg = settings.subtitles

    def change(lines: list[SubtitleLine], project: Project) -> None:
        if body.start is not None and body.end is not None:
            subtitle_edit.retime_line(lines, index, body.start, body.end, project.duration_s)
        if body.fr is not None:
            subtitle_edit.edit_line(lines, index, body.fr, cfg.max_lines, cfg.max_chars_per_line)

    return _edit_subtitles(project_id, repo, runner, account, change)


@router.post("/projects/{project_id}/subtitles", response_model=SubtitlesOut)
def add_subtitle(project_id: str, body: SubtitleNewIn, settings: SettingsDep, repo: RepoDep, runner: RunnerDep,
                 account: AccountDep) -> SubtitlesOut:
    """Adds a line; with `restaurer`, puts back a deleted one as it was (undo)."""
    cfg = settings.subtitles

    def change(lines: list[SubtitleLine], project: Project) -> None:
        if body.restaurer is None:
            subtitle_edit.add_line(lines, body.start, body.end, body.fr, cfg.max_lines, cfg.max_chars_per_line,
                                   project.duration_s)
            return
        back = SubtitleLine(start=body.start, end=body.end, fr=body.fr, **body.restaurer.model_dump())
        subtitle_edit.restore_line(lines, back, cfg.max_lines, cfg.max_chars_per_line, project.duration_s)

    return _edit_subtitles(project_id, repo, runner, account, change, creating=True)


@router.delete("/projects/{project_id}/subtitles/{index}", response_model=SubtitlesOut)
def delete_subtitle(project_id: str, index: int, settings: SettingsDep, repo: RepoDep, runner: RunnerDep,
                    account: AccountDep) -> SubtitlesOut:
    return _edit_subtitles(project_id, repo, runner, account,
                           lambda lines, _: subtitle_edit.delete_line(lines, index))


@router.get("/projects/{project_id}/transcript")
def project_transcript(project_id: str, repo: RepoDep, account: AccountDep) -> dict:
    load_project(project_id, repo, account)
    data = repo.load_artifact(project_id, "transcript.json")
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pas de transcription pour ce projet.")
    return data


# --- points and decisions -------------------------------------------------------------------


@router.get("/projects/{project_id}/points", response_model=list[Point])
def list_points(project_id: str, repo: RepoDep, account: AccountDep) -> list[Point]:
    load_project(project_id, repo, account)
    return repo.load_points(project_id)


def _references(settings: Settings):
    library = load_library(settings)
    glossary = {g.id: g for g in load_glossary(settings.resolve(settings.paths.glossary))}
    return library, glossary


@router.post("/projects/{project_id}/points/{point_id}/decision", response_model=DecisionOut)
def decide_point(project_id: str, point_id: str, body: DecisionIn,
                 settings: SettingsDep, repo: RepoDep, runner: RunnerDep,
                 account: AccountDep) -> DecisionOut:
    with runner.lock(project_id):
        project = load_project(project_id, repo, account)
        ensure_editable(project)
        points = repo.load_points(project_id)
        if not any(p.id == point_id for p in points):
            raise HTTPException(status.HTTP_404_NOT_FOUND, MISSING_ITEM)
        if body.decision == "reecrit" and not body.proposal:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Une réécriture demande une nouvelle proposition.")
        library, glossary = _references(settings)
        if body.decision != "rejete":
            point = next(p for p in points if p.id == point_id)
            _check_sound_affordable(project, point, body, library, account, settings)
        try:
            decision = decide(points, point_id, body.decision, body.proposal, library=library)
        except SoundWithdrawnError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        # A placed sound brings its cultural note; a rejected or replaced one takes it away.
        created, removed = sync_sound_notes(points, library, glossary, reserved=_used_ids(repo, project_id))
        repo.save_points(project_id, points)
        repo.append_decisions(project_id, [decision])
        mark_edited(project, repo)
        point = next(p for p in points if p.id == point_id)
        return DecisionOut(point=point, created=created, removed=removed, project=project_out(project, points))


def _check_sound_affordable(project: Project, point: Point, body: DecisionIn, library: dict[str, LibrarySound],
                            account: Account, settings: Settings) -> None:
    """A paying sound can only be placed by an account that could pay for it with purchased credits: the free
    sign-up credits never buy sounds (402). Free, own and already licensed sounds are always placeable. The export
    checks the whole bill again; this is the early, per-sound refusal."""
    if point.type != PointType.son:
        return
    chosen = (body.proposal or {}).get("chosen") if body.decision == "reecrit" else point.proposal.get("chosen")
    rec = library.get(chosen or "")
    if rec is not None:
        _check_affordable(project, rec, account, settings)


def _check_affordable(project: Project, rec: LibrarySound, account: Account, settings: Settings) -> None:
    """The per-sound refusal itself (402), shared by a decision on a point and the creation of a manual sound."""
    with database_for(settings).connect() as con:
        price = sound_cost(con, project.id, account.id, rec, settings.billing).total
        if price <= 0:
            return
        budget = sound_budget(con, account.id)
        if budget >= price:
            return
        if budget == 0 and free_credits_left(con, account.id) > 0:
            raise PaidSoundLocked
        raise InsufficientCredits(price - budget)


@router.post("/projects/{project_id}/points", response_model=DecisionOut, status_code=status.HTTP_201_CREATED)
def add_sound(project_id: str, body: ManualSoundIn, settings: SettingsDep, repo: RepoDep, runner: RunnerDep,
              account: AccountDep) -> DecisionOut:
    """Adds a sound by hand, already placed: no AI point needed. Same gates as placing an AI-suggested sound."""
    with runner.lock(project_id):
        project = load_project(project_id, repo, account)
        ensure_editable(project)
        try:
            check_interval(body.start, body.end, project.duration_s)
            if body.gain_db is not None:
                check_gain(body.gain_db)
        except ManualSoundError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        library, glossary = _references(settings)
        rec = library.get(body.chosen)
        if rec is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Son introuvable : il n'est plus dans la bibliothèque.")
        if rec.statut == "retire":
            raise HTTPException(status.HTTP_409_CONFLICT, f"Le son « {rec.titre} » a été retiré de la bibliothèque : "
                                "il ne peut plus être placé.")
        if not sound_path(rec, settings).exists():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                "Le fichier audio de ce son est absent de la bibliothèque.")
        _check_affordable(project, rec, account, settings)
        points = repo.load_points(project_id)
        gain = settings.export.foley_default_gain_db if body.gain_db is None else body.gain_db
        reserved = _used_ids(repo, project_id)
        point, decision = add_manual_sound(points, project_id, rec.id, body.start, body.end, gain, reserved)
        created, removed = sync_sound_notes(points, library, glossary, reserved=reserved)
        repo.save_points(project_id, points)
        repo.append_decisions(project_id, [decision])
        mark_edited(project, repo)
        return DecisionOut(point=point, created=created, removed=removed, project=project_out(project, points))


@router.post("/projects/{project_id}/notes", response_model=DecisionOut, status_code=status.HTTP_201_CREATED)
def add_note(project_id: str, body: ManualNoteIn, repo: RepoDep, runner: RunnerDep,
             account: AccountDep) -> DecisionOut:
    """Adds a cultural note by hand, already placed: the user is its author, the AI proposed nothing."""
    with runner.lock(project_id):
        project = load_project(project_id, repo, account)
        ensure_editable(project)
        term, short = " ".join(body.term.split()), " ".join(body.note_short.split())
        if not term:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Indiquez l'expression que la note explique.")
        if not short:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Écrivez la note que le spectateur lira.")
        try:
            check_interval(body.start, body.end, project.duration_s)
        except ManualSoundError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        points = repo.load_points(project_id)
        point, decision = add_manual_note(points, project_id, term, short, body.note_long.strip(), body.start,
                                          body.end, _used_ids(repo, project_id))
        repo.save_points(project_id, points)
        repo.append_decisions(project_id, [decision])
        mark_edited(project, repo)
        return DecisionOut(point=point, created=[], removed=[], project=project_out(project, points))


@router.put("/projects/{project_id}/points/{point_id}/intervalle", response_model=PointsChangeOut)
def move_sound(project_id: str, point_id: str, body: IntervalIn, repo: RepoDep, runner: RunnerDep,
               account: AccountDep) -> PointsChangeOut:
    """Moves or trims a sound or a cultural note (a note that came with a sound follows its sound)."""
    with runner.lock(project_id):
        project = load_project(project_id, repo, account)
        ensure_editable(project)
        points = repo.load_points(project_id)
        try:
            moved = move_point(points, point_id, body.start, body.end, project.duration_s)
        except KeyError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, MISSING_ITEM) from exc
        except ManualSoundError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        repo.save_points(project_id, points)
        mark_edited(project, repo)
        return PointsChangeOut(points=moved, removed=[], project=project_out(project, points))


@router.delete("/projects/{project_id}/points/{point_id}", response_model=PointsChangeOut)
def delete_sound(project_id: str, point_id: str, repo: RepoDep, runner: RunnerDep,
                 account: AccountDep) -> PointsChangeOut:
    """Deletes a sound added by hand, with the cultural note it brought."""
    with runner.lock(project_id):
        project = load_project(project_id, repo, account)
        ensure_editable(project)
        points = repo.load_points(project_id)
        try:
            removed = remove_manual_sound(points, point_id)
        except KeyError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, MISSING_ITEM) from exc
        except ManualSoundError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        repo.save_points(project_id, points)
        mark_edited(project, repo)
        return PointsChangeOut(points=[], removed=removed, project=project_out(project, points))


@router.post("/projects/{project_id}/sons/suggestions", response_model=SoundSuggestionsOut)
def sound_suggestions(project_id: str, body: SoundSuggestionsIn, settings: SettingsDep, repo: RepoDep,
                      account: AccountDep) -> SoundSuggestionsOut:
    """Sounds the AI would suggest for a moment of the film. Scaffold: simulated answers in fake mode, 501 otherwise."""
    load_project(project_id, repo, account)
    if not settings.fake_mode:
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED,
                            "Les suggestions de l'IA pour un moment du film ne sont pas encore disponibles.")
    data = repo.load_artifact(project_id, "subtitles_fr.json") or {"lines": []}
    dialogue = [ln["fr"] for ln in data["lines"] if ln["start"] < body.end and ln["end"] > body.start]
    found = suggest_sounds(settings, searchable(load_library(settings)), body.start, body.end, dialogue, body.query)
    return SoundSuggestionsOut(suggestions=found)


def _used_ids(repo: ProjectRepository, project_id: str) -> list[str]:
    """Point IDs named in the decision log: never reused, even once their note is withdrawn."""
    return [d.point_id for d in repo.load_decisions(project_id)]


@router.put("/projects/{project_id}/points/{point_id}/sme", response_model=Point)
def toggle_sme(project_id: str, point_id: str, body: SmeIn, settings: SettingsDep, repo: RepoDep,
               runner: RunnerDep, account: AccountDep) -> Point:
    """Switches the SME of a sound on or off, and/or rewrites it for this project (`texte`, in brackets, on one
    line like at publication; an empty text goes back to the creator's)."""
    if body.active is None and body.texte is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Rien à modifier.")
    try:
        texte = check_sme(body.texte, settings.subtitles.max_chars_per_line) if body.texte else body.texte
    except PublishError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    with runner.lock(project_id):
        project = load_project(project_id, repo, account)
        ensure_editable(project)
        points = repo.load_points(project_id)
        try:
            point = set_sme(points, point_id, body.active, texte)
        except KeyError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, MISSING_ITEM) from exc
        except ValueError as exc:  # not a sound point
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        repo.save_points(project_id, points)
        mark_edited(project, repo)
        return point


@router.post("/projects/{project_id}/approve-all", response_model=ApproveAllOut)
def approve_everything(project_id: str, settings: SettingsDep, repo: RepoDep,
                       runner: RunnerDep, account: AccountDep) -> ApproveAllOut:
    """Proof only: approves every pending point. The passport flags it."""
    with runner.lock(project_id):
        project = load_project(project_id, repo, account)
        ensure_editable(project)
        points = repo.load_points(project_id)
        decisions, _ = approve_all(points, *_references(settings), reserved=_used_ids(repo, project_id))
        repo.save_points(project_id, points)
        repo.append_decisions(project_id, decisions)
        mark_edited(project, repo)
        return ApproveAllOut(decisions=len(decisions), project=project_out(project, points))


# --- export ---------------------------------------------------------------------------------


PASSPORT_FILES = ("passport.json", "passport.html")
# What depends on the balance, not on the bill: a changed balance is not a changed quote.
BALANCE_FIELDS = {"solde", "solde_apres", "suffisant", "solde_sons", "manque_credits_achetes"}


def _kit_files(repo: ProjectRepository, project_id: str) -> list[str] | None:
    """Names of the files of the current kit, or None if the project was never exported."""
    passport = read_json(repo.paths(project_id).export / "passport.json")
    if passport is None:
        return None
    return [*passport["export"]["fichiers"], *PASSPORT_FILES]


def _registry_status(project_id: str, settings: Settings) -> RegistreStatut | None:
    with database_for(settings).connect() as con:
        entry = registry.get_entry(con, project_id)
    if entry is None:
        return None
    return RegistreStatut(id=entry.public_id, lien=registry.public_link(settings.registre, entry.public_id),
                          publie_le=entry.publie_le, etat=registry.state_of(entry, registry.today_utc()))


def _export_out(project: Project, repo: ProjectRepository, settings: Settings) -> ExportOut:
    out_dir = repo.paths(project.id).export
    names = _kit_files(repo, project.id)
    if names is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ce projet n'a pas encore été exporté.")
    passport = read_json(out_dir / "passport.json")
    files = [ExportFile(name=n, size=(out_dir / n).stat().st_size) for n in names if (out_dir / n).is_file()]
    return ExportOut(info=passport["export"], files=files, stale=project.status != "exporte",
                     registre=_registry_status(project.id, settings))


def _export_quote(con: sqlite3.Connection, project: Project, account: Account, settings: Settings,
                  repo: ProjectRepository) -> ExportQuote:
    """The quote from the points and the library as they are now (prices of the moment)."""
    sounds = placed_sounds(project, repo.load_points(project.id), load_library(settings), settings)
    return quote_export(con, project, sounds, account.id, settings.billing)


@router.get("/projects/{project_id}/export/devis", response_model=ExportQuoteOut)
def export_quote(project_id: str, settings: SettingsDep, repo: RepoDep, account: AccountDep) -> ExportQuoteOut:
    """What the next export costs: fees (first export only), each sound placed, total and balance after, and
    whether the identity can still be sealed (first export only, embargo not suspended)."""
    project = load_project(project_id, repo, account)
    with database_for(settings).connect() as con:
        quote = _export_quote(con, project, account, settings, repo)
        first_export = registry.get_entry(con, project_id) is None
        suspended = embargo_suspended(con, account.id)
    cfg = settings.registre
    return ExportQuoteOut(**quote.model_dump(), embargo_possible=first_export and not suspended,
                          embargo_suspendu=suspended, embargo_initial_mois=cfg.embargo_initial_mois,
                          embargo_plafond_mois=cfg.embargo_plafond_mois, conditions=registry.CONDITIONS)


@router.post("/projects/{project_id}/export", response_model=ExportOut)
def export(project_id: str, body: ExportIn, settings: SettingsDep, repo: RepoDep, runner: RunnerDep,
           account: AccountDep) -> ExportOut:
    """Spec 7.8, under the project lock: check the accepted total (409) and the balance (402), build the kit in
    a staging folder, then charge in one BEGIN IMMEDIATE transaction that checks the quote again, and only then
    replace `export/`. Any failure before the charge removes the staging folder and debits nothing."""
    with runner.lock(project_id):
        project = load_project(project_id, repo, account)
        ensure_editable(project)
        db = database_for(settings)
        with db.connect() as con:
            # The embargo is checked first: a refused request costs nothing and builds nothing (422).
            seal_request = (registry.SealRequest(body.embargo.motif, body.embargo.date_prevue,
                                                 body.embargo.conditions_acceptees) if body.embargo else None)
            publication = registry.resolve_publication(
                con, project_id, seal_request, registry.today_utc(), settings.registre,
                embargo_suspended(con, account.id))
            quote = _export_quote(con, project, account, settings, repo)
            licences = plan_licences(quote, licences_for_project(con, project_id))
        _accept_export_quote(quote, body.total_accepte)
        public = PublicInfo(publication.public_id, registry.public_link(settings.registre, publication.public_id),
                            publication.publie_le, publication.scelle)

        built = repo.paths(project_id).root / STAGING
        old = None
        try:
            staging_dir(repo, project_id)
            info = build_kit(project_id, settings, repo, built, licences, account.pseudonyme, public)
            passport = read_json(built / "passport.json")
            # The fallible filesystem step (a file of the current kit held open) happens before any charge.
            old = set_aside_kit(repo, project_id)
            with db.connect(immediate=True) as con:
                # The write lock is held: no price change can commit until this transaction ends.
                again = _export_quote(con, project, account, settings, repo)
                if again.model_dump(exclude=BALANCE_FIELDS) != quote.model_dump(exclude=BALANCE_FIELDS):
                    raise QuoteChanged(again.model_dump())
                now = utcnow()
                charge_export(con, project, account.id, again, licences, settings.billing, now)
                # Same transaction as the charge: no entry without a paid export, no paid export without its entry.
                registry.upsert_entry(con, project_id, account.id, publication, passport, now,
                                      conditions_acceptees=bool(body.embargo and body.embargo.conditions_acceptees))
        except BaseException as exc:
            _abandon_export(repo, project_id, built, old)
            if isinstance(exc, OSError):
                log.error("Export de %s abandonné avant le paiement : %s", project_id, exc)
                raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR,
                                    "Les fichiers du kit n'ont pas pu être écrits (un fichier de l'export est "
                                    "peut-être ouvert) : rien n'a été débité. Réessayez.") from exc
            raise
        try:
            # Paid from here on: the kit just built is never deleted. publish_kit renames it onto a free name.
            publish_kit(project_id, repo, built, info)
        except OSError as exc:
            log.error("Export de %s payé mais non publié : %s", project_id, exc)
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR,
                                "L'export est payé, mais le kit n'a pas pu être enregistré : relancez l'export, "
                                "il ne vous sera pas facturé de nouveau.") from exc
        return _export_out(repo.load_project(project_id), repo, settings)


def _abandon_export(repo: ProjectRepository, project_id: str, built: Path, old: Path | None) -> None:
    """Nothing was charged: put the previous kit back and remove the staging folder."""
    try:
        restore_kit(repo, project_id, old)
    except OSError as exc:  # the error being handled matters more; the kit set aside stays in export.old
        log.error("Ancien kit de %s non remis en place : %s", project_id, exc)
    shutil.rmtree(built, ignore_errors=True)


def _accept_export_quote(quote: ExportQuote, total_accepte: int) -> None:
    if quote.total != total_accepte:
        raise QuoteChanged(quote.model_dump())
    if quote.solde < quote.total:
        raise InsufficientCredits(quote.total - quote.solde)
    if quote.manque_credits_achetes > 0:
        raise PaidSoundLocked(quote.manque_credits_achetes)


@router.get("/projects/{project_id}/export", response_model=ExportOut)
def get_export(project_id: str, settings: SettingsDep, repo: RepoDep, account: AccountDep) -> ExportOut:
    return _export_out(load_project(project_id, repo, account), repo, settings)


@router.get("/projects/{project_id}/export/files/{name}")
def export_file(project_id: str, name: str, repo: RepoDep, account: AccountDep) -> FileResponse:
    load_project(project_id, repo, account)
    out_dir = repo.paths(project_id).export
    # Only files listed in the current kit are served: no path traversal possible.
    if name not in (_kit_files(repo, project_id) or []) or not (out_dir / name).is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Fichier introuvable : {name}")
    return FileResponse(out_dir / name, filename=name)


@router.get("/projects/{project_id}/export/zip")
def export_zip(project_id: str, repo: RepoDep, runner: RunnerDep, account: AccountDep) -> FileResponse:
    """Every file of the current kit (the list of « Fichiers du kit ») in one zip. Built under the project lock, so a
    re-export cannot swap the folder halfway; the temporary file is deleted once sent. The MP4s are stored as they
    are (already compressed), the text files deflated."""
    with runner.lock(project_id):
        load_project(project_id, repo, account)
        names = _kit_files(repo, project_id)
        if names is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ce projet n'a pas encore été exporté.")
        out_dir = repo.paths(project_id).export
        fd, tmp = tempfile.mkstemp(suffix=".zip", prefix="asaru-kit-")
        os.close(fd)
        try:
            with zipfile.ZipFile(tmp, "w") as archive:
                for name in names:
                    path = out_dir / name
                    if path.is_file():
                        archive.write(path, arcname=name, compress_type=(
                            zipfile.ZIP_STORED if name.endswith(".mp4") else zipfile.ZIP_DEFLATED))
        except BaseException:
            os.unlink(tmp)
            raise
    return FileResponse(tmp, media_type="application/zip", filename=f"{project_id}_kit.zip",
                        background=BackgroundTask(os.unlink, tmp))


@router.get("/projects/{project_id}/passport")
def passport(project_id: str, repo: RepoDep, account: AccountDep) -> dict:
    load_project(project_id, repo, account)
    data = read_json(repo.paths(project_id).export / "passport.json")
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ce projet n'a pas encore été exporté.")
    return data
