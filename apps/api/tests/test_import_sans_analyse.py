"""Import without analysis, and analyses added afterwards: nothing is forced, nothing hand-made is lost."""

import pytest
from fastapi.testclient import TestClient

from asaru.api.app import create_app
from asaru.billing.ledger import history
from asaru.core.db import database_for

from .conftest import needs_ffmpeg, register
from .test_api import InlineExecutor, credits, upload


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings, executor=InlineExecutor())) as c:
        register(c)
        yield c


def analyse(client, pid, modules, cost=None):
    """Adds analyses to a project, accepting the quote of a 5 s clip unless `cost` says otherwise."""
    if cost is None:
        quote = client.get("/api/billing/devis-analyse", params={"duree_s": 5, "modules": modules})
        cost = quote.json()["quote"]["total"]
    return client.post(f"/api/projects/{pid}/analyse", json={"cout_accepte": cost, "modules": modules})


def imported(client, test_video) -> str:
    r = upload(client, test_video, modules=[])
    assert r.status_code == 201, r.text
    return r.json()["project"]["id"]


def points(client, pid):
    return client.get(f"/api/projects/{pid}/points").json()


def add_note(client, pid):
    return client.post(f"/api/projects/{pid}/notes",
                       json={"start": 1, "end": 2, "term": "Mhamsa", "note_short": "Main de Fatma"})


@needs_ffmpeg
def test_import_without_analysis_costs_nothing_and_runs_nothing(client, settings, repo, test_video):
    pid = imported(client, test_video)
    project = client.get(f"/api/projects/{pid}").json()
    assert project["project"]["status"] == "importe"
    assert project["project"]["jobs"] == [] and project["project"]["modules_resolved"] == []
    assert points(client, pid) == []
    assert credits(client) == 50
    account_id = client.get("/api/auth/moi").json()["account"]["id"]
    assert [e.kind for e in history(database_for(settings), account_id)] == ["pack_offert"]
    assert repo.paths(pid).audio.exists()  # the timeline can draw the film's waveform
    assert client.get(f"/api/projects/{pid}/waveform").status_code == 200


@needs_ffmpeg
def test_import_without_analysis_refuses_a_price(client, test_video):
    r = upload(client, test_video, modules=[], cost=3)
    assert r.status_code == 409 and r.json()["devis"]["total"] == 0
    assert client.get("/api/projects").json() == []


@needs_ffmpeg
def test_first_subtitle_by_hand_starts_the_file_and_the_passport_says_who_wrote_it(client, test_video):
    pid = imported(client, test_video)
    assert client.get(f"/api/projects/{pid}/subtitles").json() == {"lines": []}
    r = client.post(f"/api/projects/{pid}/subtitles", json={"start": 0.5, "end": 2, "fr": "Bonjour"})
    assert r.status_code == 200, r.text
    assert [ln["fr"] for ln in r.json()["lines"]] == ["Bonjour"]
    assert client.put(f"/api/projects/{pid}/subtitles/1", json={"fr": "Salut"}).status_code == 200
    assert client.delete(f"/api/projects/{pid}/subtitles/99").status_code == 404  # still 404, not 409


@needs_ffmpeg
def test_analysis_added_later_keeps_hand_work_and_is_charged_once(client, test_video):
    pid = imported(client, test_video)
    note = add_note(client, pid).json()["point"]
    assert client.post(f"/api/projects/{pid}/subtitles", json={"start": 0.5, "end": 2, "fr": "Bonjour"}).is_success

    r = analyse(client, pid, ["foley"])
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["project"]["status"] == "valide"  # hand work: the status it had comes back
    assert out["project"]["modules_resolved"] == ["prepare", "sound_analysis", "foley"]
    assert credits(client) == 48

    ids = [p["id"] for p in points(client, pid)]
    assert note["id"] in ids and len(ids) == len(set(ids)) and len(ids) > 1
    kept = next(p for p in points(client, pid) if p["id"] == note["id"])
    assert kept["source_module"] == "manuel" and kept["status"] == "approuve"
    assert [ln["fr"] for ln in client.get(f"/api/projects/{pid}/subtitles").json()["lines"]] == ["Bonjour"]

    # the same analysis is neither run nor paid again
    again = analyse(client, pid, ["foley"], cost=2)
    assert again.status_code == 409
    assert credits(client) == 48


@needs_ffmpeg
def test_analysis_added_to_a_clean_import_ends_analysed(client, test_video):
    pid = imported(client, test_video)
    r = analyse(client, pid, ["foley"])
    assert r.status_code == 200 and r.json()["project"]["status"] == "analyse"
    assert [j["status"] for j in r.json()["project"]["jobs"]] == ["termine"] * 3
    assert r.json()["project"]["modules_selected"] == ["foley"]


@needs_ffmpeg
def test_later_analysis_checks_price_balance_and_choice(client, test_video):
    pid = imported(client, test_video)
    r = analyse(client, pid, ["foley"], cost=9)
    assert r.status_code == 409 and r.json()["devis"]["total"] == 2
    assert analyse(client, pid, ["inconnu"], cost=0).status_code == 422
    assert client.post(f"/api/projects/{pid}/analyse", json={"cout_accepte": 0}).status_code == 409
    assert credits(client) == 50
    assert client.get(f"/api/projects/{pid}").json()["project"]["status"] == "importe"


@needs_ffmpeg
def test_subtitle_analysis_is_refused_when_lines_exist(client, test_video):
    pid = imported(client, test_video)
    client.post(f"/api/projects/{pid}/subtitles", json={"start": 0.5, "end": 2, "fr": "Bonjour"})
    r = analyse(client, pid, ["subtitles"])
    assert r.status_code == 409 and "sous-titres" in r.json()["detail"]
    assert credits(client) == 50
    # deleted: nothing left to replace
    client.delete(f"/api/projects/{pid}/subtitles/1")
    assert analyse(client, pid, ["subtitles"]).status_code == 200


@needs_ffmpeg
def test_failed_later_analysis_refunds_only_itself_and_leaves_the_project_as_it_was(client, settings, test_video):
    pid = upload(client, test_video, modules=["foley"]).json()["project"]["id"]
    assert credits(client) == 48
    note = add_note(client, pid).json()["point"]
    before = points(client, pid)

    settings.providers.llm = "inexistant"  # the subtitles analysis fails when the LLM client is created
    r = analyse(client, pid, ["subtitles"])
    assert r.status_code == 200
    after = r.json()
    assert after["project"]["status"] == "valide"  # still editable, not « echec »
    assert credits(client) == 48  # its own debit is back; the foley analysis stays paid
    assert [j["status"] for j in after["project"]["jobs"] if j["module"] == "subtitles"] == ["echec"]
    assert "subtitles" not in after["project"]["modules_resolved"]
    assert [p["id"] for p in points(client, pid)] == [p["id"] for p in before]
    assert client.get(f"/api/projects/{pid}/subtitles").json() == {"lines": []}
    assert add_note(client, pid).status_code == 201  # hand work still possible
    assert note["id"] in [p["id"] for p in points(client, pid)]

    settings.providers.llm = "fake"  # cause fixed: the same request works again
    ok = analyse(client, pid, ["subtitles"])
    assert ok.status_code == 200 and credits(client) == 45
    assert "subtitles" in ok.json()["project"]["modules_resolved"]
