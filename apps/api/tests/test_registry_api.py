"""Public registry routes: no session; every entry is listed from the export; a sealed one shows no identity."""

import json
from datetime import date
from hashlib import sha256

import pytest
from fastapi.testclient import TestClient

from asaru.api.app import create_app
from asaru.core.db import database_for
from asaru.registry import store

from .test_registry_store import TODAY, make_passport, put, seal_request

REVEALED_KEYS = {"etat", "id", "titre", "cineaste", "publie_le", "exporte_le", "asaru_version", "sons",
                 "qui_a_fait_quoi", "energie", "empreinte", "empreintes_precedentes", "statut", "engagement", "sel",
                 "declarations", "revoque", "limite"}
SEALED_KEYS = {"etat", "id", "exporte_mois", "statut", "contributions_ia", "energie", "empreinte",
               "empreintes_precedentes", "engagement", "revelation_prevue", "declarations", "limite"}
CARD_KEYS = {"etat", "id", "titre", "cineaste", "publie_le", "nb_sons", "usage_ia"}
SEALED_CARD_KEYS = {"etat", "id", "exporte_mois", "contributions_ia", "revelation_prevue"}
IDENTITY = ("Secret", "Zoé", "Souk", "Bilel", "LIC-1", "secret.mp4", "acc1", "p1")


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr("asaru.registry.store.today_utc", lambda: TODAY)


@pytest.fixture
def anon(settings):
    """A client with no session cookie at all."""
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def add(settings):
    db = database_for(settings)

    def _add(project_id, public_id, **kwargs):
        put(db, project_id, public_id, **kwargs)

    return _add


def secret_passport():
    return make_passport(titre="Secret", cineaste="Zoé")


def test_public_routes_need_no_session(anon, add):
    add("p1", "pub1")
    assert anon.get("/api/registre").status_code == 200
    assert anon.get("/api/registre/pub1").status_code == 200


def test_revealed_entry_has_exactly_the_public_keys(anon, add):
    add("p1", "pub1")
    body = anon.get("/api/registre/pub1").json()
    assert set(body) == REVEALED_KEYS and body["etat"] == "revelee" and body["statut"] == "valide"
    assert body["id"] == "pub1" and body["empreinte"] == "a" * 64 and body["energie"]["mention"] == "non mesurée"
    assert "ne peut pas détecter à lui seul une sortie en dehors de la plateforme" in body["limite"]
    assert set(body["sons"][0]) == {"titre", "nature", "auteur", "licence_id"}
    dumped = json.dumps(body) + json.dumps(anon.get("/api/registre").json())
    for private in ("prix", "owner_id", "project_id", "video_source", "secret.mp4", "consentement", "p1", "acc1",
                    "motif"):
        assert private not in dumped, private


