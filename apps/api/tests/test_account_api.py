"""Packs, historique et gains par l'API (achat et retrait simulés)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from asaru.api.app import create_app
from asaru.billing.ledger import add_entry
from asaru.core.db import database_for

from .conftest import register
from .test_api import InlineExecutor


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings, executor=InlineExecutor())) as c:
        yield c


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def account_id(client) -> str:
    return client.get("/api/auth/moi").json()["account"]["id"]


def test_packs_listed_in_order_with_price_per_credit(client):
    register(client)
    r = client.get("/api/packs")
    assert r.status_code == 200
    packs = r.json()
    assert [p["id"] for p in packs] == ["hobbyist", "indie", "studio"]
    hobbyist, indie, studio = packs
    assert hobbyist["offert_a_l_inscription"] is True and hobbyist["prix_par_credit"] == 0
    assert indie["prix_par_credit"] == 0.075 and indie["credits"] == 400 and indie["devise"] == "TND"
    assert indie["nom"] == "Indie Maker" and indie["prix"] == 30
    assert studio["prix_par_credit"] == 0.075


def test_packs_require_a_session(client):
    assert client.get("/api/packs").status_code == 401
    assert client.post("/api/packs/indie/achat").status_code == 401
    assert client.get("/api/compte/historique").status_code == 401
    assert client.get("/api/compte/gains").status_code == 401
    assert client.post("/api/compte/gains/retrait", json={"credits": 100}).status_code == 401


def test_buying_a_pack_adds_credits(client):
    register(client)
    r = client.post("/api/packs/indie/achat")
    assert r.status_code == 200, r.text
    assert r.json()["credits"] == 450
    assert client.get("/api/auth/moi").json()["credits"] == 450


def test_free_or_unknown_pack_cannot_be_bought(client):
    register(client)
    r = client.post("/api/packs/hobbyist/achat")
    assert r.status_code == 409 and "offert" in r.json()["detail"]
    r = client.post("/api/packs/inconnu/achat")
    assert r.status_code == 422 and r.json()["detail"] == "Pack inconnu."
    assert client.get("/api/auth/moi").json()["credits"] == 50


def test_history_newest_first_and_own_account_only(client):
    register(client)
    client.post("/api/packs/indie/achat")
    client.post("/api/packs/studio/achat")
    rows = client.get("/api/compte/historique").json()
    assert [r["kind"] for r in rows] == ["achat_pack", "achat_pack", "pack_offert"]
    assert [r["pack_id"] for r in rows] == ["studio", "indie", "hobbyist"]
    assert rows[0]["id"] > rows[1]["id"] > rows[2]["id"]
    assert rows[0]["amount"] == 2000 and rows[0]["wallet"] == "credits"

    client.post("/api/auth/deconnexion")
    register(client, email="autre@test.tn", pseudonyme="Autre")
    assert [r["kind"] for r in client.get("/api/compte/historique").json()] == ["pack_offert"]


def test_fresh_account_gains_are_empty(client):
    register(client)
    r = client.get("/api/compte/gains")
    assert r.status_code == 200
    gains = r.json()
    assert gains["disponibles"] == 0 and gains["en_attente"] == 0 and gains["prochaine_disponibilite"] is None
    assert gains["seuil_retrait"] == 100 and gains["taux_conversion"] == 0.075 and gains["devise"] == "TND"
    assert gains["ventes"] == [] and gains["retraits"] == []


def test_withdrawal_without_gains_is_422(client):
    register(client)
    r = client.post("/api/compte/gains/retrait", json={"credits": 100})
    assert r.status_code == 422 and "gains disponibles" in r.json()["detail"]
    r = client.post("/api/compte/gains/retrait", json={"credits": 10})
    assert r.status_code == 422 and "100" in r.json()["detail"]


def test_gains_sales_pending_and_withdrawal(client, settings):
    register(client)
    me = account_id(client)
    now = datetime.now(UTC)
    with database_for(settings).connect(immediate=True) as con:
        add_entry(con, account_id=me, wallet="gains", amount=150, kind="vente", label="Vente", sound_id="souk_ambiance",
                  available_at=iso(now - timedelta(days=1)))
        add_entry(con, account_id=me, wallet="gains", amount=40, kind="vente", label="Vente", sound_id="son_disparu",
                  available_at=iso(now + timedelta(days=5)))
    gains = client.get("/api/compte/gains").json()
    assert gains["disponibles"] == 150 and gains["en_attente"] == 40
    assert gains["prochaine_disponibilite"] == iso(now + timedelta(days=5))
    by_sound = {v["sound_id"]: v for v in gains["ventes"]}
    assert by_sound["souk_ambiance"]["titre"] == "TEST souk_ambiance" and by_sound["souk_ambiance"]["credits"] == 150
    assert by_sound["son_disparu"]["titre"] == "son_disparu"  # sound gone: falls back to its id
    assert set(by_sound["souk_ambiance"]) == {"sound_id", "titre", "credits", "le", "disponible_le"}
    assert gains["ventes"][0]["sound_id"] == "son_disparu"  # newest first

    r = client.post("/api/compte/gains/retrait", json={"credits": 120})
    assert r.status_code == 200, r.text
    after = r.json()
    assert after["disponibles"] == 30 and after["en_attente"] == 40
    assert len(after["retraits"]) == 1
    retrait = after["retraits"][0]
    assert retrait["credits"] == 120 and retrait["montant"] == "9.00" and retrait["devise"] == "TND"
    assert retrait["statut"] == "simule" and retrait["le"]

    r = client.post("/api/compte/gains/retrait", json={"credits": 100})
    assert r.status_code == 422  # only 30 left


def test_sales_never_reveal_the_buyers_project(client, settings):
    """Une `vente` du grand livre peut porter le projet de l'acheteur : ni l'historique ni les gains ne le montrent."""
    register(client)
    me = account_id(client)
    with database_for(settings).connect(immediate=True) as con:
        add_entry(con, account_id=me, wallet="gains", amount=150, kind="vente", label="Vente", sound_id="souk_ambiance",
                  project_id="projet_secret_acheteur", available_at=iso(datetime.now(UTC) - timedelta(days=1)))
    history = client.get("/api/compte/historique")
    vente = next(r for r in history.json() if r["kind"] == "vente")
    assert vente["project_id"] is None and vente["sound_id"] == "souk_ambiance"
    gains = client.get("/api/compte/gains")
    assert "projet_secret_acheteur" not in history.text and "projet_secret_acheteur" not in gains.text
    assert all("project_id" not in v for v in gains.json()["ventes"])
