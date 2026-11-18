"""Export billing (spec 7.8): what is charged, the quote, the licences and the creators' gains.

The route orchestrates: quote → build the kit in a staging folder → charge in one BEGIN IMMEDIATE transaction
→ publish the kit. Nothing here touches files except `placed_sounds`, which checks that a sound's file exists.
"""

from __future__ import annotations

import secrets
import sqlite3
from datetime import datetime, timedelta

from pydantic import BaseModel

from asaru.billing.errors import InsufficientCredits, PaidSoundLocked
from asaru.billing.ledger import add_entry, balance, debit, sound_budget
from asaru.billing.pricing import SoundPrice, sound_price
from asaru.core.config import BillingCfg, Settings
from asaru.core.schemas import LibrarySound, Point, PointType, Project
from asaru.export.passport import IssuedLicence
from asaru.modules.foley.library import sound_path
from asaru.validation.links import PLACED

FREE = SoundPrice(createur=0, commission=0, total=0)


class QuoteSound(BaseModel):
    sound_id: str
    titre: str
    auteur: str | None
    createur: int  # the creator's share; 0 when nothing is charged for this sound
    commission: int
    total: int  # what the buyer pays for this sound in this export
    deja_licencie: bool  # licensed by an earlier export of this project: never charged again
    est_a_moi: bool  # the buyer's own sound: free licence
    retire: bool  # withdrawn by its creator after being placed: still sold (team decision)


class ExportQuote(BaseModel):
    frais_export: int  # 0 once paid for this project
    sons: list[QuoteSound]
    total: int
    solde: int
    solde_apres: int
    suffisant: bool
    # Credits that may pay paying sounds (the balance without the free sign-up credits still unspent), and how
    # many purchased credits the paying sounds of this export lack: > 0 means they cannot be bought yet.
    solde_sons: int = 0
    manque_credits_achetes: int = 0


def sound_cost(con: sqlite3.Connection, project_id: str, account_id: str, rec: LibrarySound,
               cfg: BillingCfg) -> SoundPrice:
    """What `account_id` pays for `rec` in this project: nothing if the project already holds its licence, if it is
    the account's own sound or a team sound; else the price of the moment."""
    if rec.id in licences_for_project(con, project_id) or rec.owner_id is None or rec.owner_id == account_id:
        return FREE
    return sound_price(rec, cfg)


def placed_sounds(project: Project, points: list[Point], library: dict[str, LibrarySound],
                  settings: Settings) -> list[LibrarySound]:
    """The sounds the kit will really mix, so the ones charged: chosen on a kept `son` point, known to the
    library and with their file on disk; once each, in point order. `build_kit` mixes with the same rule."""
    if "foley" not in project.modules_resolved:
        return []
    found: dict[str, LibrarySound] = {}
    for p in points:
        if p.type != PointType.son or p.status not in PLACED:
            continue
        rec = library.get(p.proposal.get("chosen") or "")
        if rec is not None and rec.id not in found and sound_path(rec, settings).exists():
            found[rec.id] = rec
    return list(found.values())


def licences_for_project(con: sqlite3.Connection, project_id: str) -> dict[str, IssuedLicence]:
    """Licences already issued in the project, by sound id (with whether each was free)."""
    rows = con.execute("SELECT sound_id, id, total FROM licences WHERE project_id = ?", (project_id,)).fetchall()
    return {sound_id: IssuedLicence(licence_id, total == 0) for sound_id, licence_id, total in rows}


def new_licence_id() -> str:
    return "LIC-" + secrets.token_hex(5).upper()


def plan_licences(quote: ExportQuote, existing: dict[str, IssuedLicence]) -> dict[str, IssuedLicence]:
    """Every sound of the quote with its licence: the existing one is kept, a new id is drawn for the others."""
    return {s.sound_id: existing.get(s.sound_id) or IssuedLicence(new_licence_id(), s.total == 0)
            for s in quote.sons}


def _export_fees_paid(con: sqlite3.Connection, project_id: str) -> bool:
    return con.execute("SELECT 1 FROM ledger WHERE project_id = ? AND kind = 'export' LIMIT 1",
                       (project_id,)).fetchone() is not None


def quote_export(con: sqlite3.Connection, project: Project, sounds: list[LibrarySound], account_id: str,
                 cfg: BillingCfg) -> ExportQuote:
    """Fees on the first export only; each sound at its price of the moment, unless already licensed in the
    project, the buyer's own or the team's (free)."""
    licensed = licences_for_project(con, project.id)
    sons = []
    for rec in sounds:
        deja = rec.id in licensed
        mine = rec.owner_id is not None and rec.owner_id == account_id
        price = FREE if deja or mine or rec.owner_id is None else sound_price(rec, cfg)
        sons.append(QuoteSound(sound_id=rec.id, titre=rec.titre, auteur=rec.auteur, **price.model_dump(),
                               deja_licencie=deja, est_a_moi=mine, retire=rec.statut == "retire"))
    frais = 0 if _export_fees_paid(con, project.id) else cfg.frais_export
    sons_total = sum(s.total for s in sons)
    total = frais + sons_total
    solde = balance(con, account_id)
    budget = sound_budget(con, account_id, processing_to_come=frais)
    manque = max(0, sons_total - budget)
    return ExportQuote(frais_export=frais, sons=sons, total=total, solde=solde, solde_apres=solde - total,
                       suffisant=solde >= total and manque == 0, solde_sons=budget, manque_credits_achetes=manque)


