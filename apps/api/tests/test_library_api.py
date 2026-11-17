"""Publishing sounds over the API: fiche, SME, guarantees, audio, note suggestion, withdrawals."""

import json

import pytest
from fastapi.testclient import TestClient

from asaru.api.app import create_app
from asaru.library.publish import new_sound_id

from .conftest import needs_ffmpeg, register

ALL_GUARANTEES = ["proprietaire", "voix_consentement", "pas_de_musique_tiers"]


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        register(c)
        yield c


@pytest.fixture
def wav(settings):
    path = settings.resolve(settings.paths.library_sounds) / "souk_ambiance.wav"
    if not path.exists():
        pytest.skip("ffmpeg absent")
    return path


def form(**kw):
    data = {"titre": "Souk El Attarine", "description": "Matinée au souk, marchands et passants.",
            "tags": ["souk", "foule"], "lieu": "Tunis, médina", "contexte": "matinée, jour de marché",
            "auteur": "Hédi", "sme_fr": "[Brouhaha du souk]", "voix_identifiables": "false",
            "consentement_entrainement": "true", "garanties": ALL_GUARANTEES}
    data.update(kw)
    return {k: v for k, v in data.items() if v is not None}


def publish(client, wav, filename="souk.wav", content=None, **kw):
    body = content if content is not None else wav.read_bytes()
    return client.post("/api/library", data=form(**kw), files={"audio": (filename, body, "audio/wav")})


def uploaded_files(settings):
    root = settings.resolve(settings.paths.library_uploads)
    return [p for p in root.rglob("*") if p.is_file() and ".cache" not in p.parts] if root.exists() else []


@needs_ffmpeg
def test_publish_ok(client, settings, wav):
    r = publish(client, wav)
    assert r.status_code == 201, r.text
    sound = r.json()
    assert sound["id"] == "souk-el-attarine"
    assert sound["statut"] == "publie" and sound["origine"] == "createur" and sound["nature"] == "reel"
    assert sound["file_available"] is True and sound["publie_le"]
    assert sound["garanties"] == ALL_GUARANTEES and sound["garanties_le"]
    assert sound["licence"] is None
    assert (settings.resolve(settings.paths.library_uploads) / "souk-el-attarine").is_dir()
    audio = client.get("/api/library/souk-el-attarine/audio")
    assert audio.status_code == 200 and audio.content == wav.read_bytes()
    listed = {s["id"]: s for s in client.get("/api/library").json()}
    assert listed["souk-el-attarine"]["auteur"] == "Hédi"
    assert client.get("/api/library/souk-el-attarine").json()["sme_fr"] == "[Brouhaha du souk]"


@needs_ffmpeg
def test_publish_with_note(client, wav):
    note = {"term": "souk", "note_short": "Marché couvert de la médina.", "note_long": "",
            "redigee_par": "createur"}
    r = publish(client, wav, note=json.dumps(note))
    assert r.status_code == 201, r.text
    assert r.json()["note"]["redigee_par"] == "createur"


@needs_ffmpeg
@pytest.mark.parametrize("field, value, words", [
    ("sme_fr", "", "SME"),
    ("sme_fr", "Brouhaha du souk", "crochets"),
    ("sme_fr", "[" + "x" * 41 + "]", "42"),
    ("titre", " ", "titre"),
    ("tags", None, "mot-clé"),
    ("auteur", None, "pseudonyme"),
    ("consentement_entrainement", None, "entraînement"),
    ("voix_identifiables", None, "voix"),
])
def test_publish_refuses_incomplete_fiche(client, settings, wav, field, value, words):
    r = publish(client, wav, **{field: value})
    assert r.status_code == 422 and words in r.json()["detail"], r.text
    assert uploaded_files(settings) == []


@needs_ffmpeg
def test_publish_refuses_missing_guarantee(client, wav):
    r = publish(client, wav, garanties=["proprietaire", "voix_consentement"])
    assert r.status_code == 422 and "garantie" in r.json()["detail"].lower()


@needs_ffmpeg
def test_publish_requires_voice_training_guarantee(client, wav):
    r = publish(client, wav, voix_identifiables="true")
    assert r.status_code == 422 and "entraînement" in r.json()["detail"]
    ok = publish(client, wav, voix_identifiables="true", garanties=[*ALL_GUARANTEES, "voix_entrainement"])
    assert ok.status_code == 201, ok.text
    # Without training consent, the fourth guarantee is not asked for.
    assert publish(client, wav, titre="Autre", voix_identifiables="true",
                   consentement_entrainement="false").status_code == 201


