"""SQLite database (standard library): projects, points, decisions and library sounds.

Media and large artifacts (video, audio, keyframes, transcript, subtitles, export kit, cache) stay
on disk. One connection per operation; WAL lets the progress stream read while an analysis writes.
The schema is versioned with `PRAGMA user_version`: append to MIGRATIONS, never edit a past entry.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from asaru.core.config import Settings

MIGRATIONS: list[str] = [
    # 1. Projects, points, decisions, sounds. Rows keep the full Pydantic model as JSON (`data`);
    #    the other columns are there to filter, order and cascade.
    """
    CREATE TABLE projects (
        id TEXT PRIMARY KEY,
        created_at TEXT NOT NULL,
        data TEXT NOT NULL
    );
    CREATE TABLE points (
        project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        id TEXT NOT NULL,
        ordre INTEGER NOT NULL,
        type TEXT NOT NULL,
        status TEXT NOT NULL,
        data TEXT NOT NULL,
        PRIMARY KEY (project_id, id)
    );
    CREATE TABLE decisions (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        point_id TEXT NOT NULL,
        data TEXT NOT NULL
    );
    CREATE INDEX decisions_project ON decisions(project_id);
    CREATE TABLE sounds (
        id TEXT PRIMARY KEY,
        origine TEXT NOT NULL,
        statut TEXT NOT NULL,
        data TEXT NOT NULL
    );
    """,
    # 2. Comptes, sessions, grand livre (ajout seul), licences, achats et retraits simulés ; propriétaires
    #    des projets et des sons (nuls : sons de l'équipe, ou données d'avant les comptes).
    """
    CREATE TABLE accounts (
        id TEXT PRIMARY KEY,
        email TEXT NOT NULL UNIQUE,
        pseudonyme TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE sessions (
        token_hash TEXT PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts(id),
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL
    );
    CREATE TABLE ledger (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT NOT NULL REFERENCES accounts(id),
        wallet TEXT NOT NULL,
        amount INTEGER NOT NULL,
        kind TEXT NOT NULL,
        project_id TEXT,
        sound_id TEXT,
        licence_id TEXT,
        pack_id TEXT,
        refunds INTEGER UNIQUE,
        label TEXT NOT NULL,
        available_at TEXT,
        created_at TEXT NOT NULL
    );
    CREATE INDEX ledger_account_wallet ON ledger(account_id, wallet);
    CREATE INDEX ledger_project ON ledger(project_id);
    CREATE TABLE licences (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        sound_id TEXT NOT NULL,
        buyer_id TEXT NOT NULL,
        creator_id TEXT,
        prix_createur INTEGER NOT NULL,
        commission INTEGER NOT NULL,
        total INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE (project_id, sound_id)
    );
    CREATE TABLE purchases (
        id TEXT PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts(id),
        pack_id TEXT NOT NULL,
        credits INTEGER NOT NULL,
        prix TEXT NOT NULL,
        devise TEXT NOT NULL,
        mode TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE withdrawals (
        id TEXT PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts(id),
        credits INTEGER NOT NULL,
        montant TEXT NOT NULL,
        devise TEXT NOT NULL,
        taux TEXT NOT NULL,
        statut TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    ALTER TABLE projects ADD COLUMN owner_id TEXT;
    ALTER TABLE sounds ADD COLUMN owner_id TEXT;
    CREATE INDEX projects_owner ON projects(owner_id);
    """,
    # 3. Les libellés d'historique ne disent plus « simulé » (l'écriture `simule` des tables purchases et
    #    withdrawals, elle, reste : c'est l'état réel du paiement).
    """
    UPDATE ledger SET label = REPLACE(label, 'Achat simulé du pack', 'Achat du pack')
        WHERE label LIKE 'Achat simulé du pack%';
    UPDATE ledger SET label = REPLACE(label, 'Retrait simulé de', 'Retrait de')
        WHERE label LIKE 'Retrait simulé de%';
    """,
    # 4. Registre public : une entrée par projet exporté, instantané des seules données publiques du passeport.
    #    Ni clé étrangère ni cascade : l'entrée survit à la suppression du projet.
    """
    CREATE TABLE registre (
        project_id TEXT PRIMARY KEY,
        public_id TEXT NOT NULL UNIQUE,
        publie_le TEXT NOT NULL,
        premier_export_le TEXT NOT NULL,
        mis_a_jour_le TEXT NOT NULL,
        statut TEXT NOT NULL,
        data TEXT NOT NULL
    );
    """,
    # 5. Scellement de l'identité : l'entrée existe dès l'export, `publie_le` devient « date à partir de laquelle
    #    l'identité est publique ». Propriétaire privé (l'entrée survit au projet), engagement salé du passeport,
    #    journal à ajout seul, signalements, administrateurs et suspension de l'embargo par compte.
    """
    ALTER TABLE registre ADD COLUMN owner_id TEXT;
    ALTER TABLE registre ADD COLUMN scelle INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE registre ADD COLUMN echeance TEXT;
    ALTER TABLE registre ADD COLUMN plafond_le TEXT;
    ALTER TABLE registre ADD COLUMN date_prevue TEXT;
    ALTER TABLE registre ADD COLUMN motif TEXT;
    ALTER TABLE registre ADD COLUMN derniere_declaration_le TEXT;
    ALTER TABLE registre ADD COLUMN engagement TEXT;
    ALTER TABLE registre ADD COLUMN sel TEXT;
    ALTER TABLE registre ADD COLUMN conditions_version INTEGER;
    ALTER TABLE registre ADD COLUMN conditions_acceptees_le TEXT;
    ALTER TABLE registre ADD COLUMN revoque_motif TEXT;
    UPDATE registre SET owner_id = (SELECT owner_id FROM projects WHERE projects.id = registre.project_id);
    UPDATE registre SET scelle = 1, echeance = publie_le, date_prevue = publie_le,
        motif = 'repris de l''ancien embargo', plafond_le = date(substr(premier_export_le, 1, 10), '+24 months')
        WHERE publie_le > date('now');
    CREATE TABLE registre_evenements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        public_id TEXT NOT NULL,
        type TEXT NOT NULL,
        detail TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE INDEX registre_evenements_entry ON registre_evenements(public_id);
    CREATE TABLE registre_signalements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL,
        lien TEXT NOT NULL,
        date_publique TEXT NOT NULL,
        son_id TEXT,
        public_id TEXT,
        precisions TEXT NOT NULL,
        statut TEXT NOT NULL DEFAULT 'ouvert',
        traite_le TEXT,
        entree_confirmee TEXT
    );
    ALTER TABLE accounts ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE accounts ADD COLUMN embargo_suspendu_le TEXT;
    """,
]


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._migrate()

    def _open(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=10)
        con.execute("PRAGMA foreign_keys = ON")
        return con

    @contextmanager
    def connect(self, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        """A connection for one operation: committed on success, rolled back on error, then closed.

        `immediate=True` takes the write lock at once (BEGIN IMMEDIATE), so a read-then-write
        (check a balance, then spend) is serialised with any other writer."""
        con = self._open()
        try:
            if immediate:
                con.execute("BEGIN IMMEDIATE")
            yield con
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()

    def _migrate(self) -> None:
        con = self._open()
        try:
            con.execute("PRAGMA journal_mode = WAL")
            version = con.execute("PRAGMA user_version").fetchone()[0]
            for i, script in enumerate(MIGRATIONS[version:], start=version + 1):
                con.executescript(f"BEGIN; {script} PRAGMA user_version = {i}; COMMIT;")
        finally:
            con.close()


_databases: dict[Path, Database] = {}
_databases_guard = threading.Lock()


def database_for(settings: Settings) -> Database:
    """The database named in the settings, opened (and migrated) once per process."""
    path = settings.resolve(settings.paths.database).resolve()
    with _databases_guard:
        if path not in _databases:
            _databases[path] = Database(path)
        return _databases[path]
