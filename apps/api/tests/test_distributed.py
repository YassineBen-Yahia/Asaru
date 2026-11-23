"""Distributed computing: several Ollama machines share the LLM and vision calls (docs/calcul-reparti.md).

The machines are real little HTTP servers on 127.0.0.1 speaking the OpenAI-compatible API, so the pool,
the failover and the parallel batches are exercised over real sockets."""

import base64
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import BaseModel

from asaru.core import workers
from asaru.core.config import WorkerCfg, apply_ollama_urls, load_settings, normalize_ollama_url
from asaru.core.http import ProviderError
from asaru.core.llm import make_llm
from asaru.core.parallel import run_parallel
from asaru.core.pipeline import run_pipeline
from asaru.core.vision import make_vision
from asaru.core.worker_check import machines_in_use, probe_ollama
from asaru.core.workers import WorkerPool

from .conftest import needs_ffmpeg


class FakeMachine:
    """An Ollama-like machine: answers /v1/chat/completions after `delay`, or with `status`."""

    def __init__(self, name: str, delay: float = 0.0, status: int = 200, models=("modele-test",), vram_share=1.0):
        self.name, self.delay, self.status = name, delay, status
        self.models, self.vram_share = list(models), vram_share
        self.requests: list[dict] = []
        self.active = self.max_active = 0
        self._lock = threading.Lock()
        machine = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802 (http.server API)
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                with machine._lock:
                    machine.requests.append(body)
                    machine.active += 1
                    machine.max_active = max(machine.max_active, machine.active)
                time.sleep(machine.delay)
                with machine._lock:
                    machine.active -= 1
                if machine.status != 200:
                    self.send_response(machine.status)
                    self.end_headers()
                    self.wfile.write(b"erreur simulee")
                    return
                data = json.dumps({"choices": [{"message": {"content": machine.answer(body)}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):  # noqa: N802 (http.server API) — Ollama's own routes, for worker_check
                routes = {
                    "/api/version": {"version": "0.40.17"},
                    "/api/tags": {"models": [{"name": m} for m in machine.models]},
                    "/api/ps": {"models": [{"name": m, "size": 1000, "size_vram": int(1000 * machine.vram_share)}
                                           for m in machine.models]},
                }
                data = json.dumps(routes.get(self.path, {})).encode()
                self.send_response(200 if self.path in routes else 404)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def answer(self, body: dict) -> str:
        content = body["messages"][-1]["content"]
        if isinstance(content, list):  # vision: one line per image, naming the image it was given
            images = [part["image_url"]["url"].split(",", 1)[1] for part in content if part["type"] == "image_url"]
            return "\n".join(f"{base64.b64decode(img).decode()} vue par {self.name}" for img in images)
        return json.dumps({"machine": self.name})

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Answer(BaseModel):
    machine: str


@pytest.fixture
def machines():
    started: list[FakeMachine] = []

    def start(name, **kw):
        started.append(FakeMachine(name, **kw))
        return started[-1]

    yield start
    for m in started:
        m.close()


@pytest.fixture(autouse=True)
def _fresh_pool():
    workers.POOL.reset()
    yield
    workers.POOL.reset()


def dead_url() -> str:
    """An address where nothing listens (a teammate's PC that is off)."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    return f"http://127.0.0.1:{port}/v1"


def ollama_settings(*urls, role="llm"):
    s = load_settings()
    s.providers.llm = s.providers.vision = "ollama"
    s.models["ollama"] = {"llm": "modele-test", "vision": "modele-test"}
    s.http.max_retries, s.http.backoff_base_s, s.http.connect_timeout_s = 1, 0.01, 2
    s.distributed.workers = {"ollama": {role: [WorkerCfg.model_validate(u) for u in urls]}}
    return s


# --- configuration ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("typed, url", [
    ("100.64.0.2", "http://100.64.0.2:11434/v1"),
    ("localhost:11434", "http://localhost:11434/v1"),
    ("http://pc-pc2:11434/", "http://pc-pc2:11434/v1"),
    ("http://100.64.0.2:11434/v1", "http://100.64.0.2:11434/v1"),
    ("https://gpu.example:8443/v1", "https://gpu.example:8443/v1"),
])
def test_an_ollama_address_is_accepted_as_a_person_types_it(typed, url):
    assert normalize_ollama_url(typed) == url


def test_env_line_sets_the_same_machines_for_llm_and_vision_in_order():
    s = load_settings()
    apply_ollama_urls(s, "louay=localhost, pc2=100.64.0.2,100.64.0.3")
    for role in ("llm", "vision"):
        machines = s.workers("ollama", role)
        assert [m.url for m in machines] == ["http://localhost:11434/v1", "http://100.64.0.2:11434/v1",
                                             "http://100.64.0.3:11434/v1"]
        assert [m.label for m in machines] == ["louay", "pc2", "100.64.0.3:11434"]
    assert s.parallelism("ollama", "llm") == 3


def test_without_machines_nothing_changes_one_call_at_a_time():
    s = load_settings()
    apply_ollama_urls(s, "")
    assert s.workers("ollama", "llm") == [] and s.parallelism("ollama", "llm") == 1
    assert s.parallelism("groq", "vision") == 1


def test_settings_yaml_accepts_the_three_forms_of_a_machine():
    s = load_settings()
    s.distributed = type(s.distributed).model_validate({"workers": {"ollama": {"llm": [
        "100.64.0.2", "pc2=100.64.0.3", {"url": "pc3", "name": "pc3", "parallel": 2}]}}})
    assert [(m.label, m.url, m.parallel) for m in s.workers("ollama", "llm")] == [
        ("100.64.0.2:11434", "http://100.64.0.2:11434/v1", 1),
        ("pc2", "http://100.64.0.3:11434/v1", 1),
        ("pc3", "http://pc3:11434/v1", 2),
    ]
    assert s.parallelism("ollama", "llm") == 4


# --- the pool -----------------------------------------------------------------------------------------------

def test_the_first_free_machine_is_preferred_and_a_busy_one_is_skipped():
    pool = WorkerPool()
    urls = pool.register([WorkerCfg(url="a"), WorkerCfg(url="b")])
    assert pool.acquire(urls) == "a"
    assert pool.acquire(urls) == "b"  # a is busy (one request per GPU)
    with pytest.raises(TimeoutError):
        pool.acquire(urls, wait_s=0.1)
    pool.release("a", ok=True, seconds=1)
    assert pool.acquire(urls) == "a"


def test_a_failed_machine_is_avoided_during_its_cooldown_unless_all_are_down():
    now = [0.0]
    pool = WorkerPool(clock=lambda: now[0])
    urls = pool.register([WorkerCfg(url="a"), WorkerCfg(url="b")])
    pool.release(pool.acquire(urls), ok=False, seconds=0, error="éteint", cooldown_s=60)
    assert pool.acquire(urls) == "b"
    pool.release("b", ok=False, seconds=0, error="éteint", cooldown_s=60)
    assert pool.acquire(urls) == "a"  # both down: still tried, the preferred first
    pool.release("a", ok=True, seconds=0)
    now[0] = 61
    assert pool.snapshot()["a"]["echecs"] == 1


# --- calls over real sockets --------------------------------------------------------------------------------

def test_a_machine_that_is_off_is_skipped_and_then_avoided(machines):
    live = machines("pc2")
    s = ollama_settings(f"eteint={dead_url()}", f"pc2={live.url}")
    llm = make_llm(s)
    assert llm.complete_json("t1", "sys", "q1", Answer).machine == "pc2"
    assert llm.complete_json("t2", "sys", "q2", Answer).machine == "pc2"
    stats = {v["machine"]: v for v in workers.POOL.snapshot().values()}
    assert stats["eteint"]["echecs"] == 1 and stats["eteint"]["appels"] == 1  # not tried again in its cooldown
    assert stats["pc2"]["appels"] == 2


def test_a_model_missing_on_every_machine_fails_at_once_without_waiting(machines):
    a, b = machines("a", status=404), machines("b", status=404)
    s = ollama_settings(a.url, b.url)
    sleeps = []
    with pytest.raises(ProviderError, match="Aucune machine n'a répondu") as err:
        workers.post(s, "ollama", "llm", "/chat/completions", {"model": "x"}, {}, sleep=sleeps.append)
    assert sleeps == [] and "HTTP 404" in str(err.value)


def test_busy_machines_are_retried_with_backoff_then_the_call_fails(machines):
    a = machines("a", status=503)
    s = ollama_settings(a.url)
    s.http.max_retries = 2
    sleeps = []
    with pytest.raises(ProviderError, match="HTTP 503"):
        workers.post(s, "ollama", "llm", "/chat/completions", {"model": "x"}, {}, sleep=sleeps.append)
    assert sleeps == [0.01, 0.02] and len(a.requests) == 3


def test_vision_batches_go_to_several_machines_at_once_and_keep_their_order(machines, tmp_path):
    a, b = machines("a", delay=0.4), machines("b", delay=0.4)
    s = ollama_settings(a.url, b.url, role="vision")
    s.distributed.vision_batch_size = 2
    frames = []
    for i in range(8):
        frames.append(tmp_path / f"kf_{i}.jpg")
        frames[-1].write_bytes(f"image{i}".encode())
    vision = make_vision(s)
    assert vision.parallelism == 2
    t0 = time.perf_counter()
    descriptions = vision.describe(frames)
    elapsed = time.perf_counter() - t0
    assert [d.split()[0] for d in descriptions] == [f"image{i}" for i in range(8)]
    assert len(a.requests) + len(b.requests) == 4 and a.requests and b.requests
    assert a.max_active == 1 and b.max_active == 1  # never two requests on one GPU
    assert elapsed < 4 * 0.4 * 0.85  # 4 batches on 2 machines: about 2 × 0.4 s, not 4 × 0.4 s


def test_one_machine_never_gets_two_calls_at_once_even_from_parallel_callers(machines):
    a = machines("a", delay=0.1)
    s = ollama_settings(a.url)
    llm = make_llm(s)
    run_parallel(lambda i: llm.complete_json(f"t{i}", "sys", f"q{i}", Answer), range(5), max_workers=5)
    assert len(a.requests) == 5 and a.max_active == 1


def test_without_machines_the_single_endpoint_is_called_as_before(machines):
    a = machines("seule")
    s = ollama_settings(a.url)
    s.distributed.workers = {}
    s.endpoints["ollama"] = a.url
    llm = make_llm(s)
    assert llm.parallelism == 1
    assert llm.complete_json("t", "sys", "q", Answer).machine == "seule"
    assert workers.POOL.snapshot() == {}  # no pool involved


# --- parallel helper and modules ----------------------------------------------------------------------------

def test_run_parallel_keeps_the_order_and_is_sequential_with_one_machine():
    caller = threading.current_thread()
    seen = []
    assert run_parallel(lambda i: seen.append(threading.current_thread()) or i * 2, [1, 2, 3], 1) == [2, 4, 6]
    assert all(t is caller for t in seen)
    assert run_parallel(lambda i: time.sleep(0.05 * (3 - i)) or i, [0, 1, 2], 3) == [0, 1, 2]


def test_run_parallel_raises_the_first_failure():
    def boom(i):
        if i == 1:
            raise ValueError("lot 1")
        return i

    with pytest.raises(ValueError, match="lot 1"):
        run_parallel(boom, [0, 1, 2], 3)


@needs_ffmpeg
def test_the_pipeline_gives_the_same_result_with_several_machines(settings, tmp_path, test_video, monkeypatch):
    """Fan-out in subtitles (batches) and culture (two calls) changes the speed, never the result."""
    from asaru.core import parallel
    from asaru.core.storage import open_repository
    from asaru.modules.culture import module as culture
    from asaru.modules.translation import module as translation

    fanned_out = []

    def spy(fn, items, max_workers):
        items = list(items)
        fanned_out.append((len(items), max_workers))
        return parallel.run_parallel(fn, items, max_workers)

    monkeypatch.setattr(translation, "run_parallel", spy)
    monkeypatch.setattr(culture, "run_parallel", spy)
    settings.subtitles.batch_size = 1  # 3 fake segments → 3 subtitle batches

    def run(name, n_machines):
        s = settings.model_copy(deep=True)
        s.paths.storage, s.paths.database = tmp_path / name / "storage", tmp_path / name / "asaru.db"
        if n_machines:
            s.distributed.workers = {"fake": {"llm": [WorkerCfg(url=f"m{i}") for i in range(n_machines)]}}
        repo = open_repository(s)
        project = run_pipeline(test_video, ["subtitles", "culture", "foley"], s, repo, project_id="p",
                               echo=lambda *_: None)
        assert [j.status for j in project.jobs] == ["termine"] * 6
        points = [p.model_dump(exclude={"created_at"}) for p in repo.load_points("p")]
        return points, repo.load_artifact("p", "subtitles_fr.json")

    one = run("une", 0)
    assert fanned_out == [(3, 1), (2, 1)]  # subtitles: 3 batches, culture: 2 calls, one at a time
    fanned_out.clear()
    three = run("trois", 3)
    assert fanned_out == [(3, 3), (2, 3)]  # the same calls, up to 3 at once
    assert three == one
    assert len(one[1]["lines"]) == 3 and any(p["type"] == "sens" for p in one[0])


# --- checking the machines (scripts/check_workers.py) -------------------------------------------------------

def test_machines_in_use_merges_roles_by_address_and_falls_back_to_the_single_endpoint():
    s = load_settings()
    s.providers.llm = s.providers.vision = "ollama"
    s.models["ollama"] = {"llm": "gemma4:12b", "vision": "gemma4:12b"}
    assert [m["label"] for m in machines_in_use(s)] == ["adresse unique"]
    apply_ollama_urls(s, "louay=localhost,pc2=100.64.0.2")
    found = machines_in_use(s)
    assert [m["label"] for m in found] == ["louay", "pc2"]
    assert found[0]["roles"] == {"llm": "gemma4:12b", "vision": "gemma4:12b"}


def test_probe_reports_a_ready_machine_a_missing_model_and_a_model_spilling_on_the_processor(machines):
    s = ollama_settings()
    ready = probe_ollama(machines("a").url, ["modele-test"], s)
    assert ready["joignable"] and not ready["problemes"] and not ready["avertissements"]
    assert ready["modeles"]["modele-test"]["sur_la_carte_pct"] == 100
    assert "premier_appel_s" in ready["modeles"]["modele-test"]

    missing = probe_ollama(machines("b", models=["autre"]).url, ["modele-test"], s, generate=False)
    assert missing["problemes"] == ["modèle « modele-test » absent (ollama pull modele-test)"]

    spilling = probe_ollama(machines("c", vram_share=0.55).url, ["modele-test"], s, generate=False)
    assert not spilling["problemes"] and "55 %" in spilling["avertissements"][0]

    off = probe_ollama(dead_url(), ["modele-test"], s)
    assert not off["joignable"] and off["problemes"][0].startswith("injoignable")


def test_a_machine_listed_twice_is_one_machine(machines):
    a = machines("a")
    s = ollama_settings(f"a={a.url}", f"encore={a.url}")
    assert make_llm(s).complete_json("t", "sys", "q", Answer).machine == "a"


def test_an_unexpected_error_frees_the_machine_for_the_next_calls(machines, monkeypatch):
    a = machines("a")
    s = ollama_settings(a.url)
    real = workers.httpx.Client.post

    def broken_once(self, *args, **kwargs):
        monkeypatch.setattr(workers.httpx.Client, "post", real)
        raise RuntimeError("inattendu")

    monkeypatch.setattr(workers.httpx.Client, "post", broken_once)
    with pytest.raises(RuntimeError, match="inattendu"):
        workers.post(s, "ollama", "llm", "/chat/completions", {"model": "x"}, {})
    # Its slot was given back: the next call does not wait forever.
    body = {"model": "x", "messages": [{"role": "user", "content": "q"}]}
    assert workers.post(s, "ollama", "llm", "/chat/completions", body, {}).status_code == 200
