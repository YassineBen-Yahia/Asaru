"""Registry store: migration, seal rules, state by date, owner actions, revocation, public snapshot, commitment."""

import json
from datetime import date, timedelta

import pytest

from asaru.core.config import RegistreCfg
from asaru.core.db import database_for
from asaru.registry import store
from asaru.registry.store import (
    COMMITTED_KEYS,
    Publication,
    RegistryError,
    SealRequest,
    add_months,
    commitment,
    contributions_ia,
    declarations,
    fingerprints,
    get_entry,
    public_snapshot,
    resolve_publication,
    state_of,
    upsert_entry,
)

TODAY = date(2026, 11, 18)  # initial period ends 2027-11-18, the cap is 2028-11-18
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


def seal_request(prevue=date(2031, 1, 1), motif="Première en festival", ok=True):
    return SealRequest(motif, prevue, ok)


def put(db, project_id="p1", public_id="pub1", seal=None, publie_le=None, passport=None, now=NOW, today=TODAY,
        owner="acc1"):
    """Writes an entry: sealed by `seal` (a SealRequest) or published `publie_le` (today by default)."""
    with db.connect(immediate=True) as con:
        if seal:
            pub = resolve_publication(con, project_id, seal, today, CFG, False)
            pub = Publication(public_id, pub.publie_le, True, pub.seal)
        else:
            pub = Publication(public_id, publie_le or today.isoformat(), False, None)
        upsert_entry(con, project_id, owner, pub, passport or make_passport(), now, conditions_acceptees=bool(seal))


def entry(db, project_id="p1"):
    with db.connect() as con:
        return get_entry(con, project_id)


def act(db, fn, *args, project_id="p1", **kwargs):
    """Runs an owner action on the project's entry in a write transaction; returns the entry after."""
    with db.connect(immediate=True) as con:
        fn(con, get_entry(con, project_id), *args, **kwargs)
        return get_entry(con, project_id)


def test_migration_creates_tables_without_cascade(db):
    with db.connect() as con:
        for name in ("registre", "registre_evenements", "registre_signalements"):
            assert con.execute("SELECT name FROM sqlite_master WHERE name = ?", (name,)).fetchone()
        assert con.execute("PRAGMA foreign_key_list(registre)").fetchall() == []
        columns = {r[1] for r in con.execute("PRAGMA table_info(accounts)")}
    assert {"is_admin", "embargo_suspendu_le"} <= columns


def test_add_months_clamps_to_the_end_of_the_month():
    assert add_months(date(2026, 11, 18), 12) == date(2027, 11, 18)
    assert add_months(date(2026, 8, 31), 6) == date(2027, 2, 28)
    assert add_months(date(2028, 2, 29), 12) == date(2029, 2, 28)
    assert add_months(date(2026, 12, 15), 1) == date(2027, 1, 15)


def test_no_embargo_publishes_today_with_a_random_id(db):
    with db.connect() as con:
        first = resolve_publication(con, "p1", None, TODAY, CFG, False)
        second = resolve_publication(con, "p1", None, TODAY, CFG, False)
    assert first.publie_le == TODAY.isoformat() and first.scelle is False and first.seal is None
    assert first.public_id != second.public_id and len(first.public_id) >= 12


def test_seal_dates_follow_the_settings(db):
    with db.connect() as con:
        far = resolve_publication(con, "p1", seal_request(date(2031, 1, 1)), TODAY, CFG, False)
        soon = resolve_publication(con, "p1", seal_request(date(2027, 3, 1)), TODAY, CFG, False)
        custom = resolve_publication(con, "p1", seal_request(date(2031, 1, 1)), TODAY,
                                     RegistreCfg(embargo_initial_mois=3, embargo_plafond_mois=9), False)
    assert far.seal["echeance"] == "2027-11-18" and far.seal["plafond_le"] == "2028-11-18"
    assert far.publie_le == "2027-11-18"  # the period end bounds a later intended date
    assert soon.publie_le == "2027-03-01"  # an earlier intended date reveals earlier
    assert custom.seal["echeance"] == "2027-02-18" and custom.seal["plafond_le"] == "2027-08-18"


