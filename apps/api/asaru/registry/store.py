"""Registre public : une entrée par projet exporté, créée dès l'export, sans exception.

L'embargo ne cache que l'identité du film (titre, cinéaste, sons) et il est borné. `publie_le` est la date à partir de
laquelle l'identité est publique : l'état se juge à la lecture (scellée tant que `publie_le > aujourd'hui`), sans
planificateur. Le silence révèle : à l'échéance sans renouvellement ni déclaration, l'identité devient publique.
Les tests remplacent `today_utc`.
"""

from __future__ import annotations

import calendar
import json
import secrets
import sqlite3
from datetime import UTC, date, datetime
from hashlib import sha256
from typing import Literal, NamedTuple

from asaru.core.config import RegistreCfg
from asaru.export.passport import NOTE_ELEMENT

REVOKE_REASON = "fausse déclaration de non-sortie"
CONDITIONS_VERSION = 1
CONDITIONS = [
    "Ma déclaration (motif et date de sortie prévue, puis chaque déclaration de non-sortie) est sincère.",
    "Une fausse déclaration entraîne la révélation forcée de l'entrée, la révocation du passeport et la suspension "
    "de l'option d'embargo pour mes prochains exports.",
    "Je consens d'avance à la publication de mon identité (pseudonyme) et du titre du film dans ce cas.",
]
MOTIF_MAX = 200
# What the salted commitment covers: exactly the fields the revealed entry shows, nothing that changes later (statut).
COMMITTED_KEYS = ("titre", "cineaste", "exporte_le", "asaru_version", "sons", "qui_a_fait_quoi", "energie",
                  "empreinte")

State = Literal["scellee", "revelee", "revoquee"]
Action = Literal["renouveler", "declarer"]


class RegistryError(ValueError):
    """A refused embargo request or action; the message is French and shown to the user (422)."""


class Entry(NamedTuple):
    project_id: str
    public_id: str
    publie_le: str  # AAAA-MM-JJ, UTC : à partir de ce jour, l'identité est publique
    premier_export_le: str
    mis_a_jour_le: str
    statut: str  # valide / revoque
    data: dict
    owner_id: str | None
    scelle: int  # 1 : l'identité a été scellée à l'export
    echeance: str | None  # fin de la période en cours
    plafond_le: str | None
    date_prevue: str | None
    motif: str | None  # privé
    derniere_declaration_le: str | None
    engagement: str | None
    sel: str | None
    conditions_version: int | None
    conditions_acceptees_le: str | None
    revoque_motif: str | None


_COLUMNS = ("project_id, public_id, publie_le, premier_export_le, mis_a_jour_le, statut, data, owner_id, scelle, "
            "echeance, plafond_le, date_prevue, motif, derniere_declaration_le, engagement, sel, "
            "conditions_version, conditions_acceptees_le, revoque_motif")


class SealRequest(NamedTuple):
    motif: str
    date_prevue: date
    conditions_acceptees: bool


class Publication(NamedTuple):
    """What the export decided about the entry before building the kit."""

    public_id: str
    publie_le: str
    scelle: bool  # the identity is sealed as of this export (new seal, or the entry still is)
    seal: dict | None  # the columns of a new seal; None for an existing entry or an immediate publication


# --- dates ----------------------------------------------------------------------------------------------


def today_utc() -> date:
    return datetime.now(UTC).date()


def add_months(d: date, months: int) -> date:
    """`d` plus `months` months; a day past the end of the target month falls back to its last day."""
    index = d.year * 12 + (d.month - 1) + months
    year, month = divmod(index, 12)
    return d.replace(year=year, month=month + 1, day=min(d.day, calendar.monthrange(year, month + 1)[1]))


def public_link(cfg: RegistreCfg, public_id: str) -> str:
    """The public page of an entry (the target of the passport's QR code)."""
    return f"{cfg.public_base_url.rstrip('/')}/registre/{public_id}"


def _entry(row: tuple) -> Entry:
    return Entry._make((*row[:6], json.loads(row[6]), *row[7:]))


# --- reading --------------------------------------------------------------------------------------------


def get_entry(con: sqlite3.Connection, project_id: str) -> Entry | None:
    row = con.execute(f"SELECT {_COLUMNS} FROM registre WHERE project_id = ?", (project_id,)).fetchone()
    return _entry(row) if row else None


def find_entry(con: sqlite3.Connection, public_id: str) -> Entry | None:
    row = con.execute(f"SELECT {_COLUMNS} FROM registre WHERE public_id = ?", (public_id,)).fetchone()
    return _entry(row) if row else None


