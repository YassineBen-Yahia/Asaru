"""Publishing a sound (document de référence, section 8.2) and the two withdrawals (8.4, 8.5).

No moderation: a sound is published as soon as its fiche is complete and its creator has given the
guarantees. Every refusal is a `PublishError` with a French message (HTTP 422).
"""

from __future__ import annotations

import re
import shutil
import threading
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from asaru.accounts.store import Account
from asaru.core import media
from asaru.core.config import Settings
from asaru.core.schemas import LibrarySound, SoundNote, utcnow
from asaru.library.store import sound_store

GARANTIES: dict[str, str] = {
    "proprietaire": "Cet enregistrement m'appartient.",
    "voix_consentement": "Les personnes dont la voix est reconnaissable ont donné leur consentement.",
    "pas_de_musique_tiers": "Aucune musique appartenant à un tiers n'y figure (par exemple, une radio "
                            "dans le souk).",
    "voix_entrainement": "Ces personnes ont aussi consenti à l'entraînement.",
}
AUDIO_EXTENSIONS = (".wav", ".mp3", ".flac", ".ogg", ".m4a")
MAX_TITLE, MAX_DESCRIPTION, MAX_FIELD = 120, 2000, 200

# Every write to the library (publish, withdrawals) goes through this lock.
library_lock = threading.Lock()


class PublishError(ValueError):
    """The submission does not meet the publishing rules (HTTP 422)."""


class LibraryConflict(Exception):
    """The action does not apply to this sound in its current state (HTTP 409)."""


class NotOwner(Exception):
    """A creator action attempted on a sound the account did not publish (HTTP 403)."""

    def __init__(self) -> None:
        super().__init__("Seul le créateur de ce son peut faire cela.")


class SoundSubmission(BaseModel):
    titre: str = ""
    description: str = ""
    tags: list[str] = []
    lieu: str = ""
    contexte: str | None = None
    prix: int | str | None = None  # crédits ; texte accepté pour que « abc » donne un message français
    sme_fr: str = ""
    voix_identifiables: bool | None = None
    consentement_entrainement: bool | None = None
    garanties: list[str] = []
    note: SoundNote | None = None


def required_guarantees(voix: bool, consent: bool) -> list[str]:
    keys = ["proprietaire", "voix_consentement", "pas_de_musique_tiers"]
    return [*keys, "voix_entrainement"] if voix and consent else keys


def check_sme(text: str, max_chars: int) -> str:
    sme = " ".join((text or "").split())
    if not sme:
        raise PublishError("Le sous-titre SME est obligatoire : un son ne peut pas être publié sans lui.")
    if not (sme.startswith("[") and sme.endswith("]")) or len(sme) < 3:
        raise PublishError("Le sous-titre SME s'écrit entre crochets, par exemple « [Brouhaha du souk] ».")
    if len(sme) > max_chars:
        raise PublishError(f"Le sous-titre SME doit tenir sur une ligne : {max_chars} caractères au plus "
                           f"(il en fait {len(sme)}).")
    return sme


def new_sound_id(titre: str, exists: Callable[[str], bool]) -> str:
    ascii_ = unicodedata.normalize("NFKD", titre).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")[:60].strip("-") or "son"
    sid, i = base, 1
    while exists(sid):
        i += 1
        sid = f"{base}-{i}"
    return sid


def _required(value: str | None, label: str, missing: str, max_len: int) -> str:
    text = " ".join((value or "").split())
    if not text:
        raise PublishError(missing)
    if len(text) > max_len:
        raise PublishError(f"{label} : {max_len} caractères au plus (il en fait {len(text)}).")
    return text


def check_price(value: int | str | None, settings: Settings) -> int:
    """The creator's price in credits: a whole number from 0 (free) to `prix_max_son`."""
    max_price = settings.billing.prix_max_son
    missing = "Indiquez le prix : gratuit ou un nombre de crédits."
    if value is None or isinstance(value, bool) or (isinstance(value, str) and not value.strip()):
        raise PublishError(missing)
    try:
        prix = int(value.strip()) if isinstance(value, str) else int(value)
    except ValueError as exc:
        raise PublishError("Le prix doit être un nombre entier de crédits (0 pour un son gratuit).") from exc
    if prix < 0 or prix > max_price:
        raise PublishError(f"Le prix doit être compris entre 0 et {max_price} crédits.")
    return prix


