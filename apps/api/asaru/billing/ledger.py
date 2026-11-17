"""Grand livre des crédits (ajout seul). Un solde est la somme des écritures d'un compte et d'un portefeuille."""

from __future__ import annotations

import sqlite3

from asaru.core.config import BillingCfg
from asaru.core.schemas import utcnow


def grant_signup_pack(con: sqlite3.Connection, account_id: str, cfg: BillingCfg) -> None:
    """Écrit le pack offert à l'inscription, dans la transaction de l'appelant (une fois par compte)."""
    pack = cfg.signup_pack
    con.execute(
        "INSERT INTO ledger (account_id, wallet, amount, kind, pack_id, label, created_at) "
        "VALUES (?, 'credits', ?, 'pack_offert', ?, ?, ?)",
        (account_id, pack.credits, pack.id, f"Pack {pack.nom} offert à l'inscription", utcnow()),
    )
