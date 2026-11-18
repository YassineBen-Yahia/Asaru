"""Sounds the user adds by hand (no AI point): create, move, delete; export and billing without `foley`."""

import pytest
from fastapi.testclient import TestClient

from asaru.api.app import create_app

from .conftest import needs_ffmpeg, register
from .test_api import InlineExecutor, upload
from .test_library_api import publish


@pytest.fixture
def app(settings):
    return create_app(settings, executor=InlineExecutor())


@pytest.fixture
def client(app):
    """Amel, a Hobbyist: she only has the free credits of the sign-up pack."""
    with TestClient(app) as c:
        register(c)
        yield c


@pytest.fixture
def other(app, client):
    """Bilel, a sound creator."""
    c = TestClient(app)
    register(c, email="bilel@test.tn", pseudonyme="Bilel")
    return c


@pytest.fixture
def wav(settings):
    path = settings.resolve(settings.paths.library_sounds) / "souk_ambiance.wav"
    if not path.exists():
        pytest.skip("ffmpeg absent")
    return path


def subtitles_project(client, test_video) -> str:
    """A project analysed WITHOUT the foley module: no AI sound point."""
    r = upload(client, test_video, modules=["subtitles"])
    assert r.status_code == 201, r.text
    return r.json()["project"]["id"]


def add(client, pid, **body):
    return client.post(f"/api/projects/{pid}/points", json={"start": 1, "end": 3, "chosen": "souk_ambiance", **body})


def points(client, pid):
    return client.get(f"/api/projects/{pid}/points").json()


@needs_ffmpeg
def test_adds_a_placed_human_point_without_foley(client, settings, repo, test_video):
    pid = subtitles_project(client, test_video)
    r = add(client, pid)
    assert r.status_code == 201, r.text
    point = r.json()["point"]
    assert point["type"] == "son" and point["status"] == "approuve" and point["nature"] == "humain"
    assert point["source_module"] == "manuel" and (point["start"], point["end"]) == (1, 3)
    proposal = point["proposal"]
    assert proposal["chosen"] == "souk_ambiance" and proposal["candidates"] == []
    assert proposal["gain_db"] == settings.export.foley_default_gain_db
    assert proposal["sme_actif"] is True and proposal["label"] == "Son ajouté par vous"
    assert point["id"] in [p["id"] for p in points(client, pid)]
    assert repo.load_decisions(pid)[-1].mode == "manuel"
    assert client.get(f"/api/projects/{pid}").json()["project"]["status"] == "valide"


@needs_ffmpeg
def test_overlap_with_other_points_is_allowed(client, test_video):
    pid = subtitles_project(client, test_video)
    assert add(client, pid).status_code == 201
    assert add(client, pid).status_code == 201


@needs_ffmpeg
@pytest.mark.parametrize("start,end", [(3, 1), (2, 2), (-1, 2), (1, 99), (1, 1.05)])
def test_refuses_bad_ranges(client, test_video, start, end):
    pid = subtitles_project(client, test_video)
    r = add(client, pid, start=start, end=end)
    assert r.status_code == 422 and r.json()["detail"], r.text
    assert points(client, pid) == [] or all(p["source_module"] != "manuel" for p in points(client, pid))


@needs_ffmpeg
def test_unknown_sound_is_404(client, test_video):
    pid = subtitles_project(client, test_video)
    assert add(client, pid, chosen="nexiste-pas").status_code == 404


@needs_ffmpeg
def test_withdrawn_sound_is_409(client, other, wav, test_video):
    sid = publish(other, wav).json()["id"]
    assert other.post(f"/api/library/{sid}/retirer").status_code == 200
    pid = subtitles_project(client, test_video)
    assert add(client, pid, chosen=sid).status_code == 409


@needs_ffmpeg
def test_paying_sound_with_only_free_credits_is_402_and_creates_nothing(client, other, wav, test_video):
    sid = publish(other, wav, prix="20").json()["id"]
    pid = subtitles_project(client, test_video)
    before = points(client, pid)
    r = add(client, pid, chosen=sid)
    assert r.status_code == 402 and "crédits achetés" in r.json()["detail"], r.text
    assert points(client, pid) == before


@needs_ffmpeg
def test_sound_with_a_note_adds_its_linked_note(client, test_video):
    pid = subtitles_project(client, test_video)
    out = add(client, pid, chosen="youyous").json()
    assert len(out["created"]) == 1
    note = out["created"][0]
    assert note["type"] == "sens" and note["linked_to"] == [out["point"]["id"]]


@needs_ffmpeg
def test_needs_session_and_ownership(app, client, other, test_video):
    pid = subtitles_project(client, test_video)
    assert add(TestClient(app), pid).status_code == 401
    assert add(other, pid).status_code == 404
