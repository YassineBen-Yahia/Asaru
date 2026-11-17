"""Registre public : une entrée par projet exporté, instantané des seules données publiques du passeport.

L'instantané est écrit par l'export (dans la transaction de facturation) ; l'embargo se juge à la lecture :
une entrée est visible quand `publie_le <= aujourd'hui (UTC)`. Les tests remplacent `today_utc`.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import UTC, date, datetime
from typing import NamedTuple

from asaru.core.config import RegistreCfg
from asaru.export.passport import NOTE_ELEMENT


class RegistryError(ValueError):
    """A refused publication date; the message is French and shown to the user (422)."""


class Entry(NamedTuple):
    project_id: str
    public_id: str
    publie_le: str  # AAAA-MM-JJ, UTC
    premier_export_le: str
    mis_a_jour_le: str
    statut: str
    data: dict


def today_utc() -> date:
    return datetime.now(UTC).date()


def add_years(d: date, years: int) -> date:
    """`d` plus `years` years; 29 February falls back to 28 February in a common year."""
    try:
        return d.replace(year=d.year + years)
    except ValueError:
        return d.replace(year=d.year + years, day=28)


def max_publication_date(today: date, cfg: RegistreCfg) -> date:
    return add_years(today, cfg.embargo_max_annees)


def public_link(cfg: RegistreCfg, public_id: str) -> str:
    """The public page of an entry (the target of the passport's QR code)."""
    return f"{cfg.public_base_url.rstrip('/')}/registre/{public_id}"


def _entry(row: tuple) -> Entry:
    return Entry(*row[:6], json.loads(row[6]))


_COLUMNS = "project_id, public_id, publie_le, premier_export_le, mis_a_jour_le, statut, data"


def get_entry(con: sqlite3.Connection, project_id: str) -> Entry | None:
    row = con.execute(f"SELECT {_COLUMNS} FROM registre WHERE project_id = ?", (project_id,)).fetchone()
    return _entry(row) if row else None


def resolve_publication(con: sqlite3.Connection, project_id: str, requested: date | None, today: date,
                        cfg: RegistreCfg) -> tuple[str, str]:
    """`(public_id, publie_le)` of the project's entry: the existing one (its date is fixed at the first export),
    or a new random id with the requested date (today by default). Refuses a date in the past, beyond the cap,
    or sent after the first export."""
    entry = get_entry(con, project_id)
    if entry is not None:
        if requested is not None:
            raise RegistryError("La date de publication est fixée au premier export et ne peut plus changer.")
        return entry.public_id, entry.publie_le
    if requested is not None and requested < today:
        raise RegistryError("La date de publication ne peut pas être dans le passé.")
    if requested is not None and requested > max_publication_date(today, cfg):
        raise RegistryError(
            f"La date de publication ne peut pas dépasser {cfg.embargo_max_annees} ans après l'export.")
    return secrets.token_urlsafe(9), (requested or today).isoformat()


def public_snapshot(passport: dict) -> dict:
    """What the registry may show of a passport: nothing else is copied (no price, owner, file name, model)."""
    # The detail of a note row names a word of the film's dialogue and a point id: notes are never public.
    faits = [{**f, "detail": "—"} if f["element"] == NOTE_ELEMENT else f for f in passport["qui_a_fait_quoi"]]
    return {
        "titre": passport["projet"]["titre"],
        "cineaste": passport["projet"]["cineaste"],
        "exporte_le": passport["genere_le"],
        "asaru_version": passport["asaru_version"],
        "sons": [{"titre": s["titre"], "nature": s["nature"], "auteur": s["auteur"],
                  "licence_id": (s["licence"] or {}).get("id")} for s in passport["sons"]],
        "qui_a_fait_quoi": faits,
        "usage_ia": any(f["ia"] for f in faits),
        "energie": passport["energie"],
        "empreinte": passport["empreinte"]["valeur"],
        "statut": passport["statut"],
    }


def upsert_entry(con: sqlite3.Connection, project_id: str, public_id: str, publie_le: str, passport: dict,
                 now: str) -> None:
    """Creates the project's entry, or refreshes its snapshot; the public id, the publication date and the first
    export date never change. In the caller's BEGIN IMMEDIATE transaction (the one that charges the export)."""
    if not con.in_transaction:
        raise RuntimeError("upsert_entry doit être appelé dans db.connect(immediate=True)")
    data = json.dumps(public_snapshot(passport), ensure_ascii=False)
    con.execute(
        f"INSERT INTO registre ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(project_id) DO UPDATE SET data = excluded.data, statut = excluded.statut, "
        "mis_a_jour_le = excluded.mis_a_jour_le",
        (project_id, public_id, publie_le, now, now, passport["statut"], data),
    )


def is_visible(entry: Entry, today: date) -> bool:
    return entry.publie_le <= today.isoformat()


def visible_entries(con: sqlite3.Connection, today: date) -> list[Entry]:
    """Entries whose publication date is reached, most recent first."""
    rows = con.execute(
        f"SELECT {_COLUMNS} FROM registre WHERE publie_le <= ? ORDER BY publie_le DESC, mis_a_jour_le DESC",
        (today.isoformat(),)).fetchall()
    return [_entry(r) for r in rows]


def find_visible(con: sqlite3.Connection, public_id: str, today: date) -> Entry | None:
    """The entry of a public id, or None when unknown or still under embargo (the two look the same)."""
    row = con.execute(f"SELECT {_COLUMNS} FROM registre WHERE public_id = ? AND publie_le <= ?",
                      (public_id, today.isoformat())).fetchone()
    return _entry(row) if row else None
