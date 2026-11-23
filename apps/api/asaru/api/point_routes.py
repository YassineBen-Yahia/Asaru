"""Proposals (points): decisions, sounds and notes added by hand, timing, SME, approve-all."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from asaru.accounts.store import Account
from asaru.api.deps import AccountDep, RepoDep, RunnerDep, SettingsDep, current_account
from asaru.api.models import (
    ApproveAllOut,
    DecisionIn,
    DecisionOut,
    IntervalIn,
    ManualNoteIn,
    ManualSoundIn,
    PointsChangeOut,
    SmeIn,
    SoundSuggestionsIn,
    SoundSuggestionsOut,
    project_out,
)
from asaru.api.project_access import (
    MISSING_ITEM,
    ensure_editable,
    load_project,
    mark_edited,
)
from asaru.billing.errors import InsufficientCredits, PaidSoundLocked
from asaru.billing.export import (
    sound_cost,
)
from asaru.billing.ledger import free_credits_left, sound_budget
from asaru.core.config import Settings
from asaru.core.db import database_for
from asaru.core.llm import make_llm
from asaru.core.schemas import GlossaryEntry, LibrarySound, Point, PointType, Project
from asaru.core.storage import ProjectRepository
from asaru.library.publish import (
    PublishError,
    check_sme,
)
from asaru.library.suggest import suggest_sounds
from asaru.modules.culture.glossary import load_glossary
from asaru.modules.foley.library import load_library, searchable, sound_path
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


@router.get("/projects/{project_id}/points", response_model=list[Point])
def list_points(project_id: str, repo: RepoDep, account: AccountDep) -> list[Point]:
    load_project(project_id, repo, account)
    return repo.load_points(project_id)


def _references(settings: Settings) -> tuple[dict[str, LibrarySound], dict[str, GlossaryEntry]]:
    library = load_library(settings)
    glossary = {g.id: g for g in load_glossary(settings.resolve(settings.paths.glossary), tout=True)}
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
    """Suggest only real, published library sounds for an editor-selected moment."""
    load_project(project_id, repo, account)
    data = repo.load_artifact(project_id, "subtitles_fr.json") or {"lines": []}
    dialogue = [ln["fr"] for ln in data["lines"] if ln["start"] < body.end and ln["end"] > body.start]
    found = suggest_sounds(settings, searchable(load_library(settings)), body.start, body.end, dialogue, body.query,
                           None if settings.fake_mode else make_llm(settings))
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
