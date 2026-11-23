"""Comptes et sessions dans la base. Le mot de passe et le jeton ne sont jamais stockés en clair."""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
import unicodedata
import uuid
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel

from asaru.accounts.passwords import hash_password, verify_password
from asaru.billing.ledger import grant_signup_pack
from asaru.core.config import Settings
from asaru.core.db import Database, database_for
from asaru.core.schemas import utcnow

BAD_LOGIN = "E-mail ou mot de passe incorrect."
_DUMMY_HASH = hash_password("asaru")  # pour égaliser le temps de réponse d'un e-mail inconnu


class Account(BaseModel):
    id: str
    email: str
    pseudonyme: str
    created_at: str


class AccountError(ValueError):
    """Données d'inscription refusées (422)."""


class AuthError(Exception):
    """Identifiants ou session invalides (401)."""


class WrongPassword(AccountError):
    """Mot de passe actuel incorrect au changement de mot de passe (422, compte dans les tentatives)."""


def _fold(pseudonyme: str) -> str:
    """Forme de comparaison d'un pseudonyme : COLLATE NOCASE ne replie que l'ASCII, pas « É » / « é »."""
    return unicodedata.normalize("NFC", pseudonyme).casefold()


def _clean_email(email: str) -> str:
    email = email.strip().lower()
    local, _, domain = email.partition("@")
    ok = (
        len(email) <= 254
        and email.count("@") == 1
        and local
        and "." in domain
        and not domain.startswith(".")
        and not domain.endswith(".")
        and not any(c.isspace() for c in email)
    )
    if not ok:
        raise AccountError("Saisissez une adresse e-mail valide.")
    return email


