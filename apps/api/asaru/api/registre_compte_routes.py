"""The signed-in owner's side of the registry: see their entries, reveal early, renew, declare « not made public »,
move the intended release date. Addressed by public id and checked against the entry's private `owner_id`, so it
works after the project was deleted; another account's entry is a 404."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status

from asaru.api.deps import AccountDep, SettingsDep, current_account
from asaru.api.models import ActionEntreeIn, MonEntree
from asaru.core.config import Settings
from asaru.core.db import database_for
from asaru.core.schemas import utcnow
from asaru.registry import store as registry
from asaru.registry.store import Entry

router = APIRouter(prefix="/api/compte/registre", dependencies=[Depends(current_account)])


def my_entry(entry: Entry, settings: Settings, today: date) -> MonEntree:
    state = registry.state_of(entry, today)
    sealed = state == "scellee"
    return MonEntree(
        id=entry.public_id, lien=registry.public_link(settings.registre, entry.public_id), titre=entry.data["titre"],
        etat=state, exporte_le=entry.premier_export_le, publie_le=entry.publie_le, echeance=entry.echeance,
        plafond_le=entry.plafond_le, date_prevue=entry.date_prevue, motif=entry.motif,
        derniere_declaration_le=entry.derniere_declaration_le,
        jours_restants=(date.fromisoformat(entry.publie_le) - today).days if sealed else None,
        action=registry.action_possible(entry, today, settings.registre), peut_lever=sealed,
        revoque_motif=entry.revoque_motif)


def _owned(con, public_id: str, account_id: str) -> Entry:
    entry = registry.find_entry(con, public_id)
    if entry is None or entry.owner_id != account_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cette entrée n'existe pas.")
    return entry


@router.get("", response_model=list[MonEntree])
def my_entries(settings: SettingsDep, account: AccountDep) -> list[MonEntree]:
    today = registry.today_utc()
    with database_for(settings).connect() as con:
        entries = registry.entries_of_owner(con, account.id)
    return [my_entry(e, settings, today) for e in entries]


def _act(public_id: str, settings: Settings, account_id: str,
         apply: Callable[[sqlite3.Connection, Entry, date, str], None]) -> MonEntree:
    """One owner action in a write transaction: the state is read and changed under the same lock."""
    today = registry.today_utc()
    with database_for(settings).connect(immediate=True) as con:
        entry = _owned(con, public_id, account_id)
        apply(con, entry, today, utcnow())
        updated = registry.find_entry(con, public_id)
    assert updated is not None  # it was just read and changed under the same lock
    return my_entry(updated, settings, today)


def _lift(con, entry: Entry, today: date, now: str) -> None:
    registry.lift(con, entry, today, now)


@router.post("/{public_id}/lever", response_model=MonEntree)
def lift_embargo(public_id: str, settings: SettingsDep, account: AccountDep) -> MonEntree:
    """Reveals the identity now."""
    return _act(public_id, settings, account.id, _lift)


@router.post("/{public_id}/renouveler", response_model=MonEntree)
def renew_embargo(public_id: str, body: ActionEntreeIn, settings: SettingsDep, account: AccountDep) -> MonEntree:
    return _act(public_id, settings, account.id,
                lambda con, e, today, now: registry.renew(con, e, today, now, settings.registre, body.date_prevue))


@router.post("/{public_id}/declarer", response_model=MonEntree)
def declare_not_released(public_id: str, body: ActionEntreeIn, settings: SettingsDep,
                         account: AccountDep) -> MonEntree:
    return _act(public_id, settings, account.id,
                lambda con, e, today, now: registry.declare_not_released(con, e, today, now, settings.registre,
                                                                         body.date_prevue))


@router.post("/{public_id}/date-prevue", response_model=MonEntree)
def move_expected_date(public_id: str, body: ActionEntreeIn, settings: SettingsDep, account: AccountDep) -> MonEntree:
    wanted = body.date_prevue
    if wanted is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Indiquez la nouvelle date de sortie prévue.")
    return _act(public_id, settings, account.id,
                lambda con, e, today, now: registry.set_expected_date(con, e, today, now, wanted))
