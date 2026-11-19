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


def move(client, pid, point_id, start, end):
    return client.put(f"/api/projects/{pid}/points/{point_id}/intervalle", json={"start": start, "end": end})


def remove(client, pid, point_id):
    return client.delete(f"/api/projects/{pid}/points/{point_id}")


@needs_ffmpeg
def test_move_updates_the_point_and_its_note(client, test_video):
    pid = subtitles_project(client, test_video)
    sound = add(client, pid, chosen="youyous").json()["point"]
    r = move(client, pid, sound["id"], 2, 4)
    assert r.status_code == 200, r.text
    assert len(r.json()["points"]) == 2
    assert {(p["start"], p["end"]) for p in r.json()["points"]} == {(2, 4)}
    assert {(p["start"], p["end"]) for p in points(client, pid)} == {(2, 4)}


@needs_ffmpeg
def test_move_refuses_bad_range_and_unknown_points(client, test_video):
    pid = subtitles_project(client, test_video)
    sound = add(client, pid).json()["point"]
    assert move(client, pid, sound["id"], 4, 2).status_code == 422
    assert move(client, pid, "pp_999", 1, 2).status_code == 404


@needs_ffmpeg
def test_an_ai_sound_can_be_moved_and_keeps_its_original_range_once(client, test_video):
    pid = upload(client, test_video, modules=["foley"]).json()["project"]["id"]
    ai_point = next(p for p in points(client, pid) if p["type"] == "son")
    first = (ai_point["start"], ai_point["end"])
    r = move(client, pid, ai_point["id"], 0.5, 1.5)
    assert r.status_code == 200, r.text
    moved = r.json()["points"][0]
    assert (moved["start"], moved["end"]) == (0.5, 1.5)
    assert moved["proposal"]["intervalle_ia"] == list(first)
    assert moved["status"] == ai_point["status"] and moved["nature"] == ai_point["nature"]  # not a decision
    again = move(client, pid, ai_point["id"], 0.2, 1.0).json()["points"][0]
    assert again["proposal"]["intervalle_ia"] == list(first)  # never overwritten


@needs_ffmpeg
def test_a_manual_sound_has_no_original_range(client, test_video):
    pid = subtitles_project(client, test_video)
    sound = add(client, pid).json()["point"]
    moved = move(client, pid, sound["id"], 2, 4).json()["points"][0]
    assert "intervalle_ia" not in moved["proposal"]


@needs_ffmpeg
def test_a_note_that_came_with_a_sound_only_follows_it(client, test_video):
    pid = subtitles_project(client, test_video)
    note = add(client, pid, chosen="youyous").json()["created"][0]
    r = move(client, pid, note["id"], 5, 6)
    assert r.status_code == 422 and "Cette note accompagne un son" in r.json()["detail"]


@needs_ffmpeg
def test_a_cultural_note_of_the_ai_can_be_moved(client, test_video):
    pid = upload(client, test_video, modules=["culture"]).json()["project"]["id"]
    note = next((p for p in points(client, pid) if p["type"] == "sens"), None)
    if note is None:
        pytest.skip("no cultural note in the canned data")
    r = move(client, pid, note["id"], 0.2, 0.9)
    assert r.status_code == 200, r.text
    assert r.json()["points"][0]["proposal"]["intervalle_ia"] == [note["start"], note["end"]]


@needs_ffmpeg
def test_delete_removes_the_point_and_its_note_and_never_reuses_ids(client, test_video):
    pid = subtitles_project(client, test_video)
    out = add(client, pid, chosen="youyous").json()
    sound_id, note_id = out["point"]["id"], out["created"][0]["id"]
    # An id named in the decision log must never come back (the log would point to another point): decide the note.
    decided = client.post(f"/api/projects/{pid}/points/{note_id}/decision", json={"decision": "approuve"})
    assert decided.status_code == 200
    r = remove(client, pid, sound_id)
    assert r.status_code == 200, r.text
    assert sorted(r.json()["removed"]) == sorted([sound_id, note_id])
    assert all(p["id"] not in (sound_id, note_id) for p in points(client, pid))
    again = add(client, pid, chosen="youyous").json()
    assert again["point"]["id"] not in (sound_id, note_id) and again["created"][0]["id"] not in (sound_id, note_id)


@needs_ffmpeg
def test_delete_refuses_ai_points(client, test_video):
    pid = upload(client, test_video, modules=["foley"]).json()["project"]["id"]
    ai_point = next(p for p in points(client, pid) if p["type"] == "son")
    assert remove(client, pid, ai_point["id"]).status_code == 422


