"""Groq first, the local model when Groq says « wait » (core/fallback.py). Groq and Ollama are stand-ins here."""

import httpx
import pytest
from pydantic import BaseModel

import asaru.core.fallback as fallback
from asaru.core import workers
from asaru.core.cache import DiskCache, hash_inputs
from asaru.core.config import load_settings
from asaru.core.http import ProviderError, RateLimitedError, announced_wait_s, request_with_retry
from asaru.core.llm import make_llm
from asaru.core.vision import PROMPT_VERSION, make_vision


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    fallback.reset()
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(fallback, "local_ready", lambda settings, provider, model: True)
    yield
    fallback.reset()


def settings_with(provider="ollama"):
    s = load_settings()
    s.providers.llm = s.providers.vision = "groq"
    s.fallback.provider = provider
    return s


class Reply:
    def __init__(self, content):
        self.content = content

    def json(self):
        return {"choices": [{"message": {"content": self.content}}]}


class FakePost:
    """Groq answers 429 (or not), Ollama answers; records who was asked and whether Groq was asked to wait."""

    def __init__(self, groq_limited=True, ollama_fails=False, groq_text="groq", ollama_text="local"):
        self.calls = []
        self.groq_limited, self.ollama_fails = groq_limited, ollama_fails
        self.groq_text, self.ollama_text = groq_text, ollama_text

    def __call__(self, settings, provider, role, path, body, headers, wait_on_rate_limit=True, **_):
        self.calls.append((provider, role, wait_on_rate_limit, body["model"]))
        if provider == "groq":
            if self.groq_limited and not wait_on_rate_limit:
                raise RateLimitedError(120)
            return Reply(self.groq_text)
        if self.ollama_fails:
            raise ProviderError("Ollama injoignable")
        return Reply(self.ollama_text)


def test_a_429_is_raised_at_once_with_the_wait_it_announced():
    slept = []
    limited = httpx.Response(429, headers={"retry-after": "42"}, text="rate limit")
    with pytest.raises(RateLimitedError) as caught:
        request_with_retry(lambda: limited, sleep=slept.append, wait_on_rate_limit=False)
    assert caught.value.retry_after_s == 42 and slept == []
    assert announced_wait_s(httpx.Response(429, headers={"x-ratelimit-reset-tokens": "1m30s"})) == 90
    assert announced_wait_s(httpx.Response(429)) == 60
    # The default still waits, as before.
    answers = iter([limited, httpx.Response(200, json={})])
    assert request_with_retry(lambda: next(answers), sleep=slept.append).status_code == 200
    assert slept == [42.0]


def test_vision_goes_local_when_groq_says_wait_then_skips_groq_until_the_wait_is_over(monkeypatch, tmp_path):
    post = FakePost()
    monkeypatch.setattr(workers, "post", post)
    cache = DiskCache(tmp_path)
    vision = make_vision(settings_with(), cache)
    (tmp_path / "a.jpg").write_bytes(b"a")
    (tmp_path / "b.jpg").write_bytes(b"b")

    assert vision.describe([tmp_path / "a.jpg"]) == ["local"]
    assert [c[:3] for c in post.calls] == [("groq", "vision", False), ("ollama", "vision", True)]
    assert post.calls[1][3] == "qwen3-vl:4b-instruct"
    assert fallback.paused_for("groq", vision.model) > 100
    assert vision.fallback.used
    # Not cached as Groq's answer: a later run asks Groq again.
    assert cache.get(hash_inputs("groq", vision.model, PROMPT_VERSION, tmp_path / "a.jpg"), "vision") is None
    assert cache.get(hash_inputs("ollama", vision.fallback.model, PROMPT_VERSION, tmp_path / "a.jpg"),
                     "vision") == ["local"]  # the local answer is cached under its own name

    post.calls.clear()
    assert vision.describe([tmp_path / "b.jpg"]) == ["local"]
    assert [c[0] for c in post.calls] == ["ollama"]  # Groq is not asked again during its wait


