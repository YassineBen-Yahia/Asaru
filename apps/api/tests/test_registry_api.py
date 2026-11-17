"""Public registry routes: no session, only public fields, embargo respected (list, search and entry)."""

import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from asaru.api.app import create_app
from asaru.core.db import database_for
from asaru.registry import store
from asaru.registry.store import upsert_entry

from .test_registry_store import make_passport

ENTRY_KEYS = {"id", "titre", "cineaste", "publie_le", "exporte_le", "asaru_version", "sons", "qui_a_fait_quoi",
              "energie", "empreinte", "statut", "limite"}
CARD_KEYS = {"id", "titre", "cineaste", "publie_le", "nb_sons", "usage_ia"}


@pytest.fixture
def anon(settings):
    """A client with no session cookie at all."""
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def put(settings):
    db = database_for(settings)

    def _put(project_id, public_id, publie_le=None, passport=None, now="2026-11-18T10:00:00+00:00"):
        publie_le = publie_le or store.today_utc().isoformat()
        with db.connect(immediate=True) as con:
            upsert_entry(con, project_id, public_id, publie_le, passport or make_passport(), now)

    return _put


def tomorrow():
    return (store.today_utc() + timedelta(days=1)).isoformat()


def test_public_routes_need_no_session(anon, put):
    put("p1", "pub1")
    assert anon.get("/api/registre").status_code == 200
    assert anon.get("/api/registre/pub1").status_code == 200


def test_entry_response_has_exactly_the_public_keys(anon, put):
    put("p1", "pub1")
    body = anon.get("/api/registre/pub1").json()
    assert set(body) == ENTRY_KEYS
    assert body["id"] == "pub1" and body["empreinte"] == "a" * 64 and body["energie"]["mention"] == "non mesurée"
    assert "n'utilise pas d'IA ailleurs" in body["limite"]
    assert set(body["sons"][0]) == {"titre", "nature", "auteur", "licence_id"}
    dumped = json.dumps(body) + json.dumps(anon.get("/api/registre").json())
    for private in ("prix", "owner_id", "project_id", "video_source", "secret.mp4", "consentement", "p1"):
        assert private not in dumped, private


def test_list_cards(anon, put):
    put("p1", "pub1")
    (card,) = anon.get("/api/registre").json()["items"]
    assert set(card) == CARD_KEYS
    assert card["nb_sons"] == 2 and card["usage_ia"] is True and card["id"] == "pub1"


def test_embargoed_entry_is_404_and_absent_from_list_and_search(anon, put, monkeypatch):
    put("p1", "secret", publie_le=tomorrow(), passport=make_passport(titre="Secret"))
    assert anon.get("/api/registre/secret").status_code == 404
    assert anon.get("/api/registre").json()["total"] == 0
    assert anon.get("/api/registre", params={"q": "Secret"}).json()["total"] == 0
    assert anon.get("/api/registre/secret").json() == anon.get("/api/registre/inconnu").json()
    real_today = store.today_utc()
    monkeypatch.setattr("asaru.registry.store.today_utc", lambda: real_today + timedelta(days=1))
    assert anon.get("/api/registre/secret").status_code == 200
    assert anon.get("/api/registre", params={"q": "Secret"}).json()["total"] == 1


def test_search_ignores_case_and_accents(anon, put):
    other = make_passport(titre="Autre film", cineaste="Zoé")
    other["sons"] = [{"id": "s9", "titre": "Vent", "nature": "reel", "auteur": "Hédi", "usage": "u", "licence": None}]
    put("p1", "marche", passport=make_passport(titre="Marché du soir", cineaste="Amel"))
    put("p2", "autre", passport=other, now="2026-11-18T11:00:00+00:00")

    def ids(q):
        return {c["id"] for c in anon.get("/api/registre", params={"q": q}).json()["items"]}

    assert ids("marche") == {"marche"} and ids("MARCHÉ") == {"marche"} and ids("  marché ") == {"marche"}
    assert ids("zoe") == {"autre"}  # the filmmaker, accent-insensitive
    assert ids("hedi") == {"autre"}  # a sound's creator
    assert ids("bilel") == {"marche"}
    assert ids("zzz") == set()
    assert ids("") == {"marche", "autre"}


def test_pagination(anon, put):
    for i in range(25):
        put(f"p{i}", f"pub{i}", now=f"2026-11-18T10:{i:02d}:00+00:00")
    first = anon.get("/api/registre").json()
    assert (len(first["items"]), first["total"], first["pages"], first["page"]) == (20, 25, 2, 1)
    assert first["items"][0]["id"] == "pub24"  # most recent first
    second = anon.get("/api/registre", params={"page": 2}).json()
    assert len(second["items"]) == 5
    assert anon.get("/api/registre", params={"page": 0}).status_code == 422


def test_unknown_id_404(anon):
    r = anon.get("/api/registre/inconnu")
    assert r.status_code == 404 and r.json()["detail"] == "Cette entrée n'existe pas."
