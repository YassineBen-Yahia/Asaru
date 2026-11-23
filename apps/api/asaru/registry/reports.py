"""Signalements : toute personne peut signaler qu'un film scellé est devenu public. Un signalement n'a aucun effet
tout seul : un·e administrateur·rice le vérifie, puis le confirme (l'entrée est révoquée) ou le classe."""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import NamedTuple

from asaru.registry import store


class Report(NamedTuple):
    id: int
    created_at: str
    lien: str
    date_publique: str
    son_id: str | None
    public_id: str | None
    precisions: str
    statut: str  # ouvert / confirme / classe
    traite_le: str | None
    entree_confirmee: str | None


_COLUMNS = "id, created_at, lien, date_publique, son_id, public_id, precisions, statut, traite_le, entree_confirmee"


def add_report(con: sqlite3.Connection, lien: str, date_publique: date, son_id: str | None, public_id: str | None,
               precisions: str, now: str) -> int:
    cur = con.execute(
        "INSERT INTO registre_signalements (created_at, lien, date_publique, son_id, public_id, precisions) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (now, lien, date_publique.isoformat(), son_id or None, public_id or None, precisions))
    assert cur.lastrowid is not None  # an INSERT always sets it
    return int(cur.lastrowid)


def list_reports(con: sqlite3.Connection) -> list[Report]:
    rows = con.execute(f"SELECT {_COLUMNS} FROM registre_signalements ORDER BY "
                       "CASE statut WHEN 'ouvert' THEN 0 ELSE 1 END, id DESC").fetchall()
    return [Report(*r) for r in rows]


def get_report(con: sqlite3.Connection, report_id: int) -> Report | None:
    row = con.execute(f"SELECT {_COLUMNS} FROM registre_signalements WHERE id = ?", (report_id,)).fetchone()
    return Report(*row) if row else None


def candidates(con: sqlite3.Connection, report: Report) -> list[store.Entry]:
    """The entries that could be the reported film: sealed ones that hold a licence for the reported sound
    (a sound creator reports their own sound), plus the entry the reporter named."""
    ids: list[str] = []
    if report.son_id:
        rows = con.execute(
            "SELECT DISTINCT r.public_id FROM licences l JOIN registre r ON r.project_id = l.project_id "
            "WHERE l.sound_id = ? AND r.scelle = 1 ORDER BY r.premier_export_le DESC", (report.son_id,)).fetchall()
        ids.extend(r[0] for r in rows)
    if report.public_id and report.public_id not in ids:
        ids.append(report.public_id)
    found = (store.find_entry(con, i) for i in ids)
    return [e for e in found if e is not None]


def close_report(con: sqlite3.Connection, report_id: int, statut: str, now: str, entry: str | None = None) -> None:
    con.execute("UPDATE registre_signalements SET statut = ?, traite_le = ?, entree_confirmee = ? WHERE id = ?",
                (statut, now, entry, report_id))
