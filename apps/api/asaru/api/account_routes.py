"""Routes of the signed-in account: who am I, balances."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from asaru.accounts.store import Account
from asaru.api.deps import AccountDep, SettingsDep, current_account
from asaru.api.models import MeOut
from asaru.billing.ledger import balance, gains_available, gains_pending
from asaru.core.config import Settings
from asaru.core.db import database_for
from asaru.core.schemas import utcnow

router = APIRouter(prefix="/api", dependencies=[Depends(current_account)])


def me_out(account: Account, settings: Settings) -> MeOut:
    now = utcnow()
    with database_for(settings).connect() as con:
        credits = balance(con, account.id)
        disponibles = gains_available(con, account.id, now)
        en_attente, _ = gains_pending(con, account.id, now)
    return MeOut(account=account, credits=credits, gains_disponibles=disponibles, gains_en_attente=en_attente)


@router.get("/auth/moi", response_model=MeOut)
def me(account: AccountDep, settings: SettingsDep) -> MeOut:
    return me_out(account, settings)
