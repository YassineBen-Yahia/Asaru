"""HTTP API, end to end, with fake providers and the analysis run inline (no thread)."""

import io
import json
import zipfile
from concurrent.futures import Executor, Future

import pytest
from fastapi.testclient import TestClient

from asaru.accounts.store import account_store
from asaru.api.app import create_app
from asaru.billing.ledger import debit, debit_analysis, history, refund_analysis
from asaru.core.db import database_for
from asaru.core.schemas import Job, Project

from .conftest import needs_ffmpeg, register

MODULES = ["subtitles", "culture", "foley"]


class InlineExecutor(Executor):
    def submit(self, fn, /, *args, **kwargs):
        future = Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except Exception as exc:  # pragma: no cover - the runner swallows errors itself
            future.set_exception(exc)
        return future


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings, executor=InlineExecutor())) as c:
        register(c)
        yield c


def upload(client, video, modules=MODULES, rights=True, title="Scène du souk", cost=None):
    """Envoie un clip. Sans `cost`, accepte le coût annoncé par le devis pour un clip de 5 s (0 si refusé)."""
    if cost is None:
        quote = client.get("/api/billing/devis-analyse", params={"duree_s": 5, "modules": modules})
        cost = quote.json()["quote"]["total"] if quote.is_success else 0
    with open(video, "rb") as fh:
        return client.post("/api/projects", files={"video": ("scene.mp4", fh, "video/mp4")},
                           data={"modules": modules, "rights_declared": str(rights).lower(), "title": title,
                                 "cout_accepte": str(cost)})


def export(client, pid):
    """Exporte en acceptant le total du récapitulatif."""
    total = client.get(f"/api/projects/{pid}/export/devis").json()["total"]
    return client.post(f"/api/projects/{pid}/export", json={"total_accepte": total})


def credits(client) -> int:
    return client.get("/api/auth/moi").json()["credits"]


def kinds(settings, client) -> list[str]:
    account_id = client.get("/api/auth/moi").json()["account"]["id"]
    return [e.kind for e in history(database_for(settings), account_id)]


def test_system_reports_fake_mode_and_module_dependencies(client):
    info = client.get("/api/system").json()
    assert info["fake_mode"] is True
    modules = {m["id"]: m["requires"] for m in info["modules"]}
    assert modules == {"subtitles": [], "culture": [], "foley": []}


def test_library_lists_sounds_with_file_availability(client):
    sounds = {s["id"]: s for s in client.get("/api/library").json()}
    assert sounds["youyous"]["sme_fr"] == "[Youyous au loin]"
    assert sounds["youyous"]["file_available"] is True


@needs_ffmpeg
def test_upload_requires_rights_declaration(client, test_video):
    r = upload(client, test_video, rights=False)
    assert r.status_code == 422 and "droits" in r.json()["detail"]
    assert client.get("/api/projects").json() == []


@needs_ffmpeg
def test_upload_rejects_unknown_module(client, test_video):
    r = upload(client, test_video, modules=["sme"])
    assert r.status_code == 422 and "inconnu" in r.json()["detail"]


def test_upload_rejects_non_video(client, tmp_path):
    bad = tmp_path / "notes.mp4"
    bad.write_text("pas une vidéo", encoding="utf-8")
    r = upload(client, bad)
    assert r.status_code == 422 and "vidéo" in r.json()["detail"]
    assert client.get("/api/projects").json() == []
    assert credits(client) == 50  # refused before any debit


def test_analysis_quote_route(client):
    r = client.get("/api/billing/devis-analyse", params={"duree_s": 5, "modules": ["culture", "foley"]})
    assert r.status_code == 200, r.text
    out = r.json()
    # culture no longer brings subtitles in: only what was chosen is billed
    assert out["quote"] == {"minutes": 1, "detail": {"culture": 2, "foley": 2}, "total": 4}
    assert out["solde"] == 50 and out["suffisant"] is True
    assert out["solde_apres"] == 46 and out["part_du_solde_pct"] == 8.0
    assert client.get("/api/billing/devis-analyse", params={"duree_s": 5, "modules": ["sme"]}).status_code == 422


