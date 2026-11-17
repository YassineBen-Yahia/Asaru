"""Free sign-up credits never buy paying sounds; the profile (pseudonym, password) can be changed."""

import pytest
from fastapi.testclient import TestClient

from asaru.api.app import create_app
from asaru.core.schemas import Status

from .conftest import needs_ffmpeg, register
from .test_api import InlineExecutor, upload
from .test_library_api import publish


@pytest.fixture
def app(settings):
    return create_app(settings, executor=InlineExecutor())


@pytest.fixture
def client(app):
    """Amel, a Hobbyist: she only has the free credits of the sign-up pack."""
    with TestClient(app) as c:
        register(c)
        yield c


@pytest.fixture
def other(app, client):
    """Bilel, a sound creator."""
    c = TestClient(app)
    register(c, email="bilel@test.tn", pseudonyme="Bilel")
    return c


@pytest.fixture
def wav(settings):
    path = settings.resolve(settings.paths.library_sounds) / "souk_ambiance.wav"
    if not path.exists():
        pytest.skip("ffmpeg absent")
    return path


def me(c) -> dict:
    return c.get("/api/auth/moi").json()


def foley_points(client, test_video):
    r = upload(client, test_video, modules=["foley"])
    assert r.status_code == 201, r.text
    pid = r.json()["project"]["id"]
    return pid, [p for p in client.get(f"/api/projects/{pid}/points").json() if p["type"] == "son"]


def place(client, pid, point, sound_id):
    return client.post(f"/api/projects/{pid}/points/{point['id']}/decision",
                       json={"decision": "reecrit", "proposal": {"chosen": sound_id}})


def test_signup_credits_do_not_pay_sounds(client):
    m = me(client)
    assert m["credits"] == 50 and m["credits_sons"] == 0
    assert client.post("/api/packs/indie/achat").json()["credits_sons"] == 400
    assert me(client)["credits"] == 450


@needs_ffmpeg
def test_processing_spends_the_free_credits_first(client, test_video):
    foley_points(client, test_video)  # 2 credits for 5 s
    m = me(client)
    assert m["credits"] == 48 and m["credits_sons"] == 0
    client.post("/api/packs/indie/achat")
    m = me(client)
    assert m["credits"] == 448 and m["credits_sons"] == 400


@needs_ffmpeg
def test_hobbyist_cannot_place_a_paying_sound_but_can_place_a_free_one(client, other, wav, test_video):
    paid = publish(other, wav, prix="20").json()["id"]
    pid, sons = foley_points(client, test_video)
    r = place(client, pid, sons[0], paid)
    assert r.status_code == 402 and "crédits achetés" in r.json()["detail"], r.text
    assert place(client, pid, sons[0], "souk_ambiance").status_code == 200  # a team sound is free
    free_creator = publish(other, wav, titre="Marché libre", prix="0").json()["id"]
    assert place(client, pid, sons[0], free_creator).status_code == 200


@needs_ffmpeg
def test_hobbyist_export_with_a_paying_sound_is_refused_and_nothing_is_debited(client, other, wav, test_video):
    paid = publish(other, wav, prix="20", consentement_entrainement="false").json()["id"]
    pid, sons = foley_points(client, test_video)
    # Put the paying sound in the point as if it had been placed (the decision route refuses it; the export is
    # the backstop, e.g. for "tout accepter" on a proposal made by the AI).
    repo = client.app.state.repo
    points = repo.load_points(pid)
    for p in points:
        if p.id == sons[0]["id"]:
            p.proposal["chosen"] = paid
            p.status = Status.approuve
    repo.save_points(pid, points)
    q = client.get(f"/api/projects/{pid}/export/devis").json()
    assert [s["sound_id"] for s in q["sons"]] == [paid]
    assert q["solde"] >= q["total"] and q["suffisant"] is False
    assert q["manque_credits_achetes"] == 22 and q["solde_sons"] == 0
    before = me(client)["credits"]
    r = client.post(f"/api/projects/{pid}/export", json={"total_accepte": q["total"]})
    assert r.status_code == 402 and "crédits achetés" in r.json()["detail"], r.text
    assert me(client)["credits"] == before
    assert other.get("/api/compte/gains").json()["en_attente"] == 0


