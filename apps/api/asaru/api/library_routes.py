"""Sound library: browse, publish, listen, withdraw, price, and licences bought from the editor."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from asaru.accounts.store import Account
from asaru.api.deps import AccountDep, RepoDep, SettingsDep, current_account
from asaru.api.models import (
    LibrarySoundOut,
    LicenceOut,
    LicencesOut,
    PriceIn,
)
from asaru.api.project_access import (
    load_project,
    load_sound,
    sound_out,
)
from asaru.billing.export import (
    buy_licence,
    licences_for_project,
    sound_cost,
)
from asaru.core.config import Settings
from asaru.core.db import database_for
from asaru.core.schemas import LibrarySound, SoundNote, utcnow
from asaru.core.storage import ProjectRepository
from asaru.library.note import NoteRequest, NoteSuggestion, suggest_note
from asaru.library.preview import tagged_preview
from asaru.library.publish import (
    NotOwner,
    PublishError,
    SoundSubmission,
    publish_sound,
    set_price,
    withdraw_consent,
    withdraw_sound,
)
from asaru.modules.foley.library import load_library, sound_path

# Every route here needs a session (401 otherwise); the public ones live in public_routes.py.
router = APIRouter(prefix="/api", dependencies=[Depends(current_account)])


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