def _check_fiche(sub: SoundSubmission, settings: Settings) -> dict:
    fiche: dict[str, Any] = {
        "titre": _required(sub.titre, "Titre", "Le titre est obligatoire.", MAX_TITLE),
        "description": _required(sub.description, "Description", "La description est obligatoire.",
                                 MAX_DESCRIPTION),
        "lieu": _required(sub.lieu, "Lieu", "Le lieu d'enregistrement est obligatoire.", MAX_FIELD),
        "contexte": " ".join((sub.contexte or "").split())[:MAX_FIELD] or None,
    }
    tags = list(dict.fromkeys(t for t in (" ".join(t.split()).lower() for t in sub.tags) if t))
    if not tags:
        raise PublishError("Ajoutez au moins un mot-clé : ils servent à proposer le son.")
    fiche["tags"] = tags
    fiche["prix"] = check_price(sub.prix, settings)
    fiche["sme_fr"] = check_sme(sub.sme_fr, settings.subtitles.max_chars_per_line)
    if sub.voix_identifiables is None:
        raise PublishError("Indiquez si des voix reconnaissables sont audibles dans l'enregistrement.")
    if sub.consentement_entrainement is None:
        raise PublishError("Indiquez si vous consentez à l'entraînement des modèles d'Asaru.")
    unknown = [g for g in sub.garanties if g not in GARANTIES]
    if unknown:
        raise PublishError(f"Garantie inconnue : {', '.join(unknown)}.")
    missing = [g for g in required_guarantees(sub.voix_identifiables, sub.consentement_entrainement)
               if g not in sub.garanties]
    if missing:
        raise PublishError("Cochez toutes les garanties avant de publier : " + " ".join(
            f"« {GARANTIES[g]} »" for g in missing))
    if sub.note is not None:
        max_short = settings.culture.note_short_max
        if len(sub.note.note_short) > max_short:
            raise PublishError(f"La note culturelle courte fait {len(sub.note.note_short)} caractères : "
                               f"{max_short} au plus.")
    return fiche


def _check_audio(upload: Path, filename: str, settings: Settings) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in AUDIO_EXTENSIONS:
        raise PublishError("Format de fichier non accepté : WAV, MP3, FLAC, OGG ou M4A.")
    max_mb = settings.library.max_upload_mb
    if upload.stat().st_size > max_mb * 1024 * 1024:
        raise PublishError(f"Le fichier dépasse la taille maximale ({max_mb:g} Mo).")
    try:
        info = media.probe(upload)
    except media.MediaError as exc:
        raise PublishError("Ce fichier n'est pas un enregistrement audio lisible.") from exc
    if not any(s.get("codec_type") == "audio" for s in info.get("streams", [])):
        raise PublishError("Ce fichier ne contient pas de piste audio.")
    return ext


def publish_sound(upload: Path, filename: str, sub: SoundSubmission, settings: Settings,
                  owner: Account) -> LibrarySound:
    """Check the fiche and the audio, then publish. The upload is moved, never copied.

    The owner is the signed-in account; the public author is its pseudonym at publication time."""
    fiche = _check_fiche(sub, settings)
    ext = _check_audio(upload, filename, settings)
    store = sound_store(settings)
    with library_lock:
        uploads = settings.resolve(settings.paths.library_uploads)
        # A folder may be left without its row (crash between the move and the write): skip its ID too.
        sid = new_sound_id(fiche["titre"], lambda i: store.exists(i) or (uploads / i).exists())
        folder = uploads / sid
        folder.mkdir(parents=True, exist_ok=False)
        now = utcnow()
        rec = LibrarySound(
            id=sid, fichier=f"{sid}/{sid}{ext}", origine="createur", nature="reel",
            owner_id=owner.id, auteur=owner.pseudonyme, **fiche,
            voix_identifiables=sub.voix_identifiables, consentement_entrainement=sub.consentement_entrainement,
            note=sub.note, garanties=required_guarantees(bool(sub.voix_identifiables),
                                                         bool(sub.consentement_entrainement)),
            garanties_le=now, statut="publie", publie_le=now,
        )
        try:
            shutil.move(str(upload), folder / f"{sid}{ext}")
            store.save(rec)
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
    return rec


def _creator_sound(sound_id: str, settings: Settings, account_id: str) -> LibrarySound:
    rec = sound_store(settings).get(sound_id)
    if rec is None:
        raise KeyError(sound_id)
    if rec.origine != "createur":
        raise LibraryConflict("Les sons enregistrés par l'équipe d'Asaru ne se modifient pas ici.")
    if rec.owner_id != account_id:
        raise NotOwner
    return rec


def withdraw_sound(sound_id: str, settings: Settings, account_id: str) -> LibrarySound:
    """Definitive: no longer proposed; projects that already placed it keep it."""
    with library_lock:
        rec = _creator_sound(sound_id, settings, account_id)
        if rec.statut == "retire":
            raise LibraryConflict("Ce son est déjà retiré de la bibliothèque.")
        rec = rec.model_copy(update={"statut": "retire", "retire_le": utcnow()})
        sound_store(settings).save(rec)
    return rec


def withdraw_consent(sound_id: str, settings: Settings, account_id: str) -> LibrarySound:
    """Definitive: stops future training only."""
    with library_lock:
        rec = _creator_sound(sound_id, settings, account_id)
        if rec.consentement_retire_le:
            raise LibraryConflict("Le consentement à l'entraînement est déjà retiré pour ce son.")
        if not rec.consentement_entrainement:
            raise LibraryConflict("Le créateur n'a pas consenti à l'entraînement : il n'y a rien à retirer.")
        rec = rec.model_copy(update={"consentement_entrainement": False, "consentement_retire_le": utcnow()})
        sound_store(settings).save(rec)
    return rec


def set_price(sound_id: str, prix: int | str | None, settings: Settings, account_id: str) -> LibrarySound:
    """Change the creator's price. Licences already sold keep theirs; only a published sound has a price."""
    with library_lock:
        rec = _creator_sound(sound_id, settings, account_id)
        if rec.statut != "publie":
            raise LibraryConflict("Ce son est retiré de la bibliothèque : son prix ne peut plus être modifié.")
        rec = rec.model_copy(update={"prix": check_price(prix, settings)})
        sound_store(settings).save(rec)
    return rec
