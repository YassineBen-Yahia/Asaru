"""The public registry: open without a session. Only the snapshot written at export is read, never a project folder.
Every export has an entry from the start; while the identity is sealed, only the fields of `RegistreScelleeOut` and
`RegistreCardScellee` are shown (no title, filmmaker, sound or creator). A sealed entry never matches a search."""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from asaru.api.deps import SettingsDep
from asaru.api.models import (
    ContributionsIA,
    RegistreCardRevelee,
    RegistreCardScellee,
    RegistreEntryOut,
    RegistreListOut,
    RegistreRevoque,
    RegistreScelleeOut,
    SignalementCree,
    SignalementIn,
)
from asaru.core.db import database_for
from asaru.core.schemas import utcnow
from asaru.registry import reports
from asaru.registry import store as registry
from asaru.registry.store import Entry

router = APIRouter(prefix="/api/registre")
PAGE_SIZE = 20


def _fold(text: str) -> str:
    """Lower case without accents: « Marché » and « marche » match."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def _matches(entry: Entry, needle: str) -> bool:
    data = entry.data
    haystack = [data["titre"], data["cineaste"] or "", *(s["auteur"] or "" for s in data["sons"])]
    return any(needle in _fold(h) for h in haystack)


def _card(entry: Entry, today) -> RegistreCardScellee | RegistreCardRevelee:
    d = entry.data
    state = registry.state_of(entry, today)
    if state == "scellee":
        return RegistreCardScellee(id=entry.public_id, exporte_mois=entry.premier_export_le[:7],
                                   contributions_ia=ContributionsIA(**registry.contributions_ia(d)),
                                   revelation_prevue=entry.publie_le)
    return RegistreCardRevelee(etat=state, id=entry.public_id, titre=d["titre"], cineaste=d["cineaste"],
                               publie_le=entry.publie_le, nb_sons=len(d["sons"]), usage_ia=d["usage_ia"])


def public_entry(entry: Entry, fingerprints: list[str], declarations: list[str],
                 today) -> RegistreScelleeOut | RegistreEntryOut:
    """What the public sees of an entry, by state. The one place that decides what a sealed entry shows."""
    d = entry.data
    state = registry.state_of(entry, today)
    previous = fingerprints[:-1]
    if state == "scellee":
        return RegistreScelleeOut(
            id=entry.public_id, exporte_mois=entry.premier_export_le[:7],
            contributions_ia=ContributionsIA(**registry.contributions_ia(d)), energie=d["energie"],
            empreinte=d["empreinte"], empreintes_precedentes=previous, engagement=entry.engagement,
            revelation_prevue=entry.publie_le, declarations=declarations)
    revoke = (RegistreRevoque(motif=entry.revoque_motif, public_depuis=entry.publie_le)
              if state == "revoquee" and entry.revoque_motif else None)
    fields = {k: v for k, v in d.items() if k not in ("usage_ia", "statut")}  # `usage_ia` only feeds list cards
    return RegistreEntryOut(
        etat=state, id=entry.public_id, publie_le=entry.publie_le, empreintes_precedentes=previous,
        statut=entry.statut, engagement=entry.engagement, sel=entry.sel, declarations=declarations, revoque=revoke,
        **fields)


@router.get("", response_model=RegistreListOut)
def list_registry(settings: SettingsDep, q: str = "", page: Annotated[int, Query(ge=1)] = 1) -> RegistreListOut:
    """Every entry, most recently exported first, 20 per page; `q` filters on the title, the filmmaker and the
    sound creators of the entries whose identity is public (case and accents ignored). Sealed entries never match."""
    today = registry.today_utc()
    with database_for(settings).connect() as con:
        entries = registry.all_entries(con)
    needle = _fold(q.strip())
    if needle:
        entries = [e for e in entries if registry.is_visible(e, today) and _matches(e, needle)]
    pages = max(1, math.ceil(len(entries) / PAGE_SIZE))
    chosen = entries[(page - 1) * PAGE_SIZE: page * PAGE_SIZE]
    return RegistreListOut(items=[_card(e, today) for e in chosen], page=page, pages=pages, total=len(entries))


@router.post("/signalements", response_model=SignalementCree, status_code=status.HTTP_201_CREATED)
def report_entry(body: SignalementIn, settings: SettingsDep) -> SignalementCree:
    """Anyone can report that a sealed film was made public (link and date). It changes nothing by itself."""
    if not re.match(r"^https?://\S+$", body.lien.strip()):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Le lien doit commencer par http:// ou https:// et ne pas contenir d'espace.")
    if body.date_publique > registry.today_utc():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "La date de sortie ne peut pas être dans le futur.")
    with database_for(settings).connect() as con:
        report_id = reports.add_report(con, body.lien.strip(), body.date_publique, (body.son_id or "").strip() or None,
                                       (body.public_id or "").strip() or None, body.precisions.strip(), utcnow())
    return SignalementCree(id=report_id)


@router.get("/{public_id}", response_model=RegistreScelleeOut | RegistreEntryOut)
def get_entry(public_id: str, settings: SettingsDep) -> RegistreScelleeOut | RegistreEntryOut:
    with database_for(settings).connect() as con:
        entry = registry.find_entry(con, public_id)
        if entry is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Cette entrée n'existe pas.")
        fingerprints = registry.fingerprints(con, public_id)
        declarations = registry.declarations(con, public_id)
    return public_entry(entry, fingerprints, declarations, registry.today_utc())