def test_seal_refusals(db):
    with db.connect() as con:
        def refused(request, match, suspended=False):
            with pytest.raises(RegistryError, match=match):
                resolve_publication(con, "p1", request, TODAY, CFG, suspended)

        refused(seal_request(), "suspendue", suspended=True)
        refused(seal_request(motif="  "), "motif")
        refused(seal_request(motif="x" * 201), "200 caractères")
        refused(seal_request(prevue=TODAY - timedelta(days=1)), "dans le passé")
        refused(seal_request(ok=False), "conditions")
        assert resolve_publication(con, "p1", seal_request(prevue=TODAY), TODAY, CFG, False).publie_le == "2026-11-18"


def test_a_seal_cannot_be_requested_after_the_first_export(db):
    put(db, seal=seal_request())
    with db.connect() as con:
        assert resolve_publication(con, "p1", None, TODAY, CFG, False).public_id == "pub1"
        with pytest.raises(RegistryError, match="premier export"):
            resolve_publication(con, "p1", seal_request(), TODAY, CFG, False)


def test_sealed_entry_is_written_with_its_seal_and_journal(db):
    put(db, seal=seal_request(motif="Festival"))
    e = entry(db)
    assert (e.scelle, e.motif, e.echeance, e.plafond_le, e.date_prevue) == (
        1, "Festival", "2027-11-18", "2028-11-18", "2031-01-01")
    assert e.publie_le == "2027-11-18" and e.owner_id == "acc1" and e.conditions_version == store.CONDITIONS_VERSION
    assert e.conditions_acceptees_le == NOW and e.revoque_motif is None and e.engagement and e.sel
    with db.connect() as con:
        assert [t for t, _, _ in store.events(con, "pub1")] == ["scelle", "export"]


def test_state_changes_with_the_date_and_the_silence_reveals(db):
    put(db, seal=seal_request())
    e = entry(db)
    assert state_of(e, TODAY) == "scellee"
    assert state_of(e, date(2027, 11, 17)) == "scellee"
    assert state_of(e, date(2027, 11, 18)) == "revelee"  # no renewal, no declaration: the identity is public
    put(db, "p2", "pub2")
    assert state_of(entry(db, "p2"), TODAY) == "revelee"
    assert not entry(db, "p2").scelle


def test_renewal_window_steps_and_cap(db):
    put(db, seal=seal_request())
    cfg = CFG
    assert store.action_possible(entry(db), date(2027, 6, 1), cfg) is None  # too early
    assert store.action_possible(entry(db), date(2027, 10, 1), cfg) == "renouveler"
    with pytest.raises(RegistryError, match="jours"):
        act(db, store.renew, date(2027, 6, 1), NOW, cfg, None)
    e = act(db, store.renew, date(2027, 10, 1), NOW, cfg, None)
    assert e.echeance == "2028-05-18" and e.publie_le == "2028-05-18" and state_of(e, date(2027, 12, 1)) == "scellee"
    e = act(db, store.renew, date(2028, 4, 1), NOW, cfg, None)
    assert e.echeance == "2028-11-18"  # the cap
    with pytest.raises(RegistryError, match="plafond"):
        act(db, store.renew, date(2028, 10, 1), NOW, cfg, None)
    assert store.action_possible(entry(db), date(2028, 10, 1), cfg) == "declarer"


def test_declaration_only_at_the_cap_and_repeats(db):
    put(db, seal=seal_request(prevue=date(2035, 1, 1)))
    cfg = CFG
    with pytest.raises(RegistryError, match="plafond"):
        act(db, store.declare_not_released, date(2027, 10, 1), NOW, cfg, None)
    act(db, store.renew, date(2027, 10, 1), NOW, cfg, None)
    act(db, store.renew, date(2028, 4, 1), NOW, cfg, None)
    with pytest.raises(RegistryError, match="jours"):
        act(db, store.declare_not_released, date(2028, 5, 1), NOW, cfg, None)
    e = act(db, store.declare_not_released, date(2028, 10, 1), NOW, cfg, None)
    assert e.echeance == "2029-11-18" and e.derniere_declaration_le == "2028-10-01"
    assert state_of(e, date(2028, 11, 30)) == "scellee"  # still sealed, the declaration is public
    with db.connect() as con:
        assert declarations(con, "pub1") == ["2028-10-01"]
    e = act(db, store.declare_not_released, date(2029, 10, 1), NOW, cfg, None)
    assert e.echeance == "2030-11-18"
    assert state_of(entry(db), date(2030, 11, 18)) == "revelee"  # silence at the end of the period reveals