@needs_ffmpeg
def test_move_and_delete_need_session_and_ownership(app, client, other, test_video):
    pid = subtitles_project(client, test_video)
    sound = add(client, pid).json()["point"]["id"]
    assert move(TestClient(app), pid, sound, 1, 2).status_code == 401
    assert remove(TestClient(app), pid, sound).status_code == 401
    assert move(other, pid, sound, 1, 2).status_code == 404
    assert remove(other, pid, sound).status_code == 404


def quote(client, pid) -> dict:
    return client.get(f"/api/projects/{pid}/export/devis").json()


def export(client, pid):
    return client.post(f"/api/projects/{pid}/export", json={"total_accepte": quote(client, pid)["total"]})


@needs_ffmpeg
def test_export_mixes_and_licenses_a_manual_sound_without_foley(client, test_video):
    pid = subtitles_project(client, test_video)
    add(client, pid)
    assert [s["sound_id"] for s in quote(client, pid)["sons"]] == ["souk_ambiance"]
    r = export(client, pid)
    assert r.status_code == 200, r.text
    assert client.get(f"/api/projects/{pid}/licences").json()["sons"] == ["souk_ambiance"]
    passport = client.get(f"/api/projects/{pid}/passport").json()
    assert [s["id"] for s in passport["sons"]] == ["souk_ambiance"]  # listed only when really mixed


@needs_ffmpeg
def test_passport_says_manual_sound_was_added_by_the_author(client, test_video):
    pid = subtitles_project(client, test_video)
    add(client, pid)
    assert export(client, pid).status_code == 200
    facts = client.get(f"/api/projects/{pid}/passport").json()["qui_a_fait_quoi"]
    (son,) = [f for f in facts if f["element"] == "Son"]
    assert son["mention"] == "ajouté par l'auteur·rice" and son["ia"] is False


@needs_ffmpeg
def test_rejecting_an_ai_sound_and_re_adding_it_by_hand_still_declares_the_ai(client, test_video):
    pid = upload(client, test_video, modules=["subtitles", "foley"]).json()["project"]["id"]
    ai_sound = next(p for p in points(client, pid) if p["type"] == "son" and p["proposal"].get("chosen"))
    chosen = ai_sound["proposal"]["chosen"]
    assert client.post(f"/api/projects/{pid}/points/{ai_sound['id']}/decision",
                       json={"decision": "rejete"}).status_code == 200
    r = add(client, pid, chosen=chosen, start=ai_sound["start"], end=ai_sound["end"])
    assert r.status_code == 201, r.text
    assert export(client, pid).status_code == 200
    facts = client.get(f"/api/projects/{pid}/passport").json()["qui_a_fait_quoi"]
    sons = [(f["mention"], f["ia"]) for f in facts if f["element"] == "Son"]
    assert sons == [("ajouté par l'auteur·rice", False), ("moment signalé par l'IA", True)]
    (funnel,) = [f for f in facts if f["element"] == "Propositions de l'IA" and f["mention"] == "sons"]
    assert "rejetée" in funnel["detail"]
    assert "1 ajoutée à la main (dont 1 sur un moment signalé par l'IA)" in funnel["detail"]


@needs_ffmpeg
def test_passport_and_export_follow_an_ai_sound_the_author_moved_and_a_subtitle_retimed(client, test_video):
    pid = upload(client, test_video, modules=["subtitles", "foley"]).json()["project"]["id"]
    ai_sound = next(p for p in points(client, pid) if p["type"] == "son" and p["proposal"].get("chosen"))
    assert client.post(f"/api/projects/{pid}/points/{ai_sound['id']}/decision",
                       json={"decision": "approuve"}).status_code == 200
    assert move(client, pid, ai_sound["id"], 1.0, 2.5).status_code == 200
    first = client.get(f"/api/projects/{pid}/subtitles").json()["lines"][0]
    new_end = round(first["end"] - 0.1, 3)
    assert client.put(f"/api/projects/{pid}/subtitles/{first['index']}",
                      json={"start": first["start"], "end": new_end}).status_code == 200

    assert export(client, pid).status_code == 200
    facts = client.get(f"/api/projects/{pid}/passport").json()["qui_a_fait_quoi"]
    mentions = {(f["element"], f["mention"]) for f in facts}
    assert ("Son", "moment ajusté par l'auteur·rice") in mentions
    assert ("Sous-titres", "horaires ajustés par l'auteur·rice") in mentions
    assert ("Sous-titres", "générés par IA") in mentions  # the words are still the AI's
    srt = client.get(f"/api/projects/{pid}/export/files/fr.srt")
    assert srt.status_code == 200
    h, m, s = new_end // 3600, (new_end % 3600) // 60, new_end % 60
    assert f"{int(h):02d}:{int(m):02d}:{int(s):02d},{round((s % 1) * 1000):03d}" in srt.text  # the exported times moved


