"""Routes of the signed-in account: who am I, balances, packs, history, gains, analysis quote."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from asaru.accounts.store import Account
from asaru.api.deps import AccountDep, SettingsDep, current_account
from asaru.api.models import (
    AnalysisQuoteOut,
    GainsOut,
    MeOut,
    PackOut,
    SaleOut,
    WithdrawalOut,
    WithdrawIn,
)
from asaru.billing.errors import InsufficientCredits, QuoteChanged
from asaru.billing.ledger import (
    LedgerEntry,
    balance,
    gains_available,
    gains_pending,
    history,
    purchase_pack,
    withdraw_gains,
)
from asaru.billing.pricing import analysis_cost
from asaru.core.config import Settings
from asaru.core.db import database_for
from asaru.core.pipeline import build_registry, resolve
from asaru.core.schemas import utcnow
from asaru.library.store import sound_store

HISTORY_LIMIT = 200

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


def gains_out(account: Account, settings: Settings) -> GainsOut:
    cfg = settings.billing
    now = utcnow()
    db = database_for(settings)
    with db.connect() as con:
        disponibles = gains_available(con, account.id, now)
        en_attente, prochaine = gains_pending(con, account.id, now)
        sales = con.execute(
            "SELECT sound_id, amount, created_at, available_at FROM ledger "
            "WHERE account_id = ? AND wallet = 'gains' AND kind = 'vente' ORDER BY id DESC LIMIT ?",
            (account.id, HISTORY_LIMIT),
        ).fetchall()
        withdrawals = con.execute(
            "SELECT credits, montant, devise, created_at, statut FROM withdrawals "
            "WHERE account_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (account.id, HISTORY_LIMIT),
        ).fetchall()
    store = sound_store(settings)
    titles: dict[str, str] = {}
    for sound_id, *_ in sales:
        if sound_id not in titles:
            sound = store.get(sound_id)
            titles[sound_id] = sound.titre if sound else sound_id
    return GainsOut(
        disponibles=disponibles,
        en_attente=en_attente,
        prochaine_disponibilite=prochaine,
        seuil_retrait=cfg.gains.seuil_retrait,
        taux_conversion=cfg.gains.taux_conversion,
        devise=cfg.devise,
        ventes=[SaleOut(sound_id=s, titre=titles[s], credits=amount, le=created, disponible_le=available)
                for s, amount, created, available in sales],
        retraits=[WithdrawalOut(credits=c, montant=m, devise=d, le=created, statut=st)
                  for c, m, d, created, st in withdrawals],
    )


@router.get("/auth/moi", response_model=MeOut)
def me(account: AccountDep, settings: SettingsDep) -> MeOut:
    return me_out(account, settings)


@router.get("/packs", response_model=list[PackOut])
def packs(settings: SettingsDep) -> list[PackOut]:
    cfg = settings.billing
    return [
        PackOut(id=p.id, nom=p.nom, prix=p.prix, devise=cfg.devise, credits=p.credits,
                offert_a_l_inscription=p.offert_a_l_inscription,
                prix_par_credit=round(p.prix / p.credits, 4) if p.prix > 0 and p.credits > 0 else 0.0)
        for p in cfg.packs
    ]


@router.post("/packs/{pack_id}/achat", response_model=MeOut)
def buy_pack(pack_id: str, account: AccountDep, settings: SettingsDep) -> MeOut:
    """Simulated purchase: no payment, the credits are added to the ledger."""
    purchase_pack(database_for(settings), account.id, pack_id, settings.billing)
    return me_out(account, settings)


@router.get("/compte/historique", response_model=list[LedgerEntry])
def account_history(account: AccountDep, settings: SettingsDep) -> list[LedgerEntry]:
    rows = history(database_for(settings), account.id, HISTORY_LIMIT)
    # A sale is someone else's purchase: the buyer's project must never reach the creator.
    return [row.model_copy(update={"project_id": None}) if row.kind == "vente" else row for row in rows]


@router.get("/compte/gains", response_model=GainsOut)
def gains(account: AccountDep, settings: SettingsDep) -> GainsOut:
    return gains_out(account, settings)


@router.post("/compte/gains/retrait", response_model=GainsOut)
def withdraw(body: WithdrawIn, account: AccountDep, settings: SettingsDep) -> GainsOut:
    """Simulated withdrawal: nothing is transferred."""
    withdraw_gains(database_for(settings), account.id, body.credits, settings.billing, utcnow())
    return gains_out(account, settings)


@router.get("/billing/devis-analyse", response_model=AnalysisQuoteOut)
def analysis_quote_route(
    account: AccountDep,
    settings: SettingsDep,
    duree_s: Annotated[
        float, Query(gt=0, allow_inf_nan=False, description="Durée du clip en secondes, lue par le navigateur")
    ],
    modules: Annotated[list[str], Query(description="Analyses choisies : subtitles, culture, foley")],
) -> AnalysisQuoteOut:
    """Cost of an analysis before the upload: the form calls it as soon as the browser knows the clip's length."""
    selected = [m.strip() for item in modules for m in item.split(",") if m.strip()]
    order, _ = resolve(selected, build_registry())
    return analysis_quote(account, duree_s, order, settings)