@needs_ffmpeg
def test_with_purchased_credits_a_paying_sound_can_be_placed_and_exported(client, other, wav, test_video):
    paid = publish(other, wav, prix="20", consentement_entrainement="false").json()["id"]
    client.post("/api/packs/indie/achat")
    pid, sons = foley_points(client, test_video)
    assert place(client, pid, sons[0], paid).status_code == 200
    q = client.get(f"/api/projects/{pid}/export/devis").json()
    assert q["suffisant"] is True and q["manque_credits_achetes"] == 0 and q["total"] == 27
    r = client.post(f"/api/projects/{pid}/export", json={"total_accepte": q["total"]})
    assert r.status_code == 200, r.text
    assert me(client)["credits"] == 450 - 2 - 27
    assert other.get("/api/compte/gains").json()["en_attente"] == 20


# --- profile ---------------------------------------------------------------------------------------


def test_change_pseudonym(client, other):
    r = client.put("/api/compte/profil", json={"pseudonyme": "  Amel   la Tunisoise "})
    assert r.status_code == 200 and r.json()["account"]["pseudonyme"] == "Amel la Tunisoise"
    assert me(client)["account"]["pseudonyme"] == "Amel la Tunisoise"
    # Changing only the case of one's own pseudonym is fine.
    assert client.put("/api/compte/profil", json={"pseudonyme": "amel la tunisoise"}).status_code == 200


def test_pseudonym_rules(client, other):
    r = client.put("/api/compte/profil", json={"pseudonyme": "bilel"})
    assert r.status_code == 422 and "déjà pris" in r.json()["detail"]
    r = client.put("/api/compte/profil", json={"pseudonyme": "A"})
    assert r.status_code == 422 and "2 à 40" in r.json()["detail"]
    assert me(client)["account"]["pseudonyme"] == "Amel"


@needs_ffmpeg
def test_published_sounds_follow_the_new_pseudonym(client, other, wav):
    sid = publish(client, wav, prix="5").json()["id"]
    assert other.get(f"/api/library/{sid}").json()["auteur"] == "Amel"
    assert client.put("/api/compte/profil", json={"pseudonyme": "Amel B"}).status_code == 200
    assert other.get(f"/api/library/{sid}").json()["auteur"] == "Amel B"
    team = other.get("/api/library/souk_ambiance").json()
    assert team["auteur"] != "Amel B"


def test_profile_needs_a_session(app):
    with TestClient(app) as c:
        assert c.put("/api/compte/profil", json={"pseudonyme": "Zed"}).status_code == 401
        body = {"mot_de_passe_actuel": "x", "nouveau_mot_de_passe": "motdepasse2"}
        assert c.put("/api/compte/mot-de-passe", json=body).status_code == 401


def test_change_password(app, client):
    second = TestClient(app)
    login = {"email": "amel@test.tn", "password": "motdepasse"}
    assert second.post("/api/auth/connexion", json=login).status_code == 200
    assert me(second)["account"]["email"] == "amel@test.tn"

    r = client.put("/api/compte/mot-de-passe",
                   json={"mot_de_passe_actuel": "motdepasse", "nouveau_mot_de_passe": "unautremot"})
    assert r.status_code == 204
    assert me(client)["account"]["email"] == "amel@test.tn"  # this session stays open
    assert second.get("/api/auth/moi").status_code == 401  # the other one is closed

    fresh = TestClient(app)
    assert fresh.post("/api/auth/connexion",
                      json={"email": "amel@test.tn", "password": "motdepasse"}).status_code == 401
    assert fresh.post("/api/auth/connexion",
                      json={"email": "amel@test.tn", "password": "unautremot"}).status_code == 200


def test_change_password_refusals(client):
    r = client.put("/api/compte/mot-de-passe",
                   json={"mot_de_passe_actuel": "faux", "nouveau_mot_de_passe": "unautremot"})
    # 422, not 401: the browser must not take a typo for an expired session.
    assert r.status_code == 422 and "actuel" in r.json()["detail"]
    r = client.put("/api/compte/mot-de-passe",
                   json={"mot_de_passe_actuel": "motdepasse", "nouveau_mot_de_passe": "court"})
    assert r.status_code == 422 and "8 caractères" in r.json()["detail"]
    assert me(client)["account"]["email"] == "amel@test.tn"
