import threading
from datetime import UTC, datetime, timedelta

import pytest

from asaru.accounts.store import AccountStore
from asaru.billing.errors import BillingConflict, BillingError, InsufficientCredits
from asaru.billing.ledger import (
    add_entry,
    balance,
    debit,
    gains_available,
    gains_pending,
    history,
    purchase_pack,
    withdraw_gains,
)
from asaru.billing.pricing import analysis_cost, sound_price
from asaru.core.config import BillingCfg
from asaru.core.db import database_for
from asaru.core.schemas import LibrarySound

ALL_MODULES = ["prepare", "transcription", "subtitles", "culture", "sound_analysis", "foley"]


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


@pytest.fixture
def db(settings):
    return database_for(settings)


@pytest.fixture
def account(settings, db):
    return AccountStore(db).register("louay@example.com", "motdepasse", "Louay", settings)


def test_analysis_cost():
    cfg = BillingCfg()
    quote = analysis_cost(5, ALL_MODULES, cfg)
    assert (quote.minutes, quote.total) == (1, 7)
    assert quote.detail == {"subtitles": 3, "culture": 2, "foley": 2}
    quote = analysis_cost(61, ["prepare", "sound_analysis", "foley"], cfg)
    assert (quote.minutes, quote.total) == (2, 4)
    assert quote.detail == {"foley": 4}
    assert analysis_cost(0, ["foley"], cfg).minutes == 1
    assert analysis_cost(60, ["foley"], cfg).minutes == 1
    assert analysis_cost(60.5, ["foley"], cfg).minutes == 2


def test_analysis_tariff_keys_must_be_the_selectable_modules():
    with pytest.raises(ValueError, match="analyse_par_minute"):
        BillingCfg(analyse_par_minute={"subtitles": 3, "culture": 2})
    with pytest.raises(ValueError, match="analyse_par_minute"):
        BillingCfg(analyse_par_minute={"subtitles": 3, "culture": 2, "foley": 2, "prepare": 1})


def sound(**kw) -> LibrarySound:
    base = dict(id="s1", fichier="s1.wav", titre="t", tags=[], nature="reel", licence="cc0", auteur="a",
                sme_fr="[x]", glossary_ref=None)
    return LibrarySound(**{**base, **kw})


@pytest.mark.parametrize(
    ("kw", "expected"),
    [
        ({"prix": 20}, (20, 2, 22)),
        ({"prix": 20, "consentement_entrainement": True}, (20, 1, 21)),
        ({"prix": 20, "consentement_entrainement": False, "consentement_retire_le": "2026-11-01T00:00:00+00:00"},
         (20, 2, 22)),
        ({"prix": 0}, (0, 0, 0)),
        ({"prix": 0, "consentement_entrainement": True}, (0, 0, 0)),
        ({"prix": 1}, (1, 1, 2)),
    ],
)
def test_sound_price(kw, expected):
    price = sound_price(sound(**kw), BillingCfg())
    assert (price.createur, price.commission, price.total) == expected


def test_purchase_pack_and_history(settings, db, account):
    cfg = settings.billing
    with db.connect() as con:
        assert balance(con, account.id) == 50
    result = purchase_pack(db, account.id, "indie", cfg)
    assert result["solde"] == 450
    with db.connect() as con:
        assert balance(con, account.id) == 450
        row = con.execute("SELECT pack_id, credits, prix, devise, mode FROM purchases").fetchone()
    assert row == ("indie", 400, "30.00", cfg.devise, "simule")
    assert [e.kind for e in history(db, account.id)] == ["achat_pack", "pack_offert"]
    with pytest.raises(BillingConflict):
        purchase_pack(db, account.id, "hobbyist", cfg)
    with pytest.raises(BillingError):
        purchase_pack(db, account.id, "inconnu", cfg)


def test_debit_refuses_overdraft(db, account):
    with pytest.raises(InsufficientCredits) as exc:
        with db.connect(immediate=True) as con:
            debit(con, account.id, 51, "analyse", "Analyse")
    assert exc.value.manque == 1
    assert str(exc.value) == "Crédits insuffisants : il manque 1 crédit."
    assert str(InsufficientCredits(3)) == "Crédits insuffisants : il manque 3 crédits."
    with db.connect() as con:
        assert balance(con, account.id) == 50
        assert con.execute("SELECT COUNT(*) FROM ledger WHERE kind = 'analyse'").fetchone()[0] == 0


@pytest.mark.parametrize("amount", [0, -5])
def test_debit_refuses_non_positive_amount(db, account, amount):
    with pytest.raises(ValueError):
        with db.connect(immediate=True) as con:
            debit(con, account.id, amount, "analyse", "Analyse")
    with db.connect() as con:
        assert balance(con, account.id) == 50


def test_debit_requires_an_open_transaction(db, account):
    with db.connect() as con:  # sans BEGIN IMMEDIATE
        with pytest.raises(RuntimeError, match="immediate=True"):
            debit(con, account.id, 10, "analyse", "Analyse")


def test_concurrent_debits_never_overdraw(db, account):
    barrier = threading.Barrier(2)
    outcomes: list[str] = []

    def spend() -> None:
        barrier.wait()
        try:
            with db.connect(immediate=True) as con:
                debit(con, account.id, 40, "analyse", "Analyse")
            outcomes.append("ok")
        except InsufficientCredits:
            outcomes.append("refuse")

    threads = [threading.Thread(target=spend) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes) == ["ok", "refuse"]
    with db.connect() as con:
        assert balance(con, account.id) == 10


def test_gains_retention_and_withdrawal(settings, db, account):
    cfg = settings.billing
    now = datetime.now(UTC)
    with db.connect(immediate=True) as con:
        add_entry(con, account_id=account.id, wallet="gains", amount=150, kind="vente", label="Vente",
                  available_at=iso(now + timedelta(days=14)))
    with db.connect() as con:
        assert gains_available(con, account.id, iso(now)) == 0
        assert gains_pending(con, account.id, iso(now)) == (150, iso(now + timedelta(days=14)))
    later = now + timedelta(days=15)
    with db.connect() as con:
        assert gains_available(con, account.id, iso(later)) == 150
        assert gains_pending(con, account.id, iso(later)) == (0, None)

    with pytest.raises(BillingError):
        withdraw_gains(db, account.id, 0, cfg, iso(later))
    with pytest.raises(BillingError):
        withdraw_gains(db, account.id, -5, cfg, iso(later))
    with pytest.raises(BillingError):
        withdraw_gains(db, account.id, 99, cfg, iso(later))
    with pytest.raises(BillingError):
        withdraw_gains(db, account.id, 151, cfg, iso(later))
    with pytest.raises(BillingError):  # rien n'est encore disponible avant la fin de la rétention
        withdraw_gains(db, account.id, 100, cfg, iso(now))

    result = withdraw_gains(db, account.id, 100, cfg, iso(later))
    assert result["montant"] == "7.50"
    assert result["statut"] == "simule"
    with db.connect() as con:
        assert gains_available(con, account.id, iso(later)) == 50
        row = con.execute("SELECT credits, montant, taux, statut FROM withdrawals").fetchone()
        assert balance(con, account.id) == 50  # le portefeuille de crédits est inchangé
    assert row == (100, "7.50", "0.075", "simule")
