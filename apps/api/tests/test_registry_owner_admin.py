"""The owner's actions on their entries (by public id, project deleted or not) and the admin's handling of reports."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from asaru.api.app import create_app
from asaru.core.db import database_for

from .conftest import register
from .test_registry_store import TODAY, make_passport, put, seal_request

PERIOD_END = date(2027, 11, 18)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    state = {"today": TODAY}
    monkeypatch.setattr("asaru.registry.store.today_utc", lambda: state["today"])
    return state


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def amel(app):
    with TestClient(app) as c:
        register(c)
        yield c


@pytest.fixture
def bilel(app, amel):
    c = TestClient(app)
    register(c, email="bilel@test.tn", pseudonyme="Bilel")
    return c


@pytest.fixture
def anon(app, amel):
    return TestClient(app)


def me(c) -> str:
    return c.get("/api/auth/moi").json()["account"]["id"]


def make_entry(settings, owner, project_id="p1", public_id="pub1", **kwargs):
    put(database_for(settings), project_id, public_id, owner=owner, passport=make_passport(titre="Secret"), **kwargs)


def make_admin(settings, account_id):
    with database_for(settings).connect() as con:
        con.execute("UPDATE accounts SET is_admin = 1 WHERE id = ?", (account_id,))


def test_my_entries_lists_only_mine_with_the_private_details(amel, bilel, settings):
    make_entry(settings, me(amel), seal=seal_request(motif="Festival"))
    make_entry(settings, me(bilel), project_id="p2", public_id="pub2")
    (mine,) = amel.get("/api/compte/registre").json()
    assert mine["id"] == "pub1" and mine["titre"] == "Secret" and mine["etat"] == "scellee"
    assert mine["motif"] == "Festival" and mine["echeance"] == "2027-11-18" and mine["peut_lever"] is True
    assert mine["action"] is None and mine["jours_restants"] == 365 and mine["lien"].endswith("/registre/pub1")
    assert [e["id"] for e in bilel.get("/api/compte/registre").json()] == ["pub2"]


def test_owner_routes_need_a_session(anon):
    assert anon.get("/api/compte/registre").status_code == 401
    assert anon.post("/api/compte/registre/pub1/lever").status_code == 401


def test_another_account_gets_a_404(amel, bilel, settings):
    make_entry(settings, me(amel), seal=seal_request())
    actions = (("lever", None), ("renouveler", {}), ("declarer", {}), ("date-prevue", {"date_prevue": "2027-01-01"}))
    for path, body in actions:
        assert bilel.post(f"/api/compte/registre/pub1/{path}", json=body).status_code == 404, path
    assert amel.get("/api/registre/pub1").json()["etat"] == "scellee"


def test_lift_reveals_now_even_without_the_project(amel, settings, anon):
    make_entry(settings, me(amel), seal=seal_request())  # no project exists at all: the entry stands alone
    r = amel.post("/api/compte/registre/pub1/lever")
    assert r.status_code == 200 and r.json()["etat"] == "revelee" and r.json()["publie_le"] == TODAY.isoformat()
    assert anon.get("/api/registre/pub1").json()["titre"] == "Secret"
    again = amel.post("/api/compte/registre/pub1/lever")
    assert again.status_code == 422 and "plus scellée" in again.json()["detail"]


def test_renew_then_declare_over_the_year(amel, settings, anon, clock):
    make_entry(settings, me(amel), seal=seal_request(date(2035, 1, 1)))
    clock["today"] = date(2027, 6, 1)
    refused = amel.post("/api/compte/registre/pub1/renouveler", json={})
    assert refused.status_code == 422 and "jours" in refused.json()["detail"]
    clock["today"] = date(2027, 10, 1)
    assert amel.get("/api/compte/registre").json()[0]["action"] == "renouveler"
    assert amel.post("/api/compte/registre/pub1/renouveler", json={}).json()["echeance"] == "2028-05-18"
    clock["today"] = date(2028, 4, 1)
    assert amel.post("/api/compte/registre/pub1/renouveler", json={}).json()["echeance"] == "2028-11-18"
    clock["today"] = date(2028, 10, 1)
    assert amel.get("/api/compte/registre").json()[0]["action"] == "declarer"
    assert amel.post("/api/compte/registre/pub1/renouveler", json={}).status_code == 422
    declared = amel.post("/api/compte/registre/pub1/declarer", json={}).json()
    assert declared["etat"] == "scellee" and declared["derniere_declaration_le"] == "2028-10-01"
    public = anon.get("/api/registre/pub1").json()
    assert public["etat"] == "scellee" and public["declarations"] == ["2028-10-01"]
    assert public["revelation_prevue"] == "2029-11-18"
    clock["today"] = date(2029, 11, 18)  # no declaration this time: the silence reveals
    assert anon.get("/api/registre/pub1").json()["etat"] == "revelee"


def test_move_the_intended_date(amel, settings, anon):
    make_entry(settings, me(amel), seal=seal_request(date(2027, 3, 1)))
    r = amel.post("/api/compte/registre/pub1/date-prevue", json={"date_prevue": "2027-09-01"})
    assert r.status_code == 200 and r.json()["publie_le"] == "2027-09-01"
    assert anon.get("/api/registre/pub1").json()["revelation_prevue"] == "2027-09-01"
    assert amel.post("/api/compte/registre/pub1/date-prevue", json={"date_prevue": "2027-12-01"}).status_code == 422
    assert amel.post("/api/compte/registre/pub1/date-prevue", json={}).status_code == 422


# --- admin -------------------------------------------------------------------------------------------------


def report(anon, **extra):
    body = {"lien": "https://exemple.tn/film", "date_publique": "2026-10-01", **extra}
    r = anon.post("/api/registre/signalements", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def add_licence(settings, project_id, sound_id, buyer, creator):
    with database_for(settings).connect() as con:
        con.execute("INSERT INTO licences (id, project_id, sound_id, buyer_id, creator_id, prix_createur, commission, "
                    "total, created_at) VALUES (?, ?, ?, ?, ?, 10, 1, 11, '2026-11-18')",
                    (f"LIC-{project_id}", project_id, sound_id, buyer, creator))


def test_admin_routes_need_an_admin(amel, anon):
    assert anon.get("/api/admin/signalements").status_code == 401
    r = amel.get("/api/admin/signalements")
    assert r.status_code == 403 and r.json()["detail"] == "Cette page est réservée aux administrateurs."
    assert amel.get("/api/auth/moi").json()["est_admin"] is False


def test_admin_sees_the_sealed_entries_that_licensed_the_sound(amel, bilel, settings, anon):
    make_admin(settings, me(bilel))
    make_entry(settings, me(amel), seal=seal_request(motif="Festival"))
    make_entry(settings, me(amel), project_id="p2", public_id="pub2", seal=seal_request())
    make_entry(settings, me(amel), project_id="p3", public_id="pub3")  # not sealed: not a candidate
    add_licence(settings, "p1", "souk", me(amel), me(bilel))
    add_licence(settings, "p3", "souk", me(amel), me(bilel))
    rid = report(anon, son_id="souk")
    assert bilel.get("/api/auth/moi").json()["est_admin"] is True
    (rep,) = bilel.get("/api/admin/signalements").json()
    assert rep["id"] == rid and rep["statut"] == "ouvert"
    (candidate,) = rep["candidats"]
    assert candidate["id"] == "pub1" and candidate["titre"] == "Secret" and candidate["motif"] == "Festival"
    assert candidate["etat"] == "scellee"


def test_confirming_a_report_reveals_revokes_and_suspends_but_keeps_licences(amel, bilel, settings, anon, clock):
    make_admin(settings, me(bilel))
    make_entry(settings, me(amel), seal=seal_request())
    add_licence(settings, "p1", "souk", me(amel), me(bilel))
    rid = report(anon, son_id="souk")
    clock["today"] = date(2027, 3, 1)
    r = bilel.post(f"/api/admin/signalements/{rid}/confirmer",
                   json={"public_id": "pub1", "public_depuis": "2027-02-03"})
    assert r.status_code == 200, r.text
    assert r.json()["statut"] == "confirme" and r.json()["traite_le"]
    public = anon.get("/api/registre/pub1").json()
    assert public["etat"] == "revoquee" and public["statut"] == "revoque" and public["titre"] == "Secret"
    assert public["revoque"] == {"motif": "fausse déclaration de non-sortie", "public_depuis": "2027-02-03"}
    assert public["publie_le"] == "2027-02-03"
    with database_for(settings).connect() as con:
        assert con.execute("SELECT COUNT(*) FROM licences").fetchone()[0] == 1  # the creator is not punished
    with database_for(settings).connect() as con:  # and the owner's next exports cannot be sealed
        assert con.execute("SELECT embargo_suspendu_le FROM accounts WHERE id = ?", (me(amel),)).fetchone()[0]
    assert amel.get("/api/compte/registre").json()[0]["etat"] == "revoquee"
    again = bilel.post(f"/api/admin/signalements/{rid}/confirmer",
                       json={"public_id": "pub1", "public_depuis": "2027-02-03"})
    assert again.status_code == 422 and "déjà été traité" in again.json()["detail"]


def test_a_confirmed_report_rolls_back_when_the_entry_cannot_be_revoked(amel, bilel, settings, anon):
    make_admin(settings, me(bilel))
    make_entry(settings, me(amel))  # never sealed
    rid = report(anon, public_id="pub1")
    r = bilel.post(f"/api/admin/signalements/{rid}/confirmer",
                   json={"public_id": "pub1", "public_depuis": "2026-10-01"})
    assert r.status_code == 422 and "jamais été scellée" in r.json()["detail"]
    (rep,) = bilel.get("/api/admin/signalements").json()
    assert rep["statut"] == "ouvert"
    assert bilel.post(f"/api/admin/signalements/{rid}/confirmer",
                      json={"public_id": "inconnu", "public_depuis": "2026-10-01"}).status_code == 404


def test_dismissing_a_report_changes_nothing(amel, bilel, settings, anon):
    make_admin(settings, me(bilel))
    make_entry(settings, me(amel), seal=seal_request())
    rid = report(anon, public_id="pub1")
    r = bilel.post(f"/api/admin/signalements/{rid}/classer")
    assert r.status_code == 200 and r.json()["statut"] == "classe"
    assert anon.get("/api/registre/pub1").json()["etat"] == "scellee"
    assert bilel.post(f"/api/admin/signalements/{rid}/classer").status_code == 422
    assert bilel.post("/api/admin/signalements/999/classer").status_code == 404