def test_revealed_entry_commitment_can_be_recomputed(anon, add):
    add("p1", "pub1")
    body = anon.get("/api/registre/pub1").json()
    committed = {k: body[k] for k in store.COMMITTED_KEYS}
    canonical = json.dumps(committed, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    assert sha256((body["sel"] + canonical).encode()).hexdigest() == body["engagement"]
    committed["titre"] = "Autre"
    canonical = json.dumps(committed, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    assert sha256((body["sel"] + canonical).encode()).hexdigest() != body["engagement"]


def test_sealed_entry_exists_and_shows_no_identity(anon, add):
    add("p1", "pub1", seal=seal_request(), passport=secret_passport())
    r = anon.get("/api/registre/pub1")
    assert r.status_code == 200  # a sealed entry is public: only its identity is hidden
    body = r.json()
    assert set(body) == SEALED_KEYS and body["etat"] == "scellee" and body["statut"] == "scellée"
    assert body["exporte_mois"] == "2026-11" and body["revelation_prevue"] == "2027-11-18"
    assert body["contributions_ia"] == {"sous_titres": True, "notes": False, "sons": False}
    assert body["empreinte"] == "a" * 64 and body["engagement"] and body["energie"]["mention"] == "non mesurée"
    assert body["declarations"] == [] and body["empreintes_precedentes"] == []
    for key in ("titre", "cineaste", "sons", "qui_a_fait_quoi", "sel", "motif", "revoque"):
        assert key not in body, key
    dumped = json.dumps(body, ensure_ascii=False) + json.dumps(anon.get("/api/registre").json(), ensure_ascii=False)
    for private in IDENTITY + ("Première en festival",):
        assert private not in dumped, private


def test_sealed_entry_is_listed_but_never_searchable(anon, add):
    add("p1", "pub1", seal=seal_request(), passport=secret_passport())
    (card,) = anon.get("/api/registre").json()["items"]
    assert set(card) == SEALED_CARD_KEYS and card["etat"] == "scellee"
    assert card["contributions_ia"]["sous_titres"] is True
    for q in ("Secret", "zoe", "Bilel", "Souk"):
        assert anon.get("/api/registre", params={"q": q}).json()["total"] == 0, q


def test_the_silence_reveals_the_identity_at_the_period_end(anon, add, monkeypatch):
    add("p1", "pub1", seal=seal_request(), passport=secret_passport())
    monkeypatch.setattr("asaru.registry.store.today_utc", lambda: date(2027, 11, 18))
    body = anon.get("/api/registre/pub1").json()
    assert body["etat"] == "revelee" and body["titre"] == "Secret" and body["cineaste"] == "Zoé"
    assert anon.get("/api/registre", params={"q": "Secret"}).json()["total"] == 1


def test_revoked_entry_shows_the_reason_and_the_real_date(anon, add, settings, monkeypatch):
    add("p1", "pub1", seal=seal_request(), passport=secret_passport())
    later = date(2027, 3, 1)
    monkeypatch.setattr("asaru.registry.store.today_utc", lambda: later)
    with database_for(settings).connect(immediate=True) as con:
        store.revoke(con, store.get_entry(con, "p1"), date(2027, 2, 3), later, "2027-03-01")
    body = anon.get("/api/registre/pub1").json()
    assert body["etat"] == "revoquee" and body["statut"] == "revoque"
    assert body["revoque"] == {"motif": "fausse déclaration de non-sortie", "public_depuis": "2027-02-03"}
    assert body["titre"] == "Secret"
    (card,) = anon.get("/api/registre").json()["items"]
    assert card["etat"] == "revoquee" and card["titre"] == "Secret"


def test_list_cards(anon, add):
    add("p1", "pub1")
    (card,) = anon.get("/api/registre").json()["items"]
    assert set(card) == CARD_KEYS
    assert card["nb_sons"] == 2 and card["usage_ia"] is True and card["id"] == "pub1" and card["etat"] == "revelee"


def test_search_ignores_case_and_accents(anon, add):
    other = make_passport(titre="Autre film", cineaste="Zoé")
    other["sons"] = [{"id": "s9", "titre": "Vent", "nature": "reel", "auteur": "Hédi", "usage": "u", "licence": None}]
    add("p1", "marche", passport=make_passport(titre="Marché du soir", cineaste="Amel"))
    add("p2", "autre", passport=other, now="2026-11-18T11:00:00+00:00")

    def ids(q):
        return {c["id"] for c in anon.get("/api/registre", params={"q": q}).json()["items"]}

    assert ids("marche") == {"marche"} and ids("MARCHÉ") == {"marche"} and ids("  marché ") == {"marche"}
    assert ids("zoe") == {"autre"}  # the filmmaker, accent-insensitive
    assert ids("hedi") == {"autre"}  # a sound's creator
    assert ids("bilel") == {"marche"}
    assert ids("zzz") == set()
    assert ids("") == {"marche", "autre"}


def test_pagination(anon, add):
    for i in range(25):
        add(f"p{i}", f"pub{i}", now=f"2026-11-18T10:{i:02d}:00+00:00")
    first = anon.get("/api/registre").json()
    assert (len(first["items"]), first["total"], first["pages"], first["page"]) == (20, 25, 2, 1)
    assert first["items"][0]["id"] == "pub24"  # most recently exported first
    second = anon.get("/api/registre", params={"page": 2}).json()
    assert len(second["items"]) == 5
    assert anon.get("/api/registre", params={"page": 0}).status_code == 422


def test_unknown_id_404(anon):
    r = anon.get("/api/registre/inconnu")
    assert r.status_code == 404 and r.json()["detail"] == "Cette entrée n'existe pas."


def test_report_is_stored_without_a_session_and_changes_nothing(anon, add, settings):
    add("p1", "pub1", seal=seal_request(), passport=secret_passport())
    r = anon.post("/api/registre/signalements", json={
        "lien": "https://exemple.tn/film", "date_publique": "2026-10-01", "son_id": "s1", "public_id": "pub1",
        "precisions": "Vu en salle"})
    assert r.status_code == 201 and set(r.json()) == {"id"}
    with database_for(settings).connect() as con:
        (row,) = con.execute("SELECT lien, date_publique, son_id, public_id, statut FROM registre_signalements")
    assert row == ("https://exemple.tn/film", "2026-10-01", "s1", "pub1", "ouvert")
    assert anon.get("/api/registre/pub1").json()["etat"] == "scellee"


@pytest.mark.parametrize("body", [
    {"lien": "pas un lien", "date_publique": "2026-10-01"},
    {"lien": "https://x.tn/a b", "date_publique": "2026-10-01"},
    {"lien": "https://x.tn/a", "date_publique": "2026-11-19"},  # in the future
    {"lien": "", "date_publique": "2026-10-01"},
    {"lien": "https://x.tn/a", "date_publique": "2026-10-01", "precisions": "x" * 1001},
])
def test_report_refusals(anon, body):
    assert anon.post("/api/registre/signalements", json=body).status_code == 422
