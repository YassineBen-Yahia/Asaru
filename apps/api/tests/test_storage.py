"""SQLite storage: projects, points and decisions in the database, media on disk."""

import json
import sqlite3

import pytest

from asaru.core.db import MIGRATIONS, Database
from asaru.core.schemas import Decision, Point, PointType, Project
from asaru.core.storage import ProjectRepository


def make_point(pid: str, n: int, start: float) -> Point:
    return Point(id=f"pp_{n:03d}", project_id=pid, type=PointType.sens, start=start, end=start + 1,
                 risk="r", proposal={"glossary_id": None, "term": "t", "note_short": "n",
                                     "note_long": "l", "in_glossary": False},
                 nature="ia", source_module="culture")


def test_roundtrip_project_points_decisions(repo):
    repo.create(Project(id="p1", source_video="v.mp4", title="Titre"))
    project = repo.load_project("p1")
    project.status = "analyse"
    repo.save_project(project)
    # Order is kept as saved, not sorted by start or id.
    points = [make_point("p1", 2, 5.0), make_point("p1", 1, 1.0)]
    repo.save_points("p1", points)
    repo.append_decisions("p1", [Decision(point_id="pp_002", decision="approuve")])
    repo.append_decisions("p1", [Decision(point_id="pp_001", decision="rejete")])

    assert repo.load_project("p1").status == "analyse"
    assert [p.id for p in repo.load_points("p1")] == ["pp_002", "pp_001"]
    assert repo.load_points("p1") == points
    assert [d.point_id for d in repo.load_decisions("p1")] == ["pp_002", "pp_001"]
    assert repo.exists("p1") and repo.list_ids() == ["p1"]


def test_delete_removes_rows_and_folder(repo):
    paths = repo.create(Project(id="p1", source_video="v.mp4"))
    repo.save_points("p1", [make_point("p1", 1, 0.0)])
    repo.append_decisions("p1", [Decision(point_id="pp_001", decision="approuve")])
    repo.delete("p1")
    assert not paths.root.exists()
    assert not repo.exists("p1") and repo.list_ids() == []
    with repo.db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM points").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 0


def test_list_ids_ignores_old_json_folders(repo):
    old = repo.root / "ancien-projet"
    old.mkdir(parents=True)
    (old / "project.json").write_text(json.dumps({"id": "ancien-projet", "source_video": "v.mp4"}))
    assert repo.list_ids() == []
    assert not repo.exists("ancien-projet")


def test_read_while_write_transaction_open(repo):
    repo.create(Project(id="p1", source_video="v.mp4"))
    with repo.db.connect() as writer:
        writer.execute("BEGIN IMMEDIATE")
        writer.execute("UPDATE projects SET created_at = 'x' WHERE id = 'p1'")
        # The progress stream reads while an analysis writes: WAL lets the reader through.
        assert repo.load_project("p1").id == "p1"


def test_migrations_idempotent(tmp_path):
    path = tmp_path / "asaru.db"
    Database(path)
    db = Database(path)
    with db.connect() as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS)


def test_new_id_avoids_existing_projects(tmp_path):
    repo = ProjectRepository(tmp_path / "projects", Database(tmp_path / "asaru.db"))
    first = repo.new_id(tmp_path / "Scène 1.mp4")
    repo.create(Project(id=first, source_video="v.mp4"))
    assert repo.new_id(tmp_path / "Scène 1.mp4") != first


BILLING_TABLES = {"accounts", "sessions", "ledger", "licences", "purchases", "withdrawals"}


def tables(db: Database) -> set[str]:
    with db.connect() as con:
        return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def test_migration_2_creates_billing_tables(tmp_path):
    db = Database(tmp_path / "x.db")
    with db.connect() as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS)
    assert BILLING_TABLES <= tables(db)


def test_migration_2_on_a_version_1_database(tmp_path):
    path = tmp_path / "x.db"
    con = sqlite3.connect(path)
    con.executescript(f"BEGIN; {MIGRATIONS[0]} PRAGMA user_version = 1; COMMIT;")
    con.execute("INSERT INTO projects (id, created_at, data) VALUES ('p1', 'now', '{}')")
    con.commit()
    con.close()

    db = Database(path)
    with db.connect() as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS)
        assert con.execute("SELECT owner_id FROM projects WHERE id = 'p1'").fetchone() == (None,)
    assert BILLING_TABLES <= tables(db)


def test_list_ids_filters_by_owner(repo):
    repo.create(Project(id="pa", source_video="v.mp4", owner_id="a"))
    repo.create(Project(id="pb", source_video="v.mp4", owner_id="b"))
    assert repo.list_ids("a") == ["pa"]
    assert repo.list_ids() == ["pa", "pb"]
    assert repo.load_project("pa").owner_id == "a"


def test_immediate_transaction_serialises_writers(tmp_path):
    db = Database(tmp_path / "x.db")
    with db.connect(immediate=True):
        other = sqlite3.connect(db.path, timeout=0.1)
        try:
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                other.execute("BEGIN IMMEDIATE")
        finally:
            other.close()
    # Released at commit: another writer gets in.
    other = sqlite3.connect(db.path, timeout=0.1)
    other.execute("BEGIN IMMEDIATE")
    other.rollback()
    other.close()


def test_migration_3_drops_simule_from_old_ledger_labels(tmp_path):
    path = tmp_path / "x.db"
    con = sqlite3.connect(path)
    con.executescript(f"BEGIN; {MIGRATIONS[0]} {MIGRATIONS[1]} PRAGMA user_version = 2; COMMIT;")
    con.execute("INSERT INTO accounts (id, email, pseudonyme, password_hash, created_at) "
                "VALUES ('a', 'a@x.tn', 'A', 'h', 'n')")
    old = [("achat_pack", "Achat simulé du pack Indie Maker"),
           ("retrait", "Retrait simulé de 100 crédits de gains")]
    for kind, label in old:
        con.execute("INSERT INTO ledger (account_id, wallet, amount, kind, label, created_at) "
                    "VALUES ('a', 'credits', 1, ?, ?, 'n')", (kind, label))
    con.commit()
    con.close()
    with Database(path).connect() as con:
        labels = [r[0] for r in con.execute("SELECT label FROM ledger ORDER BY id")]
    assert labels == ["Achat du pack Indie Maker", "Retrait de 100 crédits de gains"]
