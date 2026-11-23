"""Limits on repeated attempts: sign-in, sign-up, password change (accounts/throttle.py)."""

import pytest
from fastapi.testclient import TestClient

from asaru.accounts.throttle import Throttle, TooManyAttempts, wait_text
from asaru.api.app import create_app

from .conftest import register
from .test_api import InlineExecutor


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_throttle_counts_within_the_window_then_forgets():
    clock = Clock()
    throttle = Throttle(clock)
    key = ("connexion", "amel@test.tn")
    for _ in range(3):
        throttle.check(key, 3, 60, "Trop.")
        throttle.hit(key, 60)
    with pytest.raises(TooManyAttempts) as caught:
        throttle.check(key, 3, 60, "Trop.")
    assert caught.value.retry_after_s == 60 and "Réessayez dans 1 minute." in str(caught.value)
    clock.now += 60  # the oldest attempts leave the window
    throttle.check(key, 3, 60, "Trop.")
    throttle.hit(key, 60)
    throttle.clear(key)
    throttle.check(key, 1, 60, "Trop.")
    assert wait_text(61) == "2 minutes" and wait_text(5) == "1 minute"


@pytest.fixture
def client(settings):
    settings.auth.tentatives_max = 3
    settings.auth.tentatives_ip_max = 5
    settings.auth.inscriptions_ip_max = 2
    with TestClient(create_app(settings, executor=InlineExecutor())) as c:
        yield c


def login(client, email="amel@test.tn", password="motdepasse"):
    return client.post("/api/auth/connexion", json={"email": email, "password": password})


def test_failed_sign_ins_are_limited_per_email_even_with_the_right_password_after(client):
    register(client)
    client.post("/api/auth/deconnexion")
    for _ in range(3):
        assert login(client, password="mauvais!").status_code == 401
    blocked = login(client)  # right password, but the limit is reached
    assert blocked.status_code == 429
    assert "Trop de tentatives de connexion" in blocked.json()["detail"]
    assert int(blocked.headers["Retry-After"]) > 0
    # Another e-mail from the same address is not blocked by this account's counter.
    assert login(client, email="autre@test.tn").status_code == 401


def test_a_successful_sign_in_clears_the_email_counter(client):
    register(client)
    client.post("/api/auth/deconnexion")
    for _ in range(2):
        login(client, password="mauvais!")
    assert login(client).status_code == 200
    for _ in range(2):
        assert login(client, password="mauvais!").status_code == 401  # counting starts again


def test_failed_sign_ins_are_limited_per_ip_across_emails(client):
    for index in range(5):
        assert login(client, email=f"inconnu{index}@test.tn").status_code == 401
    assert login(client, email="encore@test.tn").status_code == 429


def test_sign_ups_are_limited_per_ip(client):
    register(client, email="a@test.tn", pseudonyme="Ali")
    register(client, email="b@test.tn", pseudonyme="Bob")
    r = client.post("/api/auth/inscription", json={"email": "c@test.tn", "pseudonyme": "Cyd", "password": "motdepasse"})
    assert r.status_code == 429 and "Trop de comptes" in r.json()["detail"]


def test_wrong_current_passwords_are_limited(client):
    register(client)
    body = {"mot_de_passe_actuel": "mauvais!", "nouveau_mot_de_passe": "nouveau-mdp"}
    for _ in range(3):
        assert client.put("/api/compte/mot-de-passe", json=body).status_code == 422
    right = {"mot_de_passe_actuel": "motdepasse", "nouveau_mot_de_passe": "nouveau-mdp"}
    assert client.put("/api/compte/mot-de-passe", json=right).status_code == 429
    # A too-short new password is not a guess: it is not counted.
    fresh = create_app(client.app.state.settings, executor=InlineExecutor())
    with TestClient(fresh) as other:
        register(other, email="z@test.tn", pseudonyme="Zoe")
        short = {"mot_de_passe_actuel": "motdepasse", "nouveau_mot_de_passe": "court"}
        for _ in range(4):
            assert other.put("/api/compte/mot-de-passe", json=short).status_code == 422
        assert other.put("/api/compte/mot-de-passe", json=right).status_code == 204