def all_entries(con: sqlite3.Connection) -> list[Entry]:
    """Every entry, most recently exported first: a sealed entry is public too."""
    rows = con.execute(f"SELECT {_COLUMNS} FROM registre ORDER BY premier_export_le DESC, mis_a_jour_le DESC")
    return [_entry(r) for r in rows.fetchall()]


def entries_of_owner(con: sqlite3.Connection, owner_id: str) -> list[Entry]:
    rows = con.execute(f"SELECT {_COLUMNS} FROM registre WHERE owner_id = ? ORDER BY premier_export_le DESC",
                       (owner_id,))
    return [_entry(r) for r in rows.fetchall()]


def state_of(entry: Entry, today: date) -> State:
    if entry.revoque_motif:
        return "revoquee"
    if entry.scelle and entry.publie_le > today.isoformat():
        return "scellee"
    return "revelee"


def is_visible(entry: Entry, today: date) -> bool:
    """True when the identity is public (revealed or revoked)."""
    return state_of(entry, today) != "scellee"


def events(con: sqlite3.Connection, public_id: str, kind: str | None = None) -> list[tuple[str, dict, str]]:
    sql = "SELECT type, detail, created_at FROM registre_evenements WHERE public_id = ?"
    args: tuple = (public_id,)
    if kind:
        sql += " AND type = ?"
        args = (public_id, kind)
    rows = con.execute(sql + " ORDER BY id", args).fetchall()
    return [(t, json.loads(d), c) for t, d, c in rows]


def fingerprints(con: sqlite3.Connection, public_id: str) -> list[str]:
    """Every kit fingerprint published for the entry, oldest first (the last one is the current kit's)."""
    return [d["empreinte"] for _, d, _ in events(con, public_id, "export")]


def declarations(con: sqlite3.Connection, public_id: str) -> list[str]:
    return [d["le"] for _, d, _ in events(con, public_id, "declare_non_sorti")]


def contributions_ia(data: dict) -> dict[str, bool]:
    """Which kinds of AI contribution the film involved, from the `ia` flags of « qui a fait quoi »."""
    faits = data.get("qui_a_fait_quoi", [])

    def has(element: str) -> bool:
        return any(f["ia"] for f in faits if f["element"] == element)

    return {"sous_titres": has("Sous-titres"), "notes": has(NOTE_ELEMENT), "sons": has("Son")}


# --- the export: decide, then write -----------------------------------------------------------------------


def resolve_publication(con: sqlite3.Connection, project_id: str, request: SealRequest | None, today: date,
                        cfg: RegistreCfg, suspended: bool) -> Publication:
    """The entry the export will write: the existing one (its embargo is fixed at the first export), or a new random
    id, published today or sealed. Refuses (422) a seal sent after the first export, a suspended account, a missing
    reason, a past date or unticked conditions."""
    entry = get_entry(con, project_id)
    if entry is not None:
        if request is not None:
            raise RegistryError("L'embargo se choisit au premier export et ne peut plus changer.")
        return Publication(entry.public_id, entry.publie_le, state_of(entry, today) == "scellee", None)
    public_id = secrets.token_urlsafe(9)
    if request is None:
        return Publication(public_id, today.isoformat(), False, None)
    if suspended:
        raise RegistryError("L'option d'embargo est suspendue pour votre compte : l'entrée sera publique dès l'export.")
    motif = request.motif.strip()
    if not motif:
        raise RegistryError("Indiquez le motif de l'embargo.")
    if len(motif) > MOTIF_MAX:
        raise RegistryError(f"Le motif ne peut pas dépasser {MOTIF_MAX} caractères.")
    if request.date_prevue < today:
        raise RegistryError("La date de sortie prévue ne peut pas être dans le passé.")
    if not request.conditions_acceptees:
        raise RegistryError("Acceptez les conditions de l'embargo pour sceller l'identité du film.")
    plafond = add_months(today, cfg.embargo_plafond_mois)
    echeance = min(add_months(today, cfg.embargo_initial_mois), plafond)
    publie_le = min(echeance, request.date_prevue)
    seal = {"motif": motif, "date_prevue": request.date_prevue.isoformat(), "echeance": echeance.isoformat(),
            "plafond_le": plafond.isoformat()}
    return Publication(public_id, publie_le.isoformat(), True, seal)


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