@needs_ffmpeg
def test_publish_refuses_non_audio(client, settings, wav):
    r = publish(client, wav, content=b"ceci n'est pas un son", filename="faux.wav")
    assert r.status_code == 422 and "audio" in r.json()["detail"]
    assert uploaded_files(settings) == []
    r = publish(client, wav, filename="souk.txt")
    assert r.status_code == 422 and "format" in r.json()["detail"].lower()


@needs_ffmpeg
def test_publish_refuses_too_large(client, settings, wav):
    settings.library.max_upload_mb = 0.00001
    r = publish(client, wav)
    assert r.status_code == 422 and "Mo" in r.json()["detail"]


@needs_ffmpeg
def test_publish_refuses_note_short_too_long(client, wav):
    note = {"term": "souk", "note_short": "x" * 81, "redigee_par": "createur"}
    r = publish(client, wav, note=json.dumps(note))
    assert r.status_code == 422 and "80" in r.json()["detail"]


def test_sound_id_from_accented_and_arabic_titles():
    taken: set[str] = set()
    assert new_sound_id("Youyous à la fête", taken.__contains__) == "youyous-a-la-fete"
    first = new_sound_id("زغاريد", taken.__contains__)
    taken.add(first)
    assert first == "son"
    assert new_sound_id("زغاريد", taken.__contains__) == "son-2"


@needs_ffmpeg
def test_withdraw_twice_conflicts(client, wav):
    sid = publish(client, wav).json()["id"]
    first = client.post(f"/api/library/{sid}/retirer")
    assert first.status_code == 200 and first.json()["statut"] == "retire"
    again = client.post(f"/api/library/{sid}/retirer")
    assert again.status_code == 409
    assert client.get(f"/api/library/{sid}").json()["retire_le"] == first.json()["retire_le"]


@needs_ffmpeg
def test_withdraw_consent_twice_conflicts(client, wav):
    sid = publish(client, wav).json()["id"]
    first = client.post(f"/api/library/{sid}/retirer-consentement")
    assert first.status_code == 200
    assert first.json()["consentement_entrainement"] is False and first.json()["consentement_retire_le"]
    assert client.post(f"/api/library/{sid}/retirer-consentement").status_code == 409


def test_team_sounds_cannot_be_withdrawn_here(client):
    assert client.post("/api/library/youyous/retirer").status_code == 409
    assert client.post("/api/library/youyous/retirer-consentement").status_code == 409
    assert client.post("/api/library/inconnu/retirer").status_code == 404


def test_note_suggestion_glossary(client, settings):
    r = client.post("/api/library/note-suggestion", json={"titre": "Youyous, zgharit", "tags": ["fete"]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["source"] == "glossaire" and out["glossary_statut"] == "brouillon"
    assert out["note"]["glossary_id"] == "zgharit" and out["note"]["redigee_par"] == "glossaire"
    assert out["note"]["in_glossary"] is True


def test_note_suggestion_llm_fake(client):
    before = client.get("/api/library").json()
    r = client.post("/api/library/note-suggestion", json={"titre": "Pas sur les pavés", "lieu": "Sidi Bou Saïd"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["source"] == "llm" and out["note"]["redigee_par"] == "ia"
    assert out["note"]["in_glossary"] is False and "à vérifier" in out["avertissement"]
    assert out["note"]["modele"] == "fake/simule"
    assert client.get("/api/library").json() == before  # nothing saved


def test_audio_missing_404(client, settings):
    # A team sound whose recording is still pending (like the real library today).
    (settings.resolve(settings.paths.library_sounds) / "youyous.wav").unlink(missing_ok=True)
    r = client.get("/api/library/youyous/audio")
    assert r.status_code == 404 and "introuvable" in r.json()["detail"]
    assert client.get("/api/library/inconnu/audio").status_code == 404


@needs_ffmpeg
def test_publish_skips_id_of_leftover_folder(client, settings, wav):
    # A folder left behind (e.g. a crash between the move and the database write) must not block the title.
    (settings.resolve(settings.paths.library_uploads) / "souk-el-attarine").mkdir(parents=True)
    r = publish(client, wav)
    assert r.status_code == 201, r.text
    assert r.json()["id"] == "souk-el-attarine-2"
