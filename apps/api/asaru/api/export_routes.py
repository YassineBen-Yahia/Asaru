"""Export: quote, paid kit build, kit files, zip and passport. Every user-facing message is in French."""

from __future__ import annotations

import logging
import os
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from asaru.accounts.store import Account, embargo_suspended
from asaru.api.deps import AccountDep, RepoDep, RunnerDep, SettingsDep, current_account
from asaru.api.models import (
    ExportFile,
    ExportIn,
    ExportOut,
    ExportQuoteOut,
    RegistreStatut,
)
from asaru.api.project_access import (
    ensure_editable,
    load_project,
)
from asaru.billing.errors import InsufficientCredits, PaidSoundLocked, QuoteChanged
from asaru.billing.export import (
    ExportQuote,
    charge_export,
    licences_for_project,
    placed_sounds,
    plan_licences,
    quote_export,
)
from asaru.core.config import Settings
from asaru.core.db import database_for
from asaru.core.schemas import Project, utcnow
from asaru.core.storage import ProjectRepository, read_json
from asaru.export.kit import STAGING, build_kit, publish_kit, restore_kit, set_aside_kit, staging_dir
from asaru.export.passport import PublicInfo
from asaru.modules.foley.library import load_library
from asaru.registry import store as registry

# Every route here needs a session (401 otherwise); the public ones live in public_routes.py.
router = APIRouter(prefix="/api", dependencies=[Depends(current_account)])

log = logging.getLogger("asaru.api")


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