def commitment(sel: str, fields: dict) -> str:
    """The salted commitment to the public passport: SHA-256 of the salt then the canonical JSON of the committed
    fields (sorted keys, no spaces). Published sealed; the salt is published at the reveal, so anyone can recompute
    it from the revealed entry, and a list of guessed titles cannot confirm a sealed film."""
    committed = {k: fields[k] for k in COMMITTED_KEYS}
    canonical = json.dumps(committed, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256((sel + canonical).encode("utf-8")).hexdigest()


def add_event(con: sqlite3.Connection, public_id: str, kind: str, detail: dict, now: str) -> None:
    con.execute("INSERT INTO registre_evenements (public_id, type, detail, created_at) VALUES (?, ?, ?, ?)",
                (public_id, kind, json.dumps(detail, ensure_ascii=False), now))


def upsert_entry(con: sqlite3.Connection, project_id: str, owner_id: str, publication: Publication, passport: dict,
                 now: str, conditions_acceptees: bool = False) -> None:
    """Creates the project's entry, or refreshes its snapshot; the public id, the embargo and the first export date
    never change. Every export appends its kit fingerprint to the journal, so a re-export cannot rewrite the
    published fingerprint silently. In the caller's BEGIN IMMEDIATE transaction (the one that charges the export)."""
    if not con.in_transaction:
        raise RuntimeError("upsert_entry doit être appelé dans db.connect(immediate=True)")
    snapshot = public_snapshot(passport)
    sel = secrets.token_hex(16)
    engagement = commitment(sel, snapshot)
    data = json.dumps(snapshot, ensure_ascii=False)
    pid = publication.public_id
    if get_entry(con, project_id) is None:
        seal = publication.seal or {}
        accepted = bool(seal) and conditions_acceptees
        con.execute(
            f"INSERT INTO registre ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, NULL)",
            (project_id, pid, publication.publie_le, now, now, passport["statut"], data, owner_id,
             1 if seal else 0, seal.get("echeance"), seal.get("plafond_le"), seal.get("date_prevue"),
             seal.get("motif"), engagement, sel,
             CONDITIONS_VERSION if accepted else None, now if accepted else None),
        )
        if seal:
            add_event(con, pid, "scelle", {"motif": seal["motif"], "date_prevue": seal["date_prevue"],
                                           "echeance": seal["echeance"]}, now)
    else:
        con.execute(
            "UPDATE registre SET data = ?, engagement = ?, sel = ?, mis_a_jour_le = ?, "
            "owner_id = COALESCE(owner_id, ?), "
            "statut = CASE WHEN revoque_motif IS NOT NULL THEN statut ELSE ? END WHERE project_id = ?",
            (data, engagement, sel, now, owner_id, passport["statut"], project_id))
    add_event(con, pid, "export", {"empreinte": snapshot["empreinte"], "engagement": engagement}, now)


# --- the owner's actions ------------------------------------------------------------------------------------


def _sealed(entry: Entry, today: date) -> None:
    if state_of(entry, today) != "scellee":
        raise RegistryError("Cette entrée n'est plus scellée : son identité est déjà publique.")


def _plafond(entry: Entry) -> date:
    return date.fromisoformat(entry.plafond_le or entry.echeance or entry.publie_le)


def _echeance(entry: Entry) -> date:
    return date.fromisoformat(entry.echeance or entry.publie_le)


def action_possible(entry: Entry, today: date, cfg: RegistreCfg) -> Action | None:
    """The action the owner can take now: only in the last `fenetre_action_jours` before the period ends."""
    if state_of(entry, today) != "scellee":
        return None
    echeance = _echeance(entry)
    if today < date.fromordinal(echeance.toordinal() - cfg.fenetre_action_jours) or today >= echeance:
        return None
    return "renouveler" if echeance < _plafond(entry) else "declarer"


def _reveal_date(echeance: date, date_prevue: str | None) -> str:
    return min(echeance.isoformat(), date_prevue or echeance.isoformat())


def _check_new_date(wanted: date | None, today: date) -> None:
    if wanted is not None and wanted < today:
        raise RegistryError("La date de sortie prévue ne peut pas être dans le passé.")


def lift(con: sqlite3.Connection, entry: Entry, today: date, now: str) -> None:
    """The user reveals the identity now."""
    _sealed(entry, today)
    con.execute("UPDATE registre SET publie_le = ?, mis_a_jour_le = ? WHERE public_id = ?",
                (today.isoformat(), now, entry.public_id))
    add_event(con, entry.public_id, "leve", {"le": today.isoformat()}, now)


def renew(con: sqlite3.Connection, entry: Entry, today: date, now: str, cfg: RegistreCfg,
          new_date_prevue: date | None) -> None:
    _sealed(entry, today)
    if _echeance(entry) >= _plafond(entry):
        raise RegistryError("Le plafond est atteint : révélez l'entrée ou déclarez que le film n'a pas été rendu "
                            "public.")
    if action_possible(entry, today, cfg) != "renouveler":
        raise RegistryError(f"Le renouvellement n'est possible que dans les {cfg.fenetre_action_jours} jours "
                            "avant l'échéance.")
    _check_new_date(new_date_prevue, today)
    echeance = min(add_months(_echeance(entry), cfg.embargo_renouvellement_mois), _plafond(entry))
    prevue = new_date_prevue.isoformat() if new_date_prevue else entry.date_prevue
    con.execute("UPDATE registre SET echeance = ?, date_prevue = ?, publie_le = ?, mis_a_jour_le = ? "
                "WHERE public_id = ?",
                (echeance.isoformat(), prevue, _reveal_date(echeance, prevue), now, entry.public_id))
    add_event(con, entry.public_id, "renouvele", {"le": today.isoformat(), "echeance": echeance.isoformat()}, now)


def declare_not_released(con: sqlite3.Connection, entry: Entry, today: date, now: str, cfg: RegistreCfg,
                         new_date_prevue: date | None) -> None:
    """At the cap, the user states the film has not been made public: the entry stays sealed for one more period,
    and the date of the declaration is public."""
    _sealed(entry, today)
    if _echeance(entry) < _plafond(entry):
        raise RegistryError("La déclaration de non-sortie n'est possible qu'une fois le plafond de l'embargo atteint.")
    if action_possible(entry, today, cfg) != "declarer":
        raise RegistryError(f"La déclaration n'est possible que dans les {cfg.fenetre_action_jours} jours "
                            "avant l'échéance.")
    _check_new_date(new_date_prevue, today)
    echeance = add_months(_echeance(entry), cfg.declaration_periode_mois)
    prevue = new_date_prevue.isoformat() if new_date_prevue else entry.date_prevue
    con.execute("UPDATE registre SET echeance = ?, date_prevue = ?, publie_le = ?, derniere_declaration_le = ?, "
                "mis_a_jour_le = ? WHERE public_id = ?",
                (echeance.isoformat(), prevue, _reveal_date(echeance, prevue), today.isoformat(), now,
                 entry.public_id))
    add_event(con, entry.public_id, "declare_non_sorti", {"le": today.isoformat(), "echeance": echeance.isoformat()},
              now)


def set_expected_date(con: sqlite3.Connection, entry: Entry, today: date, now: str, wanted: date) -> None:
    """Moves the intended release date, never past the end of the current period."""
    _sealed(entry, today)
    echeance = _echeance(entry)
    if wanted < today:
        raise RegistryError("La date de sortie prévue ne peut pas être dans le passé.")
    if wanted > echeance:
        raise RegistryError(f"La date de sortie prévue ne peut pas dépasser l'échéance de la période "
                            f"({echeance.isoformat()}).")
    con.execute("UPDATE registre SET date_prevue = ?, publie_le = ?, mis_a_jour_le = ? WHERE public_id = ?",
                (wanted.isoformat(), _reveal_date(echeance, wanted.isoformat()), now, entry.public_id))
    add_event(con, entry.public_id, "date_prevue", {"date_prevue": wanted.isoformat()}, now)


# --- the admin's decision -------------------------------------------------------------------------------------


def revoke(con: sqlite3.Connection, entry: Entry, public_depuis: date, today: date, now: str) -> None:
    """A confirmed false declaration: the entry is revealed at the date the film really became public, its passport
    is revoked with a public reason, and the owner's embargo option is suspended. Sound licences are untouched.
    In the caller's BEGIN IMMEDIATE transaction."""
    if not con.in_transaction:
        raise RuntimeError("revoke doit être appelé dans db.connect(immediate=True)")
    if entry.revoque_motif:
        raise RegistryError("Cette entrée est déjà révoquée.")
    if not entry.scelle:
        raise RegistryError("Cette entrée n'a jamais été scellée : il n'y a pas de fausse déclaration à sanctionner.")
    if public_depuis > today:
        raise RegistryError("La date de sortie publique ne peut pas être dans le futur.")
    con.execute("UPDATE registre SET revoque_motif = ?, statut = 'revoque', publie_le = ?, mis_a_jour_le = ? "
                "WHERE public_id = ?", (REVOKE_REASON, public_depuis.isoformat(), now, entry.public_id))
    if entry.owner_id:
        con.execute("UPDATE accounts SET embargo_suspendu_le = COALESCE(embargo_suspendu_le, ?) WHERE id = ?",
                    (now, entry.owner_id))
    add_event(con, entry.public_id, "revoque", {"public_depuis": public_depuis.isoformat()}, now)
