"""Registry store: migration, embargo rules, public snapshot, visibility by date."""

import json
from datetime import date, timedelta

import pytest

from asaru.core.config import RegistreCfg
from asaru.core.db import database_for
from asaru.registry import store
from asaru.registry.store import (
    RegistryError,
    add_years,
    find_visible,
    get_entry,
    max_publication_date,
    public_snapshot,
    resolve_publication,
    upsert_entry,
    visible_entries,
)

TODAY = date(2026, 11, 18)
CFG = RegistreCfg()
NOW = "2026-11-18T10:00:00+00:00"


def make_passport(titre="Scène", cineaste="Amel", empreinte="a" * 64) -> dict:
    return {
        "projet": {"id": "p1", "titre": titre, "cineaste": cineaste, "video_source": "secret.mp4",
                   "duree_s": 12.0},
        "genere_le": NOW, "asaru_version": "0.1.0",
        "sons": [{"id": "s1", "titre": "Souk", "nature": "reel", "auteur": "Bilel", "usage": "pp_001",
                  "licence": {"id": "LIC-1", "type": "t", "gratuite": False}, "sme": "x"},
                 {"id": "s2", "titre": "Pas", "nature": "reel", "auteur": None, "usage": "pp_002",
                  "licence": None, "sme": "x"}],
        "qui_a_fait_quoi": [{"element": "Sous-titres", "mention": "générés par IA", "detail": "d", "ia": True}],
        "energie": {"estimation": None, "mention": "non mesurée"},
        "empreinte": {"algorithme": "sha256", "valeur": empreinte, "fichiers": {"fr.srt": "b" * 64}},
        "statut": "valide",
        "traitement": {"modeles": []}, "points": {"total": 1}, "export": {"fichiers": []},
    }


@pytest.fixture
def db(settings):
    return database_for(settings)


def put(db, project_id="p1", public_id="pub1", publie_le="2026-11-18", passport=None, now=NOW):
    with db.connect(immediate=True) as con:
        upsert_entry(con, project_id, public_id, publie_le, passport or make_passport(), now)


def test_migration_creates_registre_without_cascade(db):
    with db.connect() as con:
        assert con.execute("SELECT name FROM sqlite_master WHERE name = 'registre'").fetchone()
        assert con.execute("PRAGMA foreign_key_list(registre)").fetchall() == []


def test_resolve_new_entry_defaults_to_today_and_random_id(db):
    with db.connect() as con:
        first = resolve_publication(con, "p1", None, TODAY, CFG)
        second = resolve_publication(con, "p1", None, TODAY, CFG)
    assert first[1] == TODAY.isoformat()
    assert first[0] != second[0] and len(first[0]) >= 12


def test_embargo_bounds(db):
    limit = max_publication_date(TODAY, CFG)
    assert limit == date(2029, 11, 18)
    with db.connect() as con:
        for ok in (TODAY, TODAY + timedelta(days=1), limit):
            assert resolve_publication(con, "p1", ok, TODAY, CFG)[1] == ok.isoformat()
        with pytest.raises(RegistryError, match="dépasser 3 ans"):
            resolve_publication(con, "p1", limit + timedelta(days=1), TODAY, CFG)
        with pytest.raises(RegistryError, match="dans le passé"):
            resolve_publication(con, "p1", TODAY - timedelta(days=1), TODAY, CFG)


def test_add_years_leap_day():
    assert add_years(date(2028, 2, 29), 3) == date(2031, 2, 28)
    assert add_years(date(2028, 2, 29), 4) == date(2032, 2, 29)


def test_resolve_existing_keeps_values_and_refuses_date(db):
    put(db, public_id="pub1", publie_le="2026-12-25")
    with db.connect() as con:
        assert resolve_publication(con, "p1", None, TODAY, CFG) == ("pub1", "2026-12-25")
        with pytest.raises(RegistryError, match="fixée au premier export et ne peut plus changer"):
            resolve_publication(con, "p1", TODAY, TODAY, CFG)


def test_upsert_updates_data_only(db):
    put(db, public_id="pub1", publie_le="2026-12-25", passport=make_passport(empreinte="a" * 64))
    put(db, public_id="other", publie_le="2030-01-01", passport=make_passport(empreinte="c" * 64),
        now="2026-11-20T10:00:00+00:00")
    with db.connect() as con:
        entry = get_entry(con, "p1")
    assert (entry.public_id, entry.publie_le, entry.premier_export_le) == ("pub1", "2026-12-25", NOW)
    assert entry.mis_a_jour_le == "2026-11-20T10:00:00+00:00"
    assert entry.data["empreinte"] == "c" * 64


def test_upsert_requires_transaction(db):
    with db.connect() as con, pytest.raises(RuntimeError):
        upsert_entry(con, "p1", "pub1", "2026-11-18", make_passport(), NOW)


def test_snapshot_keeps_only_public_fields():
    snap = public_snapshot(make_passport())
    assert set(snap) == {"titre", "cineaste", "exporte_le", "asaru_version", "sons", "qui_a_fait_quoi", "usage_ia",
                         "energie", "empreinte", "statut"}
    assert snap["sons"] == [{"titre": "Souk", "nature": "reel", "auteur": "Bilel", "licence_id": "LIC-1"},
                            {"titre": "Pas", "nature": "reel", "auteur": None, "licence_id": None}]
    assert snap["usage_ia"] is True and snap["empreinte"] == "a" * 64
    dumped = json.dumps(snap)
    for private in ("video_source", "secret.mp4", "traitement", "duree_s", '"id"'):
        assert private not in dumped


def test_snapshot_hides_the_content_of_cultural_notes():
    """The doc: notes are never public. A note's detail names a word of the film's dialogue and a point id."""
    passport = make_passport()
    passport["qui_a_fait_quoi"].append({"element": "Note culturelle", "mention": "brouillon IA, approuvé par "
                                        "l'auteur·rice", "detail": "pp_002 : « zgharit »", "ia": True})
    snap = public_snapshot(passport)
    note = next(f for f in snap["qui_a_fait_quoi"] if f["element"] == "Note culturelle")
    assert note["mention"] == "brouillon IA, approuvé par l'auteur·rice" and note["ia"] is True
    dumped = json.dumps(snap, ensure_ascii=False)
    assert "zgharit" not in dumped and "pp_002" not in dumped


def test_snapshot_usage_ia_false_without_ai_fact():
    passport = make_passport()
    passport["qui_a_fait_quoi"] = [{"element": "SME", "mention": "m", "detail": "d", "ia": False}]
    assert public_snapshot(passport)["usage_ia"] is False


def test_visibility_by_date_and_order(db):
    put(db, "p1", "yesterday", (TODAY - timedelta(days=1)).isoformat())
    put(db, "p2", "today", TODAY.isoformat())
    put(db, "p3", "tomorrow", (TODAY + timedelta(days=1)).isoformat())
    with db.connect() as con:
        assert [e.public_id for e in visible_entries(con, TODAY)] == ["today", "yesterday"]
        assert find_visible(con, "tomorrow", TODAY) is None
        assert find_visible(con, "today", TODAY).project_id == "p2"
        assert find_visible(con, "tomorrow", TODAY + timedelta(days=1)).project_id == "p3"


def test_today_utc_is_a_date():
    assert isinstance(store.today_utc(), date)
