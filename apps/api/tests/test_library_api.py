"""Publishing sounds over the API: fiche, SME, guarantees, audio, note suggestion, withdrawals."""

import json
import math
import subprocess
from array import array

import pytest
from fastapi.testclient import TestClient

from asaru.api.app import create_app
from asaru.library.publish import new_sound_id

from .conftest import needs_ffmpeg, register

ALL_GUARANTEES = ["proprietaire", "voix_consentement", "pas_de_musique_tiers"]


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        register(c)
        yield c


@pytest.fixture
def other(app, client):
    """A second account (Bilel), with its own cookie jar; the app's lifespan already runs in `client`."""
    c = TestClient(app)
    register(c, email="bilel@test.tn", pseudonyme="Bilel")
    return c


@pytest.fixture
def wav(settings):
    path = settings.resolve(settings.paths.library_sounds) / "souk_ambiance.wav"
    if not path.exists():
        pytest.skip("ffmpeg absent")
    return path


def form(**kw):
    data = {"titre": "Souk El Attarine", "description": "Matinée au souk, marchands et passants.",
            "tags": ["souk", "foule"], "lieu": "Tunis, médina", "contexte": "matinée, jour de marché",
            "prix": "0", "sme_fr": "[Brouhaha du souk]", "voix_identifiables": "false",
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
    assert sound["licence"] is None and sound["auteur"] == "Amel" and sound["prix"] == 0
    assert (settings.resolve(settings.paths.library_uploads) / "souk-el-attarine").is_dir()
    audio = client.get("/api/library/souk-el-attarine/audio")
    assert audio.status_code == 200 and audio.content == wav.read_bytes()  # free: no tag, the recording itself
    clean = client.get("/api/library/souk-el-attarine/fichier")
    assert clean.status_code == 200 and clean.content == wav.read_bytes()
    listed = {s["id"]: s for s in client.get("/api/library").json()}
    assert listed["souk-el-attarine"]["auteur"] == "Amel"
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
    r = client.post("/api/library/note-suggestion", json={"titre": "Pas sur les pavés", "lieu": "Cour intérieure"})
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


def _pcm_rms(path, seconds=0.15):
    """RMS of the first `seconds` of a file decoded to mono 44.1 kHz s16 PCM."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", "44100", "-"],
                         capture_output=True, check=True).stdout
    samples = array("h")
    samples.frombytes(raw[: int(44100 * seconds) * 2])
    return math.sqrt(sum(s * s for s in samples) / len(samples))


@needs_ffmpeg
def test_audio_serves_tagged_preview_of_a_paying_sound(client, other, settings, wav):
    # A paying sound: any signed-in account gets the tagged preview, never the clean file.
    sid = publish(client, wav, prix="20").json()["id"]
    r = other.get(f"/api/library/{sid}/audio")
    assert r.status_code == 200 and r.headers["content-type"].startswith("audio/")
    assert r.content != wav.read_bytes()
    cached = list((settings.resolve(settings.paths.library_uploads) / "apercus").glob(f"{sid}-*.m4a"))
    assert len(cached) == 1
    first = cached[0].stat().st_mtime_ns
    again = other.get(f"/api/library/{sid}/audio")
    assert again.status_code == 200 and again.content == r.content
    assert cached[0].stat().st_mtime_ns == first


@needs_ffmpeg
def test_audio_of_a_free_sound_is_untagged(client, other, wav):
    # Team sound and creator sound at 0 credits: nothing to protect, so no tag.
    assert other.get("/api/library/souk_ambiance/audio").content == wav.read_bytes()
    sid = publish(client, wav, prix="0").json()["id"]
    assert other.get(f"/api/library/{sid}/audio").content == wav.read_bytes()
    # Once the creator sets a price, the preview is tagged.
    assert client.put(f"/api/library/{sid}/prix", json={"prix": 5}).status_code == 200
    assert other.get(f"/api/library/{sid}/audio").content != wav.read_bytes()


@needs_ffmpeg
def test_preview_contains_the_beep(client, other, settings, wav, tmp_path):
    sid = publish(client, wav, prix="20").json()["id"]
    r = other.get(f"/api/library/{sid}/audio")
    preview = tmp_path / "preview.m4a"
    preview.write_bytes(r.content)
    assert _pcm_rms(preview) > _pcm_rms(wav)  # the tag adds energy in the first 0.15 s


@needs_ffmpeg
def test_preview_regenerates_when_source_changes(client, settings, wav):
    from asaru.library.preview import tagged_preview
    from asaru.library.store import sound_store

    rec = sound_store(settings).all()["souk_ambiance"]
    first = tagged_preview(rec, settings)
    src = wav
    original = src.read_bytes()
    try:
        src.write_bytes(original + b"\0\0" * 100)
        second = tagged_preview(rec, settings)
    finally:
        src.write_bytes(original)
    assert second != first and second.exists() and not first.exists()


@needs_ffmpeg
def test_stale_preview_that_cannot_be_removed_does_not_fail_the_new_one(client, settings, wav, monkeypatch):
    # Windows: an older preview may still be open (a client is streaming it). Regenerating must still succeed.
    from pathlib import Path

    from asaru.library.preview import tagged_preview
    from asaru.library.store import sound_store

    rec = sound_store(settings).all()["souk_ambiance"]
    first = tagged_preview(rec, settings)
    original = wav.read_bytes()
    real_unlink = Path.unlink

    def locked(self, *args, **kwargs):
        if self == first:
            raise PermissionError("fichier ouvert par un autre processus")
        return real_unlink(self, *args, **kwargs)

    try:
        wav.write_bytes(original + b"\0\0" * 100)
        monkeypatch.setattr(Path, "unlink", locked)
        second = tagged_preview(rec, settings)
    finally:
        monkeypatch.undo()
        wav.write_bytes(original)
    assert second != first and second.exists()


@needs_ffmpeg
def test_publish_skips_id_of_leftover_folder(client, settings, wav):
    # A folder left behind (e.g. a crash between the move and the database write) must not block the title.
    (settings.resolve(settings.paths.library_uploads) / "souk-el-attarine").mkdir(parents=True)
    r = publish(client, wav)
    assert r.status_code == 201, r.text
    assert r.json()["id"] == "souk-el-attarine-2"


@needs_ffmpeg
def test_publish_uses_account_pseudonym_and_price(client, other, wav):
    r = publish(client, wav, auteur="Quelqu'un d'autre", prix="20")
    assert r.status_code == 201, r.text
    sound = r.json()
    assert sound["auteur"] == "Amel" and sound["prix"] == 20
    assert "owner_id" not in sound
    assert sound["prix_detail"] == {"createur": 20, "commission": 1, "total": 21}
    assert sound["est_a_moi"] is True
    seen = other.get(f"/api/library/{sound['id']}").json()
    assert seen["est_a_moi"] is False and seen["auteur"] == "Amel" and "owner_id" not in seen
    listed = {s["id"]: s for s in other.get("/api/library").json()}
    assert listed[sound["id"]]["est_a_moi"] is False
    assert all("owner_id" not in s for s in listed.values())
    for r in (client.put(f"/api/library/{sound['id']}/prix", json={"prix": 5}),
              client.post(f"/api/library/{sound['id']}/retirer-consentement"),
              client.post(f"/api/library/{sound['id']}/retirer")):
        assert r.status_code == 200 and "owner_id" not in r.json()
    assert listed["youyous"]["est_a_moi"] is False and listed["youyous"]["prix_detail"]["total"] == 0


@needs_ffmpeg
@pytest.mark.parametrize("prix", [None, "-1", "1001", "abc", "1.5", ""])
def test_publish_price_rules(client, settings, wav, prix):
    r = publish(client, wav, prix=prix)
    assert r.status_code == 422 and isinstance(r.json()["detail"], str), r.text
    assert "prix" in r.json()["detail"].lower()
    assert uploaded_files(settings) == []


@needs_ffmpeg
def test_publish_price_bounds_are_accepted(client, wav):
    assert publish(client, wav, prix="0").status_code == 201
    assert publish(client, wav, titre="Cher", prix="1000").status_code == 201


@needs_ffmpeg
def test_only_owner_can_withdraw_or_change_price_or_download(client, other, wav):
    sid = publish(client, wav, prix="10").json()["id"]
    refused = "Seul le créateur de ce son peut faire cela."
    for method, url, body in [
        ("POST", f"/api/library/{sid}/retirer", None),
        ("POST", f"/api/library/{sid}/retirer-consentement", None),
        ("PUT", f"/api/library/{sid}/prix", {"prix": 5}),
        ("GET", f"/api/library/{sid}/fichier", None),
    ]:
        r = other.request(method, url, json=body)
        assert r.status_code == 403 and r.json()["detail"] == refused, (method, url, r.status_code)
    assert client.get(f"/api/library/{sid}").json()["prix"] == 10  # nothing changed
    file = client.get(f"/api/library/{sid}/fichier")
    assert file.status_code == 200 and file.content == wav.read_bytes()
    assert client.put(f"/api/library/{sid}/prix", json={"prix": 5}).status_code == 200
    assert client.post(f"/api/library/{sid}/retirer-consentement").status_code == 200
    assert client.post(f"/api/library/{sid}/retirer").status_code == 200


@needs_ffmpeg
def test_change_price(client, wav):
    # Without training consent the normal 10 % commission applies (with it: 5 %, 40 -> 42).
    sid = publish(client, wav, prix="10", consentement_entrainement="false").json()["id"]
    r = client.put(f"/api/library/{sid}/prix", json={"prix": 40})
    assert r.status_code == 200, r.text
    assert r.json()["prix"] == 40 and r.json()["prix_detail"]["total"] == 44
    for bad in (-1, 1001):
        r = client.put(f"/api/library/{sid}/prix", json={"prix": bad})
        assert r.status_code == 422 and isinstance(r.json()["detail"], str)
    assert client.put(f"/api/library/{sid}/prix", json={"prix": "abc"}).status_code == 422
    client.post(f"/api/library/{sid}/retirer")
    assert client.put(f"/api/library/{sid}/prix", json={"prix": 1}).status_code == 409


def test_team_sounds_have_no_owner(client):
    assert client.put("/api/library/youyous/prix", json={"prix": 3}).status_code == 409
    assert client.get("/api/library/youyous/fichier").status_code == 403
    assert client.put("/api/library/inconnu/prix", json={"prix": 3}).status_code == 404
    assert client.get("/api/library/inconnu/fichier").status_code == 404
