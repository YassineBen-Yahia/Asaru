"""Grand livre des crédits (ajout seul). Un solde est la somme des écritures d'un compte et d'un portefeuille."""

from __future__ import annotations

import sqlite3
import uuid
from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel

from asaru.billing.errors import BillingConflict, BillingError, InsufficientCredits
from asaru.core.config import BillingCfg
from asaru.core.db import Database
from asaru.core.schemas import utcnow

_COLUMNS = (
    "id, account_id, wallet, amount, kind, project_id, sound_id, licence_id, pack_id, refunds, label, "
    "available_at, created_at"
)
_CENTS = Decimal("0.01")


class LedgerEntry(BaseModel):
    id: int
    account_id: str
    wallet: str
    amount: int
    kind: str
    project_id: str | None = None
    sound_id: str | None = None
    licence_id: str | None = None
    pack_id: str | None = None
    refunds: int | None = None
    label: str
    available_at: str | None = None
    created_at: str


def _money(value: Decimal) -> str:
    return str(value.quantize(_CENTS, rounding=ROUND_HALF_UP))


def grant_signup_pack(con: sqlite3.Connection, account_id: str, cfg: BillingCfg) -> None:
    """Écrit le pack offert à l'inscription, dans la transaction de l'appelant (une fois par compte)."""
    pack = cfg.signup_pack
    con.execute(
        "INSERT INTO ledger (account_id, wallet, amount, kind, pack_id, label, created_at) "
        "VALUES (?, 'credits', ?, 'pack_offert', ?, ?, ?)",
        (account_id, pack.credits, pack.id, f"Pack {pack.nom} offert à l'inscription", utcnow()),
    )


def _sum(con: sqlite3.Connection, account_id: str, wallet: str, where: str = "", params: tuple = ()) -> int:
    row = con.execute(
        f"SELECT COALESCE(SUM(amount), 0) FROM ledger WHERE account_id = ? AND wallet = ? {where}",
        (account_id, wallet, *params),
    ).fetchone()
    return int(row[0])


def balance(con: sqlite3.Connection, account_id: str) -> int:
    """Solde en crédits (portefeuille `credits`)."""
    return _sum(con, account_id, "credits")


PROCESSING_KINDS = ("analyse", "export", "remboursement_analyse")


def free_credits_left(con: sqlite3.Connection, account_id: str) -> int:
    """Crédits offerts (pack d'inscription) pas encore dépensés. Ils paient le traitement (analyses, frais d'export)
    et d'abord : un son payant, lui, ne se paie jamais avec eux, sinon un compte gratuit ferait de l'argent
    en achetant les sons de ses propres autres comptes. Calculé depuis le grand livre, sans colonne en plus."""
    granted = _sum(con, account_id, "credits", "AND kind = 'pack_offert'")
    marks = ", ".join("?" for _ in PROCESSING_KINDS)
    processing = -_sum(con, account_id, "credits", f"AND kind IN ({marks})", PROCESSING_KINDS)
    return max(0, granted - processing)


def sound_budget(con: sqlite3.Connection, account_id: str, processing_to_come: int = 0) -> int:
    """Crédits qui peuvent payer des sons payants : le solde moins les crédits offerts restants. Les frais de
    traitement à venir (`processing_to_come`, par exemple les frais d'export) consomment d'abord les offerts."""
    free = free_credits_left(con, account_id)
    solde = balance(con, account_id) - processing_to_come
    return max(0, solde - max(0, free - processing_to_come))


# Les dates sont des chaînes ISO de `utcnow()` (même format, même fuseau) : le tri du texte suit le temps.
# `available_at` nul = disponible (les retraits sont des écritures négatives sans rétention).
def gains_available(con: sqlite3.Connection, account_id: str, now: str) -> int:
    return _sum(con, account_id, "gains", "AND (available_at IS NULL OR available_at <= ?)", (now,))


def gains_pending(con: sqlite3.Connection, account_id: str, now: str) -> tuple[int, str | None]:
    """Gains encore en rétention, et la date de disponibilité la plus proche."""
    row = con.execute(
        "SELECT COALESCE(SUM(amount), 0), MIN(available_at) FROM ledger "
        "WHERE account_id = ? AND wallet = 'gains' AND available_at > ?",
        (account_id, now),
    ).fetchone()
    return int(row[0]), row[1]


def add_entry(
    con: sqlite3.Connection,
    *,
    account_id: str,
    wallet: str,
    amount: int,
    kind: str,
    label: str,
    project_id: str | None = None,
    sound_id: str | None = None,
    licence_id: str | None = None,
    pack_id: str | None = None,
    refunds: int | None = None,
    available_at: str | None = None,
) -> int:
    cur = con.execute(
        "INSERT INTO ledger (account_id, wallet, amount, kind, project_id, sound_id, licence_id, pack_id, refunds, "
        "label, available_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (account_id, wallet, amount, kind, project_id, sound_id, licence_id, pack_id, refunds, label, available_at,
         utcnow()),
    )
    assert cur.lastrowid is not None  # an INSERT always sets it
    return int(cur.lastrowid)