def test_the_llm_shares_the_pause_and_its_local_answer_is_not_cached_as_groq(monkeypatch, tmp_path):
    class Out(BaseModel):
        ok: bool

    post = FakePost(ollama_text='{"ok": true}')
    monkeypatch.setattr(workers, "post", post)
    cache = DiskCache(tmp_path)
    settings = settings_with()
    llm = make_llm(settings, cache)
    assert llm.complete_json("t", "système", "question", Out).ok is True
    assert [c[:3] for c in post.calls] == [("groq", "llm", False), ("ollama", "llm", True)]
    assert llm.fallback.used and llm.fallback.info()["cloud"] is False
    assert cache.get(hash_inputs("groq", llm.model, "t", "système", "question"), "llm") is None

    # The vision model is the same Groq model: it is paused too, straight to the local model.
    post.calls.clear()
    (tmp_path / "a.jpg").write_bytes(b"a")
    assert make_vision(settings, cache).describe([tmp_path / "a.jpg"]) == ['{"ok": true}']
    assert [c[0] for c in post.calls] == ["ollama"]


def test_without_a_working_local_model_asaru_waits_for_groq_as_before(monkeypatch, tmp_path):
    post = FakePost(ollama_fails=True)
    monkeypatch.setattr(workers, "post", post)
    (tmp_path / "a.jpg").write_bytes(b"a")
    vision = make_vision(settings_with(), DiskCache(None))
    assert vision.describe([tmp_path / "a.jpg"]) == ["groq"]
    assert [c[:3] for c in post.calls] == [("groq", "vision", False), ("ollama", "vision", True),
                                          ("groq", "vision", True)]
    assert not vision.fallback.used

    # Local model not pulled / Ollama off: not even tried.
    fallback.reset()
    monkeypatch.setattr(fallback, "local_ready", lambda settings, provider, model: False)
    post.calls.clear()
    (tmp_path / "b.jpg").write_bytes(b"b")
    assert vision.describe([tmp_path / "b.jpg"]) == ["groq"]
    assert [c[0] for c in post.calls] == ["groq", "groq"]


def test_fallback_off_keeps_the_old_behaviour(monkeypatch, tmp_path):
    post = FakePost()
    monkeypatch.setattr(workers, "post", post)
    vision = make_vision(settings_with("off"), DiskCache(None))
    assert vision.fallback is None
    (tmp_path / "a.jpg").write_bytes(b"a")
    assert vision.describe([tmp_path / "a.jpg"]) == ["groq"]
    assert post.calls == [("groq", "vision", True, vision.model)]
    assert make_llm(settings_with("off"), DiskCache(None)).fallback is None


def test_local_ready_reads_the_models_ollama_holds(monkeypatch):
    monkeypatch.undo()
    fallback.reset()
    settings = settings_with()
    seen = []

    def fake_get(url, timeout):
        seen.append(url)
        return httpx.Response(200, json={"data": [{"id": "qwen3-vl:4b-instruct"}]})

    monkeypatch.setattr(fallback.httpx, "get", fake_get)
    assert fallback.local_ready(settings, "ollama", "qwen3-vl:4b-instruct") is True
    assert fallback.local_ready(settings, "ollama", "qwen3-vl:4b-instruct") is True
    assert len(seen) == 1  # remembered
    assert fallback.local_ready(settings, "ollama", "absent:1b") is False


def test_the_passport_lists_the_local_model_when_it_answered(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from asaru.core.pipeline import _record_providers
    from asaru.core.schemas import Project

    monkeypatch.setattr(workers, "post", FakePost())
    vision = make_vision(settings_with(), DiskCache(None))
    (tmp_path / "a.jpg").write_bytes(b"a")
    vision.describe([tmp_path / "a.jpg"])
    project = Project(id="p", source_video="v.mp4")
    _record_providers(project, SimpleNamespace(_asr=None, _llm=None, _vision=vision, _audio=None))
    assert [(u["provider"], u["cloud"]) for u in project.providers_used] == [("groq", True), ("ollama", False)]
