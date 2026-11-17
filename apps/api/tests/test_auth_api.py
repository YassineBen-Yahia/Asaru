"""Comptes par l'API : inscription, connexion, cookie de session, routes protégées, projets d'un autre compte."""

import pytest
from fastapi.testclient import TestClient

from asaru.api.app import create_app

from .conftest import needs_ffmpeg, register
from .test_api import InlineExecutor, upload


@pytest.fixture
def app(settings):
    return create_app(settings, executor=InlineExecutor())


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


def test_system_exposes_commission_rates_without_a_session(settings):
    # The publish form previews the price a buyer will see: it needs the rates, before any sign-in.
    with TestClient(create_app(settings)) as anonymous:
        billing = anonymous.get("/api/system").json()["billing"]
    cfg = settings.billing
    assert billing == {
        "commission": cfg.commission,
        "commission_consentement": cfg.commission_consentement,
        "prix_max_son": cfg.prix_max_son,
        "devise": cfg.devise,
    }
    assert billing["commission_consentement"] < billing["commission"]


def test_register_sets_session_cookie_and_returns_balance(client):
    r = client.post("/api/auth/inscription",
                    json={"email": "Amel@Test.tn", "pseudonyme": "Amel", "password": "motdepasse"})
    assert r.status_code == 201, r.text
    me = r.json()
    assert me["account"]["email"] == "amel@test.tn" and me["account"]["pseudonyme"] == "Amel"
    assert me["credits"] == 50 and me["gains_disponibles"] == 0 and me["gains_en_attente"] == 0
    assert "password" not in r.text and "hash" not in r.text
    cookie = r.headers["set-cookie"]
    lowered = cookie.lower()
    assert "asaru_session=" in cookie
    assert "httponly" in lowered and "samesite=lax" in lowered and "path=/" in lowered
    assert "secure" not in lowered  # réglage local : cookie_secure est false
    assert f"max-age={30 * 86400}" in lowered
    assert client.get("/api/auth/moi").json() == me


def test_register_refusals_are_french_422(client):
    register(client)
    r = client.post("/api/auth/inscription",
                    json={"email": "amel@test.tn", "pseudonyme": "Autre", "password": "motdepasse"})
    assert r.status_code == 422 and r.json()["detail"] == "Cet e-mail est déjà utilisé."
    r = client.post("/api/auth/inscription", json={"email": "b@test.tn", "pseudonyme": "B2", "password": "court"})
    assert r.status_code == 422 and "8 caractères" in r.json()["detail"]
    r = client.post("/api/auth/inscription",
                    json={"email": "c@test.tn", "pseudonyme": "C3", "password": "x" * 257})
    assert r.status_code == 422


def test_login_logout(client):
    register(client)
    r = client.post("/api/auth/deconnexion")
    assert r.status_code == 204
    assert "asaru_session=" in r.headers["set-cookie"]
    r = client.get("/api/auth/moi")
    assert r.status_code == 401 and r.json()["detail"] == "Connectez-vous pour continuer."

    r = client.post("/api/auth/connexion", json={"email": "amel@test.tn", "password": "faux-mot-de-passe"})
    assert r.status_code == 401 and r.json()["detail"] == "E-mail ou mot de passe incorrect."
    r = client.post("/api/auth/connexion", json={"email": "personne@test.tn", "password": "motdepasse"})
    assert r.status_code == 401 and r.json()["detail"] == "E-mail ou mot de passe incorrect."

    r = client.post("/api/auth/connexion", json={"email": "amel@test.tn", "password": "motdepasse"})
    assert r.status_code == 200 and r.json()["credits"] == 50
    assert "asaru_session=" in r.headers["set-cookie"]
    assert client.get("/api/auth/moi").status_code == 200


def test_logout_closes_the_session_server_side(client):
    register(client)
    token = client.cookies.get("asaru_session")
    assert client.post("/api/auth/deconnexion").status_code == 204
    client.cookies.set("asaru_session", token)  # a stolen copy of the cookie no longer works
    assert client.get("/api/auth/moi").status_code == 401


@pytest.mark.parametrize("method, url", [
    ("GET", "/api/projects"),
    ("GET", "/api/library"),
    ("POST", "/api/library/note-suggestion"),
    ("GET", "/api/auth/moi"),
])
def test_protected_routes_require_session(client, method, url):
    r = client.request(method, url, json={"titre": "Youyous"} if method == "POST" else None)
    assert r.status_code == 401 and r.json()["detail"] == "Connectez-vous pour continuer."
    assert client.get("/api/system").status_code == 200


def test_unknown_session_cookie_is_401(client):
    client.cookies.set("asaru_session", "jeton-invente")
    assert client.get("/api/projects").status_code == 401


def test_cors_allows_credentials(client):
    r = client.options("/api/projects", headers={
        "Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET",
    })
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert r.headers["access-control-allow-credentials"] == "true"


def test_cors_wildcard_origin_is_refused(settings, monkeypatch):
    monkeypatch.setenv("ASARU_CORS_ORIGINS", "http://localhost:3000, *")
    with pytest.raises(ValueError, match="ne peut pas contenir"):
        create_app(settings, executor=InlineExecutor())


@needs_ffmpeg
def test_other_accounts_project_is_404(app, client, test_video):
    amel = register(client)
    created = upload(client, test_video).json()["project"]
    assert created["owner_id"] == amel["account"]["id"]
    pid = created["id"]
    points = client.get(f"/api/projects/{pid}/points").json()
    assert points

    other = TestClient(app)  # its own cookie jar; the app's lifespan already runs in `client`
    register(other, email="bilel@test.tn", pseudonyme="Bilel")
    assert other.get("/api/projects").json() == []
    base = f"/api/projects/{pid}"
    for method, url, body in [
        ("GET", base, None),
        ("GET", f"{base}/events", None),
        ("GET", f"{base}/video", None),
        ("GET", f"{base}/subtitles", None),
        ("GET", f"{base}/points", None),
        ("POST", f"{base}/points/{points[0]['id']}/decision", {"decision": "approuve"}),
        ("GET", f"{base}/export/devis", None),
        ("POST", f"{base}/export", {"total_accepte": 0}),
        ("GET", f"{base}/passport", None),
        ("POST", f"{base}/analyse", {"cout_accepte": 7}),
        ("DELETE", base, None),
    ]:
        r = other.request(method, url, json=body)
        assert r.status_code == 404, (method, url, r.status_code)
        assert r.json()["detail"].startswith("Projet introuvable")

    # Nothing changed for the owner.
    assert client.get(base).status_code == 200
    assert client.get(f"{base}/points").json() == points
    assert [p["project"]["id"] for p in client.get("/api/projects").json()] == [pid]