def test_new_intended_date_can_come_with_a_renewal(db):
    put(db, seal=seal_request(prevue=date(2027, 11, 1)))
    assert entry(db).publie_le == "2027-11-01"
    e = act(db, store.renew, date(2027, 10, 1), NOW, CFG, date(2028, 3, 1))
    assert (e.date_prevue, e.publie_le) == ("2028-03-01", "2028-03-01")
    put(db, "p2", "pub2", seal=seal_request())
    with pytest.raises(RegistryError, match="passé"):
        act(db, store.renew, date(2027, 10, 1), NOW, CFG, date(2027, 9, 1), project_id="p2")


def test_lift_reveals_now_and_ends_the_actions(db):
    put(db, seal=seal_request())
    today = date(2027, 1, 5)
    e = act(db, store.lift, today, NOW)
    assert e.publie_le == "2027-01-05" and state_of(e, today) == "revelee"
    for fn, args in ((store.lift, ()), (store.set_expected_date, (date(2027, 2, 1),))):
        with pytest.raises(RegistryError, match="plus scellée"):
            act(db, fn, today, NOW, *args)


def test_expected_date_moves_within_the_period(db):
    put(db, seal=seal_request(prevue=date(2027, 3, 1)))
    e = act(db, store.set_expected_date, date(2027, 1, 1), NOW, date(2027, 9, 1))
    assert (e.date_prevue, e.publie_le) == ("2027-09-01", "2027-09-01")
    with pytest.raises(RegistryError, match="échéance"):
        act(db, store.set_expected_date, date(2027, 1, 1), NOW, date(2027, 11, 19))
    with pytest.raises(RegistryError, match="passé"):
        act(db, store.set_expected_date, date(2027, 1, 1), NOW, date(2026, 12, 31))


