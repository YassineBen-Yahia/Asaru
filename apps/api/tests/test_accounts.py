from datetime import UTC, datetime, timedelta

import pytest

from asaru.accounts.passwords import hash_password, verify_password
from asaru.accounts.store import AccountError, AuthError, account_store


@pytest.fixture
def store(settings):
    return account_store(settings)


def test_password_hash_roundtrip():
    h = hash_password("motdepasse")
    assert h.startswith("scrypt$16384$8$1$")
    assert verify_password("motdepasse", h)
    assert not verify_password("autre-mot", h)
    assert not verify_password("motdepasse", "n-importe-quoi")
    assert hash_password("motdepasse") != h


def test_register_normalises_and_grants_signup_pack(store, settings):
    acc = store.register(" Amel@Test.TN ", "motdepasse", "  Amel ", settings)
    assert acc.email == "amel@test.tn"
    assert acc.pseudonyme == "Amel"
    assert store.get(acc.id) == acc
    with store.db.connect() as con:
        rows = con.execute(
            "SELECT kind, wallet, amount, pack_id FROM ledger WHERE account_id = ?", (acc.id,)
        ).fetchall()
    assert rows == [("pack_offert", "credits", 50, "hobbyist")]


@pytest.mark.parametrize(
    ("email", "password", "pseudo", "mot"),
    [
        ("amel", "motdepasse", "Nouvelle", "e-mail"),
        ("amel@test", "motdepasse", "Nouvelle", "e-mail"),
        ("a@b@c.tn", "motdepasse", "Nouvelle", "e-mail"),
        ("nouvelle@test.tn", "1234567", "Nouvelle", "mot de passe"),
        ("nouvelle@test.tn", "motdepasse", "N", "pseudonyme"),
        ("nouvelle@test.tn", "motdepasse", "x" * 41, "pseudonyme"),
        ("AMEL@test.tn", "motdepasse", "Nouvelle", "e-mail"),
        ("nouvelle@test.tn", "motdepasse", "amel", "pseudonyme"),
    ],
)
def test_register_rejects(store, settings, email, password, pseudo, mot):
    store.register("amel@test.tn", "motdepasse", "Amel", settings)
    with pytest.raises(AccountError, match=mot):
        store.register(email, password, pseudo, settings)


@pytest.mark.parametrize("second", ["élodie", "ÉLODIE", "Élodie"])
def test_register_pseudonym_unique_beyond_ascii(store, settings, second):
    store.register("a@test.tn", "motdepasse", "Élodie", settings)
    with pytest.raises(AccountError, match="Ce pseudonyme est déjà pris."):
        store.register("b@test.tn", "motdepasse", second, settings)


def test_register_failure_leaves_no_account_nor_credits(store, settings):
    store.register("a@test.tn", "motdepasse", "Amel", settings)
    with pytest.raises(AccountError):
        store.register("b@test.tn", "motdepasse", "AMEL", settings)
    with store.db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 1
        assert con.execute("SELECT COUNT(*) FROM ledger").fetchone()[0] == 1


def test_authenticate(store, settings):
    acc = store.register("amel@test.tn", "motdepasse", "Amel", settings)
    assert store.authenticate(" AMEL@test.tn", "motdepasse") == acc
    with pytest.raises(AuthError) as wrong:
        store.authenticate("amel@test.tn", "faux-mot-de-passe")
    with pytest.raises(AuthError) as unknown:
        store.authenticate("inconnu@test.tn", "motdepasse")
    assert str(wrong.value) == str(unknown.value) == "E-mail ou mot de passe incorrect."


def test_sessions(store, settings):
    acc = store.register("amel@test.tn", "motdepasse", "Amel", settings)
    token = store.open_session(acc.id, 30)
    assert store.account_for_token(token) == acc
    with store.db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM sessions WHERE token_hash = ?", (token,)).fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1
    assert store.account_for_token(None) is None
    assert store.account_for_token("inconnu") is None
    store.close_session(token)
    assert store.account_for_token(token) is None

    expired = store.open_session(acc.id, 30)
    past = (datetime.now(UTC) - timedelta(seconds=5)).isoformat(timespec="seconds")
    with store.db.connect() as con:
        con.execute("UPDATE sessions SET expires_at = ?", (past,))
    assert store.account_for_token(expired) is None
