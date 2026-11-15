import httpx
import pytest

from asaru.core.cache import DiskCache
from asaru.core.config import load_settings
from asaru.core.http import CloudNotAllowedError, ProviderError, request_with_retry
from asaru.core.llm import make_llm
from asaru.modules.culture.module import NotesResult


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
