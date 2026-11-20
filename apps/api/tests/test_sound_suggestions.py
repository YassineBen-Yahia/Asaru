"""AI sound suggestion for a moment of the film: canned in fake mode, ranked by the LLM over the library otherwise."""

import pytest
from fastapi.testclient import TestClient

from asaru.api.app import create_app
from asaru.library.suggest import SoundSuggestion, SoundSuggestionsResult, suggest_sounds
from asaru.modules.foley.library import load_library

from .conftest import needs_ffmpeg, register
from .test_api import InlineExecutor, upload


@pytest.fixture
def app(settings):
    return create_app(settings, executor=InlineExecutor())


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        register(c)
        yield c


def suggest(client, pid, **body):
    return client.post(f"/api/projects/{pid}/sons/suggestions", json={"start": 0, "end": 2, **body})


@needs_ffmpeg
def test_fake_mode_returns_canned_suggestions_with_a_reason(client, test_video):
    pid = upload(client, test_video, modules=["subtitles"]).json()["project"]["id"]
    r = suggest(client, pid, query="souk")
    assert r.status_code == 200, r.text
    first = r.json()["suggestions"][0]
    assert first["sound_id"] == "souk_ambiance" and first["raison"]


@needs_ffmpeg
def test_real_mode_asks_the_llm_and_keeps_only_library_sounds(app, settings, client, test_video, monkeypatch):
    pid = upload(client, test_video, modules=["subtitles"]).json()["project"]["id"]
    settings.providers.asr = settings.providers.llm = "groq"

    class LLM:
        def complete_json(self, *args):
            return SoundSuggestionsResult(suggestions=[
                SoundSuggestion(sound_id="souk_ambiance", raison="Correspond à l'ambiance."),
                SoundSuggestion(sound_id="invente", raison="À ignorer."),
            ])

    monkeypatch.setattr("asaru.api.point_routes.make_llm", lambda *_: LLM())
    r = suggest(client, pid, query="souk")
    assert r.status_code == 200, r.text
    assert [s["sound_id"] for s in r.json()["suggestions"]] == ["souk_ambiance"]


def test_suggest_sounds_in_real_mode_filters_unknown_ids(settings):
    class LLM:
        def complete_json(self, *args):
            return SoundSuggestionsResult(suggestions=[
                SoundSuggestion(sound_id="souk_ambiance", raison="Correspond à l'ambiance."),
                SoundSuggestion(sound_id="invente", raison="À ignorer."),
            ])

    settings.providers.asr = settings.providers.llm = "groq"
    suggestions = suggest_sounds(settings, load_library(settings), 0, 2, [], "souk", llm=LLM())
    assert [suggestion.sound_id for suggestion in suggestions] == ["souk_ambiance"]


@needs_ffmpeg
def test_needs_session_and_ownership(app, client, test_video):
    pid = upload(client, test_video, modules=["subtitles"]).json()["project"]["id"]
    assert suggest(TestClient(app), pid).status_code == 401
    other = TestClient(app)
    register(other, email="bilel@test.tn", pseudonyme="Bilel")
    assert suggest(other, pid).status_code == 404
