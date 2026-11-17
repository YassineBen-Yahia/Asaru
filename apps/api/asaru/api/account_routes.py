"""Routes of the signed-in account: who am I, balances, analysis quote."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from asaru.accounts.store import Account
from asaru.api.deps import AccountDep, SettingsDep, current_account
from asaru.api.models import AnalysisQuoteOut, MeOut
from asaru.billing.errors import InsufficientCredits, QuoteChanged
from asaru.billing.ledger import balance, gains_available, gains_pending
from asaru.billing.pricing import analysis_cost
from asaru.core.config import Settings
from asaru.core.db import database_for
from asaru.core.pipeline import build_registry, resolve
from asaru.core.schemas import utcnow

router = APIRouter(prefix="/api", dependencies=[Depends(current_account)])


def me_out(account: Account, settings: Settings) -> MeOut:
    now = utcnow()
    with database_for(settings).connect() as con:
        credits = balance(con, account.id)
        disponibles = gains_available(con, account.id, now)
        en_attente, _ = gains_pending(con, account.id, now)
    return MeOut(account=account, credits=credits, gains_disponibles=disponibles, gains_en_attente=en_attente)


def analysis_quote(account: Account, duration_s: float, modules_resolved: list[str],
                   settings: Settings) -> AnalysisQuoteOut:
    quote = analysis_cost(duration_s, modules_resolved, settings.billing)
    with database_for(settings).connect() as con:
        solde = balance(con, account.id)
    return AnalysisQuoteOut(quote=quote, solde=solde, suffisant=solde >= quote.total)


def accept_analysis_cost(cout_accepte: int, account: Account, duration_s: float, modules_resolved: list[str],
                         settings: Settings) -> int:
    """The real cost, once checked against the one the user accepted (409 with the new quote if it changed)
    and against the balance (402). Nothing is debited here: the caller debits in its own transaction."""
    out = analysis_quote(account, duration_s, modules_resolved, settings)
    if out.quote.total != cout_accepte:
        raise QuoteChanged({**out.quote.model_dump(), "solde": out.solde})
    if not out.suffisant:
        raise InsufficientCredits(out.quote.total - out.solde)
    return out.quote.total


@router.get("/auth/moi", response_model=MeOut)
def me(account: AccountDep, settings: SettingsDep) -> MeOut:
    return me_out(account, settings)


@router.get("/billing/devis-analyse", response_model=AnalysisQuoteOut)
def analysis_quote_route(
    account: AccountDep,
    settings: SettingsDep,
    duree_s: Annotated[float, Query(gt=0, description="Durée du clip en secondes, lue par le navigateur")],
    modules: Annotated[list[str], Query(description="Analyses choisies : subtitles, culture, foley")],
) -> AnalysisQuoteOut:
    """Cost of an analysis before the upload: the form calls it as soon as the browser knows the clip's length."""
    selected = [m.strip() for item in modules for m in item.split(",") if m.strip()]
    order, _ = resolve(selected, build_registry())
    return analysis_quote(account, duree_s, order, settings)
