"""The public registry: open without a session. Only the snapshot written at export is read, never a project
folder, and an entry under embargo answers 404 like an unknown id (its existence is not revealed)."""

from __future__ import annotations

import math
import unicodedata
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from asaru.api.deps import SettingsDep
from asaru.api.models import RegistreCard, RegistreEntryOut, RegistreListOut
from asaru.core.db import database_for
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


def _card(entry: Entry) -> RegistreCard:
    d = entry.data
    return RegistreCard(id=entry.public_id, titre=d["titre"], cineaste=d["cineaste"], publie_le=entry.publie_le,
                        nb_sons=len(d["sons"]), usage_ia=d["usage_ia"])


@router.get("", response_model=RegistreListOut)
def list_registry(settings: SettingsDep, q: str = "", page: Annotated[int, Query(ge=1)] = 1) -> RegistreListOut:
    """Published entries, most recent first, 20 per page; `q` filters on the title, the filmmaker and the sound
    creators (case and accents ignored)."""
    with database_for(settings).connect() as con:
        entries = registry.visible_entries(con, registry.today_utc())
    needle = _fold(q.strip())
    if needle:
        entries = [e for e in entries if _matches(e, needle)]
    pages = max(1, math.ceil(len(entries) / PAGE_SIZE))
    chosen = entries[(page - 1) * PAGE_SIZE: page * PAGE_SIZE]
    return RegistreListOut(items=[_card(e) for e in chosen], page=page, pages=pages, total=len(entries))


@router.get("/{public_id}", response_model=RegistreEntryOut)
def get_entry(public_id: str, settings: SettingsDep) -> RegistreEntryOut:
    with database_for(settings).connect() as con:
        entry = registry.find_visible(con, public_id, registry.today_utc())
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cette entrée n'existe pas.")
    fields = {k: v for k, v in entry.data.items() if k != "usage_ia"}  # `usage_ia` only feeds the list cards
    return RegistreEntryOut(id=entry.public_id, publie_le=entry.publie_le, **fields)