@needs_ffmpeg
def test_upload_debits_the_accepted_cost(client, settings, test_video):
    r = upload(client, test_video, cost=7)
    assert r.status_code == 201, r.text
    assert credits(client) == 43
    account_id = client.get("/api/auth/moi").json()["account"]["id"]
    entry = history(database_for(settings), account_id)[0]
    assert (entry.kind, entry.amount, entry.project_id) == ("analyse", -7, r.json()["project"]["id"])
    assert entry.label == "Analyse du projet Scène du souk"


@needs_ffmpeg
def test_upload_refuses_a_different_cost(client, test_video):
    r = upload(client, test_video, cost=3)
    assert r.status_code == 409
    assert r.json()["devis"]["total"] == 7 and r.json()["devis"]["solde"] == 50
    assert client.get("/api/projects").json() == []
    assert credits(client) == 50


@needs_ffmpeg
def test_upload_refuses_when_balance_is_short(client, settings, repo, test_video):
    account_id = client.get("/api/auth/moi").json()["account"]["id"]
    with database_for(settings).connect(immediate=True) as con:
        debit(con, account_id, 45, "export", "Test : solde réduit")
    r = upload(client, test_video, cost=7)
    assert r.status_code == 402
    assert r.json()["detail"] == "Crédits insuffisants : il manque 2 crédits."
    assert client.get("/api/projects").json() == []
    assert [p.name for p in repo.root.iterdir() if p.name != ".uploads"] == []
    assert credits(client) == 5


def test_analysis_quote_refuses_an_infinite_duration(client):
    # float("inf") would overflow the minute count: a French 422, never a 500
    r = client.get("/api/billing/devis-analyse", params={"duree_s": "inf", "modules": ["foley"]})
    assert r.status_code == 422


@needs_ffmpeg
def test_failed_debit_leaves_no_project_and_no_charge(client, settings, repo, test_video, monkeypatch):
    # Any failure while debiting (not only a spent balance) must not leave an imported, unpaid project behind.
    def broken(*_args, **_kwargs):
        raise RuntimeError("base verrouillée")

    monkeypatch.setattr("asaru.api.project_routes._debit_analysis", broken)
    with pytest.raises(RuntimeError):
        upload(client, test_video, cost=7)
    monkeypatch.undo()
    assert client.get("/api/projects").json() == []
    assert [p.name for p in repo.root.iterdir() if p.name != ".uploads"] == []
    assert credits(client) == 50


