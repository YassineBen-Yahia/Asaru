import logging
from types import SimpleNamespace

import httpx
import pytest

from asaru.core.cache import DiskCache
from asaru.core.config import load_settings
from asaru.core.http import CloudNotAllowedError, ProviderError, request_with_retry
from asaru.core.llm import make_llm
from asaru.core.schemas import Project, SoundEvent
from asaru.core.vision import make_vision
from asaru.modules.base import Context
from asaru.modules.culture.module import NotesResult
from asaru.modules.sound.module import SoundAnalysisModule, SoundEventsResult


def resp(code, headers=None):
    return httpx.Response(code, headers=headers or {}, json={"ok": code == 200})


def test_backoff_on_429_then_success():
    seq = iter([resp(429), resp(429, {"retry-after": "1"}), resp(200)])
    sleeps = []
    r = request_with_retry(lambda: next(seq), max_retries=4, backoff_base_s=0.5,
                           sleep=sleeps.append)
    assert r.status_code == 200
    assert sleeps == [0.5, 1.0]


def test_backoff_gives_up_after_max_retries():
    sleeps = []
    with pytest.raises(ProviderError):
        request_with_retry(lambda: resp(429), max_retries=4, backoff_base_s=1, sleep=sleeps.append)
    assert sleeps == [1, 2, 4, 8]


def test_client_error_is_not_retried():
    with pytest.raises(ProviderError):
        request_with_retry(lambda: resp(401), sleep=lambda s: pytest.fail("no retry"))


def test_cloud_providers_refuse_when_cloud_disallowed(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy")
    s = load_settings()
    s.privacy.cloud_allowed = False
    s.providers.llm = "groq"
    with pytest.raises(CloudNotAllowedError, match="cloud"):
        make_llm(s)


def test_vision_provider_refuses_cloud_when_disallowed(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "dummy")
    s = load_settings()
    s.privacy.cloud_allowed = False
    s.providers.vision = "groq"
    with pytest.raises(CloudNotAllowedError, match="cloud"):
        make_vision(s)


def test_fake_vision_is_offline_when_fake_mode_is_enabled(tmp_path):
    s = load_settings()
    s.providers.asr = s.providers.llm = "fake"
    vision = make_vision(s)
    assert vision.describe([tmp_path / "frame.jpg"]) == ["Scène tunisienne simulée à analyser."]
    assert vision.used is True


def test_sound_analysis_uses_vision_and_structured_llm_events(tmp_path):
    class Vision:
        used = True
        def describe(self, images):
            assert images == [tmp_path / "kf_0001.jpg"]
            return ["Une rue animée, sans circulation audible."]
        def info(self):
            return {"role": "vision", "provider": "test", "model": "test", "cloud": False}

    class LLM:
        used = True
        def complete_json(self, task, system, payload, schema):
            assert task == "sound_events" and payload["images"][0]["description"].startswith("Une rue")
            return SoundEventsResult(events=[SoundEvent(
                start=-1, end=99, label="Circulation", query="rue voiture", present_in_audio=False,
            )])
        def info(self):
            return {"role": "llm", "provider": "test", "model": "test", "cloud": False}

    s = load_settings()
    s.providers.asr = s.providers.llm = "ollama"
    (tmp_path / "kf_0001.jpg").write_bytes(b"frame")
    ctx = Context(project=Project(id="sound", source_video="v.mp4", duration_s=2),
                  paths=SimpleNamespace(keyframes=tmp_path), settings=s, logger=logging.getLogger("test"),
                  llm_factory=LLM, asr_factory=lambda: None, vision_factory=Vision)
    SoundAnalysisModule().run(ctx)
    event = ctx.outputs["sound_analysis"]["events"][0]
    assert ctx.outputs["sound_analysis"]["simule"] is False
    assert event["start"] == 0.0 and event["end"] == 2.0


def test_llm_cache_avoids_second_call(tmp_path):
    s = load_settings()
    s.providers.llm = "fake"
    llm = make_llm(s, DiskCache(tmp_path))
    payload = {"items": [{"item_id": "a", "glossaire": {"note_courte": "c", "note_longue": "l"}}]}
    a = llm.complete_json("culture_notes", "sys", payload, NotesResult)
    b = llm.complete_json("culture_notes", "sys", payload, NotesResult)
    assert a == b and llm.n_calls == 1


def test_invalid_json_is_retried_once(tmp_path):
    s = load_settings()
    s.providers.llm = "fake"
    llm = make_llm(s)
    answers = iter(['pas du json', '{"notes": []}'])
    llm._chat = lambda messages, task: next(answers)
    assert llm.complete_json("t", "sys", {"x": 1}, NotesResult).notes == []
    llm2 = make_llm(s)
    llm2._chat = lambda messages, task: "toujours pas"
    with pytest.raises(ProviderError):
        llm2.complete_json("t", "sys", {"x": 2}, NotesResult)