def _clean_pseudonym(pseudonyme: str) -> str:
    pseudonyme = unicodedata.normalize("NFC", " ".join(pseudonyme.split()))
    if not 2 <= len(pseudonyme) <= 40:
        raise AccountError("Le pseudonyme doit contenir de 2 à 40 caractères.")
    return pseudonyme


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class AccountStore:
    def __init__(self, db: Database):
        self.db = db

    def register(self, email: str, password: str, pseudonyme: str, settings: Settings) -> Account:
        email = _clean_email(email)
        pseudonyme = _clean_pseudonym(pseudonyme)
        if len(password) < 8:
            raise AccountError("Le mot de passe doit contenir au moins 8 caractères.")
        password_hash = hash_password(password)  # avant la transaction : scrypt est lent
        account = Account(id=uuid.uuid4().hex, email=email, pseudonyme=pseudonyme, created_at=utcnow())
        try:
            with self.db.connect(immediate=True) as con:
                wanted = _fold(pseudonyme)
                if any(_fold(row[0]) == wanted for row in con.execute("SELECT pseudonyme FROM accounts")):
                    raise AccountError("Ce pseudonyme est déjà pris.")
                con.execute(
                    "INSERT INTO accounts (id, email, pseudonyme, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                    (account.id, account.email, account.pseudonyme, password_hash, account.created_at),
                )
                grant_signup_pack(con, account.id, settings.billing)
        except sqlite3.IntegrityError as exc:
            if "accounts.email" in str(exc):
                raise AccountError("Cet e-mail est déjà utilisé.") from exc
            if "accounts.pseudonyme" in str(exc):
                raise AccountError("Ce pseudonyme est déjà pris.") from exc
            raise
        return account

    def authenticate(self, email: str, password: str) -> Account:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT id, email, pseudonyme, created_at, password_hash FROM accounts WHERE email = ?",
                (email.strip().lower(),),
            ).fetchone()
        if row is None:
            verify_password(password, _DUMMY_HASH)
            raise AuthError(BAD_LOGIN)
        if not verify_password(password, row[4]):
            raise AuthError(BAD_LOGIN)
        return Account(id=row[0], email=row[1], pseudonyme=row[2], created_at=row[3])

    def get(self, account_id: str) -> Account | None:
        with self.db.connect() as con:
            row = con.execute(
                "SELECT id, email, pseudonyme, created_at FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()
        return Account(id=row[0], email=row[1], pseudonyme=row[2], created_at=row[3]) if row else None

    def open_session(self, account_id: str, days: int) -> str:
        """Ouvre une session et rend le jeton en clair (à poser dans le cookie) ; seule son empreinte est stockée."""
        token = secrets.token_urlsafe(32)
        now = datetime.now(UTC)
        with self.db.connect() as con:
            con.execute(
                "INSERT INTO sessions (token_hash, account_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (
                    _token_hash(token),
                    account_id,
                    now.isoformat(timespec="seconds"),
                    (now + timedelta(days=days)).isoformat(timespec="seconds"),
                ),
            )
        return token

    def account_for_token(self, token: str | None) -> Account | None:
        if not token:
            return None
        with self.db.connect() as con:
            row = con.execute(
                "SELECT a.id, a.email, a.pseudonyme, a.created_at, s.expires_at FROM sessions s "
                "JOIN accounts a ON a.id = s.account_id WHERE s.token_hash = ?",
                (_token_hash(token),),
            ).fetchone()
        if row is None or datetime.fromisoformat(row[4]) <= datetime.now(UTC):
            return None
        return Account(id=row[0], email=row[1], pseudonyme=row[2], created_at=row[3])

    def close_session(self, token: str) -> None:
        with self.db.connect() as con:
            con.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))

    def change_pseudonym(self, account_id: str, pseudonyme: str) -> Account:
        """Nouveau pseudonyme, unique comme à l'inscription. L'appelant met à jour les sons déjà publiés."""
        pseudonyme = _clean_pseudonym(pseudonyme)
        try:
            with self.db.connect(immediate=True) as con:
                wanted = _fold(pseudonyme)
                rows = con.execute("SELECT id, pseudonyme FROM accounts").fetchall()
                if any(other != account_id and _fold(name) == wanted for other, name in rows):
                    raise AccountError("Ce pseudonyme est déjà pris.")
                con.execute("UPDATE accounts SET pseudonyme = ? WHERE id = ?", (pseudonyme, account_id))
        except sqlite3.IntegrityError as exc:
            if "accounts.pseudonyme" in str(exc):
                raise AccountError("Ce pseudonyme est déjà pris.") from exc
            raise
        account = self.get(account_id)
        if account is None:
            raise AuthError("Connectez-vous pour continuer.")
        return account

    def change_password(self, account_id: str, current: str, new: str, keep_token: str | None) -> None:
        """Change le mot de passe après vérification de l'actuel, et ferme les autres sessions du compte
        (celle de `keep_token` reste ouverte). Un mauvais mot de passe actuel est un refus 422, pas un 401 :
        le navigateur ne doit pas croire que la session a expiré."""
        if len(new) < 8:
            raise AccountError("Le nouveau mot de passe doit contenir au moins 8 caractères.")
        with self.db.connect() as con:
            row = con.execute("SELECT password_hash FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if row is None or not verify_password(current, row[0]):
            raise WrongPassword("Le mot de passe actuel est incorrect.")
        new_hash = hash_password(new)  # hors transaction : scrypt est lent
        with self.db.connect(immediate=True) as con:
            con.execute("UPDATE accounts SET password_hash = ? WHERE id = ?", (new_hash, account_id))
            if keep_token:
                con.execute("DELETE FROM sessions WHERE account_id = ? AND token_hash != ?",
                            (account_id, _token_hash(keep_token)))
            else:
                con.execute("DELETE FROM sessions WHERE account_id = ?", (account_id,))


def is_admin(con: sqlite3.Connection, account_id: str) -> bool:
    row = con.execute("SELECT is_admin FROM accounts WHERE id = ?", (account_id,)).fetchone()
    return bool(row and row[0])


def embargo_suspended(con: sqlite3.Connection, account_id: str) -> bool:
    """True after a confirmed false declaration: the account's next exports are public at once."""
    row = con.execute("SELECT embargo_suspendu_le FROM accounts WHERE id = ?", (account_id,)).fetchone()
    return bool(row and row[0])


def account_store(settings: Settings) -> AccountStore:
    return AccountStore(database_for(settings))