@needs_ffmpeg
def test_full_flow_analyse_decide_export(client, test_video):
    r = upload(client, test_video)
    assert r.status_code == 201, r.text
    created = r.json()
    pid = created["project"]["id"]
    assert created["project"]["title"] == "Scène du souk"
    assert created["project"]["rights_declared_at"]
    assert created["project"]["status"] == "analyse"  # inline executor: already analysed
    assert created["stats"]["jobs_done"] == created["stats"]["jobs_total"] == 6

    # progress stream: one snapshot, then "done", then the stream closes
    with client.stream("GET", f"/api/projects/{pid}/events") as stream:
        body = "".join(stream.iter_text())
    assert "event: project" in body and "event: done" in body

    assert [p["project"]["id"] for p in client.get("/api/projects").json()] == [pid]
    points = client.get(f"/api/projects/{pid}/points").json()
    assert {p["type"] for p in points} == {"son", "sens"}
    assert client.get(f"/api/projects/{pid}/subtitles").json()["lines"]

    youyous = next(p for p in points if p["type"] == "son" and p["proposal"]["chosen"] == "youyous")
    r = client.post(f"/api/projects/{pid}/points/{youyous['id']}/decision", json={"decision": "approuve"})
    assert r.status_code == 200
    out = r.json()
    assert out["point"]["status"] == "approuve"
    (note,) = out["created"]  # the sound comes with its cultural note, to decide
    assert note["type"] == "sens" and note["status"] == "a_valider" and note["linked_to"] == [youyous["id"]]
    assert out["point"]["linked_to"] == [note["id"]] and out["removed"] == []

    # rejecting the note keeps the sound
    r = client.post(f"/api/projects/{pid}/points/{note['id']}/decision", json={"decision": "rejete"})
    assert r.json()["created"] == [] and r.json()["removed"] == []
    # rejecting the sound withdraws its note; placing it again brings a fresh note with a new ID
    r = client.post(f"/api/projects/{pid}/points/{youyous['id']}/decision", json={"decision": "rejete"})
    assert r.json()["removed"] == [note["id"]] and r.json()["point"]["linked_to"] == []
    assert note["id"] not in {p["id"] for p in client.get(f"/api/projects/{pid}/points").json()}
    r = client.post(f"/api/projects/{pid}/points/{youyous['id']}/decision", json={"decision": "approuve"})
    (fresh,) = r.json()["created"]
    assert fresh["id"] != note["id"] and fresh["status"] == "a_valider"

    r = client.put(f"/api/projects/{pid}/points/{youyous['id']}/sme", json={"active": False})
    assert r.json()["proposal"]["sme_actif"] is False

    sens = next(p for p in points if p["type"] == "sens")
    r = client.post(f"/api/projects/{pid}/points/{sens['id']}/decision",
                    json={"decision": "reecrit", "proposal": {"note_short": "Note réécrite."}})
    assert r.json()["point"]["nature"] == "humain"
    assert r.json()["point"]["proposal"]["proposition_ia"]["note_short"] == sens["proposal"]["note_short"]

    assert client.get(f"/api/projects/{pid}/export").status_code == 404
    assert client.post(f"/api/projects/{pid}/export", json={}).status_code == 422  # the accepted total is required
    r = export(client, pid)
    assert r.status_code == 200, r.text
    kit = r.json()
    names = {f["name"] for f in kit["files"]}
    assert {"fr.srt", "passport.json", "passport.html"} <= names and kit["stale"] is False
    assert credits(client) == 50 - 7 - 5  # analysis, then the export fees (the team sound is free)

    srt = client.get(f"/api/projects/{pid}/export/files/fr.srt")
    assert srt.status_code == 200 and "attachment" in srt.headers["content-disposition"]
    assert client.get(f"/api/projects/{pid}/export/files/..%2Fproject.json").status_code == 404
    passport = client.get(f"/api/projects/{pid}/passport").json()
    assert passport["projet"]["titre"] == "Scène du souk"
    assert passport["validation_complete_par_approve_all"] is False

    # a decision after the export makes the kit stale
    other = next(p for p in points if p["type"] == "son" and p["id"] != youyous["id"])
    client.post(f"/api/projects/{pid}/points/{other['id']}/decision", json={"decision": "rejete"})
    assert client.get(f"/api/projects/{pid}/export").json()["stale"] is True


@needs_ffmpeg
def test_reexport_removes_files_of_the_previous_kit(client, test_video):
    pid = upload(client, test_video, modules=["foley"]).json()["project"]["id"]
    sons = client.get(f"/api/projects/{pid}/points").json()
    for p in sons:
        client.post(f"/api/projects/{pid}/points/{p['id']}/decision", json={"decision": "approuve"})
    first = {f["name"] for f in export(client, pid).json()["files"]}
    assert "sme.srt" in first
    for p in sons:
        client.put(f"/api/projects/{pid}/points/{p['id']}/sme", json={"active": False})
    second = {f["name"] for f in export(client, pid).json()["files"]}
    assert "sme.srt" not in second
    assert client.get(f"/api/projects/{pid}/export/files/sme.srt").status_code == 404