@needs_ffmpeg
def test_without_any_sound_the_original_audio_is_kept(client, test_video):
    pid = subtitles_project(client, test_video)
    r = export(client, pid)
    assert r.status_code == 200, r.text
    assert client.get(f"/api/projects/{pid}/passport").json()["sons"] == []
    assert not any("foley" in w for w in r.json().get("warnings", []))


def raw(client, method, url, body: str):
    return client.request(method, url, content=body, headers={"content-type": "application/json"})


@needs_ffmpeg
@pytest.mark.parametrize("field", ["start", "end", "gain_db"])
def test_non_finite_numbers_are_refused_and_break_nothing(client, test_video, field):
    pid = subtitles_project(client, test_video)
    body = {"start": "1", "end": "3", "gain_db": "-6", field: "NaN"}
    text = '{"chosen": "souk_ambiance", ' + ", ".join(f'"{k}": {v}' for k, v in body.items()) + "}"
    assert raw(client, "POST", f"/api/projects/{pid}/points", text).status_code == 422
    assert points(client, pid) == [] or all(p["source_module"] != "manuel" for p in points(client, pid))  # still loads
    sound = add(client, pid).json()["point"]["id"]
    assert raw(client, "PUT", f"/api/projects/{pid}/points/{sound}/intervalle",
               '{"start": NaN, "end": 3}').status_code == 422
    assert points(client, pid)  # the project still loads


@needs_ffmpeg
def test_the_risk_text_does_not_claim_the_ai_looked(client, test_video):
    pid = subtitles_project(client, test_video)
    risk = add(client, pid).json()["point"]["risk"]
    assert risk == "Son ajouté par vous, sans proposition de l'IA."


# ---- cultural notes written by hand -------------------------------------------------------------------------------


def add_note(client, pid, **body):
    payload = {"start": 1, "end": 3, "term": "khouya", "note_short": "Mon frère : adresse familière.", **body}
    return client.post(f"/api/projects/{pid}/notes", json=payload)


@needs_ffmpeg
def test_a_note_written_by_hand_is_created_placed_and_human(client, test_video):
    pid = subtitles_project(client, test_video)
    r = add_note(client, pid)
    assert r.status_code == 201, r.text
    note = r.json()["point"]
    kind = (note["type"], note["status"], note["nature"], note["source_module"])
    assert kind == ("sens", "approuve", "humain", "manuel")
    assert note["proposal"]["term"] == "khouya" and note["proposal"]["in_glossary"] is False
    assert note["proposal"]["note_long"] == note["proposal"]["note_short"]  # the short note stands in
    assert r.json()["created"] == [] and r.json()["removed"] == []
    assert any(p["id"] == note["id"] for p in points(client, pid))


@needs_ffmpeg
def test_a_note_needs_its_words_and_a_valid_range(client, test_video):
    pid = subtitles_project(client, test_video)
    assert add_note(client, pid, term="   ").status_code == 422
    assert add_note(client, pid, note_short=" \n ").status_code == 422
    assert add_note(client, pid, note_short="x" * 81).status_code == 422
    assert add_note(client, pid, start=4, end=2).status_code == 422
    assert add_note(client, pid, start=1, end=9999).status_code == 422
    assert points(client, pid) == []


@needs_ffmpeg
def test_a_manual_note_can_be_moved_and_deleted_and_its_id_is_never_reused(client, test_video):
    pid = subtitles_project(client, test_video)
    note = add_note(client, pid).json()["point"]
    moved = move(client, pid, note["id"], 2, 4)
    assert moved.status_code == 200 and (moved.json()["points"][0]["start"], moved.json()["points"][0]["end"]) == (2, 4)
    assert "intervalle_ia" not in moved.json()["points"][0]["proposal"]
    assert remove(client, pid, note["id"]).status_code == 200
    assert points(client, pid) == []
    assert add_note(client, pid).json()["point"]["id"] != note["id"]


@needs_ffmpeg
def test_notes_need_a_session_and_ownership(app, client, other, test_video):
    pid = subtitles_project(client, test_video)
    assert add_note(TestClient(app), pid).status_code == 401
    assert add_note(other, pid).status_code == 404


@needs_ffmpeg
def test_passport_and_notes_file_carry_a_note_the_author_wrote(client, test_video):
    pid = subtitles_project(client, test_video)
    note = add_note(client, pid).json()["point"]
    assert export(client, pid).status_code == 200
    facts = client.get(f"/api/projects/{pid}/passport").json()["qui_a_fait_quoi"]
    (fact,) = [f for f in facts if f["element"] == "Note culturelle"]
    assert fact["mention"] == "ajoutée par l'auteur·rice" and fact["ia"] is False and note["id"] in fact["detail"]
    exported = client.get(f"/api/projects/{pid}/export/files/notes.json").json()["notes"]
    assert [(n["point_id"], n["terme"], n["statut"], n["nature"]) for n in exported] == [
        (note["id"], "khouya", "approuve", "humain")]
