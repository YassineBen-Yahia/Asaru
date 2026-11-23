import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from asaru.core.config import load_settings
from asaru.core.storage import open_repository

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg absent")


def make_test_video(path: Path, seconds: float = 5.0) -> Path:
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "lavfi", "-i", f"testsrc=duration={seconds}:size=320x240:rate=25",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path),
    ], check=True)
    return path


@pytest.fixture(scope="session")
def test_video(tmp_path_factory) -> Path:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg absent")
    return make_test_video(tmp_path_factory.mktemp("video") / "test5s.mp4")


@pytest.fixture
def test_library(tmp_path) -> Path:
    """Bibliothèque temporaire de sinusoïdes FFmpeg, marquées `synthetique_test`.

    Elle est créée hors de `data/library` pour les tests.
    """
    sounds = tmp_path / "sounds"
    sounds.mkdir()
    records = []
    for rid, freq, sme, ref, tags in [
        ("souk_ambiance", 300, "[Brouhaha du souk]", None, ["souk", "ambiance", "foule"]),
        ("pas_pierre", 600, "[Pas sur les pavés]", None, ["pas", "pierre", "marche"]),
        ("youyous", 1200, "[Youyous au loin]", "zgharit", ["youyous", "zgharit", "fete"]),
    ]:
        if shutil.which("ffmpeg"):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                            f"sine=frequency={freq}:duration=3", str(sounds / f"{rid}.wav")],
                           check=True)
        records.append({"id": rid, "fichier": f"{rid}.wav", "titre": f"TEST {rid}",
                        "tags": tags,
                        "nature": "synthetique_test", "licence": "test", "auteur": "pytest",
                        "sme_fr": sme, "glossary_ref": ref})
    path = tmp_path / "records.yaml"
    path.write_text(yaml.safe_dump(records, allow_unicode=True), encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def _independent_of_local_env(monkeypatch):
    """A developer's .env (ASARU_FAKE=1, real keys, the team's machines) must never change what the tests see."""
    monkeypatch.setenv("ASARU_FAKE", "0")
    monkeypatch.setenv("ASARU_OLLAMA_URLS", "")  # set (even empty), the .env value is not loaded


@pytest.fixture
def settings(tmp_path, test_library):
    s = load_settings()
    s.providers.asr = "fake"
    s.providers.llm = "fake"
    s.paths.storage = tmp_path / "storage"
    s.paths.database = tmp_path / "asaru.db"
    s.paths.library_uploads = tmp_path / "library"
    s.paths.library = test_library
    s.paths.library_sounds = test_library.parent / "sounds"
    return s


@pytest.fixture
def repo(settings):
    return open_repository(settings)


def register(client, email="amel@test.tn", pseudonyme="Amel", password="motdepasse") -> dict:
    """Crée un compte par l'API ; le client garde le cookie de session pour les requêtes suivantes."""
    r = client.post("/api/auth/inscription", json={"email": email, "pseudonyme": pseudonyme, "password": password})
    assert r.status_code == 201, r.text
    return r.json()