@needs_ffmpeg
def test_kit_zip_holds_every_file_of_the_kit(client, test_video):
    pid = upload(client, test_video, modules=["foley"]).json()["project"]["id"]
    assert client.get(f"/api/projects/{pid}/export/zip").status_code == 404  # never exported
    for p in client.get(f"/api/projects/{pid}/points").json():
        client.post(f"/api/projects/{pid}/points/{p['id']}/decision", json={"decision": "approuve"})
    names = {f["name"] for f in export(client, pid).json()["files"]}
    r = client.get(f"/api/projects/{pid}/export/zip")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert f"{pid}_kit.zip" in r.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(r.content)) as archive:
        assert archive.testzip() is None
        assert set(archive.namelist()) == names  # the very list of « Fichiers du kit »
        assert "passport.json" in names and any(n.endswith("_asaru.mp4") for n in names)
        sent = client.get(f"/api/projects/{pid}/export/files/notes.json").content
        assert archive.read("notes.json") == sent


@needs_ffmpeg
def test_kit_zip_is_private(client, test_video):
    pid = upload(client, test_video, modules=["foley"]).json()["project"]["id"]
    export(client, pid)
    stranger = TestClient(client.app)
    assert stranger.get(f"/api/projects/{pid}/export/zip").status_code == 401
    register(stranger, email="bilel@test.tn", pseudonyme="Bilel")
    assert stranger.get(f"/api/projects/{pid}/export/zip").status_code == 404


@needs_ffmpeg
def test_decision_errors(client, test_video):
    pid = upload(client, test_video).json()["project"]["id"]
    sens = next(p for p in client.get(f"/api/projects/{pid}/points").json() if p["type"] == "sens")
    url = f"/api/projects/{pid}/points"
    assert client.post(f"{url}/pp_999/decision", json={"decision": "approuve"}).status_code == 404
    assert client.post(f"{url}/{sens['id']}/decision", json={"decision": "reecrit"}).status_code == 422
    r = client.post(f"{url}/{sens['id']}/decision",
                    json={"decision": "reecrit", "proposal": {"note_short": 12}})
    assert r.status_code == 422 and "Proposition invalide" in r.json()["detail"]
    assert client.put(f"{url}/{sens['id']}/sme", json={"active": False}).status_code == 422
    assert client.get("/api/projects/inconnu/points").status_code == 404


@needs_ffmpeg
def test_approve_all_is_flagged_in_the_passport(client, test_video):
    pid = upload(client, test_video).json()["project"]["id"]
    r = client.post(f"/api/projects/{pid}/approve-all").json()
    assert r["decisions"] > 0 and r["project"]["stats"]["by_status"]["a_valider"] == 0
    assert export(client, pid).status_code == 200
    assert client.get(f"/api/projects/{pid}/passport").json()["validation_complete_par_approve_all"] is True