def charge_export(con: sqlite3.Connection, project: Project, account_id: str, quote: ExportQuote,
                  licences: dict[str, IssuedLicence], cfg: BillingCfg, now: str) -> None:
    """Writes the export, in the caller's BEGIN IMMEDIATE transaction: a `licences` row per sound not yet
    licensed (free ones too), the fees, one `licence` debit per paying sound, and the creator's `vente` gains,
    available after the retention. No ledger row of 0. Raises InsufficientCredits before writing anything."""
    if not con.in_transaction:
        raise RuntimeError("charge_export doit être appelé dans db.connect(immediate=True)")
    solde = balance(con, account_id)
    if solde < quote.total:
        raise InsufficientCredits(quote.total - solde)
    sons_total = sum(s.total for s in quote.sons if not s.deja_licencie)
    if sons_total > sound_budget(con, account_id, processing_to_come=quote.frais_export):
        raise PaidSoundLocked
    available_at = (datetime.fromisoformat(now) + timedelta(days=cfg.gains.retention_jours)).isoformat(
        timespec="seconds")
    if quote.frais_export > 0:
        debit(con, account_id, quote.frais_export, "export", f"Frais d'export du projet {project.title}",
              project_id=project.id)
    for s in quote.sons:
        if not s.deja_licencie:
            _issue_licence(con, project, account_id, s, licences[s.sound_id].id, now, available_at)


def _issue_licence(con: sqlite3.Connection, project: Project, account_id: str, s: QuoteSound, licence_id: str,
                   now: str, available_at: str) -> None:
    """One sound's licence in the project, in the caller's transaction: the `licences` row (free ones too), the
    `licence` debit and the creator's `vente` gain. Shared by the export and by the purchase in the editor."""
    row = con.execute("SELECT owner_id FROM sounds WHERE id = ?", (s.sound_id,)).fetchone()
    creator_id = row[0] if row else None
    con.execute(
        "INSERT INTO licences (id, project_id, sound_id, buyer_id, creator_id, prix_createur, commission, total, "
        "created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (licence_id, project.id, s.sound_id, account_id, creator_id, s.createur, s.commission, s.total, now),
    )
    if s.total > 0:
        debit(con, account_id, s.total, "licence", f"Licence du son {s.titre} (projet {project.title})",
              project_id=project.id, sound_id=s.sound_id, licence_id=licence_id)
    if s.createur > 0 and creator_id is not None and creator_id != account_id:
        # The sale never names the buyer's project: no project_id, a neutral label.
        add_entry(con, account_id=creator_id, wallet="gains", amount=s.createur, kind="vente",
                  label=f"Vente du son {s.titre}", sound_id=s.sound_id, licence_id=licence_id,
                  available_at=available_at)


def buy_licence(con: sqlite3.Connection, project: Project, account_id: str, rec: LibrarySound, cfg: BillingCfg,
                now: str) -> IssuedLicence:
    """Buys a sound's licence for the project from the editor, to listen to it without the tag. In the caller's
    BEGIN IMMEDIATE transaction. Idempotent: an already issued licence is returned and nothing is charged. The
    export then finds the sound licensed and charges it no more. Same rules as the export: the free sign-up
    credits never pay a paying sound (PaidSoundLocked), a short balance is InsufficientCredits."""
    if not con.in_transaction:
        raise RuntimeError("buy_licence doit être appelé dans db.connect(immediate=True)")
    existing = licences_for_project(con, project.id).get(rec.id)
    if existing is not None:
        return existing
    mine = rec.owner_id is not None and rec.owner_id == account_id
    price = FREE if mine or rec.owner_id is None else sound_price(rec, cfg)
    s = QuoteSound(sound_id=rec.id, titre=rec.titre, auteur=rec.auteur, **price.model_dump(),
                   deja_licencie=False, est_a_moi=mine, retire=rec.statut == "retire")
    if s.total > 0:
        solde = balance(con, account_id)
        if solde < s.total:
            raise InsufficientCredits(s.total - solde)
        if s.total > sound_budget(con, account_id):
            raise PaidSoundLocked
    licence = IssuedLicence(new_licence_id(), s.total == 0)
    available_at = (datetime.fromisoformat(now) + timedelta(days=cfg.gains.retention_jours)).isoformat(
        timespec="seconds")
    _issue_licence(con, project, account_id, s, licence.id, now, available_at)
    return licence