def debit(con: sqlite3.Connection, account_id: str, amount: int, kind: str, label: str, **refs) -> int:
    """Débite des crédits. À appeler dans `db.connect(immediate=True)` : le solde lu ne change plus avant l'écriture."""
    if amount <= 0:
        raise ValueError("Le montant d'un débit doit être positif (ne pas appeler debit pour 0).")
    if not con.in_transaction:
        raise RuntimeError("debit doit être appelé dans db.connect(immediate=True)")
    solde = balance(con, account_id)
    if solde < amount:
        raise InsufficientCredits(amount - solde)
    return add_entry(con, account_id=account_id, wallet="credits", amount=-amount, kind=kind, label=label, **refs)


def debit_analysis(con: sqlite3.Connection, account_id: str, project_id: str, amount: int, title: str) -> int:
    """Débit `analyse` d'un projet (dans `db.connect(immediate=True)`) ; lève `InsufficientCredits`."""
    return debit(con, account_id, amount, "analyse", f"Analyse du projet {title}", project_id=project_id)


def refund_analysis(db: Database, project_id: str, entry_id: int | None = None) -> int | None:
    """Rembourse chaque débit `analyse` du projet pas encore remboursé, au compte débité.

    À appeler quand une analyse finit en échec. `refunds` est unique : un débit n'est remboursé qu'une fois,
    même si deux appels se croisent. Renvoie le montant remboursé, ou None s'il n'y avait rien à rembourser.
    `entry_id` limite le remboursement à ce seul débit : une analyse ajoutée après coup à un projet déjà analysé
    ne doit pas rembourser les analyses précédentes, qui ont réussi."""
    with db.connect(immediate=True) as con:
        rows = con.execute(
            "SELECT d.id, d.account_id, d.amount FROM ledger d WHERE d.project_id = ? AND d.kind = 'analyse' "
            "AND (? IS NULL OR d.id = ?) "
            "AND NOT EXISTS (SELECT 1 FROM ledger r WHERE r.refunds = d.id) ORDER BY d.id",
            (project_id, entry_id, entry_id),
        ).fetchall()
        for entry_id, account_id, amount in rows:
            add_entry(con, account_id=account_id, wallet="credits", amount=-amount, kind="remboursement_analyse",
                      label="Remboursement : analyse en échec", project_id=project_id, refunds=entry_id)
    return -sum(amount for _, _, amount in rows) if rows else None


def purchase_pack(db: Database, account_id: str, pack_id: str, cfg: BillingCfg) -> dict:
    """Achat d'un pack : écriture `achat_pack` + ligne `purchases`, mode `simule` (aucun paiement réel)."""
    pack = cfg.pack(pack_id)
    if pack is None:
        raise BillingError("Pack inconnu.")
    if pack.offert_a_l_inscription:
        raise BillingConflict("Ce pack est offert à l'inscription : il ne s'achète pas.")
    purchase_id = uuid.uuid4().hex
    prix = _money(Decimal(str(pack.prix)))
    with db.connect(immediate=True) as con:
        entry_id = add_entry(
            con, account_id=account_id, wallet="credits", amount=pack.credits, kind="achat_pack",
            pack_id=pack.id, label=f"Achat du pack {pack.nom}",
        )
        con.execute(
            "INSERT INTO purchases (id, account_id, pack_id, credits, prix, devise, mode, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'simule', ?)",
            (purchase_id, account_id, pack.id, pack.credits, prix, cfg.devise, utcnow()),
        )
        solde = balance(con, account_id)
    return {"id": purchase_id, "entry_id": entry_id, "pack_id": pack.id, "credits": pack.credits, "prix": prix,
            "devise": cfg.devise, "mode": "simule", "solde": solde}


def history(db: Database, account_id: str, limit: int = 200) -> list[LedgerEntry]:
    """Écritures du compte (tous portefeuilles), la plus récente d'abord."""
    with db.connect() as con:
        rows = con.execute(
            f"SELECT {_COLUMNS} FROM ledger WHERE account_id = ? ORDER BY id DESC LIMIT ?", (account_id, limit)
        ).fetchall()
    return [LedgerEntry(**dict(zip(_COLUMNS.split(", "), row, strict=True))) for row in rows]


def withdraw_gains(db: Database, account_id: str, credits: int, cfg: BillingCfg, now: str) -> dict:
    """Retrait simulé : écriture `retrait` négative dans les gains + ligne `withdrawals` (aucun virement)."""
    seuil = cfg.gains.seuil_retrait
    if credits <= 0 or credits < seuil:
        raise BillingError(f"Le retrait minimum est de {seuil} crédits.")
    taux = Decimal(str(cfg.gains.taux_conversion))
    montant = _money(Decimal(credits) * taux)
    withdrawal_id = uuid.uuid4().hex
    with db.connect(immediate=True) as con:
        disponibles = gains_available(con, account_id, now)
        if credits > disponibles:
            raise BillingError(f"Vos gains disponibles ne couvrent pas ce retrait ({disponibles} crédits).")
        add_entry(
            con, account_id=account_id, wallet="gains", amount=-credits, kind="retrait",
            label=f"Retrait de {credits} crédits de gains",
        )
        con.execute(
            "INSERT INTO withdrawals (id, account_id, credits, montant, devise, taux, statut, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'simule', ?)",
            (withdrawal_id, account_id, credits, montant, cfg.devise, str(taux), utcnow()),
        )
        restants = gains_available(con, account_id, now)
    return {"id": withdrawal_id, "credits": credits, "montant": montant, "devise": cfg.devise, "taux": str(taux),
            "statut": "simule", "gains_disponibles": restants}