@needs_ffmpeg
def test_video_supports_range_requests_for_seeking(client, test_video):
    pid = upload(client, test_video).json()["project"]["id"]
    r = client.get(f"/api/projects/{pid}/video", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100


@needs_ffmpeg
def test_delete_project(client, test_video):
    pid = upload(client, test_video).json()["project"]["id"]
    assert client.delete(f"/api/projects/{pid}").status_code == 204
    assert client.get(f"/api/projects/{pid}").status_code == 404


@needs_ffmpeg
def test_failed_analysis_is_refunded_once_and_relaunch_is_charged(client, test_video, settings):
    settings.providers.llm = "inexistant"  # subtitles will fail when the LLM client is created
    project = upload(client, test_video, modules=["subtitles"], cost=3).json()["project"]
    assert project["status"] == "echec"
    assert next(j for j in project["jobs"] if j["status"] == "echec")["module"] == "subtitles"
    assert credits(client) == 50  # the failed analysis is refunded
    assert kinds(settings, client)[:2] == ["remboursement_analyse", "analyse"]
    assert refund_analysis(database_for(settings), project["id"]) is None  # never twice
    assert credits(client) == 50

    settings.providers.llm = "fake"  # cause fixed
    relaunch = f"/api/projects/{project['id']}/analyse"
    r = client.post(relaunch, json={"cout_accepte": 7})
    assert r.status_code == 409 and r.json()["devis"]["total"] == 3
    assert credits(client) == 50
    r = client.post(relaunch, json={"cout_accepte": 3})
    assert r.status_code == 200 and r.json()["project"]["status"] == "analyse"
    assert credits(client) == 47  # relaunching costs the analysis again
    # only a failed analysis can be relaunched
    assert client.post(relaunch, json={"cout_accepte": 3}).status_code == 409
    assert credits(client) == 47


def test_interrupted_analysis_is_refunded_at_startup(settings, repo):
    # The project exists before the app starts (recovery runs at start-up), so its owner is created directly.
    owner = account_store(settings).register("amel@test.tn", "motdepasse", "Amel", settings)
    project = Project(id="coupe", source_video="x.mp4", status="en_analyse", owner_id=owner.id,
                      jobs=[Job(module="prepare", status="termine"), Job(module="transcription", status="en_cours"),
                            Job(module="subtitles")])
    repo.create(project)
    db = database_for(settings)
    with db.connect(immediate=True) as con:
        debit_analysis(con, owner.id, "coupe", 3, "Coupe")
    login = {"email": "amel@test.tn", "password": "motdepasse"}
    with TestClient(create_app(settings, executor=InlineExecutor())) as c:
        assert c.post("/api/auth/connexion", json=login).is_success
        data = c.get("/api/projects/coupe").json()["project"]
        assert credits(c) == 50
    assert data["status"] == "echec"
    assert [j["status"] for j in data["jobs"]] == ["termine", "echec", "en_attente"]
    assert "interrompue" in json.dumps(data["jobs"][1], ensure_ascii=False)

    with TestClient(create_app(settings, executor=InlineExecutor())) as c:  # a second start refunds nothing
        assert c.post("/api/auth/connexion", json=login).is_success
        assert credits(c) == 50
    assert [e.kind for e in history(db, owner.id)].count("remboursement_analyse") == 1
    assert refund_analysis(db, "coupe") is None


def test_failed_analysis_left_unrefunded_is_refunded_at_startup(settings, repo):
    # E.g. the refund hit a locked database, or the process stopped after the pipeline saved `echec`.
    owner = account_store(settings).register("amel@test.tn", "motdepasse", "Amel", settings)
    repo.create(Project(id="rate", source_video="x.mp4", status="echec", owner_id=owner.id,
                        jobs=[Job(module="prepare", status="echec")]))
    db = database_for(settings)
    with db.connect(immediate=True) as con:
        debit_analysis(con, owner.id, "rate", 3, "Raté")
    login = {"email": "amel@test.tn", "password": "motdepasse"}
    for _ in range(2):  # a second start refunds nothing more
        with TestClient(create_app(settings, executor=InlineExecutor())) as c:
            assert c.post("/api/auth/connexion", json=login).is_success
            assert credits(c) == 50
    assert [e.kind for e in history(db, owner.id)].count("remboursement_analyse") == 1


@needs_ffmpeg
def test_withdrawn_sound_kept_where_placed_refused_elsewhere(client, settings, test_video):
    from asaru.library.store import sound_store

    pid = upload(client, test_video, modules=["foley"]).json()["project"]["id"]
    sons = [p for p in client.get(f"/api/projects/{pid}/points").json() if p["type"] == "son"]
    placed = next(p for p in sons if p["proposal"]["chosen"] == "youyous")
    pending = next(p for p in sons if p["proposal"]["chosen"] != "youyous")
    assert client.post(f"/api/projects/{pid}/points/{placed['id']}/decision",
                       json={"decision": "approuve"}).status_code == 200

    store = sound_store(settings)
    store.save(store.get("youyous").model_copy(update={"statut": "retire"}))

    # Placing the withdrawn sound on another point is refused...
    r = client.post(f"/api/projects/{pid}/points/{pending['id']}/decision",
                    json={"decision": "reecrit", "proposal": {"chosen": "youyous"}})
    assert r.status_code == 409 and "retiré" in r.json()["detail"]
    # ...but the project that already placed it still exports it.
    kit = export(client, pid).json()
    assert "1 son(s) mixé(s)" in kit["info"]["audio"]
    passport = client.get(f"/api/projects/{pid}/passport").json()
    assert [s["id"] for s in passport["sons"]] == ["youyous"]
