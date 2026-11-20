"""Helpers shared by the routes behind a session: loading a project or a sound the account may see."""

from __future__ import annotations

import re

from fastapi import HTTPException, status

from asaru.accounts.store import Account
from asaru.api.deps import AccountDep, RepoDep
from asaru.api.models import (
    LibrarySoundOut,
)
from asaru.billing.pricing import sound_price
from asaru.core.config import Settings
from asaru.core.schemas import LibrarySound, Project
from asaru.core.storage import ProjectRepository
from asaru.library.store import sound_store
from asaru.modules.foley.library import sound_path

PROJECT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
SOUND_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,80}$")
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