def add_account(db, account_id="acc1"):
    with db.connect() as con:
        con.execute("INSERT INTO accounts (id, email, pseudonyme, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                    (account_id, f"{account_id}@t.tn", account_id, "x", NOW))


def test_revoke_reveals_at_the_real_date_and_suspends_the_embargo(db):
    add_account(db)
    put(db, seal=seal_request())
    day = date(2027, 2, 3)
    with db.connect(immediate=True) as con:
        store.revoke(con, get_entry(con, "p1"), day, date(2027, 3, 1), NOW)
    e = entry(db)
    assert e.revoque_motif == store.REVOKE_REASON and e.statut == "revoque" and e.publie_le == "2027-02-03"
    assert state_of(e, date(2027, 3, 1)) == "revoquee"
    with db.connect() as con:
        from asaru.accounts.store import embargo_suspended

        assert embargo_suspended(con, "acc1") is True
        assert "revoque" in [t for t, _, _ in store.events(con, "pub1")]
        with pytest.raises(RuntimeError):
            store.revoke(con, e, day, date(2027, 3, 1), NOW)  # no write transaction: refused
    with db.connect(immediate=True) as con, pytest.raises(RegistryError, match="déjà révoquée"):
        store.revoke(con, get_entry(con, "p1"), day, date(2027, 3, 1), NOW)


def test_revoke_refuses_an_entry_never_sealed_and_a_future_date(db):
    put(db)
    with db.connect(immediate=True) as con, pytest.raises(RegistryError, match="jamais été scellée"):
        store.revoke(con, get_entry(con, "p1"), TODAY, TODAY, NOW)
    put(db, "p2", "pub2", seal=seal_request())
    with db.connect(immediate=True) as con, pytest.raises(RegistryError, match="futur"):
        store.revoke(con, get_entry(con, "p2"), TODAY + timedelta(days=1), TODAY, NOW)


def test_reexport_keeps_the_seal_and_the_revocation_and_logs_the_fingerprint(db):
    put(db, seal=seal_request(), passport=make_passport(empreinte="a" * 64))
    before = entry(db)
    with db.connect(immediate=True) as con:
        store.revoke(con, get_entry(con, "p1"), date(2027, 2, 3), date(2027, 3, 1), NOW)
    put(db, public_id="pub1", seal=None, publie_le="2030-01-01", passport=make_passport(empreinte="c" * 64),
        now="2026-11-20T10:00:00+00:00")
    after = entry(db)
    assert (after.public_id, after.premier_export_le, after.echeance) == ("pub1", NOW, before.echeance)
    assert after.statut == "revoque" and after.revoque_motif  # a re-export never undoes a revocation
    assert after.mis_a_jour_le == "2026-11-20T10:00:00+00:00" and after.data["empreinte"] == "c" * 64
    assert after.engagement != before.engagement and after.sel != before.sel
    with db.connect() as con:
        assert fingerprints(con, "pub1") == ["a" * 64, "c" * 64]


def test_upsert_requires_transaction(db):
    with db.connect() as con, pytest.raises(RuntimeError):
        upsert_entry(con, "p1", "acc1", Publication("pub1", "2026-11-18", False, None), make_passport(), NOW)


def test_commitment_is_recomputable_and_salted():
    snap = public_snapshot(make_passport())
    shown = {k: snap[k] for k in COMMITTED_KEYS}
    sel = "ab" * 16
    value = commitment(sel, snap)
    assert commitment(sel, shown) == value  # only the committed fields count (statut, usage_ia do not)
    assert commitment("cd" * 16, snap) != value
    assert commitment(sel, {**snap, "titre": "Autre"}) != value
    assert set(COMMITTED_KEYS) == {"titre", "cineaste", "exporte_le", "asaru_version", "sons", "qui_a_fait_quoi",
                                   "energie", "empreinte"}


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


def test_contributions_ia_from_the_ia_flags():
    faits = [{"element": "Sous-titres", "mention": "m", "detail": "d", "ia": True},
             {"element": "Note culturelle", "mention": "m", "detail": "d", "ia": False},
             {"element": "Son", "mention": "m", "detail": "d", "ia": True}]
    assert contributions_ia({"qui_a_fait_quoi": faits}) == {"sous_titres": True, "notes": False, "sons": True}
    assert contributions_ia({"qui_a_fait_quoi": []}) == {"sous_titres": False, "notes": False, "sons": False}


def test_today_utc_is_a_date():
    assert isinstance(store.today_utc(), date)


def test_migration_5_backfills_rows_made_under_the_old_embargo(tmp_path):
    import sqlite3

    from asaru.core.db import MIGRATIONS, Database

    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    for i, script in enumerate(MIGRATIONS[:4], start=1):
        con.executescript(f"BEGIN; {script} PRAGMA user_version = {i}; COMMIT;")
    con.execute("INSERT INTO projects (id, created_at, data, owner_id) VALUES ('p1', 'x', '{}', 'acc1')")
    data = json.dumps(public_snapshot(make_passport()))
    for pid, public_id, publie_le in (("p1", "future", "2999-01-01"), ("gone", "past", "2020-01-01")):
        con.execute("INSERT INTO registre (project_id, public_id, publie_le, premier_export_le, mis_a_jour_le, "
                    "statut, data) VALUES (?, ?, ?, '2026-11-18T10:00:00+00:00', 'x', 'valide', ?)",
                    (pid, public_id, publie_le, data))
    con.commit()
    con.close()
    db = Database(path)
    with db.connect() as con:
        future = get_entry(con, "p1")
        past = get_entry(con, "gone")
    assert (future.scelle, future.echeance, future.date_prevue, future.owner_id) == (1, "2999-01-01", "2999-01-01",
                                                                                      "acc1")
    assert future.plafond_le == "2028-11-18" and future.motif == "repris de l'ancien embargo"
    assert state_of(future, TODAY) == "scellee"
    assert past.scelle == 0 and past.owner_id is None and state_of(past, TODAY) == "revelee"
