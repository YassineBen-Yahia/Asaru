"""Subtitles of a project: read, rewrite, retime, add and delete lines. Every user-facing message is in French."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, status

from asaru.accounts.store import Account
from asaru.api.deps import AccountDep, RepoDep, RunnerDep, SettingsDep, current_account
from asaru.api.models import (
    SubtitleEditIn,
    SubtitleNewIn,
    SubtitlesOut,
)
from asaru.api.project_access import (
    ensure_editable,
    load_project,
    mark_edited,
)
from asaru.core.schemas import Project, SubtitleLine
from asaru.core.storage import ProjectRepository
from asaru.validation import subtitles as subtitle_edit

# Every route here needs a session (401 otherwise); the public ones live in public_routes.py.
router = APIRouter(prefix="/api", dependencies=[Depends(current_account)])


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
